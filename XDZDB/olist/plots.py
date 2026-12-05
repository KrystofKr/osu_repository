"""Připraví průzkumné tabulky, příklady nálezů a grafy pro notebook a zprávu.

Čte objednávky a kategorie z categories.py, audit z prepare.py a nálezy
z mining.py. Notebook ukazuje průzkum a předá společné podklady do report.py,
který volá save_figures pro uložení obrázků.
"""

from copy import deepcopy
from pathlib import Path
from textwrap import fill

import pandas as pd

from .categories import REVIEW_TIMING_LEVELS
from .mining import condition_mask


FIGURE_NAMES = ("overview", "delay_rating", "price_freight", "states", "cf_histogram", "er_diagram")


def valid_review_scores(orders: pd.DataFrame) -> pd.Series:
    scores = pd.to_numeric(orders["review_score"], errors="coerce")
    return scores.where(scores.between(1, 5) & scores.mod(1).eq(0))


def _selection_counts(orders: pd.DataFrame) -> dict:
    """Spočítá četnosti a podíly před filtrem, po něm a mezi vyřazenými."""
    retained = orders["review_after_delivery_eligible"].fillna(False).astype(bool)
    low = valid_review_scores(orders).le(2).fillna(False)
    before_n = len(orders)
    retained_n = int(retained.sum())
    excluded_n = before_n - retained_n
    low_before = int(low.sum())
    low_retained = int((low & retained).sum())
    low_excluded = low_before - low_retained
    return {
        "before_filter_n": before_n, "retained_n": retained_n, "excluded_n": excluded_n,
        "retained_fraction": retained_n / before_n if before_n else None,
        "low_n_before": low_before, "low_n_retained": low_retained, "low_n_excluded": low_excluded,
        "low_share_before": low_before / before_n if before_n else None,
        "low_share_retained": low_retained / retained_n if retained_n else None,
        "low_share_excluded": low_excluded / excluded_n if excluded_n else None,
    }


def review_filter_diagnostics(orders: pd.DataFrame, delay_levels: list[str]) -> dict:
    """Porovná hlavní P_review s doplňkovým výběrem hodnocení po doručení."""
    delivered = orders.loc[orders["delivery_eligible"].fillna(False)].copy()
    scored = delivered.loc[valid_review_scores(delivered).notna()].copy()
    main = scored.loc[scored["review_eligible"].fillna(False)].copy()
    main["delay_band"] = main["delay_band"].fillna("Missing")
    main["review_timing"] = main["review_timing"].fillna("Missing")
    if set(main["delay_band"]) - set(delay_levels):
        raise ValueError("Diagnostika narazila na nedeklarované pásmo zpoždění.")
    return {"selection": {
        "base": "P_review: delivered orders with a valid selected score and promise, independent of answer timing",
        "comparison_population": "P_review_after_delivery",
        "excluded_meaning": "Outside the supplementary comparison. These orders remain in the main analysis",
        "purpose": "Descriptive comparison of review timing. Mining uses the complete main population",
        **_selection_counts(main),
        "delivery_n": len(delivered), "scored_delivery_n": len(scored),
        "without_valid_score_n": len(delivered) - len(scored),
        "without_valid_promise_n": len(scored) - len(main),
        "timing_counts": {level: int(main["review_timing"].eq(level).sum()) for level in REVIEW_TIMING_LEVELS},
        "rows": [
            {"delay_band": level, **_selection_counts(main.loc[main["delay_band"].eq(level)])}
            for level in delay_levels
        ],
    }}


def select_orders(orders: pd.DataFrame, selected_state: str | None = None) -> pd.DataFrame:
    """Vybere stát zákazníka pro interaktivní průzkum v notebooku."""
    if selected_state is None:
        return orders.copy()
    return orders.loc[orders["customer_state"].eq(selected_state.strip().upper()).fillna(False)].copy()


def rating_summary(orders: pd.DataFrame, column: str, levels: list[str]) -> pd.DataFrame:
    """Spočítá nízká skóre v každé kategorii ze všech platných skóre skupiny."""
    groups = orders[column].fillna("Missing")
    scores = valid_review_scores(orders)
    rows = []
    for level in levels:
        selected = groups.eq(level)
        rated = scores.loc[selected].dropna()
        low_n = int(rated.le(2).sum())
        rows.append({
            column: level, "orders_n": int(selected.sum()), "rated_n": len(rated),
            "low_n": low_n, "low_share": low_n / len(rated) if len(rated) else None,
        })
    return pd.DataFrame(rows, columns=[column, "orders_n", "rated_n", "low_n", "low_share"])


