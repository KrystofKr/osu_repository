"""Výběr již nalezených příkladů a grafy se známou populací a jmenovateli."""

from copy import deepcopy
from pathlib import Path
from textwrap import fill

import pandas as pd

from .explore import delivery_summary, rating_summary
from .io import read_json, sha256_file
from .miners.common import condition_mask


FIGURE_NAMES = ("overview", "delay_rating", "price_freight", "states", "cf_histogram", "er_diagram")
FIGURE_PATHS = [f"figures/{name}.png" for name in FIGURE_NAMES]
PRESENTATION_INPUTS = (
    "outputs/ft.json", "outputs/cf.json", "outputs/categories.json", "outputs/quality.json",
    "outputs/frozen.json", "data/processed/orders_categorized.csv", "data/olist.sqlite",
)


def condition_text(condition: dict) -> str:
    return " & ".join(f"{name}={value}" for name, value in sorted(condition.items()))


def select_ft_examples(rules: list[dict], discovery: pd.DataFrame) -> list[dict]:
    if not discovery["cohort"].eq("discovery").all():
        raise ValueError("Výběr FT příkladů smí používat pouze discovery.")
    ordered = sorted(rules, key=lambda rule: (
        len(rule["condition"]), -rule["base"], -rule["lift"],
        tuple(sorted(rule["condition"].items())), rule["rule_id"],
    ))
    selected, masks = [], []
    for rule in ordered:
        mask = condition_mask(discovery, rule["condition"])
        if not mask.any():
            raise ValueError("Nalezená FT podmínka nemá žádnou průzkumnou objednávku.")
        # Shoda se týká celých skupin antecedentu, nikoli jen nízkých skóre.
        if any(int((mask & previous).sum()) / int((mask | previous).sum()) > 0.95 for previous in masks):
            continue
        selected.append(deepcopy(rule))
        masks.append(mask)
        if len(selected) == 3:
            break
    return selected


def select_cf_examples(rules: list[dict]) -> list[dict]:
    eligible = [rule for rule in rules if rule["selected"]]
    ordered = sorted(eligible, key=lambda rule: (
        len(rule["condition"]), -rule["segment_n"], tuple(sorted(rule["condition"].items())), rule["rule_id"],
    ))
    return deepcopy(ordered[:3])


def _records(frame: pd.DataFrame) -> list[dict]:
    return frame.astype(object).where(frame.notna(), None).to_dict(orient="records")


def _distribution(frame: pd.DataFrame, column: str, levels: list[str]) -> list[dict]:
    counts = frame[column].value_counts().reindex(levels, fill_value=0)
    total = int(counts.sum())
    return [{"category": level, "n": int(counts[level]), "share": int(counts[level]) / total if total else None}
            for level in levels]


