"""The analysis pipeline.

  1. Rules layer      -> EVM / margin / RAID hygiene signals                 (deterministic)
  2. Program review   -> ONE multimodal call per program: Muse Glimmer reads the
                         dashboard images and cross-checks the PM's narrative
                         against the computed numbers; returns strict JSON    (LLM + vision + JSON schema)
  3. Portfolio brief  -> executive summary + escalation drafts                (LLM)
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Callable

from . import metrics as rules
from .ingest import Portfolio, Program
from .llm import LocalLLM, UsageLog, image_part

Progress = Callable[[dict], None]

SYSTEM = (
    "You are Portfolio Sentinel, a senior delivery-governance advisor to a Client Partner who owns a "
    "multi-million-dollar IT services portfolio for logistics and industrial clients. You are skeptical "
    "of self-reported status: project managers tend to report GREEN until it is too late. You ground "
    "every claim in the evidence provided (status text, computed metrics, RAID log, dashboard images) and "
    "never invent numbers. Be concise and specific."
)

RAG = {"type": "string", "enum": ["GREEN", "AMBER", "RED"]}
REVIEW_SCHEMA = {
    "type": "object",
    "properties": {
        "reported_status": RAG,
        "assessed_status": RAG,
        "status_mismatch": {"type": "boolean"},
        "headline": {"type": "string"},
        "chart_findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "image": {"type": "string"},
                    "trend": {"type": "string", "enum": ["on_track", "behind", "ahead", "flat_or_stalled", "scope_growing", "unclear"]},
                    "key_observation": {"type": "string"},
                },
                "required": ["image", "trend", "key_observation"],
            },
        },
        "top_risks": {
            "type": "array",
            "maxItems": 3,
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "category": {"type": "string", "enum": ["schedule", "cost", "margin", "scope", "resource", "vendor", "quality", "client", "governance"]},
                    "severity": {"type": "string", "enum": ["low", "medium", "high", "critical"]},
                    "evidence": {"type": "string"},
                    "recommended_action": {"type": "string"},
                },
                "required": ["title", "category", "severity", "evidence", "recommended_action"],
            },
        },
        "escalation_required": {"type": "boolean"},
        "escalation_reason": {"type": "string"},
        "confidence": {"type": "string", "enum": ["low", "medium", "high"]},
    },
    "required": ["reported_status", "assessed_status", "status_mismatch", "headline", "chart_findings", "top_risks",
                 "escalation_required", "escalation_reason", "confidence"],
}


@dataclass
class ProgramResult:
    program_id: str
    name: str
    metrics: dict
    charts: list[dict]
    review: dict
    seconds: float


@dataclass
class PortfolioResult:
    client: str
    as_of: str
    programs: list[ProgramResult] = field(default_factory=list)
    brief_markdown: str = ""
    escalation_emails: dict[str, str] = field(default_factory=dict)
    usage: dict = field(default_factory=dict)
    total_seconds: float = 0.0

    def to_dict(self) -> dict:
        return {
            "client": self.client,
            "as_of": self.as_of,
            "programs": [p.__dict__ for p in self.programs],
            "brief_markdown": self.brief_markdown,
            "escalation_emails": self.escalation_emails,
            "usage": self.usage,
            "total_seconds": round(self.total_seconds, 1),
        }


def _compact_metrics(m: rules.ProgramMetrics) -> str:
    lines = [
        f"CPI {m.cpi} | SPI {m.spi} | EV ${m.earned_value:,.0f} vs PV ${m.planned_value:,.0f} | AC ${m.actual_cost:,.0f} | BAC ${m.budget_at_completion:,.0f}",
        f"Margin to date {m.margin_pct_to_date}% | last month {m.margin_pct_last_month}% | trend {m.margin_trend_pts} pts | unbilled vs plan ${m.unbilled_revenue:,.0f}",
        f"RAID open {m.raid_open} (high {m.raid_open_high}) | overdue: "
        + ("; ".join(f"{o['id']} {o['title']} [{o['severity']}, {o['days_overdue']}d]" for o in m.raid_overdue) or "none"),
        "Rule flags: " + ("; ".join(m.flags) or "none"),
    ]
    return "\n".join(lines)


def _review_program(llm: LocalLLM, program: Program, m: rules.ProgramMetrics, emit: Progress) -> dict:
    """One multimodal call: narrative + computed facts + RAID + dashboard images -> strict JSON."""
    step = "Reading dashboards + cross-checking narrative vs. evidence" if program.images else "Cross-checking narrative vs. evidence"
    emit({"event": "step", "program": program.program_id, "step": step})
    raid_open = "\n".join(f"- {r['id']} {r['type']}: {r['title']} [{r['severity']}, owner {r['owner']}, due {r['due']}]"
                          for r in program.raid if r.get("status", "").lower() != "closed") or "none"
    images = ", ".join(i.name for i in program.images) or "none"
    prompt = f"""Assess this program for the Client Partner.

