"""Draw two confusion matrices side by side, for each comparison. Requires matplotlib."""

import json
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "experiments/results"
IMAGES = ROOT / "docs/images"
FIGURES = {
    "05-phi-qwen-val.png": {
        "Phi-3.5-mini": "phi_val.json",
        "Qwen2.5-3B": "qwen_val.json",
    },
    "17-base-finetune-val.png": {
        "Qwen de base": "qwen_val.json",
        "Qwen fine-tuné": "qwen_finetuned_val.json",
    },
}
LABELS = ["BenignPositive", "FalsePositive", "TruePositive"]
SHORT = ["Benign", "False", "True"]
INK, MUTED = "#191919", "#666666"


def draw(name: str, models: dict[str, str]) -> None:
    blues = LinearSegmentedColormap.from_list("blues", ["#f3f7fd", "#1c5cab"])
    figure, axes = plt.subplots(1, 2, figsize=(10, 4.8), dpi=150)
    for axis, (model, file) in zip(axes, models.items(), strict=True):
        data = json.loads((RESULTS / file).read_text(encoding="utf-8"))
        rows = [[data["confusion_matrix"][t][p] for p in LABELS] for t in LABELS]
        shares = [[value / sum(row) for value in row] for row in rows]
        axis.imshow(shares, cmap=blues, vmin=0, vmax=1)
        for y, row in enumerate(rows):
            for x, value in enumerate(row):
                share = shares[y][x]
                axis.text(
                    x,
                    y,
                    f"{value}\n{share:.0%}".replace("%", " %"),
                    ha="center",
                    va="center",
                    color="white" if share > 0.55 else INK,
                    fontsize=12,
                )
        accuracy = f"{100 * data['accuracy']:.1f}".replace(".", ",")
        axis.set_title(f"{model} : accuracy {accuracy} %", color=INK, pad=12)
        axis.set_xticks(range(3), SHORT)
        axis.set_yticks(range(3), SHORT)
        axis.set_xlabel("Réponse du modèle", color=MUTED)
        axis.tick_params(colors=MUTED, length=0)
        axis.spines[:].set_visible(False)
    axes[0].set_ylabel("Vraie classe", color=MUTED)
    figure.text(
        0.01,
        0.01,
        "500 incidents de validation. Pourcentages calculés par vraie classe (ligne).",
        color=MUTED,
        fontsize=9,
    )
    figure.tight_layout(rect=(0, 0.04, 1, 1), w_pad=3)
    figure.savefig(IMAGES / name, facecolor="white")
    plt.close(figure)


def main() -> None:
    for name, models in FIGURES.items():
        draw(name, models)


if __name__ == "__main__":
    main()