def build_presentation(orders: pd.DataFrame, categories: dict, quality: dict, ft: dict, cf: dict) -> dict:
    run_id = ft["run_id"]
    if (any(value["run_id"] != run_id for value in (categories, quality, cf))
            or ft["frozen_sha256"] != cf["frozen_sha256"]
            or any(value["cohort"] != "discovery" for value in (ft, cf))):
        raise ValueError("Podklady prezentace nepatří ke stejnému společnému běhu.")
    discovery = orders.loc[orders["cohort"].eq("discovery")]
    delivery = discovery.loc[discovery["delivery_eligible"].eq(True)]
    reviews = discovery.loc[discovery["review_eligible"].eq(True)]
    levels = categories["categories"]
    return {
        "run_id": run_id, "frozen_sha256": ft["frozen_sha256"], "cutoff": categories["cutoff"],
        "price_cuts": list(categories["price_cuts"]),
        "selection": {"cohort": "discovery", "limit_per_task": 3, "ft_jaccard_max": 0.95,
                      "ft_order": ["length_asc", "base_desc", "lift_desc", "condition_asc", "rule_id_asc"],
                      "cf_order": ["length_asc", "segment_n_desc", "condition_asc", "rule_id_asc"],
                      "control_used_for_selection": False},
        "ft": select_ft_examples(ft["rules"], reviews), "cf": select_cf_examples(cf["rules"]),
        "totals": {"ft_rules": ft["rule_count"], "cf_rules": cf["rule_count"],
                   "cf_selected": cf["selected_count"], "review_discovery_n": len(reviews),
                   "delivery_discovery_n": len(delivery), "ft_control": deepcopy(ft["control"]),
                   "cf_control": deepcopy(cf["control"])},
        "target_order": list(cf["target_order"]),
        "tables": {
            "scores": _distribution(reviews, "review_score", levels["review_score"]),
            "delivery": _distribution(delivery, "delivery_band", levels["delivery_band"]),
            "delay_rating": _records(rating_summary(reviews, "delay_band", levels["delay_band"])),
            "price": _records(rating_summary(reviews, "goods_value_band", levels["goods_value_band"])),
            "freight": _records(rating_summary(reviews, "freight_ratio_band", levels["freight_ratio_band"])),
            "states": _records(delivery_summary(delivery, "customer_state", levels["customer_state"])),
        },
        "source_tables": {name: {"rows": stats["rows"], "primary_key": stats["primary_key"]}
                          for name, stats in quality["sources"].items()},
        "relations": deepcopy(quality["relations"]),
    }


def read_presentation(root: Path) -> dict | None:
    path = root / "outputs/presentation.json"
    if not path.is_file():
        return None
    value = read_json(path)
    metadata_path = root / "outputs/metadata.json"
    if metadata_path.exists():
        metadata = read_json(metadata_path)
        if (metadata.get("status") != "complete" or metadata.get("run_id") != value["run_id"]
                or metadata.get("artifact_sha256", {}).get("outputs/presentation.json") != sha256_file(path)):
            raise ValueError("Prezentace nemá platná aktivní metadata; spusťte olist-guha run.")
    if (set(value["input_sha256"]) != set(PRESENTATION_INPUTS)
            or any(not (root / name).is_file() or sha256_file(root / name) != expected
                   for name, expected in value["input_sha256"].items())
            or value["input_sha256"]["outputs/frozen.json"] != value["frozen_sha256"]):
        raise ValueError("Podklady prezentace se změnily; spusťte olist-guha run.")
    if (set(value["figures"]) != set(FIGURE_NAMES)
            or any(item["path"] != f"figures/{name}.png" or not (root / item["path"]).is_file()
                   or sha256_file(root / item["path"]) != item["sha256"] for name, item in value["figures"].items())):
        raise ValueError("Grafy prezentace se změnily; spusťte olist-guha run.")
    return value


def presentation_identity(presentation: dict) -> dict:
    return {"run_id": presentation["run_id"], "frozen_sha256": presentation["frozen_sha256"],
            "cohort": "discovery", "ft_rule_ids": [rule["rule_id"] for rule in presentation["ft"]],
            "cf_rule_ids": [rule["rule_id"] for rule in presentation["cf"]]}


def _figure(width=10, height=4):
    # Objektové API funguje i bez GUI a nemění backend ručně otevřeného notebooku.
    from matplotlib.figure import Figure
    return Figure(figsize=(width, height), layout="constrained")


def draw_overview(presentation: dict):
    fig = _figure(11, 4)
    for ax, name, title, population in zip(fig.subplots(1, 2), ("scores", "delivery"),
                                         ("Skóre recenzí", "Doba doručení (kalendářní dny)"), ("P_review", "P_delivery")):
        rows = presentation["tables"][name]
        ax.bar([row["category"] for row in rows], [row["n"] for row in rows], color="#286b91")
        ax.set(title=f"{title}\n{population}.discovery; n={sum(row['n'] for row in rows):,}", ylabel="Počet objednávek")
        ax.bar_label(ax.containers[0], padding=3, fontsize=8)
        ax.margins(y=0.15)
    return fig


