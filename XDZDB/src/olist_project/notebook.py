"""Sestavení a skutečné provedení průzkumného notebooku."""

import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile
from textwrap import dedent
from uuid import uuid4

import nbformat
from jupyter_client import KernelManager
from jupyter_client.kernelspec import KernelSpecManager
from nbclient import NotebookClient

from .diagnostics import review_filter_diagnostics
from .features import read_categorized_csv
from .io import read_json, write_json
from .state import invalidate_active_run, project_lock


def build_notebook(selected_state: str | None = None):
    cells = []

    def markdown(identifier, text):
        cells.append(nbformat.v4.new_markdown_cell(dedent(text).strip(), id=identifier))

    def code(identifier, text):
        cells.append(nbformat.v4.new_code_cell(dedent(text).strip(), id=identifier))

    markdown("purpose", """
        # Olist: průzkum objednávek a výsledky dobývání

        Jednotkou je jedna objednávka. Zkoumáme vztah vlastností objednávek
        k nízkému hodnocení a rozdělení doby doručení v různých skupinách.
        Jde o popis finálního exportu; skutečné zpoždění není při nákupu známé.
        U hodnocení před doručením porovnáváme skóre s pozdějším skutečným
        doručením; jde o zpětnou souvislost, nikoli údaj známý v čase odpovědi.
        Tento notebook nepředpovídá budoucí hodnocení ani nehledá pravidla minerem.

        Průzkumné tabulky a grafy používají pouze `discovery`. Samostatná
        diagnostika na konci popisuje výběr recenzí také v ostatních obdobích.
        Ruční provádění buněk zobrazuje výsledky bez přepisování projektových výstupů.
    """)
    code("setup", """
        from pathlib import Path
        import sqlite3

        import matplotlib.pyplot as plt
        import pandas as pd
        from IPython.display import Image, display

        from olist_project.diagnostics import review_filter_diagnostics
        from olist_project.explore import select_discovery, rating_summary, delivery_summary
        from olist_project.export import read_presentation, presentation_identity, condition_text
        from olist_project.features import read_categorized_csv
        from olist_project.io import read_json
        from olist_project.prepare import SCHEMAS

        candidates = [Path.cwd(), Path.cwd().parent, Path.cwd() / "XDZDB"]
        ROOT = next((path for path in candidates if (path / "data/processed/orders_categorized.csv").is_file()), None)
        if ROOT is None:
            raise FileNotFoundError("Spusťte olist-guha prepare a otevřete notebook v projektu XDZDB.")
        quality = read_json(ROOT / "outputs/quality.json")
        parameters = read_json(ROOT / "outputs/categories.json")
        levels = parameters["categories"]
        orders = read_categorized_csv(ROOT / "data/processed/orders_categorized.csv")
        plt.rcParams.update({"figure.figsize": (9, 4), "axes.grid": False})
        pd.set_option("display.max_colwidth", 100)
    """)
    code("state-filter", f"selected_state = {selected_state!r}  # None = všechny státy; například 'SP'.")
    markdown("source-description", """
        ## Zdroje, vazby a finanční kontrola

        Sedm zdrojových tabulek má šest ověřených vazeb. Níže jsou skutečné
        počty raw řádků v SQLite a jejich původní sloupce. Technický
        `review_row_id` zachovává řádek recenze, protože `review_id` není unikátní.
        Audit vazeb a finanční kontrola popisují celý připravený pohled.
        Peněžní součty jsou v celých centavos: 100 centavos = 1 BRL.
    """)
    code("source-audit", """
        with sqlite3.connect((ROOT / "data/olist.sqlite").resolve().as_uri() + "?mode=ro", uri=True) as connection:
            sources = [{"table": name,
                        "raw_rows": connection.execute(f"SELECT COUNT(*) FROM raw_{name}").fetchone()[0],
                        "source_columns": ", ".join(columns)}
                       for name, columns in SCHEMAS.items()]
        display(pd.DataFrame(sources))
        display(pd.DataFrame(quality["relations"]))
        display(pd.DataFrame([{"attribute": name, **values}
                              for name, values in quality["financial_reconciliation"].items()]))
    """)
    markdown("er-description", """
        ## Vazby a původ prezentovaných výsledků

        Diagram používá celý zdrojový export. Maxima potomků jsou pozorované
        hodnoty, nikoli obecná obchodní omezení. Přes `customer_id` je vazba
        zákazník–objednávka v exportu 1:1; návraty zákazníka určuje `customer_unique_id`.

        Příklady obou minerů pocházejí ze společného běhu. Výběr používá pouze
        discovery a zůstává stejný při změně filtru státu. Časová kontrola
        neslouží k výběru příkladů. Neplatné nebo změněné podklady nezobrazujeme
        jako aktuální výsledky; společný běh obnovuje příkaz `olist-guha run`.
    """)
    code("mining-results", """
        try:
            presentation = read_presentation(ROOT)
        except ValueError as error:
            print(error)
            presentation = None
        if presentation is None:
            print("Prezentace minerů není dostupná. Pro úplnou analýzu spusťte olist-guha run.")
        else:
            display({"application/json": presentation_identity(presentation)}, raw=True)
            print("Celkem nalezeno FT:", presentation["totals"]["ft_rules"],
                  "; CF:", presentation["totals"]["cf_rules"],
                  "; CF po dodatečném výběru:", presentation["totals"]["cf_selected"])
            display(Image(filename=str(ROOT / presentation["figures"]["er_diagram"]["path"])))
    """)
    markdown("population-description", """
        ## Populace a časové rozdělení

        `P_delivery` obsahuje doručené objednávky se známým a nezáporným
        intervalem nákup–doručení. Hlavní `P_review` navíc vyžaduje platné
        vybrané skóre a platný slíbený termín. Zahrnuje také recenze podané
        před doručením. `review_timing` zachovává jejich časové zařazení;
        neznámý čas má kategorii `Missing`. Doplňková `P_review_after_delivery`
        obsahuje pouze odpovědi při doručení nebo později.
        Zbylé příznaky kvality jsou evidované, samy nejsou plošnými filtry.

        Hranici nákupních období určuje prvních alespoň 80 % `P_delivery`
        po celých dnech. Všechny populace sdílejí stejné datum. Cenové kvartily
        a hlavní kategorie byly odvozeny jen z `P_delivery.discovery`;
        zde se žádné hranice nepřepočítávají, ani po změně státu.
    """)
    code("population-audit", """
        display(pd.DataFrame(quality["delivery_flow"]))
        display(pd.DataFrame(quality["review_flow"]))
        display(pd.DataFrame(quality["review_after_delivery_flow"]))
        print("Hranice nákupu (včetně dne pro discovery):", parameters["cutoff"])
        display(pd.DataFrame(parameters["counts"]).T)
        print("Cenové hranice v BRL:", parameters["price_cuts"])
        print("Hlavní kategorie:", parameters["top_categories"])
    """)
    markdown("filter-description", """
        ## Průzkumný výběr

        Změňte `selected_state` a proveďte znovu všechny následující buňky.
        Zkratka státu se ořízne a převede na velká písmena. Neexistující
        nebo nezastoupený stát vytvoří prázdný výběr, nikoli nulové hodnocení.
        Ve všech třech populacích zůstává pouze průzkumné období `discovery`.
    """)
    code("discovery-selection", """
        selected = select_discovery(orders, selected_state)
        delivery = selected.loc[selected["delivery_eligible"]].copy()
        reviews = selected.loc[selected["review_eligible"]].copy()
        reviews_after_delivery = selected.loc[selected["review_after_delivery_eligible"]].copy()
        exploration_counts = {"selected_state": selected_state, "cohort": "discovery",
                              "orders_n": len(selected), "delivery_n": len(delivery), "review_n": len(reviews),
                              "review_after_delivery_n": len(reviews_after_delivery)}
        display({"application/json": exploration_counts}, raw=True)
        if selected.empty:
            print("Výběr neobsahuje žádné průzkumné objednávky. Podíly a mediány nejsou dostupné.")

        def counts(frame, column, domain):
            frequencies = frame[column].value_counts().reindex(domain, fill_value=0)
            known_n = int(frequencies.sum())
            return pd.DataFrame({column: domain, "n": frequencies.to_numpy(),
                                 "share": frequencies.to_numpy() / known_n if known_n else [None] * len(domain)})

        def rate_plot(table, column, title):
            known = table.loc[table["rated_n"].gt(0)]
            if known.empty:
                print(title + ": žádná platná hodnocení, podíl nelze vypočítat.")
                return
            fig, ax = plt.subplots()
            ax.bar(known[column], known["low_share"].astype(float) * 100, color="#286b91")
            ax.set(title=title + " — P_review.discovery", ylabel="Hodnocení 1–2 (%)", ylim=(0, 100))
            ax.set_xticks(range(len(known)), [f"{row[column]}\\nn={row['rated_n']}" for _, row in known.iterrows()])
            plt.tight_layout()
            plt.show()
            plt.close(fig)
    """)
    markdown("distribution-description", """
        ## Rozdělení hodnocení a doby doručení

        Skóre 1–5 ukazujeme v `P_review.discovery`, doručení v
        `P_delivery.discovery`. Jmenovatelem podílu je součet uvedených
        četností dané populace. Chybějící skóre nepovažujeme za spokojenost.
        Počty a podíly v tabulkách pomáhají rozlišit velikost a složení skupin.
    """)
    code("distributions", """
        score_counts = counts(reviews, "review_score", levels["review_score"])
        delivery_counts = counts(delivery, "delivery_band", levels["delivery_band"])
        display(score_counts)
        display(delivery_counts)
        if not delivery.empty or not reviews.empty:
            fig, axes = plt.subplots(1, 2, figsize=(11, 4))
            for ax, table, column, title in (
                (axes[0], score_counts, "review_score", "Skóre — P_review.discovery"),
                (axes[1], delivery_counts, "delivery_band", "Doručení — P_delivery.discovery"),
            ):
                ax.bar(table[column], table["n"], color="#286b91")
                ax.set(title=title, ylabel="Počet objednávek")
            plt.tight_layout()
            plt.show()
            plt.close(fig)
    """)
    markdown("delay-description", """
        ## Nízké hodnocení podle zpoždění

        `low_share = low_n / rated_n`; nízké skóre znamená 1–2 hvězdičky.
        `rated_n` počítá jen platná hodnocení. Pásma rozlišují doručení před
        slibem, v den slibu a později. Hlavní přehled zahrnuje také odpovědi
        před doručením. V tabulce sloupce `after_delivery_*` ukazují doplňkový
        přísnější výběr; hlavní podíl je v grafu. Obě skupiny sdílejí stejná pásma.
    """)
    code("delay-ratings", """
        delay_ratings = rating_summary(reviews, "delay_band", levels["delay_band"])
        after_delivery_ratings = rating_summary(reviews_after_delivery, "delay_band", levels["delay_band"])
        comparison = delay_ratings.merge(
            after_delivery_ratings[["delay_band", "rated_n", "low_n", "low_share"]].rename(columns={
                "rated_n": "after_delivery_rated_n", "low_n": "after_delivery_low_n", "low_share": "after_delivery_low_share",
            }), on="delay_band", validate="one_to_one",
        )
        display(comparison)
        rate_plot(delay_ratings, "delay_band", "Nízké hodnocení podle zpoždění")
    """)
    markdown("price-description", """
        ## Cena a dopravné

        Používáme zmrazené cenové kvartily a poměr dopravné / cena zboží.
        Kategorie `Missing` zachovává neznámou vysvětlující hodnotu.
        Cenové hranice platí pro celý discovery výběr doručených objednávek,
        nikoli zvlášť pro stát. Rozdíly podílů samy nedokazují příčinu.
    """)
    code("price-freight-ratings", """
        for column, title in (("goods_value_band", "Nízké hodnocení podle ceny"),
                              ("freight_ratio_band", "Nízké hodnocení podle poměru dopravného")):
            table = rating_summary(reviews, column, levels[column])
            display(table)
            rate_plot(table, column, title)
    """)
    markdown("state-description", """
        ## Doručování podle státu zákazníka

        Medián uvádíme v kalendářních dnech v `P_delivery.discovery`.
        `delivery_known_n` je počet známých dob použitých pro medián,
        `orders_n` velikost skupiny. Prázdná skupina nemá medián nula.
    """)
    code("state-delivery", """
        by_state = delivery_summary(delivery, "customer_state", levels["customer_state"])
        display(by_state)
        known = by_state.loc[by_state["delivery_known_n"].gt(0)].sort_values("median_delivery_days")
        if not known.empty:
            fig, ax = plt.subplots(figsize=(9, max(3, len(known) * 0.3)))
            ax.barh([f"{row.customer_state} (n={row.delivery_known_n})" for row in known.itertuples()],
                    known["median_delivery_days"].astype(float), color="#286b91")
            ax.set(title="P_delivery.discovery podle státu", xlabel="Medián doručení (kalendářní dny)")
            plt.tight_layout()
            plt.show()
            plt.close(fig)
    """)
    markdown("cross-state-description", """
        ## Mezistátní zasílání

        `none` znamená všechny položky ze stejného státu jako zákazník,
        `some` část z jiného státu a `all` všechny z jiného státu.
        Neznámé lokality tvoří `Missing`. Zkratky států nevyjadřují vzdálenost.
        Porovnáváme počty a medián doručení v průzkumné populaci.
    """)
    code("cross-state-delivery", """
        cross_state = delivery_summary(delivery, "cross_state_band", levels["cross_state_band"])
        display(cross_state)
    """)
    markdown("selection-description", """
        ## Diagnostika výběru recenzí

        Tato popisná diagnostika používá celý export, nezávisle na filtru
        `selected_state`. Nehledá hypotézy na kontrole a nemění hranice kategorií.

        Výchozí jmenovatel je hlavní `P_review`: platné vybrané skóre a známý
        nezáporný slib, bez omezení času odpovědi. `retained_n` z ní patří
        do doplňkové `P_review_after_delivery`; `excluded_n` patří pouze
        do hlavní populace, ze které se neodstraňuje. Uvádíme i rozpad
        `review_timing` a počty bez platného skóre či slibu před touto analýzou.
        U každé skupiny uvádíme také počty nízkých
        skóre před výběrem, mezi ponechanými a mezi vyloučenými.
        Podíly jsou v rozsahu 0–1; při nulovém jmenovateli jsou nedostupné.

        Vysoké zpoždění může vést k odpovědi ještě před doručením. Taková
        recenze nepřejde do doplňkové `P_review_after_delivery`, ale
        hlavní `P_review` ji zachovává. Srovnání ukazuje vliv časového filtru,
        nikoli změnu původních známek. Platné recenze podané během čekání
        jsou součástí hlavní analýzy. Ta stále popisuje doručené objednávky
        s dostupným vybraným skóre a potřebnými termíny.
    """)
    code("selection-diagnostics", """
        diagnostics = review_filter_diagnostics(orders, levels["delay_band"])
        periods = diagnostics["selection"]["periods"]
        display(pd.DataFrame([{ "period": period, **{key: value for key, value in result.items() if key not in ("rows", "timing_counts")}}
                              for period, result in periods.items()]))
        for period, result in periods.items():
            print("Popisná diagnostika období:", period)
            display(pd.DataFrame(result["rows"]))
            display(pd.DataFrame(list(result["timing_counts"].items()), columns=["review_timing", "orders_n"]))
        late = next(row for row in periods["all"]["rows"] if row["delay_band"] == "late_8_plus")
        if late["before_filter_n"]:
            print(f"Zpoždění 8+ dní, celý export: hlavní P_review {late['before_filter_n']} objednávek; "
                  f"doplňková P_review_after_delivery {late['retained_n']} ({late['retained_fraction']:.2%}).")
    """)
    markdown("ft-results-description", """
        ## AO1 — nalezená pravidla pro nízké hodnocení

        Které konjunkce 1–3 vlastností souvisejí se skóre 1–2 při Base ≥ 100,
        confidence ≥ 25 % a lift ≥ 1,5? Hledání provedl 4ftMiner na celé
        `P_review.discovery`; následek je vždy `low_rating=ano`.

        Z úplných nálezů vybíráme nejvýše tři: kratší podmínky, vyšší Base,
        vyšší lift a kanonické pořadí podmínky. Téměř totožné skupiny s
        Jaccardovou shodou nad 0,95 nepřidáváme. Žádné pravidlo tím nemažeme.
        Filtr státu výše tento výběr nemění.

        Čtyřpolní tabulka rozlišuje podmínku A a nízké skóre S. Base = a,
        velikost skupiny = a+b, confidence = a/(a+b), support = a/N,
        reference = (a+c)/N, lift = confidence/reference a aad = lift−1.
    """)
    code("ft-examples", """
        if presentation is not None:
            if not presentation["ft"]:
                print("4ftMiner nenalezl žádné pravidlo splňující průzkumná kritéria.")
            for rule in presentation["ft"]:
                print("Pravidlo", rule["rule_id"], ":", condition_text(rule["condition"]), "=> low_rating=ano")
                a, b, c, d = rule["fourfold"]
                display(pd.DataFrame([[a, b], [c, d]], index=["A", "ne A"], columns=["S: skóre 1–2", "ne S: skóre 3–5"]))
                display(pd.DataFrame([{key: rule[key] for key in
                    ("base", "segment_n", "population_n", "confidence", "support", "reference", "lift", "aad")}]))
                control = rule["control"]
                print("Kontrola stejné podmínky:")
                if control["status"] == "available":
                    display(pd.DataFrame([{key: control[key] for key in
                        ("base", "segment_n", "population_n", "confidence", "reference", "lift", "stable_thresholds")}]))
                    display(control["thresholds_passed"])
                else:
                    print(control["reason"])
    """)
    markdown("cf-results-description", """
        ## AO2 — skupiny s odlišným rozdělením doby doručení

        Které skupiny mají alespoň 300 objednávek, alespoň 70 % případů v
        jediném pásmu a převahu alespoň 15 procentních bodů nad globálem?
        CFMiner hledal konjunkce 1–2 vlastností v `P_delivery.discovery`.
        Base zde označuje celou skupinu, RelMax největší podíl pásma.

        Nejvýše tři příklady vybíráme ze `selected=true` podle kratší
        podmínky, větší skupiny a kanonického pořadí. Histogram porovnává
        skupinu s celou průzkumnou populací. Kontrola testuje stejné pásmo
        jako discovery, i kdyby v pozdějším období převládalo jiné pásmo.
    """)
    code("cf-examples", """
        if presentation is not None:
            display(Image(filename=str(ROOT / presentation["figures"]["cf_histogram"]["path"])))
            for rule in presentation["cf"]:
                print("Skupina:", condition_text(rule["condition"]))
                display(pd.DataFrame([{"band": band, "n": rule["histogram"][band],
                    "share": rule["shares"][band], "global_n": rule["reference_histogram"][band],
                    "global_share": rule["reference_shares"][band]} for band in presentation["target_order"]]))
                print("Velikost:", rule["segment_n"], "; dominantní pásmo:", rule["dominant_band"],
                      "; rozdíl (procentní body):", rule["difference_pp"])
                control = rule["control"]
                if control["status"] == "available":
                    display(pd.DataFrame([{key: control[key] for key in
                        ("segment_n", "dominant_band", "dominant_share", "reference_share", "difference_pp", "stable_thresholds")}]))
                    display(control["thresholds_passed"])
                else:
                    print(control["reason"])
    """)
    markdown("conclusions", """
        ## Co lze z výsledků vyvodit

        Pravidla popisují souvislosti v historických doručených objednávkách
        s dostupnými podklady. Vztah neprokazuje příčinu a confidence není
        přesnost predikce. Skutečné zpoždění není při nákupu známé a část
        recenzí vznikla před doručením. Doplňkový výběr po doručení výrazně
        mění složení skupin; chybějící recenze není spokojenost.

        Počet pravidel není počet nezávislých objevů. Kontrola porovnává
        pozdější nákupní kohortu nad finálním exportem a nesimuluje dostupnost
        informací k datu T. Splnění prahů není test významnosti po výběru
        mnoha podmínek. Menší kontrolní vzorek může nesplnit absolutní Base
        i při vysokém podílu. CF pásmo nepředpovídá přesný termín konkrétní
        objednávky. Závěry se automaticky nevztahují na zrušené objednávky,
        zákazníky bez recenze ani současný trh.
    """)
    return nbformat.v4.new_notebook(cells=cells, metadata={
        "kernelspec": {"name": "olist-project", "display_name": "Olist (projektové prostředí)", "language": "python"},
        "language_info": {"name": "python"},
    })


