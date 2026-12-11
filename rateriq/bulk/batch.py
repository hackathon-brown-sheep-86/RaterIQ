"""An uploaded batch of policies, the inputs as uploaded and as edited in the worksheets."""

from __future__ import annotations

import secrets
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone

from rateriq.bulk.parser import ParsedFile, RowError
from rateriq.models import WorkbookInputs


@dataclass(frozen=True, slots=True)
class BatchPolicy:
    row: int  # row number in the uploaded file
    uploaded: WorkbookInputs
    inputs: WorkbookInputs  # current inputs, including edits made in the worksheets

    @property
    def edited(self) -> bool:
        return self.inputs != self.uploaded


@dataclass(frozen=True, slots=True)
class Batch:
    filename: str
    uploaded_at: datetime
    policies: tuple[BatchPolicy, ...]
    rejected: tuple[RowError, ...] = ()
    warnings: tuple[str, ...] = ()
    # Tells this upload apart from later ones, so a page left open from an earlier batch cannot change a newer one.
    id: str = field(default_factory=lambda: secrets.token_hex(8))

    @classmethod
    def from_file(cls, filename: str, parsed: ParsedFile, uploaded_at: datetime | None = None) -> Batch:
        policies = tuple(BatchPolicy(p.row, p.inputs, p.inputs) for p in parsed.policies)
        return cls(
            filename=filename,
            uploaded_at=uploaded_at or datetime.now(timezone.utc),
            policies=policies,
            rejected=parsed.rejected,
            warnings=parsed.warnings,
        )

    def __len__(self) -> int:
        return len(self.policies)

    @property
    def edited_count(self) -> int:
        return sum(1 for policy in self.policies if policy.edited)

    def with_inputs(self, index: int, inputs: WorkbookInputs) -> Batch:
        policies = list(self.policies)
        policies[index] = replace(policies[index], inputs=inputs)
        return replace(self, policies=tuple(policies))

    def reverted(self, index: int | None = None) -> Batch:
        """Undo worksheet edits for one policy, or for every policy when ``index`` is None."""
        policies = tuple(
            replace(policy, inputs=policy.uploaded) if index is None or position == index else policy
            for position, policy in enumerate(self.policies)
        )
        return replace(self, policies=policies)
