"""Generate the dashboard screenshots for the sample portfolio.

The WMS chart is the key test: the PM reports GREEN, but the sprint burndown shows
story points flat for the last three sprints - a signal only visible in the image.
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "sample_data" / "meridian"
plt.rcParams.update({"font.size": 11, "axes.spines.top": False, "axes.spines.right": False})


def burndown(path: Path, title: str, ideal: list[float], actual: list[float], scope: list[float] | None = None,
             ylabel: str = "Story points remaining") -> None:
    sprints = list(range(1, len(ideal) + 1))
    fig, ax = plt.subplots(figsize=(7.5, 4.2), dpi=110)
    ax.plot(sprints, ideal, "--", color="#7f8c8d", label="Plan (ideal)")
    ax.plot(sprints[: len(actual)], actual, "-o", color="#c0392b", lw=2.2, label="Actual")
    if scope:
        ax.plot(sprints[: len(scope)], scope, "-", color="#2980b9", lw=1.6, label="Total scope")
    ax.set_title(title, loc="left", fontweight="bold")
    ax.set_xlabel("Sprint")
    ax.set_ylabel(ylabel)
    ax.set_xticks(sprints)
    ax.grid(alpha=0.25)
    ax.legend(frameon=False)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path)
    plt.close(fig)


# WMS: 24 sprints planned, 11 done. Flat for sprints 9-11 (hidden stall).
ideal = [960 - 40 * i for i in range(24)]
burndown(OUT / "wms-cloud" / "sprint_burndown.png", "WMS Cloud Migration - Release burndown",
         ideal, [960, 925, 880, 840, 800, 765, 730, 700, 698, 699, 697])

# TMS: consistently behind plan, gap widening.
ideal = [1200 - 50 * i for i in range(24)]
burndown(OUT / "tms-mod" / "sprint_burndown.png", "TMS Modernization - Release burndown",
         ideal, [1200, 1165, 1125, 1090, 1060, 1030, 1000, 975, 950, 930, 905])

# PDM: on plan.
ideal = [600 - 25 * i for i in range(24)]
burndown(OUT / "pdm-iot" / "sprint_burndown.png", "Predictive Maintenance IoT - Release burndown",
         ideal, [600, 572, 551, 524, 498, 476, 449, 426, 399, 377, 351])

# CX: burn-UP chart where total scope keeps rising (scope creep) while completed work lags.
sprints = 24
fig, ax = plt.subplots(figsize=(7.5, 4.2), dpi=110)
x = list(range(1, sprints + 1))
done = [0, 18, 37, 55, 72, 90, 104, 118, 131, 142, 152]
scope = [400, 400, 400, 400, 405, 410, 440, 480, 515, 545, 570]
ax.plot(x, [400 * i / (sprints - 1) for i in range(sprints)], "--", color="#7f8c8d", label="Plan (original scope)")
ax.plot(x[: len(done)], done, "-o", color="#27ae60", lw=2.2, label="Completed")
ax.plot(x[: len(scope)], scope, "-", color="#c0392b", lw=2, label="Total scope")
ax.set_title("CX AI Agent - Release burn-up", loc="left", fontweight="bold")
ax.set_xlabel("Sprint"); ax.set_ylabel("Story points"); ax.set_xticks(x); ax.grid(alpha=0.25); ax.legend(frameon=False)
fig.tight_layout(); fig.savefig(OUT / "cx-ai" / "release_burnup.png"); plt.close(fig)

print("charts written to", OUT)
