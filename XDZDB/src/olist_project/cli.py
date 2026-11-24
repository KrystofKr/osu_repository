"""Příkazové rozhraní projektu Olist."""

import argparse
from collections.abc import Sequence
from importlib.metadata import version
from pathlib import Path
from urllib.error import URLError
from zipfile import BadZipFile

from .prepare import import_dataset
from .source import download_dataset
from .analytical import prepare_dataset


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="olist-guha",
        description="Nástroje projektu Olist pro analýzu objednávek.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {version('olist-guha-project')}",
        help="zobrazí verzi balíčku",
    )
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="kořen projektu (výchozí: aktuální adresář)")
    commands = parser.add_subparsers(dest="command")
    download = commands.add_parser("download", help="stáhne a ověří datovou sadu Olist")
    download.add_argument("--archive", type=Path, help="místní ZIP stejné verze místo stažení")
    raw_import = commands.add_parser("import", help="ověří tabulky a vytvoří raw SQLite a audit")
    prepare = commands.add_parser("prepare", help="sestaví analytický pohled objednávek a audit")
    notebook = commands.add_parser("notebook", help="vytvoří a provede interaktivní průzkum")
    notebook.add_argument("--state", help="omezí průzkum na stát zákazníka, např. SP")
    notebook.add_argument("--output", type=Path, help="cesta notebooku, relativně ke kořeni projektu")
    ft = commands.add_parser("mine-ft", help="najde a ověří pravidla pro nízká hodnocení")
    ft.add_argument("--config", type=Path, help="konfigurace, relativně ke kořeni projektu")
    cf = commands.add_parser("mine-cf", help="najde a ověří skupiny s odlišným rozdělením doby doručení")
    cf.add_argument("--config", type=Path, help="konfigurace, relativně ke kořeni projektu")
    run = commands.add_parser("run", help="provede společnou analýzu včetně kontrolní kohorty")
    run.add_argument("--config", type=Path, help="konfigurace, relativně ke kořeni projektu")
    run.add_argument("--no-documents", action="store_true", help="vynechá provedení notebooku")
    for command in (download, raw_import, prepare, notebook, ft, cf, run):
        command.add_argument("--root", type=Path, default=argparse.SUPPRESS, help="kořen projektu")
    args = parser.parse_args(argv)
    try:
        if args.command == "download":
            manifest = download_dataset(args.root, args.archive)
            print(f"Olist — datová sada projektu v1: ověřeno {len(manifest['files'])} CSV.")
        elif args.command == "import":
            audit = import_dataset(args.root)
            for name, stats in audit["sources"].items():
                print(f"{name}: {stats['rows']} řádků, {stats['exact_duplicates']} přesných kopií.")
            print(f"Ověřeno {len(audit['relations'])} vazeb; data/olist.sqlite a outputs/quality.json vytvořeny.")
        elif args.command == "prepare":
            result = prepare_dataset(args.root)
            print(f"Analytický pohled: {len(result.orders)} objednávek, {result.audit['view']['data_attributes']} atributů.")
            print("Vytvořeny data/processed/orders.csv, data/olist.sqlite a outputs/quality.json.")
            sizes = result.audit["population_sizes"]
            print(f"P_delivery: {sizes['P_delivery']}, P_review: {sizes['P_review']}; časová hranice {result.audit['time_split']['cutoff']}.")
            print(f"Doplňkové srovnání P_review_after_delivery: {sizes['P_review_after_delivery']}.")
            print("Vytvořeny kategorizované CSV pohledy a outputs/categories.json.")
        elif args.command == "notebook":
            from .notebook import execute_notebook

            result = execute_notebook(args.root, args.state, args.output)
            print(f"Notebook proveden: {result['code_cells']} kódových buněk, {result['figures']} grafů.")
            print(result["path"])
        elif args.command == "mine-ft":
            from .mining import run_ft

            result = run_ft(args.root, args.config)
            print(f"4ftMiner: {result['population_n']} objednávek, {result['rule_count']} pravidel; všechny metriky ověřeny.")
            print("Vytvořeny outputs/ft.json, outputs/ft.csv a outputs/ft.log.")
        elif args.command == "mine-cf":
            from .mining import run_cf

            result = run_cf(args.root, args.config)
            print(f"CFMiner: {result['population_n']} objednávek; nálezů {result['rule_count']}, vybraných {result['selected_count']}.")
            print("Všechny histogramy ověřeny; vytvořeny outputs/cf.json, outputs/cf.csv a outputs/cf.log.")
        elif args.command == "run":
            from .pipeline import run_pipeline

            result = run_pipeline(args.root, args.config, no_documents=args.no_documents)
            print(f"Běh {result['run_id']} dokončen; FT pravidel {result['results']['ft']['rule_count']}, CF nálezů {result['results']['cf']['rule_count']}.")
            print(f"Notebook proveden: {result['notebook_executed']}; archiv outputs/runs/{result['run_id']}/.")
        else:
            parser.print_help()
    except (ValueError, OSError, URLError, BadZipFile) as error:
        parser.exit(1, f"Chyba: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
