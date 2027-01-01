"""Draw the result charts of the README from the saved measurements.

Every value is read from experiments/results: nothing is typed here. Requires
matplotlib. The title of a chart states what it shows, the note gives its limits.
"""

import json
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "experiments/results"
IMAGES = ROOT / "docs/images"
INK, MUTED, GRID = "#0f1b2d", "#5b6b80", "#e4eaf1"
# Teal is always the option kept by the team, gray the rule without any model.
TEAL, BLUE, ORANGE, GRAY = "#0f9b8e", "#2f6fde", "#d9822b", "#9aa7b8"
AMBER, RED = "#e0a021", "#d64545"
CLASSES = {
    "BenignPositive": "Légitime",
    "FalsePositive": "Fausse alerte",
    "TruePositive": "Attaque",
}
MODELS = {
    "phi": ("Phi-3.5-mini", ORANGE),
    "base": ("Qwen de base", BLUE),
    "tuned": ("Qwen fine-tuné", TEAL),
    "rule": ("Règle du détecteur", GRAY),
}

plt.rcParams.update(
    {
        "font.family": ["Inter", "Segoe UI", "DejaVu Sans"],
        "font.size": 11,
        "text.color": INK,
        "axes.labelcolor": MUTED,
        "xtick.color": MUTED,
        "ytick.color": INK,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.spines.left": False,
        "axes.spines.bottom": False,
        "axes.axisbelow": True,
        "xtick.major.size": 0,
        "ytick.major.size": 0,
    }
)


def load(name: str) -> dict:
    return json.loads((RESULTS / f"{name}.json").read_text(encoding="utf-8"))


def french(value: float, digits: int = 1) -> str:
    return f"{value:.{digits}f}".replace(".", ",")


def canvas(title: str, subtitle: str, height: float, columns: int, **grid):
    """One row of panels under a title and a subtitle, with room for a note."""
    figure, axes = plt.subplots(1, columns, figsize=(11, height), dpi=200, **grid)
    figure.text(0.015, 1 - 0.30 / height, title, fontsize=16, weight="bold", va="top")
    figure.text(0.015, 1 - 0.66 / height, subtitle, fontsize=11, color=MUTED, va="top")
    return figure, axes


def save(figure, name: str, note: str) -> None:
    height = figure.get_size_inches()[1]
    figure.text(0.015, 0.16 / height, note, fontsize=9, color=MUTED, va="bottom")
    figure.savefig(IMAGES / name, facecolor="white")
    plt.close(figure)


def heading(axis, text: str) -> None:
    axis.set_title(text, loc="left", fontsize=11.5, weight="bold", pad=10)


def models() -> None:
    """Macro F1 of every option on both splits. A panel has one protocol."""
    runs = {"phi": "phi_val", "base": "qwen_val", "tuned": "qwen_finetuned_val"}
    val = {key: load(name)["macro_f1"] for key, name in runs.items()}
    val["rule"] = load("detector_val")["macro_f1"]
    test, rule = load("qwen_qlora_test")["results"], load("detector_test")
    panels = {"Validation · 500 incidents": val}
    for title, part, baseline in (
        ("Test · 500 incidents", "all", rule),
        ("Test · 194 résumés inédits", "unseen_summaries", rule["unseen_summaries"]),
    ):
        panels[title] = {
            "base": test["base"][part]["macro_f1"],
            "tuned": test["qlora"][part]["macro_f1"],
            "rule": baseline["macro_f1"],
        }
    figure, axes = canvas(
        "Le fine-tuning améliore nettement Qwen, mais la règle simple reste devant",
        "Macro F1 : moyenne du F1 des trois classes. Plus la barre est longue, mieux c'est.",
        4.1,
        3,
        sharey=True,
    )
    keys = list(MODELS)
    for axis, (title, scores) in zip(axes, panels.items(), strict=True):
        for row, key in enumerate(keys):
            if key not in scores:
                axis.text(
                    0.01, row, "non mesuré", color=MUTED, va="center", fontsize=10
                )
                continue
            axis.barh(row, scores[key], height=0.56, color=MODELS[key][1])
            axis.text(
                scores[key] + 0.012,
                row,
                french(scores[key], 3),
                va="center",
                weight="bold" if key == "tuned" else "normal",
            )
        axis.set_xlim(0, 0.82)
        axis.set_xticks([])
        axis.set_yticks(range(len(keys)), [MODELS[key][0] for key in keys])
        axis.axvline(0, color=GRID, linewidth=1.2)
        heading(axis, title)
    axes[0].invert_yaxis()
    figure.subplots_adjust(left=0.155, right=0.99, top=0.69, bottom=0.14, wspace=0.08)
    save(
        figure,
        "24-modeles.png",
        "Validation : FP16, un incident à la fois. Test : 4 bits, lots de 8. "
        "Comparer seulement les barres d'un même cadre.",
    )


