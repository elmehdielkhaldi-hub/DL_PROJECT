"""Draw the A7 figure from the saved Kaggle measurements. Requires matplotlib."""

import json
from pathlib import Path

import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "experiments/results/serving_a7.json"
FIGURE = ROOT / "docs/images/09-serving.png"
INK, MUTED, GRID = "#191919", "#666666", "#e7e7e7"
BLUE, ORANGE = "#257de0", "#eb6834"


def french(value: float, digits: int = 1) -> str:
    return f"{value:.{digits}f}".replace(".", ",")


def style(axis, title: str, xlabel: str, ylabel: str) -> None:
    axis.set_title(title, loc="left", color=INK, fontsize=13, fontweight="bold", pad=14)
    axis.set_xlabel(xlabel, color=MUTED)
    axis.set_ylabel(ylabel, color=MUTED)
    axis.tick_params(colors=MUTED, length=0)
    axis.grid(axis="y", color=GRID, linewidth=0.8)
    axis.set_axisbelow(True)
    axis.spines[:].set_visible(False)


def main() -> None:
    data = json.loads(REPORT.read_text(encoding="utf-8"))
    figure, (left, right) = plt.subplots(1, 2, figsize=(12, 4.8), dpi=150)

    tokens = [row["new_tokens"] for row in data["kv_cache"]]
    for key, label, color in (
        ("without_cache", "Sans KV cache", ORANGE),
        ("with_cache", "Avec KV cache", BLUE),
    ):
        values = [row[key]["mean_s"] for row in data["kv_cache"]]
        left.plot(tokens, values, color=color, linewidth=2, marker="o", markersize=8)
        left.annotate(
            f"{label}\n{french(values[-1])} s",
            (tokens[-1], values[-1]),
            xytext=(12, 0),
            textcoords="offset points",
            va="center",
            color=INK,
        )
    left.set_xticks(tokens)
    left.set_xlim(8, 172)
    left.set_ylim(0, 27)
    style(
        left,
        "Le KV cache divise le temps par 3 à 4,7",
        "Tokens générés",
        "Temps moyen par incident (s)",
    )

    sizes = [str(row["batch_size"]) for row in data["batching"]]
    speeds = [row["tokens_per_s"] for row in data["batching"]]
    bars = right.bar(sizes, speeds, width=0.5, color=BLUE)
    right.bar_label(
        bars, [french(value) for value in speeds], padding=4, color=INK, fontsize=11
    )
    right.set_ylim(0, 130)
    style(
        right,
        "Le batching augmente le débit",
        "Incidents traités ensemble",
        "Tokens générés par seconde",
    )

    figure.text(
        0.01,
        0.01,
        "Phi-3.5-mini, Tesla T4, FP16, SDPA. Batching : 64 incidents, 32 tokens chacun.",
        color=MUTED,
        fontsize=9,
    )
    figure.tight_layout(rect=(0, 0.05, 1, 1), w_pad=3)
    figure.savefig(FIGURE, facecolor="white")


if __name__ == "__main__":
    main()
