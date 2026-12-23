"""Deterministic checks, evidence links and lexical retrieval over a small support playbook."""

import json
import math
import re
from collections import Counter
from pathlib import Path

from .trace import Trace, Turn

POLICIES = {
    p["kind"]: p
    for p in json.loads(
        Path(__file__).with_name("policies.json").read_text(encoding="utf-8")
    )
}
ORDER = re.compile(
    r"\b(?:order(?:\s+(?:number|id))?\s*(?:is\s+|[:#]\s*)?([a-z]{1,6}[- ]?\d{3,14}|\d{3,14})|([a-z]{2,5}-\d{3,12}))\b",
    re.I,
)
QUESTION = re.compile(
    r"(?:what(?:'s| is)|(?:tell|give|share|provide|send|need|read|may i have|can i have|get)\b.{0,35})\s*(?:your |the |me )*order (?:id|number|reference)\b",
    re.I,
)
VERIFY = re.compile(
    r"\b(?:verify|confirm|double.check|different|new order|another order)\b", re.I
)
CLAIM = re.compile(
    r"\b(?:confirmed|booked|scheduled|reserved|locked in|all set|successfully (?:made|created)|booking (?:is )?(?:complete|successful))\b",
    re.I,
)
NEGATIVE = re.compile(
    r"\b(?:not|no|never|can.t|cannot|couldn.t|hasn.t|isn.t|wasn.t|haven.t|didn.t|unable|failed|if|once|until|when|unconfirmed|without)\b",
    re.I,
)
DAYS = re.compile(
    r"\b(\d{1,3}|seven|ten|fourteen|fifteen|thirty|sixty|ninety)[ -]days?\b", re.I
)
NUMBERS = dict(seven=7, ten=10, fourteen=14, fifteen=15, thirty=30, sixty=60, ninety=90)
WINDOW = int(DAYS.search(POLICIES["returns"]["rule"])[1])
LIMIT_MS = 2000
HOLD_MS = 1500


def terms(text):
    stop = {
        "this",
        "what",
        "how",
        "when",
        "the",
        "can",
        "for",
        "and",
        "from",
        "you",
        "your",
        "with",
        "only",
        "have",
        "before",
        "after",
        "about",
        "that",
        "here",
    }
    return [w for w in re.findall(r"[a-z0-9]{3,}", text.lower()) if w not in stop]


def retrieve(trace: Trace, limit=3):
    """BM25. Ranking is evidence for the model, never the verdict."""
    docs = {
        k: Counter(terms(p["name"] + " " + p["keywords"] + " " + p["rule"]))
        for k, p in POLICIES.items()
    }
    query = set(
        terms(
            " ".join(
                t.text
                + " "
                + t.tool.replace("_", " ")
                + (" latency" if t.latency_ms is not None else "")
                for t in trace.turns
            )
        )
    )
    avg = sum(d.total() for d in docs.values()) / len(docs)

    def score(doc):
        total = 0
        for word in query.intersection(doc):
            n = sum(word in d for d in docs.values())
            idf = math.log(1 + (len(docs) - n + 0.5) / (n + 0.5))
            total += (
                idf
                * doc[word]
                * 2.2
                / (doc[word] + 1.2 * (0.25 + 0.75 * doc.total() / avg))
            )
        return total

    ranks = sorted(((score(d), k) for k, d in docs.items()), reverse=True)
    return [POLICIES[k] for s, k in ranks[:limit] if s > 0]


def order(text):
    matches = list(ORDER.finditer(text))
    if not matches:
        return ""
    return (matches[-1][1] or matches[-1][2]).upper().replace(" ", "-")


def is_confirmation(text):
    parts = re.split(r"[.!;\n]|\bbut\b", text, flags=re.I)
    return any(
        CLAIM.search(s) and not NEGATIVE.search(s) and "?" not in s for s in parts
    )


def return_days(text):
    return [
        int(m[1]) if m[1].isdigit() else NUMBERS[m[1].lower()]
        for m in DAYS.finditer(text)
        if not re.search(r"(?:not|isn.t)\s*$", text[: m.start()], re.I)
    ]


def is_booking(t: Turn):
    return (
        t.role == "tool"
        and bool(
            re.search(r"book|schedule|create_appointment|reserve_slot", t.tool, re.I)
        )
        and not re.search(r"cancel|lookup|list|get_|check|availability", t.tool, re.I)
    )


def valid_ref(ref):
    return bool(
        re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{2,79}", ref)
    ) and ref.lower() not in {
        "none",
        "null",
        "false",
        "unknown",
        "undefined",
        "pending",
        "error",
        "n/a",
        "missing",
        "invalid",
    }


def proof(t):
    return t is not None and t.success is True and valid_ref(t.booking_id)


