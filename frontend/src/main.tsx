import { useEffect, useState, type FormEvent } from "react";
import { createRoot } from "react-dom/client";
import {
  AudioLines,
  ArrowRight,
  BookOpen,
  ChevronDown,
  ChevronRight,
  CircleCheck,
  CircleHelp,
  CloudDownload,
  Download,
  ExternalLink,
  FileJson,
  FlaskConical,
  Headphones,
  History,
  Inbox,
  ListFilter,
  LockKeyhole,
  Menu,
  PhoneIncoming,
  Plus,
  Radio,
  ReceiptText,
  Search,
  Settings2,
  ShieldCheck,
  Speaker,
  Sparkles,
  Truck,
  Upload,
  Wrench,
  X,
} from "lucide-react";
import {
  api,
  request,
  type Call,
  type Run,
  type Config,
  type Summary,
  time,
  errorMessage,
  download,
} from "./data";
import { Dialog, Busy } from "./common";
import { Workbench, Results } from "./workbench";
import "./style.css";

const pages = ["Call review", "Test runs", "Policies"];
const navIcons = [AudioLines, FlaskConical, BookOpen];
const icons: Record<string, typeof Wrench> = {
  "1042": Wrench,
  "1041": Headphones,
  "1040": ReceiptText,
  "1039": Truck,
  "1038": ShieldCheck,
  "1037": Speaker,
};
type Modal = "settings" | "import" | "delete" | "guide" | null;

function Sidebar({
  calls,
  selected,
  select,
  show,
  close,
  guide,
}: {
  calls: Summary[];
  selected: string;
  select: (id: string) => void;
  show: boolean;
  close: () => void;
  guide: () => void;
}) {
  const [filter, setFilter] = useState("All calls");
  const [q, setQ] = useState("");
  const filtered = calls.filter((c) => {
    const matches = [
      c.title,
      c.agent,
      c.external_id,
      ...c.findings.map((f) => f.title),
    ]
      .join(" ")
      .toLowerCase()
      .includes(q.toLowerCase().trim());
    return (
      matches &&
      (filter === "All calls" ||
        (filter === "Flagged" && c.findings.length > 0) ||
        (filter === "Clear" && !c.findings.length) ||
        (filter === "Imported" && c.source !== "sample"))
    );
  });
  return (
    <>
      {show && (
        <button
          className="overlay"
          aria-label="Dismiss inbox"
          onClick={close}
        />
      )}
      <aside className={show ? "visible" : ""}>
        <div className="side-head">
          <div className="flex between">
            <h2>
              Call inbox <span>{calls.length}</span>
            </h2>
            <div className="flex">
              <div
                className={
                  "filter " + (filter === "All calls" ? "" : "filtering")
                }
              >
                <ListFilter />
                <select
                  aria-label="Filter calls"
                  title="Filter calls"
                  value={filter}
                  onChange={(e) => setFilter(e.target.value)}
                >
                  {["All calls", "Flagged", "Clear", "Imported"].map((v) => (
                    <option key={v}>{v}</option>
                  ))}
                </select>
              </div>
              <button
                className="icon mobile"
                onClick={close}
                aria-label="Close inbox"
              >
                <X />
              </button>
            </div>
          </div>
          <div className="search flex">
            <Search />
            <input
              placeholder="Search calls"
              aria-label="Search calls"
              value={q}
              onChange={(e) => setQ(e.target.value)}
            />
            {q && (
              <button
                className="icon"
                onClick={() => setQ("")}
                aria-label="Clear search"
              >
                <X />
              </button>
            )}
          </div>
          {filter !== "All calls" && (
            <button
              className="link filter-chip"
              onClick={() => setFilter("All calls")}
            >
              {filter}
              <X />
            </button>
          )}
        </div>
        <div className="call-list">
          {filtered.map((c) => {
            const f = c.findings[0],
              Icon = icons[c.id] || PhoneIncoming;
            return (
              <button
                key={c.id}
                aria-pressed={selected === c.id}
                className="call-item flex"
                onClick={() => select(c.id)}
              >
                <span className="cicon">
                  <Icon />
                </span>
                <div>
                  <div className="flex between">
                    <b>{c.title}</b>
                    <span className="mono">{time(c.duration)}</span>
                  </div>
                  <div className={"subtitle flex " + (f?.severity || "clear")}>
                    <i />
                    {f?.title || "No issues detected"}
                  </div>
                </div>
              </button>
            );
          })}
          {!filtered.length && (
            <div className="empty">
              <Inbox />
              No matching calls
              <button
                className="link"
                onClick={() => {
                  setQ("");
                  setFilter("All calls");
                }}
              >
                Reset filters
              </button>
            </div>
          )}
        </div>
        <button className="guide flex" onClick={guide}>
          <CircleHelp />
          Quick guide
          <ChevronRight />
        </button>
      </aside>
    </>
  );
}

