"""Pydantic models shared by the dummy APIs and the workflow."""

from __future__ import annotations

from pydantic import BaseModel, Field


class TrackingRecordIn(BaseModel):
    tracking_id: str = Field(..., min_length=3, examples=["TRK123456"])
    carrier: str = Field(..., examples=["SwiftShip"])
    status: str = Field(..., examples=["In transit"])
    last_update: str = Field(..., examples=["2026-12-11T09:24:00+00:00"])
    eta: str | None = Field(None, examples=["2026-12-16"])
    recipient: str | None = Field(None, examples=["Sample Customer"])


class TrackingRecord(TrackingRecordIn):
    created_at: str


class TicketIn(BaseModel):
    subject: str = Field(..., min_length=1)
    body: str = Field(..., min_length=1)
    category: str = Field(..., examples=["other"])


class Ticket(TicketIn):
    id: str
    status: str
    created_at: str


class ProcessResult(BaseModel):
    """Shape of the workflow result, mirrored into the htmx partial."""

    classification: str
    classifier_source: str
    tracking_id: str | None = None
    tracking_record: dict | None = None
    ticket_id: str | None = None
    response_text: str
    events: list[str] = []
