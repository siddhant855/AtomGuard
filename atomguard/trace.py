"""Normalize Atoms API envelopes, dashboard exports and the local fixture format.

Only selected operational fields cross the storage boundary. Speaker turns stay
in their original order when the provider does not supply comparable timestamps.
"""

import json
import math
import re
from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field


class Turn(BaseModel):
    role: Literal["user", "agent", "tool"]
    text: str = Field(max_length=4000)
    at_ms: int | None = None
    end_ms: int | None = None
    latency_ms: int | None = None
    tool: str = ""
    status: int | None = None
    success: bool | None = None
    booking_id: str = ""
    order_id: str = ""
    slot: str = ""
    execution_ms: int | None = None


class Trace(BaseModel):
    id: str
    external_id: str
    title: str
    agent: str
    source: Literal["sample", "json", "atoms"]
    duration: float | None
    audio: str | None = None
    turns: list[Turn]
    warnings: list[str] = Field(default_factory=list)


def clean(value, limit=140):
    if not isinstance(value, (str, int, float)) or isinstance(value, bool):
        return ""
    s = re.sub(r"\s+", " ", str(value)).strip()
    s = re.sub(r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}", "[email]", s)
    s = re.sub(r"(?<![\w-])\+?\d[\d .()-]{8,}\d(?!\w)", "[phone]", s)
    s = re.sub(r"(?i)bearer\s+[a-z0-9._-]+", "[credential]", s)
    return s[:limit]


def mapping(value):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (ValueError, RecursionError):
            return {}
    return value if isinstance(value, dict) else {}


def number(value, upper=86400000):
    try:
        x = float(value)
        if math.isfinite(x) and 0 <= x <= upper and type(value) is not bool:
            return x
    except (ValueError, TypeError, OverflowError):
        pass
    return None


def millis(value):
    n = number(value)
    return round(n) if n is not None else None


def stamp(row):
    for key in ("at_ms", "start_ms", "startMs", "timestampMs"):
        if key in row:
            x = number(row[key], 4102444800000)
            return round(x) if x is not None else None
    value = row.get("timestamp", row.get("start"))
    t = number(value, 4102444800000)
    if t is not None:
        return round(t if t > 10**11 else t * 1000)
    if isinstance(value, str):
        try:
            if re.fullmatch(r"(?:\d{1,2}:)?\d{1,2}:\d{2}(?:\.\d+)?", value):
                return round(
                    1000
                    * sum(
                        float(v) * 60**i for i, v in enumerate(value.split(":")[::-1])
                    )
                )
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return round(
                (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).timestamp()
                * 1000
            )
        except (ValueError, OverflowError, OSError):
            pass
    return None


def tool_turn(row):
    fn = mapping(row.get("function"))
    name = clean(row.get("name") or row.get("tool") or fn.get("name"), 80)
    if not name:
        raise ValueError("Every tool needs a name.")
    args = mapping(row.get("arguments", row.get("args", fn.get("arguments"))))
    raw = row.get("response", row.get("result", row.get("output", {})))
    result = mapping(raw)
    body = (
        mapping(result.get("body"))
        or mapping(result.get("data"))
        or mapping(result.get("result"))
        or result
    )
    # Negative evidence wins if a transport wrapper says 200 but the
    # underlying booking service reports a failure.
    statuses = [
        int(x)
        for obj in (row, result, body)
        for k in ("statusCode", "status_code", "httpStatus", "status")
        if (x := number(obj.get(k), 599)) is not None and x >= 100 and x.is_integer()
    ]
    status = next(
        (s for s in statuses if not 200 <= s < 300), statuses[0] if statuses else None
    )
    if (
        isinstance(raw, str)
        and not result
        and (
            match := re.match(
                r"^\s*(?:HTTP(?:/\d(?:\.\d)?)?\s+)?([45]\d\d)\b", raw, re.I
            )
        )
    ):
        status = int(match[1])
    flags = [
        obj[k]
        for obj in (row, result, body)
        for k in ("success", "ok")
        if type(obj.get(k)) is bool
    ]
    error = next(
        (
            clean(o[k], 160) or "Tool reported an error"
            for o in (row, result, body)
            for k in ("error", "errorMessage")
            if o.get(k)
        ),
        "",
    )
    failed = any(
        str(o.get("status", "")).lower()
        in {"failed", "error", "timeout", "rejected", "cancelled"}
        for o in (row, result, body)
    )
    if (
        error
        or failed
        or any(v is False for v in flags)
        or (status is not None and not 200 <= status < 300)
    ):
        success = False
    else:
        success = (
            True
            if flags or status is not None or result.get("status") == "success"
            else None
        )
    ref = next(
        (
            clean(o[k], 100)
            for o in (body, result, row)
            for k in ("booking_id", "bookingId", "appointment_id", "appointmentId")
            if clean(o.get(k))
        ),
        "",
    )
    return Turn(
        role="tool",
        tool=name,
        at_ms=stamp(row),
        status=status,
        success=success,
        text=error
        or clean(body.get("message"), 160)
        or (
            "Failed"
            if success is False
            else "Success"
            if success
            else "Outcome unavailable"
        ),
        order_id=clean(
            args.get("order_id") or args.get("orderId") or row.get("order_id"), 80
        ),
        slot=clean(args.get("slot") or row.get("slot"), 100),
        booking_id=ref,
        execution_ms=millis(row.get("executionMs")),
    )