def _rating_axes(ax, rows: list[dict], column: str, title: str, labels: dict | None = None):
    known = [row for row in rows if row["rated_n"]]
    ax.set(title=title + "\nP_review.discovery", ylabel="Hodnocení 1–2 (%)", ylim=(0, 105))
    if not known:
        ax.text(.5, .5, "Žádná platná hodnocení; podíl není dostupný.", ha="center", transform=ax.transAxes)
        ax.set_xticks([])
        return
    ax.bar(range(len(known)), [100 * row["low_share"] for row in known], color="#286b91")
    labels = labels or {}
    ax.set_xticks(range(len(known)), [f"{labels.get(row[column], row[column])}\nn={row['rated_n']}" for row in known], fontsize=8)
    ax.bar_label(ax.containers[0], labels=[f"{100 * row['low_share']:.1f}%" for row in known], padding=3, fontsize=8)


def draw_delay_rating(presentation: dict):
    fig = _figure()
    labels = {"before": "před slibem", "on_time": "v den slibu", "late_1_3": "+1–3 dny",
              "late_4_7": "+4–7 dnů", "late_8_plus": "+8 a více dnů", "Missing": "neznámé"}
    _rating_axes(fig.subplots(), presentation["tables"]["delay_rating"], "delay_band", "Nízká hodnocení podle zpoždění", labels)
    return fig


def draw_price_freight(presentation: dict):
    fig = _figure(12, 4)
    cuts = presentation["price_cuts"]
    price_labels = {"Missing": "neznámé"}
    for index in range(len(cuts) + 1):
        if not cuts:
            label = "známá cena (BRL)"
        elif index == 0:
            label = f"≤ {cuts[0]:g} BRL"
        elif index == len(cuts):
            label = f"> {cuts[-1]:g} BRL"
        else:
            label = f"({cuts[index-1]:g}; {cuts[index]:g}] BRL"
        price_labels[f"price_{index+1}"] = label.replace(".", ",")
    for ax, name, column, title in zip(fig.subplots(1, 2), ("price", "freight"),
                                     ("goods_value_band", "freight_ratio_band"),
                                     ("Cenové pásmo zboží", "Dopravné / cena zboží")):
        _rating_axes(ax, presentation["tables"][name], column, title, price_labels if name == "price" else {"Missing": "neznámé"})
    return fig


def draw_states(presentation: dict):
    known = sorted((row for row in presentation["tables"]["states"] if row["delivery_known_n"]),
                   key=lambda row: (row["median_delivery_days"], row["customer_state"]))
    fig = _figure(10, max(3, len(known) * .27 + 1))
    ax = fig.subplots()
    if known:
        ax.barh([f"{row['customer_state']} (n={row['delivery_known_n']})" for row in known],
                [row["median_delivery_days"] for row in known], color="#286b91")
        ax.invert_yaxis()
    else:
        ax.text(.5, .5, "Žádné známé doby doručení.", ha="center", transform=ax.transAxes)
    ax.set(title="Doručení podle státu zákazníka — P_delivery.discovery", xlabel="Medián (kalendářní dny)")
    return fig


def draw_cf_histogram(presentation: dict):
    rules = presentation["cf"]
    fig = _figure(10, max(3, 3.7 * len(rules)))
    if not rules:
        ax = fig.subplots()
        ax.axis("off")
        ax.text(.5, .5, "Žádná skupina nesplnila kritéria průzkumného výběru.\n"
                "P_delivery.discovery; úplné výsledky zůstávají v cf.json.", ha="center", va="center")
        return fig
    axes = fig.subplots(len(rules), 1, squeeze=False).ravel()
    bands = presentation["target_order"]
    for ax, rule in zip(axes, rules):
        ax.bar([i - .2 for i in range(len(bands))], [100 * rule["shares"][band] for band in bands],
               width=.4, label=f"Skupina (n={rule['segment_n']})", color="#286b91")
        ax.bar([i + .2 for i in range(len(bands))], [100 * rule["reference_shares"][band] for band in bands],
               width=.4, label=f"Celá populace (n={rule['population_n']})", color="#a9b6bf")
        ax.set_xticks(range(len(bands)), bands)
        ax.set(title=fill(condition_text(rule["condition"]), 85) + "\nP_delivery.discovery",
               xlabel="Doba doručení (kalendářní dny)", ylabel="Podíl objednávek (%)", ylim=(0, 105))
        ax.legend(fontsize=8)
    return fig


