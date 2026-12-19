"""Command line entry point.

    sentinel analyze sample_data/northwind --out runs/latest.json
    sentinel serve --port 8000
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import analyze, metrics
from .ingest import load_portfolio


def _print_event(e: dict) -> None:
    ev = e.get("event")
    if ev == "program_start":
        print(f"\n== {e['name']} ({e['program']})", flush=True)
    elif ev == "metrics":
        m = e["metrics"]
        print(f"   rules: {m['rules_rag']}  CPI={m['cpi']} SPI={m['spi']} margin(last)={m['margin_pct_last_month']}%", flush=True)
        for f in m["flags"]:
            print(f"     - {f}", flush=True)
    elif ev == "step":
        print(f"   ... {e['step']}", flush=True)
    elif ev == "program_done":
        r = e["result"]["review"]
        mm = " [MISMATCH: narrative more optimistic than evidence]" if r.get("status_mismatch") else ""
        print(f"   PM said {r.get('reported_status')} -> Sentinel says {r.get('assessed_status')}{mm}", flush=True)
        print(f"   {r.get('headline')}  ({e['result']['seconds']}s)", flush=True)
    elif ev == "done":
        print(f"\nDone in {e['total_seconds']}s  usage={e['usage']}", flush=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="sentinel")
    sub = ap.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("analyze", help="Analyze a portfolio folder")
    a.add_argument("portfolio")
    a.add_argument("--out", default="runs/latest.json")
    a.add_argument("--no-emails", action="store_true")

    r = sub.add_parser("rules", help="Rules layer only (no LLM) - baseline")
    r.add_argument("portfolio")

    s = sub.add_parser("serve", help="Run the web UI")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)

    args = ap.parse_args(argv)

    if args.cmd == "analyze":
        pf = load_portfolio(args.portfolio)
        res = analyze.run(pf, _print_event, emails=not args.no_emails,
                          on_brief_token=lambda t: (sys.stdout.write(t), sys.stdout.flush()))
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(res.to_dict(), indent=2), encoding="utf-8")
        print(f"\nSaved {out}")
    elif args.cmd == "rules":
        pf = load_portfolio(args.portfolio)
        for p in pf.programs:
            m = metrics.compute(p, pf.as_of)
            print(f"{p.program_id:10s} {m.rules_rag:6s} CPI={m.cpi} SPI={m.spi} margin={m.margin_pct_last_month}%  flags={m.flags}")
    elif args.cmd == "serve":
        import uvicorn
        uvicorn.run("sentinel.app:app", host=args.host, port=args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
