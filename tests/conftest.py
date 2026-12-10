from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from rateriq.data import load_reference_data
from rateriq.engine import rate
from rateriq.models import ClaimYear, RatingResult, ReferenceData, RiskInput, WorkbookInputs
from rateriq.web.app import create_app


@pytest.fixture(scope="session")
def reference() -> ReferenceData:
    return load_reference_data()


@pytest.fixture
def rate_with(reference: ReferenceData):
    """Rate the demo case with selected Risk Input fields (and optionally claims) overridden."""

    def _rate(claims: tuple[ClaimYear, ...] | None = None, **risk_changes: object) -> RatingResult:
        inputs = WorkbookInputs(risk_input=RiskInput(**risk_changes))
        if claims is not None:
            inputs = inputs.model_copy(update={"claims_history": claims})
        return rate(inputs, reference)

    return _rate


@pytest.fixture
def client():
    with TestClient(create_app()) as test_client:
        yield test_client
