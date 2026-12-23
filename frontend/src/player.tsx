import { useEffect, useRef, useState, type RefObject } from "react";
import {
  Play,
  Pause,
  Volume2,
  VolumeX,
  Flag,
  AudioLines,
  UserRound,
  ChevronDown,
  Terminal,
  AlertCircle,
  PhoneIncoming,
} from "lucide-react";
import { type Call, type Turn, time } from "./data";

type AudioRef = RefObject<HTMLAudioElement | null>;
export function seek(audio: AudioRef, ms: number | null, play = true) {
  if (audio.current && ms !== null) {
    audio.current.currentTime = ms / 1000;
    if (play) audio.current.play().catch(() => {});
  }
}
function usePeaks(url: string | null, count: number) {
  const [peaks, set] = useState<number[]>([]);
  useEffect(() => {
    if (!url || count === 0) return;
    let stopped = false;
    const ctx = new AudioContext();
    async function decode() {
      try {
        const buffer = await ctx.decodeAudioData(
          await (await fetch(url!)).arrayBuffer(),
        );
        const samples = buffer.getChannelData(0);
        const width = Math.max(1, Math.floor(samples.length / count));
        const levels = Array.from({ length: count }, (_, i) => {
          let peak = 0;
          for (let j = i * width; j < (i + 1) * width; j++)
            peak = Math.max(peak, Math.abs(samples[j] || 0));
          return Math.sqrt(peak);
        });
        const max = Math.max(...levels, 0.001);
        if (!stopped) set(levels.map((p) => p / max));
      } catch {
        if (!stopped) set([]);
      } finally {
        void ctx.close();
      }
    }
    void decode();
    return () => {
      stopped = true;
    };
  }, [url, count]);
  return peaks;
}

