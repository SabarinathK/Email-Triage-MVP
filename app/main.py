"""FastAPI application: htmx UI, workflow endpoint, and the dummy APIs."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import graph as graph_module
from . import ticketing_service, tracking_service
from .config import settings
from .db import init_db
from .schemas import ProcessResult, Ticket, TicketIn, TrackingRecord, TrackingRecordIn

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    # Seed the dummy tracking API once, so the "details found" branch works
    # out of the box. Skipped when records already exist.
    if not tracking_service.list_records(limit=1):
        count = tracking_service.seed_records()
        logger.info("Seeded %d sample tracking records", count)
    if not settings.has_groq_key:
        logger.warning(
            "GROQ_API_KEY is not set - falling back to the rule-based classifier. "
            "Set it in .env to use ChatGroq."
        )
    yield


app = FastAPI(title="Email Triage MVP", version="0.1.0", lifespan=lifespan)

templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
STATIC_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# --- UI --------------------------------------------------------------------


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "classifier_mode": settings.classifier_mode,
            "has_groq_key": settings.has_groq_key,
            "groq_model": settings.groq_model,
        },
    )


@app.post("/process", response_class=HTMLResponse)
def process_email(request: Request, email_text: str = Form("")):
    """htmx target: run the workflow and return the result partial."""
    if not email_text.strip():
        return templates.TemplateResponse(
            request=request,
            name="partials/error.html",
            context={"message": "Please paste an email before processing."},
            status_code=400,
        )

    try:
        state = graph_module.run_workflow(email_text)
    except Exception:
        logger.exception("Workflow failed for an incoming email")
        return templates.TemplateResponse(
            request=request,
            name="partials/error.html",
            context={"message": "Something went wrong while processing this email. Check the server log."},
            status_code=500,
        )

    return templates.TemplateResponse(
        request=request,
        name="partials/result.html",
        context={"result": state, "record": state.get("tracking_record")},
    )


@app.get("/tickets", response_class=HTMLResponse)
def tickets_partial(request: Request):
    """htmx target: recent tickets panel."""
    return templates.TemplateResponse(
        request=request,
        name="partials/tickets.html",
        context={"tickets": ticketing_service.list_tickets(limit=20)},
    )


# --- Workflow as JSON ------------------------------------------------------


@app.post("/api/process", response_model=ProcessResult)
def api_process(email_text: str = Form(...)):
    """Same workflow, JSON in / JSON out. Handy for tests and integrations."""
    state = graph_module.run_workflow(email_text)
    return ProcessResult(**state)


# --- Dummy tracking API ----------------------------------------------------


@app.post("/api/tracking", response_model=TrackingRecord, status_code=201)
def create_tracking_record(payload: TrackingRecordIn):
    """Create or replace a tracking record."""
    return tracking_service.upsert_record(**payload.model_dump())


@app.get("/api/tracking", response_model=list[TrackingRecord])
def list_tracking_records(limit: int = 100):
    return tracking_service.list_records(limit=limit)


@app.get("/api/tracking/{tracking_id}", response_model=TrackingRecord)
def read_tracking_record(tracking_id: str):
    record = tracking_service.get_record(tracking_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"No tracking record for '{tracking_id}'")
    return record


# --- Dummy ticketing API ---------------------------------------------------


@app.post("/api/tickets", response_model=Ticket, status_code=201)
def create_ticket(payload: TicketIn):
    return ticketing_service.create_ticket(**payload.model_dump())


@app.get("/api/tickets", response_model=list[Ticket])
def list_tickets(limit: int = 50):
    return ticketing_service.list_tickets(limit=limit)


@app.get("/api/tickets/{ticket_id}", response_model=Ticket)
def read_ticket(ticket_id: str):
    ticket = ticketing_service.get_ticket(ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail=f"No ticket with id '{ticket_id}'")
    return ticket


@app.get("/health")
def health():
    return {"status": "ok", "classifier_mode": settings.classifier_mode, "groq_configured": settings.has_groq_key}