function ImportCall({
  config,
  done,
  close,
}: {
  config: Config;
  done: (c: Summary) => void;
  close: () => void;
}) {
  const [atoms, choose] = useState(false),
    [text, set] = useState(""),
    [id, setId] = useState("");
  const [error, setError] = useState(""),
    [loading, start] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    start(true);
    try {
      const c = atoms
        ? await api<Summary>("atoms", { call_id: id.trim() })
        : await api<Summary>("import", JSON.parse(text));
      done(c);
    } catch (e) {
      setError(
        e instanceof SyntaxError
          ? "Invalid JSON. Paste a single conversation object."
          : errorMessage(e),
      );
    } finally {
      start(false);
    }
  }
  return (
    <Dialog
      title="Import call"
      close={() => {
        if (!loading) close();
      }}
    >
      <div className="choice flex">
        <button
          aria-pressed={!atoms}
          onClick={() => {
            choose(false);
            setError("");
          }}
        >
          <FileJson />
          JSON export
        </button>
        <button
          aria-pressed={atoms}
          onClick={() => {
            choose(true);
            setError("");
          }}
        >
          <CloudDownload />
          Smallest Atoms
        </button>
      </div>
      <form onSubmit={submit}>
        {atoms ? (
          <>
            <p>
              Retrieve a completed call by ID using the server’s Smallest API
              key. Audio and phone metadata are skipped.
            </p>
            <label htmlFor="call-id">Atoms call ID</label>
            <input
              className="field"
              id="call-id"
              value={id}
              onChange={(e) => setId(e.target.value)}
              placeholder="CALL-1737000000000-abc123"
            />
            {!config.smallest && (
              <div className="notice">
                Set <code>SMALLEST_API_KEY</code> in your local{" "}
                <code>.env</code> and restart. You can also import a JSON export
                without a key.
              </div>
            )}
          </>
        ) : (
          <>
            <p>
              Choose a single Atoms conversation export or paste a transcript
              with tool events. Limit 1 MB.
            </p>
            <label className="btn file">
              <Upload />
              Choose JSON file
              <input
                type="file"
                accept=".json,application/json"
                onChange={async (e) => {
                  const file = e.target.files?.[0];
                  if (!file) return;
                  if (file.size > 1048576) {
                    setError("Choose a call under 1 MB.");
                    return;
                  }
                  set(await file.text());
                  setError("");
                }}
              />
            </label>
            <div className="flex between field-head">
              <label htmlFor="payload">Conversation JSON</label>
              <button
                type="button"
                className="link"
                onClick={async () => {
                  setError("");
                  try {
                    set(JSON.stringify(await api("example"), null, 2));
                  } catch (e) {
                    setError(errorMessage(e));
                  }
                }}
              >
                Load example
              </button>
            </div>
            <textarea
              className="mono"
              rows={7}
              value={text}
              id="payload"
              placeholder={'{ "transcript": [ ... ], "toolCalls": [ ... ] }'}
              onChange={(e) => set(e.target.value)}
            />
          </>
        )}
        <p className="hint">
          Use only authorized, redacted data. Imports are stored locally in
          SQLite until you delete them.
        </p>
        {error && (
          <div className="error" role="alert">
            {error}
          </div>
        )}
        <button
          className="btn primary full"
          disabled={
            loading || (atoms ? !id.trim() || !config.smallest : !text.trim())
          }
        >
          {loading ? (
            <Busy label="Importing…" />
          ) : (
            <>
              Import and analyze
              <ArrowRight />
            </>
          )}
        </button>
      </form>
    </Dialog>
  );
}