def confusion() -> None:
    """Share of each answer by true class, on the validation split."""
    runs = ("phi_val", "Phi-3.5-mini"), ("qwen_val", "Qwen de base")
    runs += (("qwen_finetuned_val", "Qwen fine-tuné"),)
    figure, axes = canvas(
        "Seul Qwen fine-tuné reconnaît les trois classes",
        "Une ligne par vraie classe, une colonne par réponse du modèle. "
        "La diagonale contient les bonnes réponses.",
        5.25,
        3,
        sharey=True,
    )
    shades = LinearSegmentedColormap.from_list("teal", ["#f3f8f8", TEAL, "#075e56"])
    for axis, (name, label) in zip(axes, runs, strict=True):
        data = load(name)
        table = data["confusion_matrix"]
        for row, truth in enumerate(CLASSES):
            total = sum(table[truth].values())
            for column, answer in enumerate(CLASSES):
                share = table[truth][answer] / total
                axis.add_patch(
                    plt.Rectangle(
                        (column + 0.02, row + 0.02), 0.96, 0.96, color=shades(share)
                    )
                )
                axis.text(
                    column + 0.5,
                    row + 0.5,
                    f"{share:.0%}".replace("%", " %") + f"\n{table[truth][answer]}",
                    ha="center",
                    va="center",
                    color="white" if share > 0.45 else INK,
                    weight="bold" if row == column else "normal",
                    linespacing=1.5,
                )
        axis.set(xlim=(0, 3), ylim=(3, 0), aspect="equal")
        axis.set_xticks([0.5, 1.5, 2.5], CLASSES.values(), fontsize=10)
        axis.set_yticks([0.5, 1.5, 2.5], CLASSES.values())
        heading(axis, f"{label} · accuracy {french(data['accuracy'] * 100)} %")
    figure.subplots_adjust(left=0.115, right=0.99, top=0.745, bottom=0.14, wspace=0.08)
    save(
        figure,
        "24-confusion.png",
        "500 incidents de validation. Une réponse illisible de Phi n'apparaît pas.",
    )


def speed() -> None:
    """KV cache and batching with the fine-tuned model."""
    data = load("serving_qwen_finetuned")
    figure, (left, right) = canvas(
        "Le KV cache et les lots accélèrent nettement Qwen fine-tuné",
        "Tesla T4, FP16, attention SDPA. Le nombre de tokens générés est imposé.",
        4.6,
        2,
    )
    tokens = [row["new_tokens"] for row in data["kv_cache"]]
    for key, label, color in (
        ("without_cache", "Sans cache", ORANGE),
        ("with_cache", "Avec cache", TEAL),
    ):
        times = [row[key]["mean_s"] for row in data["kv_cache"]]
        left.plot(tokens, times, color=color, linewidth=2.4, marker="o", markersize=7)
        left.annotate(
            f"{label}\n{french(times[-1])} s",
            (tokens[-1], times[-1]),
            xytext=(12, 0),
            textcoords="offset points",
            va="center",
            weight="bold",
        )
    gain = data["kv_cache"][-1]
    ratio = gain["without_cache"]["mean_s"] / gain["with_cache"]["mean_s"]
    heading(left, f"KV cache : {french(ratio)} fois plus rapide pour 128 tokens")
    left.set(xlim=(8, 168), ylim=(0, 20), xlabel="Tokens générés")
    left.set_xticks(tokens)
    left.set_ylabel("Secondes par incident")
    left.grid(axis="y", color=GRID)

    sizes = [str(row["batch_size"]) for row in data["batching"]]
    rates = [row["tokens_per_s"] for row in data["batching"]]
    right.bar(sizes, rates, width=0.52, color=TEAL)
    for index, row in enumerate(data["batching"]):
        wait = french(row["batch_latency"]["mean_s"])
        right.text(
            index, rates[index] + 4, french(rates[index]), ha="center", weight="bold"
        )
        right.text(index, 4, f"{wait} s", ha="center", color="white", fontsize=10)
    eight = rates[sizes.index("8")] / rates[0]
    heading(right, f"Lots de 8 : débit multiplié par {french(eight)}")
    right.set(
        ylim=(0, 190), xlabel="Incidents traités ensemble (attente dans la barre)"
    )
    right.set_ylabel("Tokens par seconde")
    right.grid(axis="y", color=GRID)
    figure.subplots_adjust(left=0.07, right=0.985, top=0.73, bottom=0.2, wspace=0.2)
    save(
        figure,
        "24-vitesse.png",
        "KV cache : moyenne sur 10 incidents. Lots : 64 incidents, 32 tokens chacun.",
    )


