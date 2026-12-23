import { useRef, useState, useEffect, type RefObject } from "react";
import {
  ArrowRight,
  AudioLines,
  BookOpen,
  ChevronDown,
  CircleAlert,
  Download,
  FileDown,
  FlaskConical,
  GitCompareArrows,
  Headset,
  MessageSquareText,
  Play,
  RefreshCcw,
  ScanSearch,
  ShieldCheck,
  Sparkles,
  Terminal,
  Trash2,
  WandSparkles,
} from "lucide-react";
import {
  type Call,
  type Patch,
  type Config,
  type Run,
  type Pair,
  api,
  request,
  errorMessage,
  source,
  time,
  download,
} from "./data";
import { Dialog, Busy, CopyButton, Outcome } from "./common";
import { Player, Transcript, seek } from "./player";

export function Results({ run }: { run: Run }) {
  return (
    <>
      <div className="scores flex">
        <div>
          <label>Original</label>
          <strong>
            {run.before}
            <small> / {run.total}</small>
          </strong>
        </div>
        <ArrowRight />
        <div>
          <label>With guard</label>
          <strong className={run.after === run.total ? "good" : "bad"}>
            {run.after}
            <small> / {run.total}</small>
          </strong>
        </div>
      </div>
      <div className="flex between result-head">
        <b>Local regression tests</b>
        <button
          className="link"
          onClick={() => download(run, "run-" + run.id.slice(0, 8) + ".json")}
        >
          <FileDown />
          Save
        </button>
      </div>
      <div className="test-table">
        <div className="test-grid th">
          <span>Scenario</span>
          <span>Before</span>
          <span>After</span>
        </div>
        {run.tests.map((t, i) => (
          <details key={i}>
            <summary className="test-grid">
              <span>
                <ChevronDown />
                {t.name}
              </span>
              <Outcome small ok={t.was} />
              <Outcome small ok={t.passed} />
            </summary>
            <div className="test-detail">
              <b>{t.check}</b>
              {t.input.status !== null && (
                <code>
                  HTTP {t.input.status} · ID {t.input.booking_id || "missing"}
                </code>
              )}
              {t.input.requested && (
                <code>Caller ID · {t.input.requested}</code>
              )}
              <p>
                <strong>Before</strong> {t.before}
              </p>
              <p>
                <strong>After</strong> {t.after}
              </p>
            </div>
          </details>
        ))}
      </div>
      <p className="hint">
        Simulated events · Local guard only · No live calls
      </p>
    </>
  );
}
type Props = {
  call: Call;
  config: Config;
  openPolicy: (id: string) => void;
  remove: () => void;
  settings: () => void;
};
export function Workbench({
  call,
  config,
  openPolicy,
  remove,
  settings,
}: Props) {
  const [position, setPosition] = useState(0);
  const [index, setIndex] = useState(0);
  const audio = useRef<HTMLAudioElement>(null);
  const f = call.findings[index];
  return (
    <div className="review">
      <div className="review-head flex between">
        <div>
          <div className="title-row flex">
            <h1>{call.title}</h1>
            <span className={"risk " + (f?.severity ?? "clear")}>
              <i />
              {f ? f.severity + " risk" : "Clear"}
            </span>
          </div>
          <div className="meta flex">
            <span>
              <Headset />
              {call.agent}
            </span>
            <i />
            <span className="mono">{call.external_id}</span>
            <i />
            <span>{source(call)}</span>
          </div>
        </div>
        <div className="flex action-set">
          {call.source !== "sample" && (
            <button
              className="icon"
              title="Delete imported call"
              aria-label="Delete imported call"
              onClick={remove}
            >
              <Trash2 />
            </button>
          )}
          <a
            className="btn export"
            download
            href={"/api/calls/" + call.id + "/export"}
          >
            <Download />
            Export <span className="extra">report</span>
          </a>
        </div>
      </div>
      {call.warnings.map((w) => (
        <div className="notice" key={w}>
          {w}
        </div>
      ))}
      <Player {...{ call, audio, position, setPosition }} issue={index} />
      <div className="review-grid">
        <Transcript {...{ call, audio, position }} issue={index} />
        <Panel
          key={index}
          {...{ call, config, openPolicy, index, setIndex, audio, settings }}
        />
      </div>
    </div>
  );
}
function Panel({
  call,
  config,
  openPolicy,
  index,
  setIndex,
  audio,
  settings,
}: Omit<Props, "remove"> & {
  index: number;
  setIndex: (i: number) => void;
  audio: RefObject<HTMLAudioElement | null>;
}) {
  const [tab, switchTab] = useState(0);
  const [patch, setPatch] = useState<Patch>();
  const [run, setRun] = useState<Run>();
  const [pair, setPair] = useState<Pair>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [edited, setEdited] = useState(false);
  const [trial, showTrial] = useState(false);
  const [listening, setListening] = useState(false);
  const body = useRef<HTMLDivElement>(null);
  const preview = useRef<HTMLAudioElement | null>(null);
  useEffect(() => {
    const recording = audio.current;
    const stop = () => preview.current?.pause();
    recording?.addEventListener("play", stop);
    return () => {
      stop();
      recording?.removeEventListener("play", stop);
      if (preview.current) URL.revokeObjectURL(preview.current.src);
    };
  }, [audio]);
  const f = call.findings[index],
    p = config.policies.find((p) => p.kind === f?.kind);
  const root = "calls/" + call.id + "/";
  const candidate = {
    issue: index,
    reply: patch?.reply,
    prompt: patch?.prompt,
    draft_id: patch?.draft_id,
  };
  function go(i: number) {
    preview.current?.pause();
    switchTab(i);
    setError("");
    body.current?.scrollTo(0, 0);
  }
  async function perform(label: string, fn: () => Promise<void>) {
    setError("");
    setBusy(label);
    try {
      await fn();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy("");
    }
  }
  function repair(model = false) {
    if (
      model &&
      !window.confirm(
        "Send selected call turns and policy evidence to " +
          config.host +
          " for a model review? Provider charges may apply.",
      )
    )
      return;
    perform(model ? "Reviewing with model…" : "Preparing repair…", async () => {
      const result = await api<Patch>(root + "repair", {
        issue: index,
        engine: model ? "model" : "local",
      });
      setPatch(result);
      setPair(undefined);
      setRun(undefined);
      setEdited(false);
      go(1);
    });
  }
  function test() {
    perform("Running scenarios…", async () => {
      setRun(await api<Run>(root + "runs", candidate));
      go(2);
    });
  }
  function compare() {
    if (
      !window.confirm(
        "Send the call prefix and both prompts to " +
          config.host +
          " for two separate model requests? Provider charges may apply.",
      )
    )
      return;
    perform("Comparing model replies…", async () => {
      setPair(await api<Pair>(root + "compare", candidate));
    });
  }
  function listen() {
    if (preview.current && !preview.current.paused) {
      preview.current.pause();
      return;
    }
    audio.current?.pause();
    const player = new Audio("/audio/" + f.kind + "-reply.mp3");
    preview.current = player;
    player.onplay = () => setListening(true);
    player.onpause = () => setListening(false);
    player
      .play()
      .catch(() =>
        setError("Playback unavailable. Check the local audio files."),
      );
  }
  function speak() {
    if (
      !window.confirm(
        "Synthesize this reply with Smallest Waves? The text goes to Smallest and may use credits.",
      )
    )
      return;
    perform("Synthesizing…", async () => {
      const url = URL.createObjectURL(
        await (await request("voice", { text: patch!.reply })).blob(),
      );
      audio.current?.pause();
      if (preview.current) {
        preview.current.pause();
        URL.revokeObjectURL(preview.current.src);
      }
      preview.current = new Audio(url);
      await preview.current.play();
    });
  }
  function edit(field: "prompt" | "reply", value: string) {
    preview.current?.pause();
    setEdited(true);
    setRun(undefined);
    setPair(undefined);
    setPatch({ ...patch!, [field]: value });
  }
  function jump(i: number) {
    const el = document.getElementById("turn-" + i);
    if (!el) return;
    if (call.turns[i].role === "tool") {
      const d = el.querySelector("details");
      if (d) d.open = true;
    } else seek(audio, call.turns[i].at_ms);
    el.scrollIntoView({ behavior: "smooth", block: "nearest" });
    el.animate(
      [{ backgroundColor: "#e9e3ff" }, { backgroundColor: "transparent" }],
      { duration: 1100 },
    );
  }
  return (
    <section className="surface analysis">
      {trial && patch && <Trial patch={patch} close={() => showTrial(false)} />}
      <div className="tabs flex">
        {["Diagnosis", "Repair", "Tests"].map((t, i) => {
          const Icon = [ScanSearch, WandSparkles, FlaskConical][i];
          return (
            <button
              key={i}
              aria-pressed={tab === i}
              disabled={!!busy || (i === 1 && !patch) || (i === 2 && !run)}
              onClick={() => go(i)}
            >
              <Icon />
              {t}
            </button>
          );
        })}
      </div>
      <div className="panel-body" ref={body}>
        {call.findings.length > 1 && (
          <select
            className="field finding-select"
            aria-label="Finding"
            value={index}
            onChange={(e) => setIndex(+e.target.value)}
          >
            {call.findings.map((v, i) => (
              <option key={i} value={i}>
                {i + 1} of {call.findings.length} · {v.title}
              </option>
            ))}
          </select>
        )}
        {!f || !p ? (
          <div className="empty">
            <ShieldCheck />
            <h2>No issues detected</h2>
            <p>
              None of the {config.policies.length} local checks flagged this
              call. Review the transcript for anything outside the support
              policies.
            </p>
            <button className="btn" onClick={() => openPolicy("")}>
              <BookOpen />
              View policies
            </button>
          </div>
        ) : (
          <>
            {tab === 0 && (
              <div className="diagnosis">
                <div className="issue-title flex">
                  <div>
                    <CircleAlert />
                  </div>
                  <h2>{f.title}</h2>
                </div>
                <p className="detail">{f.detail}</p>
                <div className="section-label">Evidence</div>
                <div className="evidence">
                  {[...(f.related === null ? [] : [f.related]), f.at].map(
                    (i) => {
                      const t = call.turns[i];
                      return (
                        <button key={i} onClick={() => jump(i)}>
                          <div className="flex evidence-top">
                            {t.role === "tool" ? (
                              <Terminal />
                            ) : (
                              <MessageSquareText />
                            )}
                            <strong>
                              {t.role === "tool"
                                ? t.tool
                                : t.role === "user"
                                  ? "Customer"
                                  : "Agent response"}
                            </strong>
                            <span className="mono">
                              {t.at_ms === null
                                ? "Turn " + (i + 1)
                                : time(t.at_ms / 1000)}
                            </span>
                          </div>
                          <div className="excerpt">
                            {t.role === "tool" ? (
                              <>
                                <b className={t.success === false ? "bad" : ""}>
                                  {t.status
                                    ? "HTTP " + t.status
                                    : t.success
                                      ? "Success"
                                      : "Tool result"}
                                </b>{" "}
                                · {t.text}
                                {t.order_id ? " · " + t.order_id : ""}
                              </>
                            ) : (
                              "“" + t.text + "”"
                            )}
                          </div>
                        </button>
                      );
                    },
                  )}
                </div>
                <button
                  className="policy-card"
                  onClick={() => openPolicy(p.id)}
                >
                  <div className="flex">
                    <BookOpen />
                    <b>{p.name}</b>
                    <code>{p.id}</code>
                  </div>
                  <p>{p.rule}</p>
                </button>
              </div>
            )}
            {tab === 1 && patch && (
              <div className="repair">
                <div className="flex between">
                  <h2>Proposed repair</h2>
                  <span className="tag">
                    {edited
                      ? "Edited"
                      : patch.engine === "model"
                        ? "AI draft"
                        : "Local draft"}
                  </span>
                </div>
                {patch.judge && (
                  <div className="notice">
                    <b>{patch.model} · Model review</b>
                    <p>{patch.judge.reason}</p>
                    <q>{patch.judge.quote}</q>
                  </div>
                )}
                <div className="guard flex">
                  <ShieldCheck />
                  {patch.guard}
                </div>
                <div className="flex between field-head">
                  <label htmlFor="instruction">Prompt addition</label>
                  <CopyButton text={patch.prompt} />
                </div>
                <textarea
                  id="instruction"
                  value={patch.prompt}
                  maxLength={800}
                  onChange={(e) => edit("prompt", e.target.value)}
                  rows={4}
                />
                <div className="flex between field-head">
                  <label htmlFor="reply">
                    {f.kind === "latency"
                      ? "Holding message"
                      : "Replacement reply"}
                  </label>
                  <div className="flex">
                    {patch.reply === p.reply && (
                      <button className="link" onClick={listen}>
                        <AudioLines />
                        {listening ? "Stop" : "Listen"}
                      </button>
                    )}
                    {config.smallest ? (
                      <button
                        className="link"
                        disabled={!!busy}
                        onClick={speak}
                      >
                        <AudioLines />
                        Waves
                      </button>
                    ) : (
                      <CopyButton text={patch.reply} />
                    )}
                  </div>
                </div>
                <textarea
                  className="reply"
                  id="reply"
                  value={patch.reply}
                  maxLength={400}
                  onChange={(e) => edit("reply", e.target.value)}
                  rows={3}
                />
                <p className="hint">
                  Guard tests use the reply. Model replay tests the prompt.
                </p>
                {config.model &&
                  ["booking", "returns", "context"].includes(f.kind) && (
                    <button
                      className="btn full"
                      disabled={!!busy || !patch.prompt.trim()}
                      onClick={compare}
                    >
                      <GitCompareArrows />
                      Compare model replies
                    </button>
                  )}
                {!config.model && (
                  <button className="link" onClick={settings}>
                    <Sparkles />
                    Set up AI review
                  </button>
                )}
                {pair && (
                  <div className="comparison">
                    <b>{pair.model} · One prompt pair</b>
                    {(["original", "repaired"] as const).map((k) => (
                      <div key={k}>
                        <div className="flex between">
                          <b>
                            {k === "original"
                              ? "Base prompt"
                              : "With instruction"}
                          </b>
                          <Outcome ok={pair[k].passed} />
                        </div>
                        <p>{pair[k].text}</p>
                      </div>
                    ))}
                    <button
                      className="link"
                      onClick={() =>
                        download({ ...pair, patch }, "model-comparison.json")
                      }
                    >
                      <Download />
                      Save comparison
                    </button>
                  </div>
                )}
              </div>
            )}
            {tab === 2 && run && <Results run={run} />}
          </>
        )}
      </div>
      {f && (
        <div className="panel-bottom">
          {error && (
            <div className="error" role="alert">
              {error}
            </div>
          )}
          {busy ? (
            <Busy label={busy} />
          ) : tab === 0 ? (
            <>
              <button
                className="btn primary full"
                onClick={() => (patch ? go(1) : repair())}
              >
                <WandSparkles />
                {patch ? "View repair" : "Generate repair"}
                <ArrowRight />
              </button>
              {config.model && (
                <button className="link center" onClick={() => repair(true)}>
                  <Sparkles />
                  Review and repair with AI
                </button>
              )}
            </>
          ) : tab === 1 ? (
            <button
              disabled={!patch?.reply.trim() || !patch.prompt.trim()}
              className="btn primary full"
              onClick={test}
            >
              <Play />
              Run regression tests
              <ArrowRight />
            </button>
          ) : (
            <div className="flex row-actions">
              <button className="btn" onClick={() => go(1)}>
                Edit repair
              </button>
              {f.kind === "booking" ? (
                <button className="btn primary" onClick={() => showTrial(true)}>
                  <FlaskConical />
                  Try a custom case
                </button>
              ) : (
                <button className="btn primary" onClick={test}>
                  <RefreshCcw />
                  Run again
                </button>
              )}
            </div>
          )}
        </div>
      )}
    </section>
  );
}

