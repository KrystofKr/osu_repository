"""Příkazové rozhraní projektu Olist."""

import argparse
from collections.abc import Sequence
from importlib.metadata import version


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
    parser.parse_args(argv)
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