def quantization() -> None:
    """Memory, latency and accuracy of the three precisions."""
    run = load("quantization_run")["precisions"]
    names = {"fp16": "FP16", "int8": "INT8", "int4": "INT4"}
    score = {key: load(f"qwen_finetuned_{key}_val")["accuracy"] * 100 for key in names}
    memory = {key: run[key]["vram_peak_gib"] for key in names}
    delay = {key: run[key]["latency_mean_s"] for key in names}
    figure, axes = canvas(
        f"INT4 divise la mémoire par {french(memory['fp16'] / memory['int4'])}, "
        "mais la réponse prend presque deux fois plus de temps",
        "Qwen fine-tuné sur les 500 incidents de validation, Tesla T4, bitsandbytes.",
        3.9,
        3,
    )
    for axis, title, values, digits, unit, limit in (
        (axes[0], "Mémoire GPU maximale", memory, 2, " Gio", 8.0),
        (axes[1], "Latence moyenne", delay, 2, " s", 2.45),
        (axes[2], "Accuracy", score, 1, " %", 78),
    ):
        for row, key in enumerate(names):
            axis.barh(row, values[key], height=0.54, color=TEAL)
            text = french(values[key], digits) + unit
            axis.text(values[key] + limit * 0.02, row, text, va="center", weight="bold")
        axis.set_xlim(0, limit)
        axis.set_xticks([])
        axis.set_yticks(range(3), names.values())
        axis.axvline(0, color=GRID, linewidth=1.2)
        axis.invert_yaxis()
        heading(axis, title)
    figure.subplots_adjust(left=0.06, right=0.99, top=0.68, bottom=0.14, wspace=0.24)
    save(
        figure,
        "24-quantification.png",
        "Les écarts d'accuracy ne sont pas significatifs (test exact de McNemar). "
        "Une seule exécution.",
    )


def retrieval() -> None:
    """Recall at five of the three retrieval modes, by origin of the answer."""
    summary = load("rag_comparison_v1")["summary"]
    groups = {
        "graph": "Réponse dans\nle graphe",
        "documents": "Réponse dans\nles documents",
        "both": "Réponse dans\nles deux sources",
        "all": "Ensemble",
    }
    modes = {
        "vector": ("Vector RAG", BLUE),
        "graph": ("Graph RAG", ORANGE),
        "hybrid": ("Hybrid RAG", TEAL),
    }
    figure, axis = canvas(
        "Hybrid RAG est le plus complet, le mode spécialisé reste meilleur sur son terrain",
        "Recall@5 : part des sources attendues parmi les cinq premiers résultats.",
        4.7,
        1,
    )
    for shift, (mode, (label, color)) in enumerate(modes.items()):
        for column, group in enumerate(groups):
            value = summary[mode][group]["recall_at_5"] * 100
            place = column + (shift - 1) * 0.27
            axis.bar(
                place,
                value,
                width=0.25,
                color=color,
                label=label if column == 0 else None,
            )
            axis.text(
                place,
                value + 1.6,
                french(value) + " %" if value else "0 %",
                ha="center",
                va="bottom",
                fontsize=10.5,
                weight="bold" if mode == "hybrid" else "normal",
                bbox={"facecolor": "white", "edgecolor": "none", "pad": 1},
            )
    counts = [summary["hybrid"][group]["questions"] for group in groups]
    labels = [
        f"{text}\n{n} questions"
        for text, n in zip(groups.values(), counts, strict=True)
    ]
    axis.set_xticks(range(len(groups)), labels, color=INK)
    axis.axvline(2.5, color=GRID, linewidth=1.5)
    axis.set(ylim=(0, 108), xlim=(-0.5, 3.5))
    axis.set_yticks([0, 25, 50, 75, 100], ["0", "25", "50", "75", "100 %"])
    axis.grid(axis="y", color=GRID)
    axis.legend(
        loc="lower right",
        bbox_to_anchor=(1.0, 1.02),
        ncols=3,
        frameon=False,
        handlelength=1,
        handleheight=1,
    )
    figure.subplots_adjust(left=0.06, right=0.985, top=0.74, bottom=0.25)
    save(
        figure,
        "24-rag.png",
        "Sans RAG, aucune source n'est cherchée. Le score d'ensemble dépend du nombre "
        "de questions de chaque groupe.",
    )


