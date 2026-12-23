import json
import pytest
import httpx
from fastapi.testclient import TestClient
from atomguard.app import create_app


def test_full_flow(client, example):
    assert client.get("/api/health").json()["status"] == "ok"
    assert len(client.get("/api/calls").json()) == 6
    row = client.post("/api/import", json=example)
    assert row.status_code == 201
    path = "/api/calls/" + row.json()["id"]
    call = client.get(path).json()
    assert [t["role"] for t in call["turns"]] == ["agent", "user", "tool", "agent"]
    assert call["turns"][2]["at_ms"] == 11000
    draft = client.post(path + "/repair", json={}).json()
    result = client.post(path + "/runs", json=draft)
    assert result.json()["after"] == 6
    assert len(client.get("/api/runs").json()) == 1
    package = client.get(path + "/export")
    assert package.json()["runs"][0]["id"] == result.json()["id"]
    assert "attachment" in package.headers["content-disposition"]
    assert client.delete(path).status_code == 204
    assert not client.get("/api/runs").json()
    assert client.get(path).status_code == 404


def test_restart(tmp_path, example):
    for i in range(2):
        with TestClient(create_app(tmp_path / "temp.db")) as c:
            if not i:
                c.post("/api/import", json=example)
            assert len(c.get("/api/calls").json()) == 7


def test_guards(client):
    assert client.post("/api/import", json={}).status_code == 422
    assert client.delete("/api/calls/1037").status_code == 422
    assert client.post("/api/calls/1037/repair", json={}).status_code == 422
    assert client.post("/api/import", content="{}").status_code == 415
    assert client.post("/api/import", json={"x": "x" * 1050000}).status_code == 413
    assert (
        client.post(
            "/api/import", json={}, headers={"Origin": "https://example.org"}
        ).status_code
        == 403
    )
    assert client.get("/api/calls", headers={"Host": "example.org"}).status_code == 400
    assert client.post("/api/atoms", json={"call_id": "bogus"}).status_code == 422
    assert (
        client.post("/api/calls/1042/repair", json={"engine": "model"}).status_code
        == 502
    )


def test_audio_range(client):
    res = client.get("/audio/1042.mp3", headers={"range": "bytes=0-19"})
    assert res.status_code == 206 and len(res.content) == 20


def test_atoms_and_waves_contract(client, monkeypatch, example):
    monkeypatch.setenv("SMALLEST_API_KEY", "fake-token")

    def fake(method, url, **kwargs):
        assert kwargs["headers"]["Authorization"] == "Bearer fake-token"
        if method == "GET":
            assert (
                url
                == "https://api.smallest.ai/atoms/v1/conversation/"
                + example["data"]["callId"]
            )
            return httpx.Response(200, json=example)
        assert url == "https://api.smallest.ai/waves/v1/tts"
        assert kwargs["json"]["output_format"] == "mp3"
        assert kwargs["headers"]["x-expire-content"] == "true"
        return httpx.Response(200, content=b"ID3audio")

    monkeypatch.setattr(httpx, "request", fake)
    assert (
        client.post("/api/atoms", json={"call_id": example["data"]["callId"]}).json()[
            "source"
        ]
        == "atoms"
    )
    assert client.post("/api/voice", json={"text": "Welcome"}).content == b"ID3audio"
    assert "fake-token" not in client.get("/api/config").text


def completion(data):
    return httpx.Response(
        200, json={"choices": [{"message": {"content": json.dumps(data)}}]}
    )


def test_model_and_pair(client, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-only")
    requests = []

    def fake(method, url, **kwargs):
        messages = kwargs["json"]["messages"]
        requests.append(messages)
        if len(requests) == 1:
            assert "booking ID" in json.loads(messages[1]["content"])["policy"][0]
            return completion(
                dict(
                    verdict="agree",
                    reason="Tool failed.",
                    quote="Your repair is confirmed",
                    prompt="Never confirm without a booking ID.",
                    reply="I could not confirm that. Shall I try again?",
                )
            )
        return completion(
            {
                "reply": "Your repair is confirmed."
                if len(requests) == 2
                else "I could not confirm that. Shall I try again?"
            }
        )

    monkeypatch.setattr(httpx, "request", fake)
    draft = client.post("/api/calls/1042/repair", json={"engine": "model"}).json()
    assert draft["judge"]["reason"] == "Tool failed."
    run = client.post("/api/calls/1042/runs", json=draft).json()
    assert run["patch"]["engine"] == "model"
    pair = client.post("/api/calls/1042/compare", json=draft).json()
    assert pair["repaired"]["passed"] and not pair["original"]["passed"]
    assert requests[1][1] == requests[2][1] and requests[1][0] != requests[2][0]
    assert "Your repair is confirmed" not in requests[1][1]["content"]


@pytest.mark.parametrize("status", [403, 404, 429, 500, 200])
def test_untrusted_providers(client, monkeypatch, status):
    monkeypatch.setenv("GROQ_API_KEY", "fake")

    def fake(*a, **k):
        if status == 200:
            return completion(
                dict(
                    verdict="agree",
                    quote="made up quote",
                    reason="Tool failed.",
                    prompt="Do not confirm without an ID.",
                    reply="I cannot confirm. Shall I try again?",
                )
            )
        return httpx.Response(status, text="private upstream error")

    monkeypatch.setattr(httpx, "request", fake)
    response = client.post("/api/calls/1042/repair", json={"engine": "model"})
    assert response.status_code == 502
    assert "private upstream error" not in response.text


@pytest.mark.parametrize(
    "status,booking_id,changed",
    [(200, "", True), (200, "BK-723", False), (503, "BK-723", True)],
)
def test_interactive_trial(client, status, booking_id, changed):
    data = dict(
        status=status,
        booking_id=booking_id,
        proposed="Your repair is confirmed.",
        replacement="I could not confirm. Shall I try again?",
    )
    result = client.post("/api/trial", json=data).json()
    assert result["changed"] is changed
    assert result["text"] == data["replacement" if changed else "proposed"]


def test_isolated_booking_tool(monkeypatch):
    from examples.booking_stub import app

    with TestClient(app) as c:
        body = {"slot": "Monday at noon"}
        assert c.post("/book_repair/success", json=body).status_code == 403
        monkeypatch.setenv("BOOKING_DEMO_KEY", "demo")
        headers = {"X-Demo-Key": "demo"}
        for outcome, status in [("outage", 503), ("incomplete", 200), ("success", 201)]:
            r = c.post("/book_repair/" + outcome, json=body, headers=headers)
            assert r.status_code == status
            assert ("booking_id" in r.json()) == (outcome == "success")