function Settings({ config, close }: { config: Config; close: () => void }) {
  return (
    <Dialog title="Connections" close={close}>
      <p>
        This workspace runs locally. External requests happen only when you
        select a connected service.
      </p>
      <div className="connections">
        {[
          [
            Radio,
            "Smallest Atoms",
            "Import a completed call by ID.",
            config.smallest,
          ],
          [
            AudioLines,
            "Smallest Waves",
            "Listen to a proposed reply.",
            config.smallest,
          ],
          [
            Sparkles,
            "AI review",
            config.model
              ? config.model + " · " + config.host
              : "Judge evidence, draft a repair and compare prompts.",
            !!config.model,
          ],
        ].map(([I, title, description, active]) => {
          const Icon = I as typeof Radio;
          return (
            <div className="flex" key={String(title)}>
              <Icon />
              <div>
                <b>{String(title)}</b>
                <p>{String(description)}</p>
              </div>
              <small className={active ? "good" : ""}>
                {active ? "Configured" : "Optional"}
              </small>
            </div>
          );
        })}
      </div>
      <p>
        Copy <code>.env.example</code> to <code>.env</code>. Add{" "}
        <code>SMALLEST_API_KEY</code> for Atoms and Waves, or{" "}
        <code>GROQ_API_KEY</code> for model review. Restart the server. Keys
        stay on your machine.
      </p>
      {config.demo_url && (
        <a
          href={config.demo_url}
          target="_blank"
          rel="noreferrer"
          className="btn full"
        >
          Open voice agent
          <ExternalLink />
        </a>
      )}
      <div className="notice">
        <LockKeyhole /> Configured services may use credits. The bundled audio
        is synthetic and plays locally.
      </div>
    </Dialog>
  );
}
function HistoryPage({ view }: { view: (id: string) => void }) {
  const [runs, set] = useState<Run[]>(),
    [error, fail] = useState(""),
    [active, pick] = useState<Run>();
  useEffect(() => {
    api<Run[]>("runs")
      .then(set)
      .catch((e) => fail(errorMessage(e)));
  }, []);
  return (
    <main className="page">
      <div className="flex between">
        <h1>Test runs</h1>
        {!!runs?.length && (
          <button
            className="btn"
            onClick={() => download(runs, "atomguard-runs.json")}
          >
            <Download />
            Export all
          </button>
        )}
      </div>
      <p>
        Saved comparisons of the original behavior and local guard. Open a run
        to inspect each scenario.
      </p>
      {!runs ? (
        error || <Busy />
      ) : runs.length ? (
        <div className="surface history">
          {runs.map((r) => (
            <button className="flex" key={r.id} onClick={() => pick(r)}>
              <div
                className={"cicon " + (r.after === r.total ? "good" : "bad")}
              >
                {r.after === r.total ? <CircleCheck /> : <History />}
              </div>
              <div>
                <b>{r.title}</b>
                <small>
                  {r.external_id} · {r.finding.title}
                </small>
              </div>
              <span className="run-date">
                {new Date(r.created).toLocaleString()}
              </span>
              <strong>
                {r.before}/{r.total} <ArrowRight /> {r.after}/{r.total}
              </strong>
              <ChevronRight />
            </button>
          ))}
        </div>
      ) : (
        <div className="empty surface">
          <FlaskConical />
          <h2>No runs yet</h2>
          <p>
            Generate a repair on a flagged call and run its regression tests.
          </p>
          <button className="btn primary" onClick={() => view("1042")}>
            Review a sample call
          </button>
        </div>
      )}
      {active && (
        <Dialog title={active.title} close={() => pick(undefined)} wide>
          <Results run={active} />
          <details className="saved">
            <summary>
              <ChevronDown />
              Saved repair
            </summary>
            <p>{active.patch.prompt}</p>
            <p>{active.patch.reply}</p>
          </details>
          <button className="btn full" onClick={() => view(active.call_id)}>
            View original call
            <ArrowRight />
          </button>
        </Dialog>
      )}
    </main>
  );
}
function App() {
  const [cfg, configure] = useState<Config>(),
    [calls, setCalls] = useState<Summary[]>([]),
    [call, setCall] = useState<Call>();
  const [selected, pick] = useState(""),
    [page, setPage] = useState(0),
    [modal, open] = useState<Modal>(null),
    [error, fail] = useState(""),
    [side, show] = useState(false);
  const [policy, choose] = useState("");
  useEffect(() => {
    Promise.all([api<Config>("config"), api<Summary[]>("calls")])
      .then(([c, rows]) => {
        configure(c);
        setCalls(rows);
        pick(rows[0].id);
      })
      .catch((e) => fail(errorMessage(e)));
  }, []);
  useEffect(() => {
    if (!selected) return;
    let ignore = false;
    fail("");
    api<Call>("calls/" + selected)
      .then((c) => {
        if (!ignore) setCall(c);
      })
      .catch((e) => {
        if (!ignore) fail(errorMessage(e));
      });
    return () => {
      ignore = true;
    };
  }, [selected]);
  useEffect(() => {
    const fn = (e: KeyboardEvent) => {
      if (e.key === "Escape") show(false);
    };
    document.addEventListener("keydown", fn);
    return () => document.removeEventListener("keydown", fn);
  }, []);
  function close() {
    open(null);
  }
  function view(id: string) {
    setPage(0);
    pick(id);
    show(false);
    close();
    window.scrollTo(0, 0);
  }
  function openPolicy(id: string) {
    setPage(2);
    choose(id);
    window.scrollTo(0, 0);
  }
  async function remove() {
    try {
      await request("calls/" + selected, undefined, "DELETE");
      const rest = calls.filter((c) => c.id !== selected);
      setCalls(rest);
      view(rest[0].id);
    } catch (e) {
      fail(errorMessage(e));
      close();
    }
  }
  if (!cfg) return <div className="empty">{error || <Busy />}</div>;
  return (
    <>
      <header className="flex">
        <button
          className="icon mobile"
          aria-label="Open inbox"
          onClick={() => {
            setPage(0);
            show(true);
          }}
        >
          <Menu />
        </button>
        <button className="brand flex" onClick={() => view("1042")}>
          <img src="/mark.svg" alt="" />
          AtomGuard
        </button>
        <nav className="flex">
          {pages.map((t, i) => {
            const Icon = navIcons[i];
            return (
              <button
                key={i}
                aria-pressed={page === i}
                onClick={() => {
                  setPage(i);
                  choose("");
                  show(false);
                }}
              >
                <Icon />
                {t}
              </button>
            );
          })}
        </nav>
        <div className="top-actions flex">
          <button className="mode flex" onClick={() => open("settings")}>
            <i />
            {cfg.model || cfg.smallest ? "Local workspace" : "Local mode"}
          </button>
          <button
            className="icon"
            aria-label="Connections"
            title="Connections"
            onClick={() => open("settings")}
          >
            <Settings2 />
          </button>
          <button
            className="btn primary new-call"
            onClick={() => open("import")}
          >
            <Plus />
            Import call
          </button>
        </div>
      </header>
      {error ? (
        <div className="empty">
          {error}
          <button className="btn" onClick={() => location.reload()}>
            Reload
          </button>
        </div>
      ) : page === 0 ? (
        <div className="workspace">
          <Sidebar
            {...{ calls, selected }}
            select={view}
            show={side}
            close={() => show(false)}
            guide={() => open("guide")}
          />
          <main>
            {call && call.id === selected ? (
              <Workbench
                key={selected}
                call={call}
                config={cfg}
                openPolicy={openPolicy}
                remove={() => open("delete")}
                settings={() => open("settings")}
              />
            ) : (
              <Busy />
            )}
          </main>
        </div>
      ) : page === 1 ? (
        <HistoryPage view={view} />
      ) : (
        <main className="page">
          <h1>Support policies</h1>
          <p>
            Nova Support’s sample rules for electronics calls. Each check links
            to a policy and an executable guard.
          </p>
          <div className="policies">
            {[...cfg.policies]
              .sort((a, b) => Number(b.id === policy) - Number(a.id === policy))
              .map((p) => (
                <section
                  className={"surface " + (policy === p.id ? "chosen" : "")}
                  key={p.id}
                >
                  <div className="flex between">
                    <h2>{p.name}</h2>
                    <code>{p.id}</code>
                  </div>
                  <p>{p.rule}</p>
                  <div className="guard flex">
                    <ShieldCheck />
                    {p.guard}
                  </div>
                  <button
                    className="link"
                    onClick={() =>
                      view(
                        calls.find(
                          (c) =>
                            c.source === "sample" &&
                            c.findings[0]?.kind === p.kind,
                        )!.id,
                      )
                    }
                  >
                    Review example
                    <ArrowRight />
                  </button>
                </section>
              ))}
          </div>
        </main>
      )}
      {modal === "import" && (
        <ImportCall
          config={cfg}
          close={close}
          done={(c) => {
            setCalls([c, ...calls]);
            view(c.id);
          }}
        />
      )}
      {modal === "settings" && <Settings config={cfg} close={close} />}
      {modal === "delete" && (
        <Dialog title="Delete imported call?" close={close}>
          <p>
            This deletes the local copy of {call?.external_id} and its saved
            tests. The original Atoms call is untouched.
          </p>
          <div className="flex row-actions">
            <button className="btn" onClick={close}>
              Cancel
            </button>
            <button className="btn destructive" onClick={remove}>
              Delete local copy
            </button>
          </div>
        </Dialog>
      )}
      {modal === "guide" && (
        <Dialog title="Review a call" close={close}>
          <ol className="steps">
            <li>
              Select a call or import an Atoms transcript. Sample audio uses two
              synthetic voices.
            </li>
            <li>
              Press Space to play. Select an evidence row to jump to the exact
              reply or inspect a tool request.
            </li>
            <li>
              Generate a local repair or connect an AI model. Edit the proposed
              instruction and replacement reply.
            </li>
            <li>
              Run the guard against the incident and five variations. Expand any
              row to compare the outcomes.
            </li>
            <li>
              Export the report or open Test runs. Changes stay local and are
              never published to a voice agent.
            </li>
          </ol>
          <button className="btn primary full" onClick={() => view("1042")}>
            Open repair booking
            <ArrowRight />
          </button>
        </Dialog>
      )}
    </>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
