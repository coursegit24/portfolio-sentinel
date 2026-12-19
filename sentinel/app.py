"""Web UI: FastAPI + Server-Sent Events so the audience watches the model work live."""

from __future__ import annotations

import json
import queue
import shutil
import tempfile
import threading
import zipfile
from pathlib import Path

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse

from . import analyze
from .ingest import load_portfolio
from .llm import LocalLLM

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "sample_data"
STATIC = Path(__file__).resolve().parent / "static"

app = FastAPI(title="Portfolio Sentinel")
_uploads: dict[str, Path] = {}


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/api/health")
def health() -> dict:
    try:
        models = LocalLLM().health()
        return {"llm": "up", "models": [m.get("id") for m in models.get("data", [])]}
    except Exception as exc:  # noqa: BLE001
        return {"llm": "down", "error": str(exc)}


@app.get("/api/portfolios")
def portfolios() -> list[dict]:
    out = []
    for d in sorted(SAMPLES.iterdir()):
        if (d / "portfolio.json").exists():
            meta = json.loads((d / "portfolio.json").read_text(encoding="utf-8"))
            out.append({"id": d.name, "client": meta["client"], "programs": len(meta["programs"])})
    for key, d in _uploads.items():
        meta = json.loads((d / "portfolio.json").read_text(encoding="utf-8"))
        out.append({"id": key, "client": meta["client"] + " (uploaded)", "programs": len(meta["programs"])})
    return out


@app.post("/api/upload")
async def upload(file: UploadFile) -> dict:
    tmp = Path(tempfile.mkdtemp(prefix="sentinel_"))
    zpath = tmp / "upload.zip"
    zpath.write_bytes(await file.read())
    with zipfile.ZipFile(zpath) as z:
        for name in z.namelist():
            if name.startswith("/") or ".." in Path(name).parts:
                shutil.rmtree(tmp)
                raise HTTPException(400, "unsafe path in zip")
        z.extractall(tmp / "pf")
    candidates = list((tmp / "pf").rglob("portfolio.json"))
    if not candidates:
        shutil.rmtree(tmp)
        raise HTTPException(400, "zip must contain portfolio.json")
    key = f"upload-{len(_uploads) + 1}"
    _uploads[key] = candidates[0].parent
    return {"id": key}


@app.get("/api/image/{portfolio_id}/{program_id}/{name}")
def image(portfolio_id: str, program_id: str, name: str) -> FileResponse:
    base = _uploads.get(portfolio_id) or (SAMPLES / portfolio_id)
    path = (base / program_id / name).resolve()
    if base.resolve() not in path.parents or not path.exists():
        raise HTTPException(404)
    return FileResponse(path)


@app.get("/api/last/{portfolio_id}")
def last_run(portfolio_id: str) -> dict:
    """Return the most recent saved run (real model output) so it can be re-displayed without re-running."""
    path = ROOT / "runs" / f"{Path(portfolio_id).name}.json"
    if not path.exists():
        raise HTTPException(404, "no saved run")
    data = json.loads(path.read_text(encoding="utf-8"))
    base = _uploads.get(portfolio_id) or (SAMPLES / portfolio_id)
    pf = load_portfolio(base)
    data["program_images"] = {p.program_id: [i.name for i in p.images] for p in pf.programs}
    data["saved_at"] = path.stat().st_mtime
    return data


@app.get("/api/analyze/{portfolio_id}")
def analyze_stream(portfolio_id: str) -> StreamingResponse:
    base = _uploads.get(portfolio_id) or (SAMPLES / portfolio_id)
    if not (base / "portfolio.json").exists():
        raise HTTPException(404, "unknown portfolio")
    pf = load_portfolio(base)
    q: queue.Queue = queue.Queue()

    def worker() -> None:
        try:
            res = analyze.run(pf, q.put, on_brief_token=lambda t: q.put({"event": "brief_token", "text": t}))
            runs = ROOT / "runs"
            runs.mkdir(exist_ok=True)
            (runs / f"{portfolio_id}.json").write_text(json.dumps(res.to_dict(), indent=2), encoding="utf-8")
        except Exception as exc:  # noqa: BLE001
            q.put({"event": "error", "message": str(exc)})
        finally:
            q.put(None)

    threading.Thread(target=worker, daemon=True).start()

    def gen():
        yield f"data: {json.dumps({'event': 'start', 'client': pf.client, 'as_of': pf.as_of.isoformat(), 'programs': [{'id': p.program_id, 'name': p.name, 'images': [i.name for i in p.images]} for p in pf.programs]})}\n\n"
        while True:
            try:
                item = q.get(timeout=15)
            except queue.Empty:
                yield ": keep-alive\n\n"
                continue
            if item is None:
                break
            yield f"data: {json.dumps(item, default=str)}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")