def draw_er_diagram(presentation: dict):
    from matplotlib.patches import FancyBboxPatch
    fig = _figure(13, 9)
    ax = fig.subplots()
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.axis("off")
    positions = {"customers": (.02, .77), "orders": (.37, .77), "order_payments": (.72, .77),
                 "order_reviews": (.72, .43), "order_items": (.37, .43),
                 "products": (.02, .09), "sellers": (.72, .09)}
    foreign_keys = {name: [] for name in positions}
    for relation in presentation["relations"]:
        foreign_keys[relation["child"]].append(relation["fk"])
    for name, (x, y) in positions.items():
        stats = presentation["source_tables"][name]
        ax.add_patch(FancyBboxPatch((x, y), .26, .16, boxstyle="round,pad=0.008",
                                   facecolor="#edf3f6", edgecolor="#286b91"))
        ax.text(x + .13, y + .134, name, ha="center", weight="bold", fontsize=10)
        text = f"n={stats['rows']:,}\nPK: {', '.join(stats['primary_key'])}"
        if foreign_keys[name]:
            text += "\nFK: " + ", ".join(foreign_keys[name])
        if name == "order_reviews":
            text += "\nreview_id není unikátní"
        ax.text(x + .01, y + .105, text, va="top", fontsize=8)
    for relation in presentation["relations"]:
        parent, child = relation["parent"], relation["child"]
        x1, y1 = positions[parent]; x2, y2 = positions[child]
        if y1 == y2:
            start, end = (x1 + .27, y1 + .08), (x2 - .01, y2 + .08)
        elif x1 == x2:
            start, end = (x1 + .13, y1 - .01), (x2 + .13, y2 + .17)
        elif y1 > y2:
            start, end = (x1 + .27, y1 + .02), (x2 - .01, y2 + .15)
        else:
            start, end = (x1 + .13, y1 + .17), (x2 + (.03 if x1 < x2 else .23), y2 - .01)
        ax.annotate("", xy=end, xytext=start, arrowprops={"arrowstyle": "->", "color": "#415b6c"})
        midpoint = tuple((a + b) / 2 for a, b in zip(start, end))
        ax.text(*midpoint, f"max. {relation['max_children']}", ha="center", va="center", fontsize=8,
                bbox={"facecolor": "white", "edgecolor": "none", "pad": 2})
    ax.set_title("Olist — zdrojové tabulky, celý export\nŠipka vede od rodiče k potomkovi; klíče a vazby ověřuje import.", fontsize=12)
    fig.text(.5, .015, "Maxima jsou pozorování exportu, nikoli obchodní omezení vazeb 1:N.\n"
             "customers → orders je přes customer_id v exportu 1:1; opakovaného zákazníka určuje customer_unique_id.",
             ha="center", fontsize=8)
    return fig


def save_figures(root: Path, presentation: dict) -> dict:
    builders = (draw_overview, draw_delay_rating, draw_price_freight, draw_states, draw_cf_histogram, draw_er_diagram)
    populations = ("P_review / P_delivery", "P_review", "P_review", "P_delivery", "P_delivery", "raw")
    manifest = {}
    for name, builder, population in zip(FIGURE_NAMES, builders, populations):
        path = root / f"figures/{name}.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        cohort = "all" if name == "er_diagram" else "discovery"
        fig = builder(presentation)
        fig.savefig(path, dpi=150, metadata={"run_id": presentation["run_id"], "population": population, "cohort": cohort})
        fig.clear()
        manifest[name] = {"path": f"figures/{name}.png", "sha256": sha256_file(path),
                          "population": population, "cohort": cohort}
    return manifest
