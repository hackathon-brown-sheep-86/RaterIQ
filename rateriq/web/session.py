"""Per-browser workbook state.

Each browser session owns its own copy of the editable inputs (Risk Input + Claims
History), held in memory and identified by an HttpOnly cookie. Every page is rendered by
recalculating the workbook from that state, so all sheets stay dynamically connected.
"""

from __future__ import annotations

import secrets
import threading
from collections import OrderedDict
from collections.abc import Awaitable, Callable

from starlette.requests import Request
from starlette.responses import Response

from rateriq.config import SESSION_COOKIE_MAX_AGE, SESSION_COOKIE_NAME, SESSION_MAX_ENTRIES
from rateriq.models import WorkbookInputs

_SESSIONLESS_PREFIXES = ("/static", "/api", "/docs", "/redoc", "/openapi.json")


class SessionStore:
    """Thread-safe, size-bounded (least recently used eviction) in-memory session store."""

    def __init__(self, max_entries: int = SESSION_MAX_ENTRIES) -> None:
        self._entries: OrderedDict[str, WorkbookInputs] = OrderedDict()
        self._lock = threading.Lock()
        self._max_entries = max_entries

    def __contains__(self, session_id: object) -> bool:
        with self._lock:
            return session_id in self._entries

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)

    def create(self) -> str:
        session_id = secrets.token_urlsafe(24)
        self.save(session_id, WorkbookInputs())
        return session_id

    def get(self, session_id: str) -> WorkbookInputs:
        with self._lock:
            inputs = self._entries.get(session_id)
            if inputs is None:
                inputs = WorkbookInputs()
                self._entries[session_id] = inputs
            self._touch(session_id)
            return inputs

    def save(self, session_id: str, inputs: WorkbookInputs) -> None:
        with self._lock:
            self._entries[session_id] = inputs
            self._touch(session_id)

    def update(self, session_id: str, change: Callable[[WorkbookInputs], WorkbookInputs]) -> WorkbookInputs:
        """Atomically apply ``change`` to a session's inputs (no lost updates between tabs)."""
        with self._lock:
            updated = change(self._entries.get(session_id) or WorkbookInputs())
            self._entries[session_id] = updated
            self._touch(session_id)
            return updated

    def reset(self, session_id: str) -> None:
        self.save(session_id, WorkbookInputs())

    def _touch(self, session_id: str) -> None:
        self._entries.move_to_end(session_id)
        while len(self._entries) > self._max_entries:
            self._entries.popitem(last=False)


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
