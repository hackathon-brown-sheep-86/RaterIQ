"""FastAPI application factory. Run with ``python -m rateriq`` or ``uvicorn rateriq.web.app:app``."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from rateriq import __version__
from rateriq.config import APP_NAME, WORKBOOK_TITLE
from rateriq.data import load_reference_data
from rateriq.models import ReferenceData
from rateriq.web.routes import api, bulk, pages
from rateriq.web.session import SessionStore, session_middleware

STATIC_DIR = Path(__file__).resolve().parent / "static"


def create_app(reference: ReferenceData | None = None, sessions: SessionStore | None = None) -> FastAPI:
    app = FastAPI(
        title=f"{APP_NAME} – {WORKBOOK_TITLE}",
        version=__version__,
        description=(
            "Public Liability pricing rater replicating the Advanced Liability Pricing Rater workbook. "
            "All rates and claims are synthetic - demonstration only, not an actuarially approved pricing tool."
        ),
    )
    app.state.reference = reference if reference is not None else load_reference_data()
    app.state.sessions = sessions if sessions is not None else SessionStore()
    app.middleware("http")(session_middleware)
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    app.include_router(api.router)
    app.include_router(bulk.router)
    app.include_router(pages.router)
    return app


app = create_app()
