# Build log: running Meta's Muse Glimmer 1.5 30B on a laptop

What I did, in order, and what I learned at each step. Every number here comes from this build
(December 18–19, 2026). The machine was an Intel Core Ultra 9 288V laptop with 32 GB RAM, Intel Arc
140V integrated graphics, no NVIDIA GPU, and Windows 11.

## 1. The model

[Muse Glimmer 1.5 30B](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B) was released by Meta on
2026-12-10 under Apache-2.0.

- **Size and design:** a dense ~30B model (~28B language model plus a ~1.8B vision encoder).
- **Inputs and outputs:** it takes **text, images and video** and answers in text.
- **Context:** up to 1M+ tokens. It uses a hybrid local/global attention pattern (3 local layers with a
  2,048-token window, then 1 global layer) and GQA with 16 query heads per KV head. Together these keep
  the long-context memory cost down.
- **Reasoning effort:** adjustable per request (`low` / `medium` / `high` / `xhigh`). I used `low` for speed.
- **Variants:**

| Variant | Size | Target hardware |
|---|---|---|
| BF16 | ~60 GB | Data-centre GPUs |
| NVFP4 | 4-bit | NVIDIA Blackwell |
| INT4 | ~18 GB | Meta's `muse-inference` server (Linux/macOS) |
| **GGUF Q4_K** | **15.7 GB + 1.7 GB vision projector** | **llama.cpp on CPUs, Intel/AMD graphics** |

**Learning:** read the model card's variant table before downloading anything. On a 32 GB laptop with
no NVIDIA GPU, the GGUF was the only version that would actually run.

## 2. Day-zero runtime support

Vision support for Glimmer 1.5 was merged into llama.cpp
([PR #35153](https://github.com/ggml-org/llama.cpp/pull/35153)) **on the day I started**. The project
publishes prebuilt binaries for every commit, so release **b13494** already had it. I didn't need to
compile anything.

**Learning:** open-source inference engines now ship support for a new model within days. Check the
release notes before building from a pull-request branch.

## 3. Windows blocked the binary, so I used WSL2

The Windows build of llama.cpp failed silently (exit code `0xC0E90002`). The Code Integrity event log
showed that **Smart App Control** was blocking the unsigned executables. Turning Smart App Control off is
permanent unless you reinstall Windows, so I didn't. I ran the same release's Linux build inside WSL2 Ubuntu.

**Learning:** treat endpoint security as a constraint to design around, not something to switch off.
Enterprise laptops will behave the same way.

## 4. WSL setup details that mattered

| Problem | Fix |
|---|---|
| WSL only gets 50% of RAM by default (15 GB), and the model needs ~18–20 GB | Set `memory=26GB` and `swap=8GB` in `%UserProfile%\.wslconfig`, then `wsl --shutdown` |
| The llama.cpp CPU build needs `libgomp`, and installing it needs `sudo` | Ran `apt download libgomp1` and extracted it next to the binary, with no root needed |
| Loading 16 GB from `/mnt/c` crosses WSL's slow 9P file bridge | Copied the model to the Linux filesystem (`~/models`). It then loaded in ~2.5 minutes |
| The 15.7 GB download dropped repeatedly | Resumed it with `curl -C -` in a retry loop, then **checked the SHA-256 against Hugging Face** (it matched) |

## 5. Performance tuning

| Configuration | Prompt processing | Generation |
|---|---|---|
| First server start (q8_0 KV cache, 4 slots) | 7.4 tok/s | 2.4 tok/s |
| `llama-bench` ceiling, 8 threads | 16.4 tok/s | 3.0 tok/s |
| `llama-bench`, 4 threads | 12.5 tok/s | 2.6 tok/s |
| **Tuned server (f16 KV cache, 1 slot, `-b 2048 -ub 512`)** | **12.7 tok/s** | **2.4 tok/s** |

- Measuring with the plain benchmark tool first showed the server was leaving speed unused. Changing the
  cache and slot settings gave **~1.7× faster prompt processing**.
- Generation speed is limited by memory bandwidth: every generated token reads all ~15 GB of weights.
  The fix for that is a GPU, not tuning. (Intel's iGPU isn't reachable from inside WSL on this setup.)
- At the app level, I **merged the separate "read the chart" and "review the program" calls into one
  multimodal call** per program. That avoids sending the same context twice. Each program now takes
  4.5–6.6 minutes, and the whole portfolio takes 38.6 minutes.

## 6. Designing the app around the model's strengths

- **No LLM arithmetic.** Python computes CPI, SPI, margin and RAID ageing. The model gets them as facts,
  then reads charts, interprets the narrative, connects evidence and writes.
- **JSON-schema-constrained output** (`response_format: json_schema` in llama-server) makes every review
  machine-checkable for the UI and the evaluation.
- **Vision quality was the standout.** From a PNG alone, it read *"Actual flat at ~700 story points
  remaining Sprints 8-11 while Plan falls… ~200 points behind plan"*. It also spotted a scope line rising
  from ~400 to ~570 points in a burn-up chart.

## 7. Honest evaluation

| | PM self-report | Rules only | Rules + Muse Glimmer |
|---|---|---|---|
| Correct RAG (4 programs) | 1/4 | 4/4 | 4/4 |
| Over-optimistic narratives caught | n/a | n/a | 3/3, 0 false alarms |
| Golden-set checks | | | 17/19 |

**Learning:** simple rules already got the colours right. The model earns its place by **explaining
why**, reading the charts, proposing actions for this week, and writing the brief and the sponsor emails.

**Misses:** a key-person resignation didn't make its top-3 risks. A vendor blocker was filed as
"schedule". One chart trend label was wrong, although its written observation was right. Keep a human
in the loop.

## 8. What I'd do next

- Run it on a machine with a GPU, or test the Vulkan/SYCL backends, to fix generation speed.
- Try `reasoning_effort=medium` and compare quality against speed on the same eval.
- Use anonymised real status packs and a larger golden set.