def execute_notebook(root: Path, selected_state: str | None = None, output: Path | None = None) -> dict:
    with project_lock(root):
        return _execute_notebook(root, selected_state, output)


def _execute_notebook(root: Path, selected_state: str | None, output: Path | None) -> dict:
    root = root.resolve()
    required = ["data/processed/orders_categorized.csv", "data/olist.sqlite", "outputs/categories.json", "outputs/quality.json"]
    if any(not (root / path).is_file() for path in required):
        raise ValueError("Chybějí připravená data. Nejprve spusťte olist-guha prepare.")
    runtime = root / ".notebook-runtime"
    kernels = runtime / "kernels"
    for directory in (kernels / "olist-project", runtime / "ipython", runtime / "jupyter", runtime / "matplotlib"):
        directory.mkdir(parents=True, exist_ok=True)
    write_json(kernels / "olist-project/kernel.json", {
        "argv": [sys.executable, "-m", "ipykernel_launcher", "-f", "{connection_file}"],
        "display_name": "Olist (projektové prostředí)", "language": "python",
    })
    manager = KernelManager(
        kernel_name="olist-project", kernel_spec_manager=KernelSpecManager(kernel_dirs=[str(kernels)]),
        connection_file=str(runtime / f"kernel-{uuid4().hex}.json"),
    )
    notebook = build_notebook(selected_state)
    client = NotebookClient(notebook, km=manager, timeout=300, resources={"metadata": {"path": str(root)}})
    environment = {
        **os.environ, "IPYTHONDIR": str(runtime / "ipython"),
        "JUPYTER_RUNTIME_DIR": str(runtime / "jupyter"), "MPLCONFIGDIR": str(runtime / "matplotlib"),
        "MPLBACKEND": "module://matplotlib_inline.backend_inline",
    }
    try:
        client.execute(env=environment, cleanup_kc=True)
    except Exception as error:
        nbformat.write(notebook, runtime / "failed-analysis.ipynb")
        raise ValueError(f"Notebook nebyl dokončen; rozpracovaný výstup je v .notebook-runtime/failed-analysis.ipynb: {error}") from error
    code_cells = [cell for cell in notebook.cells if cell.cell_type == "code"]
    if any(cell.execution_count is None or any(item.output_type == "error" for item in cell.outputs) for cell in code_cells):
        raise ValueError("Notebook neobsahuje úspěšně provedené všechny kódové buňky.")
    parameters = read_json(root / "outputs/categories.json")
    diagnostics = review_filter_diagnostics(
        read_categorized_csv(root / "data/processed/orders_categorized.csv"), parameters["categories"]["delay_band"],
    )
    destination = output if output is not None else Path("notebooks/analysis.ipynb")
    destination = root / destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=destination.parent, suffix=".ipynb", delete=False) as stream:
        temporary = Path(stream.name)
    try:
        nbformat.write(notebook, temporary)
        invalidate_active_run(root, "notebook")
        write_json(root / "outputs/diagnostics.json", diagnostics)
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)
    figures = sum("image/png" in item.get("data", {}) for cell in code_cells for item in cell.outputs)
    return {"path": str(destination), "code_cells": len(code_cells), "figures": figures, "selected_state": selected_state}
