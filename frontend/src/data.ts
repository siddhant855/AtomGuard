export type Finding = {
  kind: string;
  title: string;
  severity: "High" | "Medium";
  at: number;
  related: number | null;
  detail: string;
  signal: string;
  policy: string;
};
export type Summary = {
  id: string;
  external_id: string;
  source: "sample" | "json" | "atoms";
  title: string;
  duration: number | null;
  agent: string;
  findings: Finding[];
};
export type Turn = {
  role: "agent" | "user" | "tool";
  text: string;
  at_ms: number | null;
  end_ms: number | null;
  latency_ms: number | null;
  status: number | null;
  success: boolean | null;
  tool: string;
  booking_id: string;
  order_id: string;
  execution_ms: number | null;
  slot: string;
};
export type Call = Summary & {
  audio: string | null;
  turns: Turn[];
  warnings: string[];
  retrieved: string[];
};
export type Policy = {
  id: string;
  kind: string;
  name: string;
  title: string;
  rule: string;
  guard: string;
  severity: string;
  reply: string;
};
export type Config = {
  smallest: boolean;
  model: string | null;
  host: string | null;
  demo_url: string;
  policies: Policy[];
};
export type Patch = {
  kind: string;
  rule: string;
  engine: string;
  original: string;
  prompt: string;
  reply: string;
  guard: string;
  model: string | null;
  judge?: { reason: string; quote: string };
  draft_id?: string;
};
export type Result = {
  name: string;
  was: boolean;
  passed: boolean;
  check: string;
  before: string;
  after: string;
  input: {
    status: number | null;
    booking_id: string;
    requested: string;
    argument: string;
    latency: number;
  };
};
export type Run = {
  id: string;
  call_id: string;
  external_id: string;
  title: string;
  kind: string;
  created: string;
  finding: Finding;
  before: number;
  after: number;
  total: number;
  regressions: number;
  tests: Result[];
  patch: Patch;
};
export type Pair = {
  model: string;
  original: { text: string; passed: boolean };
  repaired: { text: string; passed: boolean };
};
export const time = (n: number | null) =>
  n === null
    ? "—"
    : [Math.floor(n / 60), Math.floor(n % 60)]
        .map((i) => String(i).padStart(2, "0"))
        .join(":");
export const source = (c: Summary) =>
  c.source === "sample"
    ? "Synthetic call"
    : c.source === "json"
      ? "JSON import"
      : "Smallest Atoms";
export const errorMessage = (e: unknown) =>
  e instanceof Error ? e.message : "Unexpected error";
export async function request(url: string, data?: unknown, method?: string) {
  const response = await fetch("/api/" + url, {
    method: method ?? (data !== undefined ? "POST" : "GET"),
    headers: data !== undefined ? { "Content-Type": "application/json" } : {},
    body: JSON.stringify(data),
  });
  if (!response.ok) {
    const e = await response.json().catch(() => ({}));
    throw new Error(e.detail || "Request failed. Check the local server.");
  }
  return response;
}
export async function api<T>(url: string, data?: unknown): Promise<T> {
  return (await request(url, data)).json();
}
export function download(data: unknown, name: string) {
  const href = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
  );
  const a = document.createElement("a");
  a.download = name;
  a.href = href;
  a.click();
  setTimeout(() => URL.revokeObjectURL(href), 2000);
}