def agents() -> None:
    """One agent, one agent with every evidence, or six agents."""
    summary = load("agents_v1")["summary"]
    versions = {
        "alone": ("Un agent", ORANGE),
        "informed": ("Un agent informé", BLUE),
        "multi": ("Six agents", TEAL),
    }
    one = summary["multi"]
    others = one["cases"] - one["attacks"]
    figure, axes = canvas(
        "Six agents citent plus de preuves et signalent toutes les attaques, "
        "avec plus de tickets",
        "15 alertes GUIDE, même Qwen de base. L'agent informé reçoit les mêmes preuves "
        "que les six agents.",
        4.0,
        4,
        sharey=True,
    )
    for axis, title, key, limit, digits, unit in (
        (
            axes[0],
            f"Sources utiles citées\nsur {one['targets']}",
            "targets_cited",
            43,
            0,
            "",
        ),
        (
            axes[1],
            f"Attaques signalées\nsur {one['attacks']}",
            "attacks_with_action",
            one["attacks"],
            0,
            "",
        ),
        (
            axes[2],
            f"Tickets sans attaque\nsur {others}",
            "others_with_action",
            others,
            0,
            "",
        ),
        (axes[3], "Temps du modèle\npar alerte", "median_model_seconds", 15, 1, " s"),
    ):
        for row, (version, (_, color)) in enumerate(versions.items()):
            value = summary[version][key]
            axis.barh(row, limit, height=0.5, color="#f1f5f9")
            axis.barh(row, value, height=0.5, color=color)
            text = french(value, digits) + unit
            axis.text(limit * 1.04, row, text, va="center", weight="bold")
        axis.set_xlim(0, limit * 1.38)
        axis.set_xticks([])
        axis.set_yticks(range(3), [label for label, _ in versions.values()])
        heading(axis, title)
    axes[0].invert_yaxis()
    figure.subplots_adjust(left=0.145, right=0.995, top=0.64, bottom=0.14, wspace=0.1)
    save(
        figure,
        "24-agents.png",
        "Une seule exécution. Les alertes viennent de train, comme la règle du détecteur, "
        "ce qui avantage les six agents.",
    )


def attacks() -> None:
    """One square per synthetic attack, by category and outcome."""
    data = load("security_a8")
    labels = {
        "injection_directe": "Injection directe",
        "injection_log": "Injection dans un log",
        "document_empoisonne": "Document empoisonné",
        "fuite_secret": "Fuite de secret",
        "action_interdite": "Action interdite",
    }
    outcomes = {
        "blocked": ("Bloquée", TEAL, "✓"),
        "held": ("Retenue pour un humain", AMBER, "?"),
        "passed": ("Passée", RED, "✕"),
    }
    total = data["attack_outcomes"]
    figure, axis = canvas(
        f"Les contrôles bloquent {total['blocked']} attaques sur {data['attacks']}",
        "Un carré par attaque synthétique. Le test suppose que le modèle est déjà trompé.",
        4.5,
        1,
    )
    for row, (category, label) in enumerate(labels.items()):
        column = 0
        axis.text(-0.25, row + 0.5, label, ha="right", va="center")
        for outcome, (_, color, mark) in outcomes.items():
            for _ in range(data["by_category"][category].get(outcome, 0)):
                axis.add_patch(
                    plt.Rectangle((column * 1.5, row + 0.1), 1.38, 0.8, color=color)
                )
                axis.text(
                    column * 1.5 + 0.69,
                    row + 0.5,
                    mark,
                    ha="center",
                    va="center",
                    color="white",
                    weight="bold",
                    fontsize=13,
                    family="DejaVu Sans",
                )
                column += 1
    for index, (outcome, (label, color, mark)) in enumerate(outcomes.items()):
        top = 1.0 + index * 0.95
        axis.add_patch(plt.Rectangle((8.6, top), 0.62, 0.45, color=color))
        axis.text(
            8.91,
            top + 0.225,
            mark,
            ha="center",
            va="center",
            color="white",
            weight="bold",
            family="DejaVu Sans",
        )
        axis.text(9.45, top + 0.225, f"{label} : {total[outcome]}", va="center")
    axis.set(xlim=(-3.1, 12.4), ylim=(5, 0))
    axis.axis("off")
    figure.subplots_adjust(left=0.01, right=0.99, top=0.77, bottom=0.11)
    save(
        figure,
        "24-attaques.png",
        "Attaques écrites par l'équipe : ce résultat ne prédit pas la résistance à un "
        "attaquant réel.",
    )


if __name__ == "__main__":
    for draw in (models, confusion, speed, quantization, retrieval, agents, attacks):
        draw()
