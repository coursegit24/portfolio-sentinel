"""Thin client for the local llama.cpp server (OpenAI-compatible /v1/chat/completions).

Nothing here talks to the internet: the base URL points at llama-server on localhost.
"""

from __future__ import annotations

import base64
import json
import mimetypes
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import httpx

from .config import settings


@dataclass
class CallStats:
    label: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    seconds: float = 0.0
    prompt_tps: float | None = None
    gen_tps: float | None = None


@dataclass
class UsageLog:
    calls: list[CallStats] = field(default_factory=list)

    def summary(self) -> dict:
        tot_p = sum(c.prompt_tokens for c in self.calls)
        tot_c = sum(c.completion_tokens for c in self.calls)
        secs = sum(c.seconds for c in self.calls)
        gen = [c.gen_tps for c in self.calls if c.gen_tps]
        pp = [c.prompt_tps for c in self.calls if c.prompt_tps]
        return {
            "llm_calls": len(self.calls),
            "prompt_tokens": tot_p,
            "completion_tokens": tot_c,
            "llm_seconds": round(secs, 1),
            "avg_generation_tokens_per_s": round(sum(gen) / len(gen), 2) if gen else None,
            "avg_prompt_tokens_per_s": round(sum(pp) / len(pp), 1) if pp else None,
        }


def image_part(path: Path) -> dict:
    mime = mimetypes.guess_type(path.name)[0] or "image/png"
    b64 = base64.b64encode(path.read_bytes()).decode()
    return {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}}


_JSON_RE = re.compile(r"\{.*\}", re.S)


def extract_json(text: str) -> Any:
    """Parse JSON from a model reply, tolerating code fences or leading reasoning."""
    text = text.strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = _JSON_RE.search(text)
        if not m:
            raise
        return json.loads(m.group(0))


class LocalLLM:
    def __init__(self, usage: UsageLog | None = None):
        self.usage = usage or UsageLog()
        self._client = httpx.Client(base_url=settings.llm_base_url, timeout=settings.request_timeout_s)

    def health(self) -> dict:
        r = self._client.get("/models", timeout=10)
        r.raise_for_status()
        return r.json()

    def chat(
        self,
        messages: list[dict],
        *,
        label: str,
        schema: dict | None = None,
        max_tokens: int = 1200,
        on_token: Callable[[str], None] | None = None,
    ) -> str:
        body: dict[str, Any] = {
            "model": settings.llm_model,
            "messages": messages,
            "temperature": settings.temperature,
            "top_p": 0.95,
            "top_k": 64,
            "max_tokens": max_tokens,
            "stream": True,
            "stream_options": {"include_usage": True},
            "chat_template_kwargs": {"reasoning_effort": settings.reasoning_effort},
        }
        if schema is not None:
            body["response_format"] = {"type": "json_schema", "json_schema": {"name": label, "schema": schema}}

        stats = CallStats(label=label)
        t0 = time.perf_counter()
        out: list[str] = []
        with self._client.stream("POST", "/chat/completions", json=body) as r:
            if r.status_code >= 400:
                r.read()
                raise RuntimeError(f"LLM error {r.status_code}: {r.text[:500]}")
            for line in r.iter_lines():
                if not line.startswith("data: "):
                    continue
                data = line[6:]
                if data.strip() == "[DONE]":
                    break
                chunk = json.loads(data)
                for choice in chunk.get("choices", []):
                    delta = choice.get("delta", {}).get("content")
                    if delta:
                        out.append(delta)
                        if on_token:
                            on_token(delta)
                if chunk.get("usage"):
                    stats.prompt_tokens = chunk["usage"].get("prompt_tokens", 0)
                    stats.completion_tokens = chunk["usage"].get("completion_tokens", 0)
                if chunk.get("timings"):
                    stats.prompt_tps = chunk["timings"].get("prompt_per_second")
                    stats.gen_tps = chunk["timings"].get("predicted_per_second")
        stats.seconds = time.perf_counter() - t0
        self.usage.calls.append(stats)
        return "".join(out)

    def chat_json(self, messages: list[dict], *, label: str, schema: dict, **kw) -> Any:
        text = self.chat(messages, label=label, schema=schema, **kw)
        return extract_json(text)
