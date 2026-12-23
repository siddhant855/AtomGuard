"""Cross-platform launcher. A release zip includes the UI. A checkout builds it once."""

import argparse
from hashlib import sha256
from pathlib import Path
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import venv
import webbrowser

ROOT = Path(__file__).resolve().parent
ENV = ROOT / ".venv"
PYTHON = ENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def prepare(dev=False, rebuild=False):
    if sys.version_info < (3, 11):
        raise SystemExit("Install Python 3.11 or newer. Python 3.12 is recommended.")
    if not PYTHON.exists():
        print("Creating the local Python environment…", flush=True)
        venv.create(ENV, with_pip=True)
    req = ROOT / ("requirements-dev.txt" if dev else "requirements.txt")
    key = sha256(
        (ROOT / "requirements.txt").read_bytes() + req.read_bytes()
    ).hexdigest()
    mark = ENV / (".deps-dev" if dev else ".deps")
    if not mark.is_file() or mark.read_text() != key:
        subprocess.run(
            [
                str(PYTHON),
                "-m",
                "pip",
                "install",
                "--disable-pip-version-check",
                "-r",
                str(req),
            ],
            check=True,
            cwd=ROOT,
        )
        mark.write_text(key)
    if rebuild or not (ROOT / "atomguard" / "static" / "index.html").is_file():
        npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
        if not npm:
            raise SystemExit(
                "This source checkout needs Node.js 22.12+ and npm. Install Node, reopen your terminal and run again."
            )
        for args in (["ci", "--no-audit", "--no-fund"], ["run", "build"]):
            subprocess.run([npm, *args], cwd=ROOT / "frontend", check=True)


def open_when_ready(url):
    for _ in range(100):
        try:
            with urllib.request.urlopen(url + "/api/health", timeout=1) as response:
                if response.status == 200:
                    webbrowser.open(url)
                    return
        except OSError:
            time.sleep(0.2)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument(
        "--rebuild",
        action="store_true",
        help="Rebuild the UI with npm ci and npm run build.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Install dev dependencies and run backend tests without starting the server.",
    )
    args = parser.parse_args()
    prepare(args.check, args.rebuild)
    if args.check:
        subprocess.run([str(PYTHON), "-m", "pytest", "-q"], cwd=ROOT, check=True)
        subprocess.run([str(PYTHON), "-m", "atomguard.evaluate"], cwd=ROOT, check=True)
        return
    if not 1 <= args.port <= 65535:
        raise SystemExit("Choose a port from 1 to 65535.")
    with socket.socket() as test:
        try:
            test.bind(("127.0.0.1", args.port))
        except OSError as exc:
            raise SystemExit(
                f"Port {args.port} is busy. Try python run.py --port {args.port + 1}"
            ) from exc
    url = f"http://127.0.0.1:{args.port}"
    print(f"Open {url} · Press Ctrl+C to stop.", flush=True)
    if not args.no_browser:
        threading.Thread(target=open_when_ready, args=(url,), daemon=True).start()
    subprocess.run(
        [
            str(PYTHON),
            "-m",
            "uvicorn",
            "atomguard.app:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(args.port),
            "--no-access-log",
        ],
        cwd=ROOT,
        check=True,
    )


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except subprocess.CalledProcessError as exc:
        raise SystemExit(
            f"Setup or execution failed (exit {exc.returncode}). Check the preceding message and README."
        ) from exc
