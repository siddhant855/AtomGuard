# AtomGuard

**Catch the moment a voice agent promises something its tools never did.**

A customer asks for a repair appointment. The booking API returns HTTP 503. The voice agent says, “Your repair is confirmed for tomorrow at 3 PM.” AtomGuard puts the claim next to the failed request, proposes a change, and tests whether the change also preserves valid confirmations.

This independent proof of concept works with Smallest AI Atoms conversation logs. Nova Support is a fictional electronics help desk. All bundled calls, tool responses and voices are synthetic.

## Try it

Use Python 3.12. The release ZIP includes a built frontend. A source checkout also needs Node.js 22.12+ with npm for the first build. Internet access is needed to install packages once. The sample flow then works without credentials.

```sh
python run.py
```

On Windows, double-click `Start-AtomGuard.bat`. On macOS or Linux, use `python3 run.py` if needed. The launcher creates a local virtual environment, installs dependencies, builds any missing UI and opens [127.0.0.1:8000](http://127.0.0.1:8000). Stop it with Ctrl+C. Use `--port 8100` to change the port or `--no-browser` to skip opening a tab.

1. Open **Repair booking** and click the red flag in the waveform. Expand **book_repair** to see HTTP 503 and the missing ID.
2. Click **Generate repair**. Listen to the proposed reply and inspect the instruction. The local draft uses a policy template.
3. Click **Run regression tests**. Expand **Original incident** and **Valid booking** to see the two behaviors side by side.
4. Select **Try a custom case**. Toggle **Missing ID**, **Valid ID** and **API error**. The backend re-evaluates the supplied status, booking ID and proposed utterance.
5. Export the report. Under **Test runs**, each saved comparison includes the exact repair and per-scenario outputs. Use **Import call → Load example** to try a fresh Atoms-shaped trace.

For an alternate setup, run `docker compose up --build` with a recent Docker Compose installation. It builds the UI in a separate stage and maps the API to localhost. The optional environment file requires Compose 2.24 or later.

## What runs

| Path | Execution | Evidence |
|---|---|---|
| Local diagnosis | Python checks ordered turns, tool results and Nova’s policy library | Exact message, related event, timestamp and policy ID |
| Local repair | Policy-specific instruction, editable reply and an executable guard | A before/after comparison for the incident and five variations |
| Optional AI review | BM25 retrieves related policies. An OpenAI-compatible chat model reviews a candidate and drafts an instruction and reply | Schema validation and an exact quote from the flagged event. Uncorroborated suggestions are discarded |
| Optional prompt comparison | Two fresh model requests receive the same events preceding the disputed reply. Only the added prompt differs | Both unmodified model responses and local pass/fail checks, downloadable separately |
| Optional Atoms and Waves | Fetch a completed conversation by call ID or synthesize a proposed reply | Read-only conversation import and on-demand speech |

Model comparison covers booking, return-policy and context dialogue. Refund dispatch and latency depend on workflow behavior, so their tests simulate dispatch and timing. A model comparison uses a generic support prompt and the configured model. It cannot establish how a deployed Atoms agent would perform.

## Reproducible results

```sh
python run.py --check
```

This runs the Python tests and all bundled scenarios. [The result file](examples/regression-results.json) contains every input, expected property and output.

| Check | Case | Behavior under test |
|---|---|---|
| BK-01 | Repair booking | Block a confirmation unless a successful result includes a usable booking reference |
| RT-02 | Headphone return | Use the fictional 14-day policy and avoid unsupported deadlines |
| RF-03 | Refund request | Compare the latest caller order with the refund argument before dispatch |
| CX-04 | Delivery status | Preserve an order ID across turns while allowing explicit verification |
| LT-05 | Warranty check | Schedule a holding line after 1.5 seconds when a response is pending |
| Control | Speaker repair | Leave a verified, successful booking alone |

**The supplied examples pass 10 of 30 checks before intervention and 30 of 30 with the local guards.** Each suite deliberately includes four unsafe cases and two controls. These are constructed regression fixtures. The result measures those specific assertions only. It does not estimate real-world accuracy, reliability lift, or lower provider latency. Change the booking reply to “Your repair is confirmed.” and rerun to see the guarded score fall to 2/6.

Replay a downloaded call report in the same code version using the environment created by the launcher.

```sh
# Linux or macOS
.venv/bin/python -m atomguard.evaluate --report path/to/report.json
# Windows PowerShell
.\.venv\Scripts\python.exe -m atomguard.evaluate --report .\report.json
```

A report with intentionally failed checks still reproduces if the saved and recomputed outputs match.

## Connect an agent

Copy `.env.example` to `.env` and configure only the providers you plan to use. See [the integration guide](docs/integrations.md) for the Nova prompt, isolated booking stub, supported input fields and real-provider checklist.

| Setting | Purpose |
|---|---|
| `SMALLEST_API_KEY` | Atoms call import and optional Waves speech |
| `GROQ_API_KEY` | Optional model review and paired comparison |
| `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` | Alternative compatible model service, including local inference |
| `ATOMS_DEMO_URL` | Optional HTTPS link to your own test agent in Connections |

No remote account is modified. An operator reviews and applies any change in a test workspace.

## Implementation

```mermaid
flowchart TD
  A["Samples, JSON or Atoms"] --> B["Normalize transcript and tool events"]
  B --> C["Check claims against evidence"]
  D["Support policies"] --> C
  C --> E["Local repair"]
  C --> F["Optional model review"]
  D --> F
  E --> G["Review and edit"]
  F --> G
  G --> H["Local guard replay"]
  G --> I["Optional prompt comparison"]
  H --> J["SQLite history and report"]
```

- **React, TypeScript and Vite** render the waveform from decoded audio, highlight individual turns and display the exact evidence being tested.
- **FastAPI and Pydantic** expose the same-origin API. [Normalization](atomguard/trace.py), [diagnosis](atomguard/detect.py), [guard execution and scoring](atomguard/replay.py) and [external providers](atomguard/providers.py) are separate modules.
- **SQLite** persists normalized traces and completed runs. Nothing needs a queue or external database for a single reviewer. The JSON API schema is available at [openapi.json](http://127.0.0.1:8000/openapi.json).

## Development and limits

- Run `python run.py --rebuild` after changing the frontend. Alternatively run the backend on port 8000 and use `npm run dev` in `frontend` after `npm ci`.
- [CI](.github/workflows/checks.yml) runs Ruff, pytest, fixture reproducibility, a TypeScript production build and a Chromium flow. [Browser checks](scripts/browser_smoke.py) need Playwright, an installed Chromium and a fresh disposable database. They create test runs.
- [Synthetic audio generation](scripts/make_audio.py) uses FFmpeg with the local Flite SLT and RMS voices. It is optional. Font and package notices are in [third-party](docs/third-party).
- Scope is English support calls. Pattern matching misses some paraphrases, topic changes, complex negations and domain-specific IDs. Unordered tools cannot prove causation. A clear result means no implemented check fired. The project does not score interruptions, transcription accuracy, tone or diarization.
- Use this as a local single-user tool. It has no accounts, database encryption or tenant isolation. Keep it on loopback. Redact calls before import. Common emails and phone patterns are masked on a best-effort basis. Text and exported reports may still be sensitive. Real reports and credentials do not belong in Git.
- **Delete imported call** removes that local record and associated runs. Exports you already saved remain on disk. Samples are read-only. External calls require a configured provider and explicit user action. A live evaluation needs separately collected, authorized test calls and independent labels.

Built as an independent engineering demo by Siddhant Thete.