def normalize(payload: dict, source="json", sample_id=None):
    obj = mapping(payload.get("data")) or payload
    messages = obj.get("transcript", obj.get("messages", obj.get("turns")))
    tools = obj.get("toolCalls", obj.get("tool_calls", [])) or []
    if (
        not isinstance(messages, list)
        or not isinstance(tools, list)
        or not 1 <= len(messages) + len(tools) <= 500
    ):
        raise ValueError(
            "Provide a single call with a transcript array (up to 500 events)."
        )
    rows = []
    notes = []
    roles = {
        "agent": "agent",
        "assistant": "agent",
        "bot": "agent",
        "ai": "agent",
        "customer": "user",
        "caller": "user",
        "human": "user",
        "user": "user",
    }
    for m in messages:
        if not isinstance(m, dict):
            raise ValueError("Every message must be an object with role and content.")
        role = clean(m.get("role") or m.get("speaker")).lower()
        if role in {"tool", "function"}:
            rows.append(tool_turn(m))
        elif role in roles:
            content = m.get("text") or m.get("content")
            if not isinstance(content, str) or not content.strip():
                raise ValueError("Each spoken turn needs non-empty text or content.")
            if len(content) > 4000:
                raise ValueError("A turn exceeds the 4,000-character limit.")
            rows.append(
                Turn(
                    role=roles[role],
                    text=clean(content, 4000),
                    at_ms=stamp(m),
                    end_ms=millis(m.get("end_ms")),
                    latency_ms=millis(m.get("latency_ms", m.get("latencyMs"))),
                )
            )
        elif role != "system":
            raise ValueError("Unknown speaker. Use user, agent or tool.")
    if not any(t.role == "agent" for t in rows):
        raise ValueError("The call needs at least one agent response.")
    placed = {}
    unplaced = []
    for tool in tools:
        if not isinstance(tool, dict):
            raise ValueError("Tool calls must be objects.")
        turn = tool_turn(tool)
        pos = tool.get("after_turn")
        if pos is None:
            unplaced.append(turn)
        elif type(pos) is int and 1 <= pos <= len(rows):
            placed.setdefault(pos, []).append(turn)
        else:
            raise ValueError(
                "after_turn must identify a transcript turn starting at 1."
            )
    # Position values always refer to the original transcript, never prior insertions.
    rows = [
        event for i, row in enumerate(rows, 1) for event in [row, *placed.get(i, [])]
    ] + unplaced
    times = [r.at_ms for r in rows if r.at_ms is not None]
    if times and max(times) - min(times) > 86400000:
        raise ValueError(
            "Mixed timestamps. Use relative seconds, at_ms, or ISO dates consistently."
        )
    origin = min(times) if times and min(times) > 86400000 else 0
    if origin:
        for r in rows:
            if r.at_ms is not None:
                r.at_ms -= origin
    if len(times) == len(rows):
        rows.sort(key=lambda r: r.at_ms)
    elif any("after_turn" not in t for t in tools):
        notes.append(
            "Unordered tool logs were appended. Supply timestamps or after_turn to link them to claims."
        )
    stats = obj.get("turns", [])
    if isinstance(stats, list) and stats is not messages:
        agents = [r for r in rows if r.role == "agent"]
        if len(stats) == len(agents) and all(
            isinstance(s, dict) and "ttfbMs" in s for s in stats
        ):
            for row, stat in zip(agents, stats):
                if row.latency_ms is None:
                    row.latency_ms = millis(stat["ttfbMs"])
        elif stats:
            notes.append(
                "Unmatched turn metrics were omitted. Supply latency_ms on each measured agent turn."
            )
    title = clean(obj.get("title"), 70) or next(
        (r.text[:58] for r in rows if r.role == "user"), "Imported call"
    )
    external = str(
        obj.get("callId") or obj.get("call_id") or obj.get("external_id") or ""
    )
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", external):
        external = "IMPORT-" + uuid4().hex[:6].upper()
    dur = number(obj.get("duration"), 86400)
    if dur is None and (ms := millis(obj.get("callDurationMs"))) is not None:
        dur = ms / 1000
    return Trace(
        id=sample_id or uuid4().hex,
        external_id=external,
        title=title,
        agent=clean(
            mapping(obj.get("agent")).get("name")
            or obj.get("agentName")
            or obj.get("agent"),
            65,
        )
        or "Support agent",
        source=source,
        duration=dur,
        turns=rows,
        audio=f"/audio/{sample_id}.mp3" if sample_id else None,
        warnings=notes,
    )
