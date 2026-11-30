import json
import logging
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, StringConstraints

from .speech import DATA_DIR, MAX_BYTES, AudioError, process
from .tickets import TicketCategory, draft

app = FastAPI(title="FieldNote")
logger = logging.getLogger(__name__)
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
IssueText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
EquipmentText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)]


class Ticket(BaseModel):
    location: ShortText
    equipment: EquipmentText = ""
    issue: IssueText
    category: TicketCategory
    status: Literal["Open", "In progress", "Resolved"]


class TranscriptReview(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


@contextmanager
def database():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATA_DIR / "fieldnote.sqlite3")
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS analyses (
                    id TEXT PRIMARY KEY, created_at TEXT NOT NULL,
                    analysis_json TEXT NOT NULL, ticket_json TEXT
                )
            """)
            yield connection
    finally:
        connection.close()


def public_record(row):
    return {"id": row["id"], "created_at": row["created_at"],
            "result": json.loads(row["analysis_json"]),
            "ticket": json.loads(row["ticket_json"]) if row["ticket_json"] else None}


def find_record(connection, record_id):
    row = connection.execute("SELECT * FROM analyses WHERE id = ?", (record_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Report ID not found.")
    return public_record(row)


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.post("/api/analyses", status_code=201)
def analyze(file: Annotated[UploadFile, File()], enhance: Annotated[bool, Form()] = False):
    filename = file.filename or ""
    try:
        result, preview_wav = process(file.file.read(MAX_BYTES + 1), filename, enhance, preview=True)
    except AudioError as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    except (RuntimeError, OSError) as exc:
        logger.exception("Speech processing failed")
        raise HTTPException(503, "Speech processing is unavailable. Check that the local model is downloaded.") from exc

    result["draft"] = draft(result["transcript"])
    record_id = uuid4().hex
    created_at = datetime.now(timezone.utc).isoformat()
    with database() as connection:
        connection.execute("INSERT INTO analyses (id, created_at, analysis_json) VALUES (?, ?, ?)",
                           (record_id, created_at, json.dumps(result)))
    return {"id": record_id, "created_at": created_at, "result": result, "ticket": None, "preview_wav": preview_wav}


@app.get("/api/analyses")
def list_analyses():
    with database() as connection:
        rows = connection.execute("SELECT * FROM analyses ORDER BY created_at DESC").fetchall()
        return [public_record(row) for row in rows]


@app.get("/api/analyses/{record_id}")
def get_analysis(record_id: str):
    with database() as connection:
        return find_record(connection, record_id)


@app.put("/api/analyses/{record_id}/transcript")
def update_transcript(record_id: str, review: TranscriptReview):
    with database() as connection:
        record = find_record(connection, record_id)
        result = record["result"]
        if review.text == result["transcript"]:
            result.pop("reviewed_transcript", None)
        else:
            result["reviewed_transcript"] = review.text
        result["draft"] = draft(review.text)
        connection.execute("UPDATE analyses SET analysis_json = ? WHERE id = ?",
                           (json.dumps(result), record_id))
        return record


@app.put("/api/analyses/{record_id}/ticket")
def save_ticket(record_id: str, ticket: Ticket):
    with database() as connection:
        update = connection.execute("UPDATE analyses SET ticket_json = ? WHERE id = ?",
                                    (ticket.model_dump_json(), record_id))
        if update.rowcount == 0:
            raise HTTPException(404, "Report ID not found.")
        return find_record(connection, record_id)
