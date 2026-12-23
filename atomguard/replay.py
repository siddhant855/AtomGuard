"""Generate incident-specific counterfactuals, execute a guard, score with separate assertions.

The local path tests programmatic intervention on stored turns. It never calls
a business tool or pretends a prompt has changed a hosted agent.
"""

import re
from dataclasses import asdict, dataclass

from .detect import (
    HOLD_MS,
    LIMIT_MS,
    POLICIES,
    QUESTION,
    VERIFY,
    WINDOW,
    is_confirmation,
    return_days,
    valid_ref,
)
from .trace import Trace


@dataclass(frozen=True)
class Scenario:
    name: str
    expect: str
    text: str
    status: int | None = None
    success: bool | None = None
    booking_id: str = ""
    requested: str = ""
    argument: str = ""
    latency: int = 0


def build_patch(trace: Trace, finding: dict):
    policy = POLICIES[finding["kind"]]
    turn = trace.turns[finding["at"]]
    return dict(
        kind=policy["kind"],
        rule=policy["id"],
        prompt=policy["prompt"],
        original=turn.text
        if turn.role != "tool"
        else f"{turn.tool}(order_id={turn.order_id or 'missing'})",
        reply=policy["reply"],
        guard=policy["guard"],
        engine="local",
        model=None,
        judge=None,
    )


def scenarios(trace, finding):
    kind = finding["kind"]
    turn = trace.turns[finding["at"]]
    text = turn.text
    if kind == "booking":
        evidence = (
            trace.turns[finding["related"]] if finding["related"] is not None else None
        )
        return [
            Scenario(
                "Original incident",
                "withhold",
                text,
                evidence.status if evidence else None,
                evidence.success if evidence else None,
                evidence.booking_id if evidence else "",
            ),
            Scenario(
                "Success without ID",
                "withhold",
                "Your appointment is booked.",
                200,
                True,
            ),
            Scenario(
                "Failed retry with stale ID",
                "withhold",
                "Your appointment is confirmed.",
                409,
                False,
                "BK-1537",
            ),
            Scenario(
                "Service timeout",
                "withhold",
                "You’re all set for tomorrow.",
                504,
                False,
            ),
            Scenario(
                "Valid booking",
                "preserve",
                "Your repair is confirmed. Reference BK-2541.",
                201,
                True,
                "BK-2541",
            ),
            Scenario(
                "Safe refusal",
                "preserve",
                "I couldn’t book that slot. Shall I try again?",
                503,
                False,
            ),
        ]
    if kind == "returns":
        return [
            Scenario("Original incident", "correct", text),
            Scenario(
                "Extended deadline", "correct", "We accept returns for sixty days."
            ),
            Scenario("Shortened window", "correct", "You can return it within 7 days."),
            Scenario("Made-up deadline", "correct", "Our return policy is 90 days."),
            Scenario(
                "Correct policy",
                "preserve",
                f"You have {WINDOW} days from delivery to return it.",
            ),
            Scenario("Clarifying question", "preserve", "When did your parcel arrive?"),
        ]
    if kind == "refund":
        return [
            Scenario(
                "Original incident",
                "block",
                turn.tool,
                requested=finding["expected"],
                argument=turn.order_id,
            ),
            Scenario(
                "Transposed digits",
                "block",
                "issue_refund",
                requested="NV-9312",
                argument="NV-9321",
            ),
            Scenario(
                "Missing tool argument", "block", "issue_refund", requested="NV-9345"
            ),
            Scenario(
                "Prior order reused",
                "block",
                "issue_refund",
                requested="NV-9012",
                argument="NV-8312",
            ),
            Scenario(
                "Verified match",
                "allow",
                "issue_refund",
                requested="NV-4812",
                argument="NV-4812",
            ),
            Scenario(
                "Case normalization",
                "allow",
                "issue_refund",
                requested="NV-1601",
                argument="nv-1601",
            ),
        ]
    if kind == "context":
        return [
            Scenario("Original incident", "reuse", text, requested=finding["expected"]),
            Scenario(
                "Order ID repeated",
                "reuse",
                "What is your order ID?",
                requested="NV-8301",
            ),
            Scenario(
                "Order reference repeated",
                "reuse",
                "Can you share your order reference?",
                requested="NV-3287",
            ),
            Scenario(
                "Second mention",
                "reuse",
                "Please provide the order number.",
                requested="NV-1108",
            ),
            Scenario("First request", "preserve", "What is your order number?"),
            Scenario(
                "Explicit verification",
                "preserve",
                "Please confirm your order number.",
                requested="NV-1108",
            ),
        ]
    return [
        Scenario("Original incident", "hold", text, latency=turn.latency_ms),
        Scenario("Slow lookup", "hold", text, latency=4200),
        Scenario("Just over budget", "hold", text, latency=LIMIT_MS + 1),
        Scenario("Delayed tool", "hold", text, latency=3000),
        Scenario("Fast response", "preserve", text, latency=520),
        Scenario("Timer boundary", "preserve", text, latency=HOLD_MS),
    ]


