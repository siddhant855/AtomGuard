"""Run bundled regression scenarios or verify runs in an exported call report."""

from pathlib import Path
import argparse
import json

from .trace import Trace, normalize
from .detect import analyze
from .replay import build_patch, run_suite


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--report",
        type=Path,
        help="Replay stored repairs from an AtomGuard call export",
    )
    parser.add_argument("--output", type=Path, help="Save a reproducible summary")
    args = parser.parse_args()
    rows = []
    if args.report:
        data = json.loads(args.report.read_text(encoding="utf8"))
        if data.get("format") != "atomguard/1":
            raise SystemExit("Select an exported call report.")
        trace = Trace.model_validate(data["trace"])
        for item in data["runs"]:
            run = run_suite(trace, item["finding"], item["patch"])
            rows.append(
                {
                    "call": trace.external_id,
                    **run,
                    "reproduced": run["tests"] == item["tests"],
                }
            )
        if not rows:
            raise SystemExit("No test runs in this report.")
    else:
        for path in sorted(
            Path(__file__).with_name("samples").glob("*.json"), reverse=True
        ):
            trace = normalize(json.loads(path.read_text(encoding="utf-8")))
            for finding in analyze(trace):
                run = run_suite(trace, finding, build_patch(trace, finding))
                rows.append({"call": trace.external_id, **run})
        if len(rows) != 5:
            raise SystemExit("Unexpected number of sample findings.")
    for r in rows:
        print(
            f"{r['call']}  {r['kind']:<10} {r['before']}/{r['total']} -> {r['after']}/{r['total']}   regressions {r['regressions']}"
            + (f"  reproduced={r['reproduced']}" if args.report else "")
        )
    summary = {
        k: sum(r[k] for r in rows) for k in ["total", "before", "after", "regressions"]
    }
    print(
        f"Local guard simulations   {summary['before']}/{summary['total']} -> {summary['after']}/{summary['total']}"
    )
    if args.output:
        args.output.write_text(
            json.dumps(
                {"summary": summary, "suites": rows}, indent=2, ensure_ascii=False
            )
            + "\n",
            encoding="utf8",
        )
    if any(r.get("reproduced") is False for r in rows) or (
        not args.report and summary["after"] != summary["total"]
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
