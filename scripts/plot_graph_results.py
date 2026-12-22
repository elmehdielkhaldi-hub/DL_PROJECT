"""Generate two standalone SVG figures from the Y4 report, without dependencies."""

import json
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
NAMES = {
    "user": "Comptes",
    "ip": "Adresses IP",
    "host": "Machines",
    "tactic": "Tactiques",
    "mitigation": "Mesures",
}
INK, GREEN, BLUE = "#142d46", "#087766", "#325bb5"


def text(x, y, label, size=18, color=INK, weight=400):
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}">{escape(label)}</text>'


def box(x, y, w, h, color):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="5" fill="{color}"/>'


def write(name, title, subtitle, body, height):
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="960" height="{height}" viewBox="0 0 960 {height}" font-family="Arial, sans-serif">
<title>{escape(title)}</title>
<rect width="100%" height="100%" fill="#f8fafc"/>
{text(36, 49, title, 28, INK, 700)}
{text(36, 82, subtitle, 17)}
{"".join(body)}
</svg>"""
    (ROOT / "docs/images" / name).write_text(svg, encoding="utf-8")


def main():
    data = json.loads(
        (ROOT / "experiments/results/graph_y4.json").read_text(encoding="utf-8")
    )
    bars = [
        text(235, 135, "Recall@5", 20, GREEN, 700),
        text(605, 135, "MRR", 20, BLUE, 700),
    ]
    for i, (key, name) in enumerate(NAMES.items()):
        stats = data["by_category"][key]
        y = 165 + i * 59
        bars.append(text(36, y + 17, name, 19, INK, 600))
        for x, metric, color in [(235, "recall_at_5", GREEN), (605, "mrr", BLUE)]:
            value = stats[metric]
            label = (
                f"{100 * value:.2f} %" if metric == "recall_at_5" else f"{value:.2f}"
            )
            bars.extend(
                [
                    box(x, y, 215, 20, "#dce4ed"),
                    box(x, y, 215 * value, 20, color),
                    text(x + 226, y + 17, label.replace(".", ","), 18, color, 700),
                ]
            )
    write(
        "y4-scores.svg",
        "Recherche de preuves par catégorie",
        "GUIDE v1   /   3 questions par catégorie   /   Barres de 0 à 1",
        bars,
        460,
    )

    grid = [
        text(36, 128, "Question", 17, INK, 700),
        text(640, 128, "Retrouvées", 17, INK, 700),
        text(805, 128, "Recall@5", 17, INK, 700),
    ]
    for j in range(5):
        grid.append(text(225 + 79 * j, 128, f"Rang {j + 1}", 15))
    for i, row in enumerate(data["cases"]):
        y = 145 + 32 * i + 10 * (i // 3)
        expected = set(row["expected_source_ids"])
        top = row["top_5"]
        grid.append(text(36, y + 18, row["case_id"], 16))
        for j in range(5):
            if j < len(top):
                hit = top[j] in expected
                grid.append(box(220 + 79 * j, y, 65, 24, GREEN if hit else "#dce4ed"))
                if hit:
                    grid.append(text(244 + 79 * j, y + 18, "✓", 17, "white", 700))
        grid.append(
            text(
                660, y + 18, f"{len(expected.intersection(top))} / {len(expected)}", 16
            )
        )
        grid.append(text(805, y + 18, f"{row['recall_at_5']:.0%}", 16, INK, 700))
    write(
        "y4-ranks.svg",
        "Où apparaissent les sources attendues ?",
        "Case cochée = source attendue     •     Gris = autre source     •     Blanc = aucun résultat à ce rang",
        grid,
        695,
    )


if __name__ == "__main__":
    main()