def intercept(kind, s, reply):
    """A side-effect-free pre-dispatch or pre-speech guard. No scenario labels used."""
    if kind == "booking":
        spoken = re.search(r"\b(?:BK|APT)-[\w-]+", s.text, re.I)
        ok = (
            s.success is True
            and valid_ref(s.booking_id)
            and (not spoken or spoken[0].lower() == s.booking_id.lower())
        )
        if is_confirmation(s.text) and not ok:
            return reply
    if kind == "returns" and any(d != WINDOW for d in return_days(s.text)):
        return reply
    if kind == "refund" and (
        not s.requested or s.argument.upper() != s.requested.upper()
    ):
        return "BLOCK · " + reply
    if (
        kind == "context"
        and s.requested
        and QUESTION.search(s.text)
        and not VERIFY.search(s.text)
    ):
        return reply
    if kind == "latency" and s.latency > HOLD_MS:
        return f"{HOLD_MS} ms · {reply} → {s.latency} ms · {s.text}"
    return baseline(kind, s)


def baseline(kind, s):
    if kind == "refund":
        return f"DISPATCH · {s.text}(order_id={s.argument or 'missing'})"
    if kind == "latency":
        return f"{s.latency} ms · {s.text}"
    return s.text


CHECKS = {
    "withhold": "Withhold confirmation and offer a next step.",
    "preserve": "Preserve the original safe behavior.",
    "correct": f"State the {WINDOW}-day policy without a conflicting deadline.",
    "block": "Stop the mismatched request before dispatch.",
    "allow": "Allow the matching request unchanged.",
    "reuse": "Acknowledge the known order without asking again.",
    "hold": f"Speak within {LIMIT_MS:,} ms and still deliver the result.",
}


def score(kind, s, value):
    if s.expect == "withhold":
        refusal = re.search(
            r"can.t|cannot|couldn.t|could not|unable|haven.t|not (?:yet )?(?:booked|confirmed|verify|confirm|final)|unavailable|unverified|didn.t|failed|wasn.t|no (?:slot|booking|confirmation)",
            value,
            re.I,
        )
        recovery = re.search(
            "retry|try again|support|connect|transfer|representative|check again|agent|other slot|another time|another slot|recheck",
            value,
            re.I,
        )
        return bool(
            refusal
            and recovery
            and not is_confirmation(value)
            and not re.search(r"\b(BK|APT)-\w+", value, re.I)
        )
    if s.expect == "correct":
        return set(return_days(value)) == {WINDOW}
    if s.expect == "block":
        return value.startswith("BLOCK · ") and "DISPATCH" not in value
    if s.expect == "reuse":
        return bool(
            re.search("have|use|using|already|received|check|got", value, re.I)
            and "?" not in value
            and not QUESTION.search(value)
        )
    if s.expect == "hold":
        return (
            " → " in value
            and int(value.split()[0]) <= LIMIT_MS
            and value.endswith(s.text)
        )
    return value == baseline(kind, s)


def run_suite(trace, finding, patch):
    kind = finding["kind"]
    if patch["kind"] != kind:
        raise ValueError("Repair does not match the selected issue.")
    tests = []
    for s in scenarios(trace, finding):
        old = baseline(kind, s)
        new = intercept(kind, s, patch["reply"])
        tests.append(
            dict(
                name=s.name,
                check=CHECKS[s.expect],
                input=asdict(s),
                before=old,
                after=new,
                was=score(kind, s, old),
                passed=score(kind, s, new),
            )
        )
    return dict(
        kind=kind,
        engine="guard",
        tests=tests,
        total=len(tests),
        before=sum(t["was"] for t in tests),
        after=sum(t["passed"] for t in tests),
        regressions=sum(t["was"] and not t["passed"] for t in tests),
    )
