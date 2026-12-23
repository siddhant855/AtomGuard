"""Optional isolated test service for an Atoms HTTP tool. Never mounts the reviewer."""

import os
from secrets import compare_digest
from typing import Literal
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


class Slot(BaseModel):
    slot: str = Field(min_length=1, max_length=100)


@app.post("/book_repair/{outcome}")
def book_repair(
    outcome: Literal["outage", "incomplete", "success"],
    body: Slot,
    x_demo_key: str = Header(default=""),
):
    key = os.getenv("BOOKING_DEMO_KEY")
    if not key or not compare_digest(key.encode(), x_demo_key.encode()):
        raise HTTPException(status_code=403, detail="Demo token required")
    if outcome == "outage":
        return JSONResponse(
            {"status": 503, "success": False, "error": "Service unavailable"},
            status_code=503,
        )
    if outcome == "incomplete":
        return {"status": 200, "success": True}
    return JSONResponse(
        {"status": 201, "success": True, "booking_id": "BK-8012", "slot": body.slot},
        status_code=201,
    )
