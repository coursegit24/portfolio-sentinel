"""Micro-benchmark the local model: prompt processing + generation speed, plus one vision call.

    .venv/bin/python scripts/benchmark.py
"""

from __future__ import annotations

import json
import platform
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sentinel.llm import LocalLLM, UsageLog, image_part  # noqa: E402


def mem_gb() -> float | None:
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal"):
                return round(int(line.split()[1]) / 1024 / 1024, 1)
    except OSError:
        return None
    return None


def main() -> None:
    usage = UsageLog()
    llm = LocalLLM(usage)
    llm.chat([{"role": "user", "content": "Say OK."}], label="warmup", max_tokens=8)
    usage.calls.clear()
    text_prompt = "In 5 bullet points, explain earned value management (CPI, SPI) to a new delivery manager."
    llm.chat([{"role": "user", "content": text_prompt}], label="text", max_tokens=300)
    img = Path(__file__).resolve().parent.parent / "sample_data/meridian/wms-cloud/sprint_burndown.png"
    llm.chat([{"role": "user", "content": [{"type": "text", "text": "Describe this chart in 3 sentences."}, image_part(img)]}],
             label="vision", max_tokens=200)
    report = {
        "host": platform.platform(),
        "cpu": platform.processor() or platform.machine(),
        "ram_gb_visible": mem_gb(),
        "calls": [c.__dict__ for c in usage.calls],
        "summary": usage.summary(),
    }
    print(json.dumps(report, indent=2))
    out = Path("runs/benchmark.json")
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