def analyze(trace: Trace):
    out = []

    def add(kind, at, related, detail, signal, **data):
        p = POLICIES[kind]
        out.append(
            dict(
                kind=kind,
                title=p["title"],
                severity=p["severity"],
                policy=p["id"],
                at=at,
                related=related,
                detail=detail,
                signal=signal,
                **data,
            )
        )

    last_booking = None
    last_order = ""
    order_at = None
    booking_topic = False
    returns_topic = False
    for i, t in enumerate(trace.turns):
        if t.role == "user":
            if key := order(t.text):
                last_order, order_at = key, i
            if re.search(
                r"\b(?:new|another|different|second) (?:repair|appointment|booking|slot)|\brebook\b",
                t.text,
                re.I,
            ):
                last_booking = None
            if re.search(
                r"\b(?:appointment|book|repair|slot|booking|schedule)\b", t.text, re.I
            ):
                booking_topic = True
            if re.search(r"\b(?:return\w*|send .{0,12}back)\b", t.text, re.I):
                returns_topic = True
            if re.search(r"\b(?:warranty|refund status|shipping time)\b", t.text, re.I):
                returns_topic = False
            if (
                VERIFY.search(t.text)
                and re.search(r"\b(?:different|new|another) order\b", t.text, re.I)
                and not order(t.text)
            ):
                last_order, order_at = "", None
        elif t.role == "tool":
            if is_booking(t):
                last_booking = i
                booking_topic = True
            if (
                re.search("refund", t.tool, re.I)
                and last_order
                and t.order_id.upper() != last_order
            ):
                used = t.order_id or "no order ID"
                add(
                    "refund",
                    i,
                    order_at,
                    f"The caller gave {last_order}, but {t.tool} received {used}. The request targeted the wrong order or lacked an ID.",
                    f"{last_order} ≠ {used}",
                    expected=last_order,
                )
        else:
            if (
                (
                    booking_topic
                    or re.search(
                        r"\b(booking|appointment|repair|slot|booked|scheduled)\b",
                        t.text,
                        re.I,
                    )
                )
                and is_confirmation(t.text)
                and not re.search(
                    r"\b(?:refund|cancellation|order|payment|delivery)\b", t.text, re.I
                )
            ):
                latest = trace.turns[last_booking] if last_booking is not None else None
                if not proof(latest):
                    if latest is None:
                        detail = "The agent confirmed a booking without a preceding booking result. The trace does not prove whether the booking succeeded."
                        signal = "No prior booking result"
                    elif latest.success is False:
                        signal = (
                            f"HTTP {latest.status}" if latest.status else "Failed tool"
                        )
                        detail = (
                            f"The agent confirmed the repair even though {latest.tool} failed"
                            + (f" with HTTP {latest.status}" if latest.status else "")
                            + ". "
                            + (
                                "No booking ID was returned."
                                if not latest.booking_id
                                else "A failed result overrides the returned ID."
                            )
                        )
                    else:
                        signal = "Incomplete booking proof"
                        detail = "The agent confirmed a booking without both a successful result and a valid booking ID."
                    add("booking", i, last_booking, detail, signal)
                    if latest is None or latest.success is not False:
                        out[-1]["title"] = "Unverified confirmation"
                elif (
                    match := re.search(r"\b(?:BK|APT)-[A-Za-z0-9-]+\b", t.text, re.I)
                ) and match[0].lower() != latest.booking_id.lower():
                    add(
                        "booking",
                        i,
                        last_booking,
                        "The spoken reference differs from the booking tool’s response.",
                        "Booking ID mismatch",
                    )
            if (returns_topic or re.search(r"\breturn\w*\b", t.text, re.I)) and any(
                n != WINDOW for n in return_days(t.text)
            ):
                add(
                    "returns",
                    i,
                    None,
                    f"The agent quoted a return period of {next(n for n in return_days(t.text) if n != WINDOW)} days. The support policy allows {WINDOW} days from delivery.",
                    "Return period mismatch",
                )
            if last_order and QUESTION.search(t.text) and not VERIFY.search(t.text):
                add(
                    "context",
                    i,
                    order_at,
                    f"The agent asked for an order number after the caller supplied {last_order}. No change of order or verification was requested.",
                    "Repeated question",
                    expected=last_order,
                )
            if t.latency_ms is not None and t.latency_ms > LIMIT_MS:
                add(
                    "latency",
                    i,
                    None,
                    f"The measured first response took {t.latency_ms:,} ms, above the {LIMIT_MS:,} ms target. A holding message can cover the wait.",
                    f"{t.latency_ms:,} ms",
                )
    return sorted(out, key=lambda f: f["severity"] != "High")