def delivery_summary(orders: pd.DataFrame, column: str, levels: list[str]) -> pd.DataFrame:
    """Vrátí medián známé doby doručení a počet případů, z nichž vychází."""
    groups = orders[column].fillna("Missing")
    days = pd.to_numeric(orders["delivery_days"], errors="coerce")
    rows = []
    for level in levels:
        selected = groups.eq(level)
        known = days.loc[selected].dropna()
        rows.append({
            column: level, "orders_n": int(selected.sum()), "delivery_known_n": len(known),
            "median_delivery_days": float(known.median()) if len(known) else None,
        })
    return pd.DataFrame(rows, columns=[column, "orders_n", "delivery_known_n", "median_delivery_days"])


def condition_text(condition: dict) -> str:
    return " & ".join(f"{name}={value}" for name, value in sorted(condition.items()))


def select_ft_examples(rules: list[dict], reviews: pd.DataFrame) -> list[dict]:
    """Vybere nejvýše tři krátké podmínky s velkým Base a omezeným překryvem."""
    ordered = sorted(rules, key=lambda rule: (
        len(rule["condition"]), -rule["base"], -rule["lift"],
        tuple(sorted(rule["condition"].items())), rule["rule_id"],
    ))
    selected, masks = [], []
    for rule in ordered:
        mask = condition_mask(reviews, rule["condition"])
        if not mask.any():
            raise ValueError("Nalezená FT podmínka nemá žádnou průzkumnou objednávku.")
        # Jaccardova shoda je průnik dělený sjednocením celých skupin antecedentů.
        if any(int((mask & previous).sum()) / int((mask | previous).sum()) > 0.95 for previous in masks):
            continue
        selected.append(deepcopy(rule))
        masks.append(mask)
        if len(selected) == 3:
            break
    return selected


def select_cf_examples(rules: list[dict]) -> list[dict]:
    """Vybere k zobrazení krátké a početné skupiny splňující dodatečný filtr."""
    eligible = [rule for rule in rules if rule["selected"]]
    ordered = sorted(eligible, key=lambda rule: (
        len(rule["condition"]), -rule["segment_n"], tuple(sorted(rule["condition"].items())), rule["rule_id"],
    ))
    return deepcopy(ordered[:3])


def _records(frame: pd.DataFrame) -> list[dict]:
    """Připraví řádky tabulky pro JSON, včetně null pro nedostupné hodnoty."""
    return frame.astype(object).where(frame.notna(), None).to_dict(orient="records")


def _distribution(frame: pd.DataFrame, column: str, levels: list[str]) -> list[dict]:
    """Zachová deklarované pořadí kategorií a uvede i nulové četnosti."""
    counts = frame[column].value_counts().reindex(levels, fill_value=0)
    total = int(counts.sum())
    return [{"category": level, "n": int(counts[level]), "share": int(counts[level]) / total if total else None}
            for level in levels]


