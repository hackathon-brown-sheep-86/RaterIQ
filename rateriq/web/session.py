"""Per-browser workbook state.

Each browser session owns its own copy of the editable inputs (Risk Input + Claims
History), held in memory and identified by an HttpOnly cookie. Every page is rendered by
recalculating the workbook from that state, so all sheets stay dynamically connected.

A session can also hold an uploaded bulk batch. While a batch policy is open (``active``),
the worksheets show that policy and edits are written back to it; otherwise they show the
session's own single quote.

Pages post back the :attr:`SessionState.target` they were rendered for, so a change always
applies to the quote or policy that page showed, even if another tab (or a navigation click
racing an autosave) has since opened a different one.
"""

from __future__ import annotations

import secrets
import threading
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field, replace

from starlette.requests import Request
from starlette.responses import Response

from rateriq.bulk.batch import Batch, BatchPolicy
from rateriq.config import SESSION_COOKIE_MAX_AGE, SESSION_COOKIE_NAME, SESSION_MAX_BATCHES, SESSION_MAX_ENTRIES
from rateriq.models import WorkbookInputs

_SESSIONLESS_PREFIXES = ("/static", "/api", "/docs", "/redoc", "/openapi.json")
QUOTE_TARGET = "quote"


class StaleTargetError(LookupError):
    """A change was posted for a batch policy the session no longer has (new upload, cleared or evicted)."""


@dataclass(frozen=True, slots=True)
class SessionState:
    quote: WorkbookInputs = field(default_factory=WorkbookInputs)  # the single quote
    batch: Batch | None = None
    active: int | None = None  # index of the batch policy shown in the worksheets

    @property
    def viewing_batch(self) -> bool:
        return self.batch is not None and self.active is not None and 0 <= self.active < len(self.batch.policies)

    @property
    def active_policy(self) -> BatchPolicy | None:
        return self.batch.policies[self.active] if self.viewing_batch else None

    @property
    def inputs(self) -> WorkbookInputs:
        """The workbook the worksheets show: the open batch policy, or the single quote."""
        policy = self.active_policy
        return policy.inputs if policy is not None else self.quote

    @property
    def target(self) -> str:
        """Names what the worksheets show: ``quote``, or ``<batch id>:<policy index>``."""
        return f"{self.batch.id}:{self.active}" if self.viewing_batch else QUOTE_TARGET

    def viewing(self, target: str | None) -> SessionState:
        """This state with the worksheets showing ``target`` (``None`` keeps the current view)."""
        if target is None or target == self.target:
            return self
        if target == QUOTE_TARGET:
            return replace(self, active=None)
        batch_id, _, number = target.partition(":")
        try:
            index = int(number)
        except ValueError:
            index = -1
        if self.batch is None or batch_id != self.batch.id or not 0 <= index < len(self.batch.policies):
            raise StaleTargetError(target)
        return replace(self, active=index)

    def with_inputs(self, inputs: WorkbookInputs) -> SessionState:
        if self.viewing_batch:
            return replace(self, batch=self.batch.with_inputs(self.active, inputs))
        return replace(self, quote=inputs)

    def edit(self, change: Callable[[WorkbookInputs], WorkbookInputs], target: str | None = None) -> SessionState:
        """Apply ``change`` to the inputs of ``target`` (default: what is shown), keeping the current view."""
        view = self.viewing(target)
        return replace(view.with_inputs(change(view.inputs)), active=self.active)

    def reset(self, target: str | None = None) -> SessionState:
        """Revert ``target``'s batch policy to its uploaded values, or reset the single quote to the demo case."""
        view = self.viewing(target)
        if view.viewing_batch:
            view = replace(view, batch=view.batch.reverted(view.active))
        else:
            view = replace(view, quote=WorkbookInputs())
        return replace(view, active=self.active)

    def with_batch(self, batch: Batch | None) -> SessionState:
        return replace(self, batch=batch, active=None)

    def open(self, index: int | None) -> SessionState:
        if index is not None and (self.batch is None or not 0 <= index < len(self.batch.policies)):
            index = None
        return replace(self, active=index)


class SessionStore:
    """Thread-safe, size-bounded (least recently used eviction) in-memory session store.

    At most ``max_batches`` sessions keep an uploaded batch; beyond that the least recently
    used session's batch is dropped (its single quote is kept).
    """

    def __init__(self, max_entries: int = SESSION_MAX_ENTRIES, max_batches: int = SESSION_MAX_BATCHES) -> None:
        self._entries: OrderedDict[str, SessionState] = OrderedDict()
        self._lock = threading.Lock()
        self._max_entries = max_entries
        self._max_batches = max_batches

    def __contains__(self, session_id: object) -> bool:
        with self._lock:
            return session_id in self._entries

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)

    def create(self) -> str:
        session_id = secrets.token_urlsafe(24)
        self.update_state(session_id, lambda state: state)
        return session_id

    def state(self, session_id: str) -> SessionState:
        return self.update_state(session_id, lambda state: state)

    def get(self, session_id: str) -> WorkbookInputs:
        """The inputs the worksheets show (the open batch policy or the single quote)."""
        return self.state(session_id).inputs

    def update_state(self, session_id: str, change: Callable[[SessionState], SessionState]) -> SessionState:
        """Atomically apply ``change`` to a session's state (no lost updates between tabs)."""
        with self._lock:
            updated = change(self._entries.get(session_id) or SessionState())
            self._entries[session_id] = updated
            self._entries.move_to_end(session_id)
            while len(self._entries) > self._max_entries:
                self._entries.popitem(last=False)
            self._limit_batches()
            return updated

    def update(
        self, session_id: str, change: Callable[[WorkbookInputs], WorkbookInputs], target: str | None = None
    ) -> SessionState:
        """Apply ``change`` to the inputs of ``target`` (default: what the worksheets show).

        Raises :class:`StaleTargetError`, leaving the session unchanged, if the target policy is gone.
        """
        return self.update_state(session_id, lambda state: state.edit(change, target))

    def reset(self, session_id: str, target: str | None = None) -> None:
        self.update_state(session_id, lambda state: state.reset(target))

    def _limit_batches(self) -> None:
        holders = [key for key, state in self._entries.items() if state.batch is not None]
        for key in holders[: max(0, len(holders) - self._max_batches)]:  # oldest first
            self._entries[key] = self._entries[key].with_batch(None)


async def session_middleware(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    """Attach ``request.state.session_id`` to page requests, issuing a cookie for new sessions."""
    if request.url.path.startswith(_SESSIONLESS_PREFIXES):
        return await call_next(request)
    store: SessionStore = request.app.state.sessions
    session_id = request.cookies.get(SESSION_COOKIE_NAME)
    is_new = not session_id or session_id not in store
    if is_new:
        session_id = store.create()
    request.state.session_id = session_id
    response = await call_next(request)
    if is_new:
        response.set_cookie(
            SESSION_COOKIE_NAME, session_id, max_age=SESSION_COOKIE_MAX_AGE, httponly=True, samesite="lax"
        )
    return response
