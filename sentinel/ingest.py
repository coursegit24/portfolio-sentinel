"""Load a portfolio from disk.

Layout:
    <portfolio>/portfolio.json            {"client": ..., "as_of": "YYYY-MM-DD", "programs": [ids]}
    <portfolio>/<program_id>/status.md     weekly status report (free text, as written by the PM)
    <portfolio>/<program_id>/raid.csv      id,type,title,severity,owner,status,raised,due
    <portfolio>/<program_id>/financials.csv month,planned_cost,actual_cost,planned_revenue,billed_revenue,planned_pct,actual_pct
    <portfolio>/<program_id>/*.png|*.jpg   dashboard screenshots (burndown, Gantt, ...)
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


@dataclass
class Program:
    program_id: str
    name: str
    status_report: str
    raid: list[dict]
    financials: list[dict]
    images: list[Path] = field(default_factory=list)


@dataclass
class Portfolio:
    client: str
    as_of: date
    programs: list[Program]
    root: Path


def _read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as fh:
        return [dict(row) for row in csv.DictReader(fh)]


def _program_name(status_report: str, fallback: str) -> str:
    for line in status_report.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return fallback


def load_portfolio(root: str | Path) -> Portfolio:
    root = Path(root)
    meta = json.loads((root / "portfolio.json").read_text(encoding="utf-8"))
    programs: list[Program] = []
    for pid in meta["programs"]:
        pdir = root / pid
        status = (pdir / "status.md").read_text(encoding="utf-8") if (pdir / "status.md").exists() else ""
        programs.append(
            Program(
                program_id=pid,
                name=_program_name(status, pid),
                status_report=status,
                raid=_read_csv(pdir / "raid.csv"),
                financials=_read_csv(pdir / "financials.csv"),
                images=sorted(p for p in pdir.iterdir() if p.suffix.lower() in IMAGE_EXTS),
            )
        )
    return Portfolio(
        client=meta["client"],
        as_of=date.fromisoformat(meta["as_of"]),
        programs=programs,
        root=root,
    )
