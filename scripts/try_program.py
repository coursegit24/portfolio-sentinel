"""Run the multimodal review on a single program (quick smoke test).

    .venv/bin/python scripts/try_program.py sample_data/meridian wms-cloud
"""

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sentinel import analyze, metrics  # noqa: E402
from sentinel.ingest import load_portfolio  # noqa: E402
from sentinel.llm import LocalLLM, UsageLog  # noqa: E402

pf = load_portfolio(sys.argv[1] if len(sys.argv) > 1 else "sample_data/meridian")
pid = sys.argv[2] if len(sys.argv) > 2 else pf.programs[0].program_id
program = next(p for p in pf.programs if p.program_id == pid)
usage = UsageLog()
t0 = time.time()
review = analyze._review_program(LocalLLM(usage), program, metrics.compute(program, pf.as_of), print)
print(json.dumps(review, indent=1))
print(usage.summary(), f"{time.time() - t0:.1f}s")
