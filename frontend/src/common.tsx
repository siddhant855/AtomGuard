import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  Check,
  Copy,
  X,
  CircleCheck,
  CircleX,
  LoaderCircle,
} from "lucide-react";

export function Dialog({
  title,
  children,
  close,
  wide = false,
}: {
  title: string;
  children: ReactNode;
  close: () => void;
  wide?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current!;
    d.showModal();
    return () => d.close();
  }, []);
  return (
    <dialog
      aria-label={title}
      ref={ref}
      className={wide ? "wide" : ""}
      onCancel={close}
      onClick={(e) => {
        if (e.target === ref.current) close();
      }}
    >
      <div className="modal-body">
        <div className="flex between modal-head">
          <h2>{title}</h2>
          <button className="icon" onClick={close} aria-label="Close">
            <X />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  );
}
export function CopyButton({
  text,
  label = "Copy",
}: {
  text: string;
  label?: string;
}) {
  const [done, set] = useState(false);
  return (
    <button
      className="link copy"
      title={label}
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(text);
          set(true);
          setTimeout(() => set(false), 1600);
        } catch {
          window.prompt("Copy this text", text);
        }
      }}
    >
      {done ? <Check /> : <Copy />}
      {done ? "Copied" : label}
    </button>
  );
}
export function Outcome({
  ok,
  small = false,
}: {
  ok: boolean;
  small?: boolean;
}) {
  return (
    <span
      className={"outcome " + (ok ? "good" : "bad")}
      aria-label={ok ? "Passed" : "Failed"}
    >
      {ok ? <CircleCheck /> : <CircleX />}
      {!small && (ok ? "Pass" : "Fail")}
    </span>
  );
}
export function Busy({ label = "Loading…" }: { label?: string }) {
  return (
    <span className="busy" role="status">
      <LoaderCircle className="spin" />
      {label}
    </span>
  );
}
