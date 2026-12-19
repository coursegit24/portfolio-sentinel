"""Deterministic rules layer.

Every number the LLM sees is computed here, in plain Python, so the model reasons
over facts instead of doing arithmetic (where LLMs hallucinate). These signals are
also reported verbatim in the UI so a delivery lead can audit the AI's conclusion.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date

from .config import settings
from .ingest import Program


@dataclass
class ProgramMetrics:
    months_reported: int
    budget_at_completion: float
    planned_value: float
    earned_value: float
    actual_cost: float
    cpi: float | None
    spi: float | None
    margin_pct_to_date: float | None
    margin_pct_last_month: float | None
    margin_trend_pts: float | None  # last month vs first month, percentage points
    unbilled_revenue: float
    raid_open: int
    raid_open_high: int
    raid_overdue: list[dict] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)
    rules_rag: str = "GREEN"

    def to_dict(self) -> dict:
        return asdict(self)


def _f(row: dict, key: str) -> float:
    try:
        return float(row.get(key) or 0)
    except ValueError:
        return 0.0


def _margin(rev: float, cost: float) -> float | None:
    return round((rev - cost) / rev * 100, 1) if rev else None


def compute(program: Program, as_of: date) -> ProgramMetrics:
    fin = program.financials
    total_planned_cost = sum(_f(r, "planned_cost") for r in fin)
    # BAC: the financial plan's final cumulative planned cost is stored in the last row
    bac = _f(fin[-1], "bac") if fin and fin[-1].get("bac") else total_planned_cost
    pv = total_planned_cost
    ac = sum(_f(r, "actual_cost") for r in fin)
    actual_pct = _f(fin[-1], "actual_pct") / 100 if fin else 0.0
    ev = actual_pct * bac
    rev_billed = sum(_f(r, "billed_revenue") for r in fin)
    rev_planned = sum(_f(r, "planned_revenue") for r in fin)

    cpi = round(ev / ac, 2) if ac else None
    spi = round(ev / pv, 2) if pv else None
    margin_to_date = _margin(rev_billed, ac)
    m_first = _margin(_f(fin[0], "billed_revenue"), _f(fin[0], "actual_cost")) if fin else None
    m_last = _margin(_f(fin[-1], "billed_revenue"), _f(fin[-1], "actual_cost")) if fin else None
    trend = round(m_last - m_first, 1) if m_first is not None and m_last is not None else None

    open_items = [r for r in program.raid if r.get("status", "").lower() != "closed"]
    overdue = []
    for r in open_items:
        try:
            due = date.fromisoformat(r.get("due", ""))
        except ValueError:
            continue
        days = (as_of - due).days
        if days > 0:
            overdue.append({"id": r.get("id"), "title": r.get("title"), "severity": r.get("severity"),
                            "owner": r.get("owner"), "days_overdue": days})
    overdue.sort(key=lambda x: -x["days_overdue"])

    m = ProgramMetrics(
        months_reported=len(fin),
        budget_at_completion=round(bac, 0),
        planned_value=round(pv, 0),
        earned_value=round(ev, 0),
        actual_cost=round(ac, 0),
        cpi=cpi,
        spi=spi,
        margin_pct_to_date=margin_to_date,
        margin_pct_last_month=m_last,
        margin_trend_pts=trend,
        unbilled_revenue=round(max(rev_planned - rev_billed, 0), 0),
        raid_open=len(open_items),
        raid_open_high=sum(1 for r in open_items if r.get("severity", "").lower() in {"high", "critical"}),
        raid_overdue=overdue,
    )

    score = 0  # 0 green, 1 amber, 2 red
    def flag(text: str, level: int) -> None:
        nonlocal score
        m.flags.append(text)
        score = max(score, level)

    if cpi is not None and cpi < settings.cpi_red:
        flag(f"Cost overrun: CPI {cpi} (< {settings.cpi_red})", 2)
    elif cpi is not None and cpi < settings.cpi_amber:
        flag(f"Cost pressure: CPI {cpi} (< {settings.cpi_amber})", 1)
    if spi is not None and spi < settings.spi_red:
        flag(f"Schedule slip: SPI {spi} (< {settings.spi_red})", 2)
    elif spi is not None and spi < settings.spi_amber:
        flag(f"Schedule pressure: SPI {spi} (< {settings.spi_amber})", 1)
    if m_last is not None and m_last < settings.margin_floor_pct:
        flag(f"Margin {m_last}% last month is below the {settings.margin_floor_pct}% floor", 2 if m_last < settings.margin_floor_pct - 5 else 1)
    if trend is not None and trend <= -5:
        flag(f"Margin eroded {abs(trend)} pts since first reported month", 1)
    if m.unbilled_revenue > 0.05 * max(rev_planned, 1):
        flag(f"Unbilled revenue ${m.unbilled_revenue:,.0f} vs plan (possible unapproved scope / billing delay)", 1)
    stale_high = [o for o in overdue if o["days_overdue"] >= settings.raid_stale_days and (o["severity"] or "").lower() in {"high", "critical"}]
    if stale_high:
        flag(f"{len(stale_high)} high-severity RAID item(s) overdue >= {settings.raid_stale_days} days", 2 if any(o["days_overdue"] >= 30 for o in stale_high) else 1)

    m.rules_rag = ["GREEN", "AMBER", "RED"][score]
    return m