## PM's weekly status report (self-reported)
{program.status_report.strip()}

## Computed delivery metrics (deterministic; trust these numbers, do not recompute)
{_compact_metrics(m)}

## Open RAID items
{raid_open}

## Attached dashboard images: {images}
For each image, compare the Actual line with the Plan line (and Total scope if shown) and report it in chart_findings.

Rules: reported_status = RAG the PM declared. assessed_status = your independent RAG from ALL evidence.
status_mismatch = true if the narrative is materially more optimistic than the evidence. Each risk cites concrete
evidence (metric, RAID id or chart). recommended_action = something the Client Partner can do this week.
escalation_required = true only if it needs client-sponsor attention now. Keep text fields short. JSON only."""
    content: list[dict] = [{"type": "text", "text": prompt}] + [image_part(i) for i in program.images]
    msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": content}]
    return llm.chat_json(msgs, label=f"review:{program.program_id}", schema=REVIEW_SCHEMA, max_tokens=900)


def _brief(llm: LocalLLM, pf: Portfolio, results: list[ProgramResult], emit: Progress, on_token) -> str:
    emit({"event": "step", "program": "portfolio", "step": "Writing executive portfolio brief"})
    compact = [{"program": r.name, "id": r.program_id, "rules_rag": r.metrics["rules_rag"],
                "cpi": r.metrics["cpi"], "spi": r.metrics["spi"], "margin_last_month": r.metrics["margin_pct_last_month"],
                **{k: r.review.get(k) for k in ("reported_status", "assessed_status", "status_mismatch", "headline",
                                                 "escalation_required", "escalation_reason")},
                "top_risks": [{k: x[k] for k in ("title", "severity", "recommended_action")} for x in r.review.get("top_risks", [])]}
               for r in results]
    prompt = f"""Write the weekly executive portfolio brief for {pf.client} (as of {pf.as_of}).
Audience: Client Partner and the client's executive sponsor. Markdown, max ~300 words:
1. **Bottom line** (2 sentences).
2. A table: Program | PM-reported | Sentinel-assessed | Key issue.
3. **Hidden risks** - where the PM's narrative is more optimistic than the evidence.
4. **Top 3 actions this week** (owner role + action).
5. **Commercial watch** - margin / unbilled revenue implications.

Program assessments:
{json.dumps(compact, indent=1)}"""
    msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]
    return llm.chat(msgs, label="brief", max_tokens=650, on_token=on_token).strip()


def _escalation_email(llm: LocalLLM, pf: Portfolio, r: ProgramResult, emit: Progress) -> str:
    emit({"event": "step", "program": r.program_id, "step": "Drafting escalation email"})
    prompt = f"""Draft a short, calm, factual escalation email from the Client Partner to the client's executive
sponsor at {pf.client} about '{r.name}'. Include: situation (2 lines), impact, what we are doing, the decision or
support we need from them, and a proposed 30-minute meeting. Under 170 words. No placeholders except [Sponsor name].

Assessment: {json.dumps(r.review)}
Metrics: CPI {r.metrics['cpi']}, SPI {r.metrics['spi']}, margin last month {r.metrics['margin_pct_last_month']}%."""
    msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]
    return llm.chat(msgs, label=f"email:{r.program_id}", max_tokens=350).strip()


def run(pf: Portfolio, emit: Progress | None = None, *, emails: bool = True,
        on_brief_token: Callable[[str], None] | None = None) -> PortfolioResult:
    emit = emit or (lambda e: None)
    usage = UsageLog()
    llm = LocalLLM(usage)
    t_all = time.perf_counter()
    result = PortfolioResult(client=pf.client, as_of=pf.as_of.isoformat())

    for program in pf.programs:
        t0 = time.perf_counter()
        emit({"event": "program_start", "program": program.program_id, "name": program.name})
        m = rules.compute(program, pf.as_of)
        emit({"event": "metrics", "program": program.program_id, "metrics": m.to_dict()})
        review = _review_program(llm, program, m, emit)
        charts = review.get("chart_findings", [])
        pr = ProgramResult(program.program_id, program.name, m.to_dict(), charts, review, round(time.perf_counter() - t0, 1))
        result.programs.append(pr)
        emit({"event": "program_done", "program": program.program_id, "result": pr.__dict__})

    result.brief_markdown = _brief(llm, pf, result.programs, emit, on_brief_token)
    emit({"event": "brief", "markdown": result.brief_markdown})

    if emails:
        for pr in result.programs:
            if pr.review.get("escalation_required"):
                result.escalation_emails[pr.program_id] = _escalation_email(llm, pf, pr, emit)
                emit({"event": "email", "program": pr.program_id, "text": result.escalation_emails[pr.program_id]})

    result.usage = usage.summary()
    result.total_seconds = time.perf_counter() - t_all
    emit({"event": "done", "usage": result.usage, "total_seconds": round(result.total_seconds, 1)})
    return result