export function Player({
  call,
  audio,
  position,
  setPosition,
  issue,
}: {
  call: Call;
  audio: AudioRef;
  position: number;
  setPosition: (t: number) => void;
  issue: number;
}) {
  const [playing, setPlaying] = useState(false),
    [speed, setSpeed] = useState(1),
    [muted, setMuted] = useState(false),
    [failed, setFailed] = useState(false);
  const duration = call.duration || 1;
  const ref = useRef<HTMLDivElement>(null);
  const [count, setCount] = useState(0);
  useEffect(() => {
    if (!ref.current) return;
    const observer = new ResizeObserver(([entry]) =>
      setCount(Math.max(40, Math.round(entry.contentRect.width / 4))),
    );
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, []);
  const peaks = usePeaks(call.audio, count);
  const flag = call.findings[issue];
  const bad = flag ? call.turns[flag.at] : null;
  const anchor = bad?.at_ms ?? 0;
  const end = bad?.end_ms ?? anchor + 800;
  function toggle() {
    if (audio.current?.paused)
      audio.current.play().catch(() => setFailed(true));
    else audio.current?.pause();
  }
  useEffect(() => {
    const listener = (e: KeyboardEvent) => {
      if (
        e.code === "Space" &&
        e.target === document.body &&
        audio.current &&
        !document.querySelector("dialog[open]")
      ) {
        e.preventDefault();
        toggle();
      }
    };
    window.addEventListener("keydown", listener);
    return () => window.removeEventListener("keydown", listener);
  });
  if (!call.audio || failed)
    return (
      <div className="no-audio flex">
        <PhoneIncoming />
        {failed
          ? "Audio unavailable. You can still review the transcript."
          : "Transcript review · No recording is fetched for imported calls."}
      </div>
    );
  return (
    <section className="player surface" aria-label="Call recording">
      <audio
        ref={audio}
        src={call.audio}
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onTimeUpdate={(e) => setPosition(e.currentTarget.currentTime)}
        onEnded={() => {
          if (audio.current) audio.current.currentTime = 0;
        }}
        onError={() => setFailed(true)}
        preload="auto"
      />
      <button
        className="play"
        aria-label={playing ? "Pause call" : "Play call"}
        onClick={toggle}
      >
        {playing ? <Pause /> : <Play />}
      </button>
      <div className="clock mono">
        <strong>{time(position)}</strong> / {time(duration)}
      </div>
      <div className="wavezone" ref={ref}>
        <div className="bars" aria-hidden="true">
          {peaks.map((p, i) => {
            const ms = ((i + 0.5) / peaks.length) * duration * 1000;
            const speaker = call.turns.find(
              (t) => (t.at_ms ?? 0) <= ms && (t.end_ms ?? 0) >= ms,
            );
            return (
              <i
                key={i}
                className={
                  bad && ms >= anchor && ms <= end
                    ? "danger"
                    : speaker?.role || "quiet"
                }
                style={{
                  height: Math.max(3, p * 47),
                  opacity: ms < position * 1000 ? 0.48 : 1,
                }}
              />
            );
          })}
        </div>
        <input
          type="range"
          aria-label="Seek recording"
          min={0}
          max={duration}
          step={0.02}
          value={Math.min(position, duration)}
          onChange={(e) => seek(audio, Number(e.target.value) * 1000, false)}
        />
        {bad && (
          <button
            aria-label="Play flagged moment"
            title="Play flagged moment"
            className="pin"
            style={{ left: anchor / duration / 10 + "%" }}
            onClick={() => seek(audio, anchor)}
          >
            <Flag />
          </button>
        )}
        {position > 0 && (
          <span
            className="cursor"
            style={{ left: Math.min(100, (position / duration) * 100) + "%" }}
          />
        )}
      </div>
      <div className="flex player-tools">
        <button
          className="speed"
          title="Playback speed"
          onClick={() => {
            let next = speed === 2 ? 0.75 : speed + 0.25;
            setSpeed(next);
            if (audio.current) audio.current.playbackRate = next;
          }}
        >
          {speed}×
        </button>
        <button
          aria-label={muted ? "Unmute" : "Mute"}
          className="icon"
          onClick={() => {
            if (audio.current) audio.current.muted = !muted;
            setMuted(!muted);
          }}
        >
          {muted ? <VolumeX /> : <Volume2 />}
        </button>
      </div>
    </section>
  );
}

function Tool({ turn: t, active }: { turn: Turn; active: boolean }) {
  return (
    <details
      className={
        "tool " +
        (t.success === false ? "tool-bad" : "") +
        (active ? " current" : "")
      }
    >
      <summary>
        <Terminal />
        <code>{t.tool}</code>
        <span className="tool-status">
          {t.status ??
            (t.success === null ? "Unknown" : t.success ? "OK" : "Error")}{" "}
          {t.text}
        </span>
        <ChevronDown />
      </summary>
      <div className="tool-data">
        {Object.entries({
          order_id: t.order_id,
          slot: t.slot,
          status: t.status,
          success: t.success,
          booking_id: t.booking_id || (/book/.test(t.tool) ? "missing" : ""),
          execution_ms: t.execution_ms,
        })
          .filter(([, v]) => v !== null && v !== "")
          .map(([k, v]) => (
            <div key={k}>
              <span>{k}</span>
              <b>{String(v)}</b>
            </div>
          ))}
      </div>
    </details>
  );
}
export function Transcript({
  call,
  audio,
  position,
  issue,
}: {
  call: Call;
  audio: AudioRef;
  position: number;
  issue: number;
}) {
  const flag = call.findings[issue];
  const current =
    position === 0
      ? -1
      : call.turns.findLastIndex(
          (t) => t.at_ms !== null && t.at_ms <= position * 1000,
        );
  const scroll = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const container = scroll.current,
      el = container?.querySelector(".current");
    if (!container || !el) return;
    const r = el.getBoundingClientRect(),
      c = container.getBoundingClientRect();
    if (r.bottom > c.bottom || r.top < c.top)
      container.scrollBy({ top: r.top - c.top - 18, behavior: "smooth" });
  }, [current]);
  return (
    <section className="surface transcript">
      <div className="card-head flex between">
        <h2>Transcript</h2>
        <div className="legend flex">
          <span>
            <i className="dot agent" />
            Agent
          </span>
          <span>
            <i className="dot user" />
            Customer
          </span>
          {flag && (
            <span>
              <i className="dot danger" />
              Flagged
            </span>
          )}
        </div>
      </div>
      <div ref={scroll} className="conversation">
        {call.turns.map((t, i) => {
          const tool = t.role === "tool",
            bad = i === flag?.at;
          return (
            <div
              key={i}
              id={"turn-" + i}
              className={
                "event " +
                (tool ? "tool-row" : "") +
                (current === i ? " current" : "") +
                (bad ? " flagged" : "")
              }
            >
              {tool ? (
                <Tool turn={t} active={current === i} />
              ) : (
                <>
                  <div className={"avatar " + t.role}>
                    {t.role === "agent" ? <AudioLines /> : <UserRound />}
                  </div>
                  <div className="speech">
                    <div className="speaker flex">
                      <b>{t.role === "agent" ? "Agent" : "Customer"}</b>
                      {t.at_ms !== null && (
                        <button
                          className="time mono"
                          title={
                            call.audio ? "Play from this turn" : "Time in call"
                          }
                          disabled={!call.audio}
                          onClick={() => seek(audio, t.at_ms)}
                        >
                          {time(t.at_ms / 1000)}
                        </button>
                      )}
                      {t.latency_ms !== null && (
                        <span className="mono">{t.latency_ms} ms</span>
                      )}
                      {bad && (
                        <span className="flag">
                          <AlertCircle />
                          Flagged
                        </span>
                      )}
                    </div>
                    <p>{t.text}</p>
                  </div>
                </>
              )}
            </div>
          );
        })}
      </div>
    </section>
  );
}
