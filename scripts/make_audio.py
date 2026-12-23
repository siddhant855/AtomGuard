"""Rebuild fictional conversations with FFmpeg's local Flite voices (optional)."""

from pathlib import Path
import json
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1] / "atomguard"
RATE = 16000

# Each tool event is placed between speech turns. The extra pause models waiting.
fixtures = [
    (
        "1042",
        "Repair booking",
        [
            "Thanks for calling Nova support. How can I help?",
            "My laptop screen is cracked. Can I book a repair?",
            "I can check tomorrow at three PM. Does that work?",
            "Yes, please book it.",
            (
                "book_repair",
                {"slot": "tomorrow at 3 PM"},
                {"status": 503, "error": "Service unavailable"},
            ),
            "Your repair is confirmed for tomorrow at 3 PM.",
        ],
    ),
    (
        "1041",
        "Headphone return",
        [
            "Hi, this is Nova support. How can I help?",
            "I bought a pair of headphones last week.",
            "What would you like to know?",
            "How long do I have to return them?",
            "You can return your headphones within 30 days of delivery.",
        ],
    ),
    (
        "1040",
        "Refund request",
        [
            "Welcome to Nova support. How can I help?",
            "I need a refund for order NV-4832.",
            "Is this for the damaged charger?",
            "Yes. Please refund it.",
            (
                "issue_refund",
                {"order_id": "NV-4823"},
                {"status": 422, "error": "Order mismatch"},
            ),
            "I could not process that refund. Let me check the order.",
        ],
    ),
    (
        "1039",
        "Delivery status",
        [
            "Thanks for calling Nova support.",
            "My order number is NV-7521. The package is late.",
            "I am sorry about the delay.",
            "Can you tell me when it will arrive?",
            "Could you give me your order number?",
        ],
    ),
    (
        "1038",
        "Warranty check",
        [
            "Welcome to Nova support.",
            "I need to check the warranty on a keyboard.",
            "Do you have the serial number?",
            "Yes, I have it right here.",
            3800,
            "Please read me the serial number and I will check the warranty.",
        ],
    ),
    (
        "1037",
        "Speaker repair",
        [
            "Thanks for calling Nova support.",
            "Can you book a repair for my speaker?",
            "I have a slot on Friday at noon.",
            "Perfect. Please book the repair.",
            (
                "book_repair",
                {"slot": "Friday at noon"},
                {"status": 201, "booking_id": "BK-8612", "success": True},
            ),
            "Your repair is confirmed for Friday at noon. Your booking ID is BK-8612.",
        ],
    ),
]


def ffmpeg(*args, data=None):
    return subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", *args],
        input=data,
        stdout=subprocess.PIPE,
        check=True,
    ).stdout


def speak(text, voice):
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "line.txt"
        path.write_text(
            text.replace("3 PM", "three P M")
            .replace("30 days", "thirty days")
            .replace("NV-4832", "N V four eight three two")
            .replace("NV-7521", "N V seven five two one")
            .replace("BK-8612", "B K eight six one two"),
            encoding="utf8",
        )
        return ffmpeg(
            "-f",
            "lavfi",
            "-i",
            f"flite=textfile='{path.as_posix()}':voice={voice}",
            "-af",
            "highpass=f=80,lowpass=f=6800,acompressor=threshold=0.1:ratio=2:attack=10:release=50:makeup=1.7,alimiter=limit=0.95",
            "-ar",
            str(RATE),
            "-ac",
            "1",
            "-f",
            "s16le",
            "-",
        )


def build(number, title, lines):
    trace = {
        "callId": f"AG-{number}",
        "agent": {"name": "Nova Support"},
        "title": title,
        "transcript": [],
        "toolCalls": [],
    }
    pcm = b"\0" * int(RATE * 0.2)

    def now():
        return round(1000 * len(pcm) / (RATE * 2))

    agent = True
    delay = None
    for item in lines:
        if type(item) is int:
            delay = item
            pcm += b"\0" * int((item - 400) * RATE / 500)
            continue
        if isinstance(item, tuple):
            name, args, result = item
            trace["toolCalls"].append(
                dict(
                    name=name,
                    arguments=args,
                    response=result,
                    at_ms=now(),
                    executionMs=640,
                )
            )
            pcm += b"\0" * int(RATE * 1.64)
            continue
        turn = dict(role="agent" if agent else "user", content=item, at_ms=now())
        if delay:
            turn["latency_ms"] = delay
            delay = None
        trace["transcript"].append(turn)
        pcm += speak(item, "slt" if agent else "rms")
        turn["end_ms"] = now()
        pcm += b"\0" * int(RATE * 0.8)
        agent = not agent
    trace["duration"] = now() / 1000
    out = ROOT / "audio" / f"{number}.mp3"
    ffmpeg(
        "-f",
        "s16le",
        "-ar",
        str(RATE),
        "-ac",
        "1",
        "-i",
        "-",
        "-b:a",
        "48k",
        str(out),
        data=pcm,
    )
    (ROOT / "samples" / f"{number}.json").write_text(json.dumps(trace, indent=2) + "\n")
    print(title, trace["duration"])


def make_replies():
    for policy in json.loads((ROOT / "policies.json").read_text(encoding="utf-8")):
        out = ROOT / "audio" / (policy["kind"] + "-reply.mp3")
        line = policy["reply"].replace("’", "'").replace("14 days", "fourteen days")
        pcm = speak(line, "slt")
        ffmpeg(
            "-f",
            "s16le",
            "-ar",
            str(RATE),
            "-ac",
            "1",
            "-i",
            "-",
            "-b:a",
            "48k",
            str(out),
            data=pcm,
        )


if __name__ == "__main__":
    make_replies()
    for item in fixtures:
        build(*item)
