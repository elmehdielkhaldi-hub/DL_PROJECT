"""Create the local CyberSOC dashboard once, then verify its saved queries."""

import json
from datetime import UTC, datetime, timedelta
from urllib.parse import quote

from scripts.langfuse_local import CONFIG, _request, verify

DASHBOARDS = "unstable/dashboards"
WIDGETS = "unstable/dashboard-widgets"
TITLE = "CyberSOC Y7 · Performances des agents"


def eq(column, value):
    return dict(type="string", column=column, operator="=", value=value)


def tiles():
    mode = dict(
        type="stringObject", column="metadata", key="mode", operator="=", value="qwen"
    )
    root = [mode, eq("name", "CyberSOC Investigation")]
    # generation() excludes simulations at export. Requiring mode here would
    # remove the real generations recorded before child spans carried mode.
    model = [eq("name", "Qwen2.5-3B-Instruct"), eq("type", "GENERATION")]
    steps = [
        mode,
        dict(
            type="stringOptions",
            column="name",
            operator="any of",
            value=["Knowledge Graph", "Threat Intelligence", "Timeline"],
        ),
    ]

    def widget(
        name, desc, filters, measure="count", agg="count", chart="NUMBER", group=None
    ):
        return dict(
            name=name,
            description=desc,
            view="observations",
            filters=filters,
            metrics=[dict(measure=measure, agg=agg)],
            chartType=chart,
            dimensions=[dict(field=group)] if group else [],
        )

    return [
        widget("Investigations Qwen", "Parcours réels, terminés ou interrompus.", root),
        widget(
            "Durée moyenne du parcours",
            "De la lecture GUIDE à la fin du workflow, hors export.",
            root,
            "latency",
            "avg",
        ),
        widget("Générations mesurées", "Appels Qwen instrumentés depuis Y7.3.", model),
        widget(
            "Tokens consommés",
            "Entrée et sortie des générations instrumentées.",
            model,
            "totalTokens",
            "sum",
        ),
        widget(
            "Recherche et chronologie · durée moyenne",
            "Étapes marquées qwen depuis Y7.5. Les anciennes observations sans mode sont exclues.",
            steps,
            "latency",
            "avg",
            "HORIZONTAL_BAR",
            "name",
        ),
        widget(
            "Investigation et modèle · durée moyenne",
            "Le modèle est inclus dans Investigation. Ne pas additionner ces durées. Mesures depuis Y7.5.",
            [
                mode,
                dict(
                    type="stringOptions",
                    column="name",
                    operator="any of",
                    value=["Investigation", "Qwen2.5-3B-Instruct"],
                ),
            ],
            "latency",
            "avg",
            "HORIZONTAL_BAR",
            "name",
        ),
        widget(
            "Durée moyenne des investigations Qwen",
            "Moyenne par intervalle pour les parcours réels.",
            root,
            "latency",
            "avg",
            "BAR_TIME_SERIES",
        ),
        widget(
            "État des parcours Qwen",
            "DEFAULT indique une exécution sans erreur technique signalée. La justesse de la réponse reste à évaluer.",
            root,
            chart="PIE",
            group="level",
        ),
        widget(
            "Tokens en entrée",
            "Somme des tokens de contexte par intervalle.",
            model,
            "inputTokens",
            "sum",
            "BAR_TIME_SERIES",
        ),
        widget(
            "Tokens en sortie",
            "Somme des tokens générés par intervalle.",
            model,
            "outputTokens",
            "sum",
            "BAR_TIME_SERIES",
        ),
    ]


def layout(ids):
    return [
        dict(
            id=f"cybersoc-{i}",
            type="widget",
            widgetId=key,
            x=i * 3 if i < 4 else i % 2 * 6,
            y=0 if i < 4 else 4 + (i - 4) // 2 * 6,
            width=3 if i < 4 else 6,
            height=4 if i < 4 else 6,
        )
        for i, key in enumerate(ids)
    ]


def listing(config, path):
    page = 1
    while True:
        result = _request(config, f"{path}?limit=100&page={page}")
        yield from result["data"]
        if page >= result["meta"]["totalPages"]:
            return
        page += 1


def provision(config):
    if not verify(config):
        raise ValueError("Unexpected Langfuse project")
    existing = next(
        (d for d in listing(config, DASHBOARDS) if d["name"] == TITLE), None
    )
    if existing:
        return _request(config, DASHBOARDS + "/" + existing["id"])
    known = {w["name"]: w for w in listing(config, WIDGETS)}
    ids = []
    for spec in tiles():
        widget = known.get(spec["name"])
        if widget:
            saved = _request(config, WIDGETS + "/" + widget["id"])
            if any(saved.get(k) != v for k, v in spec.items()):
                raise ValueError("Review existing widget: " + spec["name"])
        else:
            widget = _request(config, WIDGETS, spec)
        ids.append(widget["id"])
    return _request(
        config,
        DASHBOARDS,
        dict(
            name=TITLE,
            description="Qwen de base · Hors simulations. Les mesures par agent commencent en Y7.5 et les tokens en Y7.3.",
            definition=dict(widgets=layout(ids)),
        ),
    )


def main():
    config = dict(
        line.split("=", 1)
        for line in CONFIG.read_text(encoding="utf8").splitlines()
        if line
    )
    dashboard = provision(config)
    print(TITLE, dashboard["id"])
    now = datetime.now(UTC)
    for tile in dashboard["definition"]["widgets"]:
        w = _request(config, WIDGETS + "/" + tile["widgetId"])
        query = {k: w[k] for k in ("view", "dimensions", "filters")}
        query.update(
            metrics=[
                dict(measure=m["measure"], aggregation=m["agg"]) for m in w["metrics"]
            ],
            fromTimestamp=(now - timedelta(days=7)).isoformat(),
            toTimestamp=now.isoformat(),
        )
        if w["chartType"].endswith("TIME_SERIES"):
            query["timeDimension"] = {"granularity": "day"}
        result = _request(config, "v2/metrics?query=" + quote(json.dumps(query)))
        print(w["name"], result["data"])


if __name__ == "__main__":
    main()