function Trial({ patch, close }: { patch: Patch; close: () => void }) {
  const [status, setStatus] = useState("200"),
    [reference, setReference] = useState(""),
    [text, setText] = useState(patch.original);
  const [result, setResult] = useState<{ text: string; changed: boolean }>(),
    [err, setErr] = useState("");
  useEffect(() => {
    let active = true;
    setErr("");
    setResult(undefined);
    if (!text.trim() || !/^[1-5]\d\d$/.test(status)) return;
    const timer = setTimeout(() => {
      api<{ text: string; changed: boolean }>("trial", {
        status: +status,
        booking_id: reference,
        proposed: text,
        replacement: patch.reply,
      })
        .then((r) => {
          if (active) setResult(r);
        })
        .catch((e) => {
          if (active) setErr(errorMessage(e));
        });
    }, 130);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [status, reference, text, patch]);
  return (
    <Dialog title="Try a custom booking" close={close}>
      <p>
        Change the simulated tool result to see what the agent would say. This
        local trial cannot create a booking.
      </p>
      <div className="flex row-actions">
        <label>
          HTTP status
          <input
            className="field mono"
            value={status}
            inputMode="numeric"
            maxLength={3}
            onChange={(e) => setStatus(e.target.value)}
          />
        </label>
        <label>
          Booking ID
          <input
            className="field mono"
            value={reference}
            placeholder="Missing"
            maxLength={80}
            onChange={(e) => setReference(e.target.value)}
          />
        </label>
      </div>
      <label>
        Proposed agent reply
        <textarea
          className="field"
          rows={2}
          value={text}
          maxLength={400}
          onChange={(e) => setText(e.target.value)}
        />
      </label>
      <div aria-live="polite">
        {result ? (
          <div className="trial-output">
            <strong>
              {result.changed ? "Guard intervened" : "Reply unchanged"}
            </strong>
            <p>{result.text}</p>
          </div>
        ) : (
          <div className="hint">
            {err || "Use a three-digit HTTP status and a non-empty reply."}
          </div>
        )}
      </div>
      <div className="flex row-actions">
        <button
          className="btn"
          onClick={() => {
            setStatus("503");
            setReference("");
          }}
        >
          API error
        </button>
        <button
          className="btn"
          onClick={() => {
            setStatus("200");
            setReference("");
          }}
        >
          Missing ID
        </button>
        <button
          className="btn"
          onClick={() => {
            setStatus("201");
            setReference("BK-8012");
          }}
        >
          Valid ID
        </button>
      </div>
    </Dialog>
  );
}