def build_presentation(orders: pd.DataFrame, categories: dict, quality: dict, ft: dict, cf: dict) -> dict:
    """Odvodí z původních výsledků společné podklady pro obrázky a zprávu."""
    delivery = orders.loc[orders["delivery_eligible"].eq(True)]
    reviews = orders.loc[orders["review_eligible"].eq(True)]
    levels = categories["categories"]
    return {
        "price_cuts": list(categories["price_cuts"]),
        "selection": {"limit_per_task": 3, "ft_jaccard_max": 0.95,
                      "ft_order": ["length_asc", "base_desc", "lift_desc", "condition_asc", "rule_id_asc"],
                      "cf_order": ["length_asc", "segment_n_desc", "condition_asc", "rule_id_asc"]},
        "ft": select_ft_examples(ft["rules"], reviews), "cf": select_cf_examples(cf["rules"]),
        "totals": {"ft_rules": ft["rule_count"], "cf_rules": cf["rule_count"],
                   "cf_selected": cf["selected_count"], "review_n": len(reviews),
                   "delivery_n": len(delivery)},
        "target_order": list(cf["target_order"]),
        # Hodnocení vychází z P_review a doba doručení z P_delivery.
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
        ax.set(title=f"{title}\n{population}, n={sum(row['n'] for row in rows):,}", ylabel="Počet objednávek")
        ax.bar_label(ax.containers[0], padding=3, fontsize=8)
        ax.margins(y=0.15)
    return fig


def _rating_axes(ax, rows: list[dict], column: str, title: str, labels: dict | None = None):
    known = [row for row in rows if row["rated_n"]]
    ax.set(title=title + "\nP_review", ylabel="Hodnocení 1–2 (%)", ylim=(0, 105))
    if not known:
        ax.text(.5, .5, "Žádná platná hodnocení. Podíl není dostupný.", ha="center", transform=ax.transAxes)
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
    """Porovná nízká hodnocení podle cenových pásem a podílu dopravného."""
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
    ax.set(title="Doručení podle státu zákazníka — P_delivery", xlabel="Medián (kalendářní dny)")
    return fig


def draw_cf_histogram(presentation: dict):
    """Vykreslí podíly každého pásma ve vybrané skupině i v celé populaci."""
    rules = presentation["cf"]
    fig = _figure(max(10, 5.5 * len(rules)), 4)
    if not rules:
        ax = fig.subplots()
        ax.axis("off")
        ax.text(.5, .5, "Žádná skupina nesplnila kritéria průzkumného výběru.\n"
                "P_delivery. Úplné výsledky zůstávají v outputs/results.json.", ha="center", va="center")
        return fig
    axes = fig.subplots(1, len(rules), squeeze=False).ravel()
    bands = presentation["target_order"]
    for ax, rule in zip(axes, rules):
        ax.bar([i - .2 for i in range(len(bands))], [100 * rule["shares"][band] for band in bands],
               width=.4, label=f"Skupina (n={rule['segment_n']})", color="#286b91")
        ax.bar([i + .2 for i in range(len(bands))], [100 * rule["reference_shares"][band] for band in bands],
               width=.4, label=f"Celá populace (n={rule['population_n']})", color="#a9b6bf")
        ax.set_xticks(range(len(bands)), bands)
        ax.set(title=fill(condition_text(rule["condition"]), 40 if len(rules) > 1 else 85) + "\nP_delivery",
               xlabel="Doba doručení (kalendářní dny)", ylabel="Podíl objednávek (%)", ylim=(0, 105))
        ax.legend(fontsize=8)
    return fig


def draw_er_diagram(presentation: dict):
    """Zobrazí ověřené vazby a pozorovaná maxima počtu potomků z auditu."""
    from matplotlib.patches import FancyBboxPatch
    from textwrap import fill
    fig = _figure(10, 7.5)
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
        ax.add_patch(FancyBboxPatch((x, y), .26, .19, boxstyle="round,pad=0.008",
                                   facecolor="#edf3f6", edgecolor="#286b91"))
        ax.text(x + .13, y + .16, name, ha="center", weight="bold", fontsize=14)
        text = f"n={stats['rows']:,}\n" + fill("PK: " + ", ".join(stats["primary_key"]),
                                             width=27, subsequent_indent="    ", break_long_words=False)
        if foreign_keys[name]:
            text += "\n" + fill("FK: " + ", ".join(foreign_keys[name]),
                                 width=27, subsequent_indent="    ", break_long_words=False)
        if name == "order_reviews":
            text += "\nreview_id není unikátní"
        ax.text(x + .01, y + .13, text, va="top", fontsize=11)
    for relation in presentation["relations"]:
        parent, child = relation["parent"], relation["child"]
        x1, y1 = positions[parent]; x2, y2 = positions[child]
        if y1 == y2:
            start, end = (x1 + .27, y1 + .095), (x2 - .01, y2 + .095)
        elif x1 == x2:
            start, end = (x1 + .13, y1 - .01), (x2 + .13, y2 + .20)
        elif y1 > y2:
            start, end = (x1 + .27, y1 + .02), (x2 - .01, y2 + .15)
        else:
            start, end = (x1 + .13, y1 + .20), (x2 + (.03 if x1 < x2 else .23), y2 - .01)
        ax.annotate("", xy=end, xytext=start, arrowprops={"arrowstyle": "->", "color": "#415b6c"})
        midpoint = tuple((a + b) / 2 for a, b in zip(start, end))
        ax.text(*midpoint, f"max. {relation['max_children']}", ha="center", va="center", fontsize=10,
                bbox={"facecolor": "white", "edgecolor": "none", "pad": 2})
    ax.set_title("Olist — zdrojové tabulky, celý export\nŠipka vede od rodiče k potomkovi. Klíče a vazby ověřuje import.", fontsize=12)
    fig.text(.5, .015, "Maxima jsou pozorování exportu, nikoli obchodní omezení vazeb 1:N.\n"
             "customers → orders používá customer_id. Opakovaného zákazníka určuje customer_unique_id.",
             ha="center", fontsize=10)
    return fig




def save_figures(root: Path, presentation: dict) -> None:
    """Uloží šest obrázků ze stejných podkladů, jaké zobrazuje notebook."""
    builders = (draw_overview, draw_delay_rating, draw_price_freight, draw_states, draw_cf_histogram, draw_er_diagram)
    (root / "figures").mkdir(exist_ok=True)
    for name, builder in zip(FIGURE_NAMES, builders):
        figure = builder(presentation)
        figure.savefig(root / f"figures/{name}.png", dpi=150)
        figure.clear()
