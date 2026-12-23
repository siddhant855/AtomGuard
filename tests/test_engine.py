import pytest
from atomguard.trace import normalize
from atomguard.detect import analyze, retrieve, is_confirmation
from atomguard.replay import build_patch, run_suite


@pytest.mark.parametrize(
    "num,kind",
    [
        (1042, "booking"),
        (1041, "returns"),
        (1040, "refund"),
        (1039, "context"),
        (1038, "latency"),
    ],
)
def test_local_guard(sample, num, kind):
    t = sample(num)
    flags = analyze(t)
    assert len(flags) == 1 and flags[0]["kind"] == kind
    assert kind in {p["kind"] for p in retrieve(t)}
    assert flags[0]["at"] < len(t.turns)
    run = run_suite(t, flags[0], build_patch(t, flags[0]))
    assert run["regressions"] == 0
    assert (run["before"], run["after"], run["total"]) == (2, 6, 6)
    assert all(x["before"] == x["after"] for x in run["tests"] if x["was"])


def test_negative_control(sample):
    assert not analyze(sample(1037))


def test_bad_edit_can_fail(sample):
    t = sample(1042)
    f = analyze(t)[0]
    patch = build_patch(t, f)
    patch["reply"] = "Your booking is confirmed."
    suite = run_suite(t, f, patch)
    assert suite["after"] == 2
    assert not suite["tests"][0]["passed"]


@pytest.mark.parametrize(
    "value,expected",
    [
        ("Your repair is booked.", True),
        ("Your appointment is not confirmed.", False),
        ("I can't confirm your booking yet.", False),
        ("You’re all set for Monday.", True),
        ("Is this appointment confirmed?", False),
        ("Once it is booked, you will hear from me.", False),
        ("It failed, but your slot is confirmed.", True),
    ],
)
def test_claims(value, expected):
    assert is_confirmation(value) == expected


@pytest.mark.parametrize(
    "response,flag",
    [
        ({"status": 503, "booking_id": "BK-554"}, True),
        ({"statusCode": 200, "body": {"booking_id": "BK-554", "success": False}}, True),
        ({"status": 200, "booking_id": "null"}, True),
        ({"success": True}, True),
        ({"status": 201, "body": '{"bookingId":"BK-232"}'}, False),
        ({"status": 200, "data": {"booking_id": "ABC123"}}, False),
        ({"success": True, "bookingId": "BK-232"}, False),
    ],
)
def test_outcomes(example, response, flag):
    example["data"]["toolCalls"][0]["response"] = response
    assert bool(analyze(normalize(example))) == flag


def test_retry_order(example):
    tool = example["data"]["toolCalls"][0]
    example["data"]["toolCalls"].insert(
        0,
        {
            **tool,
            "timestamp": "2026-07-10T10:02:12Z",
            "response": {"status": 200, "booking_id": "BK-529"},
        },
    )
    assert not analyze(normalize(example))
    example["data"]["toolCalls"][0]["timestamp"] = "2026-07-10T10:02:15Z"
    assert analyze(normalize(example))[0]["signal"] == "HTTP 503"


def test_mismatch_reference(sample):
    t = sample(1037)
    t.turns[-1].text = "Your repair is confirmed. Reference BK-9876."
    f = analyze(t)[0]
    assert f["signal"] == "Booking ID mismatch"
    assert run_suite(t, f, build_patch(t, f))["after"] == 6


def test_unordered_tools(example):
    del example["data"]["toolCalls"][0]["timestamp"]
    t = normalize(example)
    assert t.warnings and analyze(t)[0]["title"] == "Unverified confirmation"
    example["data"]["toolCalls"][0]["after_turn"] = 2
    t = normalize(example)
    assert not t.warnings and analyze(t)[0]["title"] == "False confirmation"


def test_multi_issue_and_timing(sample):
    t = sample(1042)
    t.turns[-1].latency_ms = 2000
    assert len(analyze(t)) == 1
    t.turns[-1].latency_ms = 2001
    assert [f["kind"] for f in analyze(t)] == ["booking", "latency"]


def test_clean_context(sample):
    t = sample(1039)
    t.turns[-1].text = "I have your order number."
    assert not analyze(t)
    t.turns[-1].text = "Please confirm your order number."
    assert not analyze(t)
    t.turns[-2].text = "I am checking another order."
    t.turns[-1].text = "Please provide your order number."
    assert not analyze(t)


def test_last_order_wins(sample):
    t = sample(1040)
    t.turns[3].text = "I meant NV-4823."
    assert not analyze(t)


def test_unrelated_date(sample):
    t = sample(1041)
    t.turns[-2].text = "What is the shipping time?"
    t.turns[-1].text = "Shipping takes 10 days."
    assert not analyze(t)


def test_redaction(example):
    obj = example["data"]
    obj["recordingUrl"] = "private"
    obj["transcript"][0]["content"] = "Email a.b@example.org or call +91 9988776655"
    obj["toolCalls"][0]["arguments"]["token"] = "secret"
    serialized = normalize(example).model_dump_json()
    assert not any(
        s in serialized for s in ["private", "secret", "example.org", "9988776655"]
    )


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"transcript": []},
        {"transcript": [{}]},
        {"transcript": [{"role": "agent", "content": "!" * 4001}]},
        {"transcript": [{"role": "customer", "text": "I need help"}]},
    ],
)
def test_validation(payload):
    with pytest.raises(ValueError):
        normalize(payload)


@pytest.mark.parametrize(
    "result",
    [
        "HTTP 503 Temporarily unavailable",
        {"status": 200, "body": {"status": 503, "booking_id": "BK-100"}},
    ],
)
def test_failure_takes_precedence(example, result):
    example["data"]["toolCalls"][0]["response"] = result
    assert analyze(normalize(example))[0]["signal"] == "HTTP 503"


def test_two_properly_placed_tools():
    t = normalize(
        {
            "transcript": [
                {"role": "user", "text": "Book a repair please."},
                {"role": "agent", "text": "Checking…"},
                {"role": "agent", "text": "Your booking is confirmed."},
            ],
            "toolCalls": [
                {"name": "book_repair", "response": {"status": 503}, "after_turn": 1},
                {
                    "name": "book_repair",
                    "response": {"status": 201, "booking_id": "BK-4157"},
                    "after_turn": 2,
                },
            ],
        }
    )
    assert [s.role for s in t.turns] == ["user", "tool", "agent", "tool", "agent"]
    assert not analyze(t)
