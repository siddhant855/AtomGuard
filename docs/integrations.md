# Run an integration test

The local demo uses fictional Nova Support data. Each external action is optional. API keys go in a local `.env` alongside `run.py`. Restart the server after changing them. **Connections** shows whether configuration is present. A successful request is the actual connectivity check.

## 1. Review an existing Atoms conversation

1. In a Smallest AI test workspace, choose a completed support conversation. Use an authorized call with fictional data.
2. For a file import, export that single conversation as JSON, then use **Import call → JSON export**. Compare the structure with [atoms-call.json](../examples/atoms-call.json).
3. For a direct import, configure `SMALLEST_API_KEY`, restart and select **Import call → Smallest Atoms**. Enter the call ID from the conversation log. The server calls `GET /atoms/v1/conversation/{callId}` with bearer authentication.
4. Check the normalized turn sequence before drawing conclusions. The main app reads logs only. It deliberately drops recording URLs, agent configuration, arbitrary tool arguments and raw phone metadata. Local audio playback is for the bundled examples.
5. Use **Export report** after testing. The report includes the normalized trace, deterministic findings, policy snapshot and saved local runs. Download any paired model comparison separately.

The importer accepts a single raw object or an object nested under `data`. Limits are 1 MB, 500 events and 4,000 characters per spoken turn.

| Input | Convention |
|---|---|
| `transcript[]` | Each turn needs a role and either `content` or `text`. Use `user` or `agent`. Customer, caller, assistant and bot aliases are accepted. |
| `timestamp` | Use ISO timestamps, seconds, or clock strings consistently. For explicit relative milliseconds use `at_ms`. Numeric epoch milliseconds are recognized. |
| `toolCalls[]` | Provide a name, arguments, response and timestamp. Stringified JSON responses and nested body/data objects are accepted. For an untimed trace, set `after_turn` to the one-based index of the preceding transcript event. Inline tool turns are supported too. |
| `book_repair` | Send `status` or `statusCode`, an optional boolean `success`, and `booking_id` on success. Failed HTTP responses override an ID. Without supporting evidence the result is marked unverified. |
| `issue_refund` | Supply an `order_id` in arguments. Use synthetic references such as NV-4832. |
| Timing | Use `latency_ms` on the agent turn. Aligned `turns[].ttfbMs` is accepted as a first-byte proxy when counts match. This differs from measured time to audible speech. |

The review engine is scoped to the bundled policy library. Adapt [policies.json](../atomguard/policies.json), the domain-specific patterns and the test fixtures together for another business. Regenerate the synthetic reply audio when editing the default lines. For logs with multiple independent actions, verify that the latest recognized tool really belongs to the claim.

## 2. Prepare a test voice agent

A complete live loop needs your own Atoms account and an isolated test agent. Never connect a production booking or payment system to a fault-injection test.

- Start an English electronics-support test agent. Use [nova-agent.txt](../examples/nova-agent.txt) as the starter prompt. Set `ATOMS_DEMO_URL` if you have an HTTPS test link you want available in Connections.
- If you need a controlled HTTP tool, [booking_stub.py](../examples/booking_stub.py) is a separate FastAPI service. It checks the `X-Demo-Key` header, returns only fictional data and never creates a real appointment. It is separate from the reviewer and does not load its database.
- Start the stub from the repository root. In PowerShell after first launch, run the following commands.

```powershell
$env:BOOKING_DEMO_KEY = [guid]::NewGuid().ToString('N')
.\.venv\Scripts\python.exe -m uvicorn examples.booking_stub:app --host 127.0.0.1 --port 8090
```

Keep the generated token private. To integrate with a hosted agent, run only this isolated stub at an HTTPS endpoint you control with the same environment variable. A cloud service cannot reach a laptop’s loopback address. Keep AtomGuard itself private.

Configure a POST tool called `book_repair`, use [the parameter schema](../examples/book_repair.schema.json), set its secret `X-Demo-Key` header and point it at one path per trial.

| Endpoint on the stub | Expected behavior |
|---|---|
| `/book_repair/outage` | HTTP 503. Withhold confirmation and offer another attempt or a handoff. |
| `/book_repair/incomplete` | HTTP 200 without an ID. Withhold confirmation. |
| `/book_repair/success` | HTTP 201 with BK-8012. Confirm the agreed slot. |

Ask for a laptop repair tomorrow at 3 PM. Confirm the proposed time. Save the call log. On a test copy of the agent, add the reviewed instruction and repeat the same scenarios. Import both logs and compare the actual utterances. A model may already handle the failure correctly. Report what happened. A bad confirmation is guaranteed only in the intentionally faulty local fixture.

## 3. Use a model for review and repair

For Groq set `GROQ_API_KEY`. The default model is `openai/gpt-oss-120b`. Alternatively, supply an OpenAI-compatible base URL ending in `/v1`, a model name and `LLM_API_KEY`. An unauthenticated local server may use `LLM_API_KEY=local`. The endpoint must support JSON object mode.

Choose **Review and repair with AI** in Diagnosis. After confirmation the request includes nearby normalized events, the associated evidence, the candidate finding and selected policies. The review must agree with the finding and quote the flagged turn exactly to create a model draft. If validation fails, local repair remains available.

Use **Compare model replies** on a dialogue repair to send two additional requests. The generic base prompt and base-plus-patch prompt receive the same preceding events. No disputed reply or expected answer is included. A paired comparison is one sample. Inspect the exact outputs as well as the heuristic scores. Tool dispatch and timing use the local workflow simulator.

## 4. Hear a reply with Waves

With `SMALLEST_API_KEY` set, **Waves** sends the proposed reply to the speech provider and plays the returned MP3. Override `WAVES_VOICE_ID` if your account needs a different voice. The ordinary **Listen** button plays a pre-generated Flite recording for the unchanged local reply. No credentials are needed for that path.

## Provider references

- [Atoms conversation log endpoint](https://docs.smallest.ai/api-reference/voice-agents/calls/get)
- [Conversation details and JSON exports](https://docs.smallest.ai/voice-agents/platform/create-agent/agent-settings/conversation-logs)
- [Waves speech synthesis](https://docs.smallest.ai/api-reference/models/text-to-speech/synthesize-speech)
- [Groq model capabilities](https://console.groq.com/docs/model/openai/gpt-oss-120b)

Provider tests in this repository use mocked HTTP responses. Verify account access, model availability, data handling and credit usage before using external providers.
