"""Sestavení samostatného ZIPu s individuální funkcí.

Z modulu `individual` získá definice a rozbor zvolené varianty. Běžným
parserem a evaluátorem ověří příklad. Potom spojí příslušnou dokumentaci,
zdroje, testy a vstup s naměřeným výstupem do jednoho archivu.
"""

from __future__ import annotations

import argparse
import sys
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parent
# Absolutní cesta od skriptu zpřístupní zdroje i při spuštění odjinud.
sys.path.insert(0, str(ROOT / "src"))

from prf_interpreter import EvaluationContext, Result, Status, evaluate
from prf_interpreter.cli import format_result
from prf_interpreter.individual import Individual, make_individual
from prf_interpreter.parser import parse_program


# Statické položky doplní README, knihovny a příklad dané varianty.
SUBMISSION_FILES = (
    "src/run.py",
    "src/prf_interpreter/__init__.py",
    "src/prf_interpreter/__main__.py",
    "src/prf_interpreter/ast.py",
    "src/prf_interpreter/cli.py",
    "src/prf_interpreter/evaluator.py",
    "src/prf_interpreter/individual.py",
    "src/prf_interpreter/parser.py",
    "tests/__init__.py",
    "tests/fixtures/individual-example.txt",
    "tests/test_cli.py",
    "tests/test_individual.py",
    "tests/test_interpreter.py",
)


def _build_readme(
    name: str,
    individual: Individual,
    equality: str,
    arguments: tuple[int, int],
    result: Result,
    shorter: Result,
) -> str:
    # Společný výklad se přebírá z README, osobní odvození a pokus se sestaví znovu.
    title, _, template = (ROOT / "README.md").read_text(encoding="utf-8").split("\n\n", 2)
    shared, personal_heading, rest = template.partition("\n## Individuální funkce\n")
    _, limits_heading, rest = rest.partition("\n## Omezení\n")
    limits, packaging_heading, _ = rest.partition("\n## Vytvoření odevzdání\n")
    if not (personal_heading and limits_heading and packaging_heading):
        raise ValueError("README.md postrádá některý z oddílů pro sestavení odevzdání.")

    x, y = arguments
    return (
        f"{title}\n\n{name} - {individual.student_id}\n\n"
        f"{shared.rstrip()}\n\n"
        "## Individuální funkce\n\n"
        "Předpis je v [functions/individual.txt](functions/individual.txt). "
        f"Konvence rovnosti je `{equality}`.\n\n"
        f"{individual.derivation.strip()}\n\n"
        "### Experimenty\n\n"
        f"Přiložený vstup `F({x},{y})` při limitu `{result.step_limit}`.\n\n"
        f"```text\n{format_result(result)}\n```\n\n"
        f"Stejný vstup s rozpočtem `{shorter.step_limit}` kroků.\n\n"
        "```bash\n"
        f"python3 src/run.py --max-steps {shorter.step_limit} "
        "--load functions/required.txt --load functions/individual.txt examples/input.txt\n"
        "```\n\n"
        f"```text\n{format_result(shorter)}\n```\n\n"
        "Při kratším běhu se rozpočet vyčerpal. Hodnotu na stejném vstupu "
        "dokládá dokončený výpočet výše.\n\n"
        f"## Omezení\n{limits.rstrip()}\n"
    )


def _write_archive(output: Path, prefix: str, generated: dict[str, str]) -> None:
    # Sestav uzavřený ZIP před vytvořením cíle, aby chyba balení nezanechala soubor.
    with BytesIO() as buffer:
        with ZipFile(buffer, "w", compression=ZIP_DEFLATED) as archive:
            for path in SUBMISSION_FILES:
                archive.write(ROOT / path, f"{prefix}/{path}")
            for path, content in generated.items():
                archive.writestr(f"{prefix}/{path}", content)
        output.parent.mkdir(parents=True, exist_ok=True)
        try:
            # Exkluzivní otevření odmítne existující cíl i při souběžném balení.
            stream = output.open("xb")
        except FileExistsError as error:
            raise ValueError(f"Archiv {output} již existuje.") from error
        try:
            with stream:
                stream.write(buffer.getvalue())
        except OSError:
            output.unlink(missing_ok=True)
            raise


def main(argv: list[str] | None = None) -> int:
    """Ověří vstupy, změří příklad a zapíše samostatné odevzdání."""
    parser = argparse.ArgumentParser(description="Sestavit ZIP s individuální funkcí XTILO")
    parser.add_argument("student_id", help="Studentské číslo")
    parser.add_argument("--name", required=True, help="Jméno studenta v README")
    parser.add_argument("--output", type=Path, help="Cesta k PRF_<číslo>.zip")
    parser.add_argument("--equality", choices=("EQ", "EQ0"), default="EQ")
    parser.add_argument("--r89", choices=("formula", "recurrence"))
    parser.add_argument("--input", type=int, nargs=2, metavar=("X", "Y"))
    parser.add_argument("--max-steps", type=int, default=100_000)
    options = parser.parse_args(argv)

    try:
        individual = make_individual(options.student_id, equality=options.equality, r89=options.r89)
        prefix = f"PRF_{individual.student_id}"
        filename = f"{prefix}.zip"
        output = options.output if options.output is not None else ROOT / "dist" / filename
        if output.name != filename:
            raise ValueError(f"Název archivu musí být {filename} podle formátu odevzdání.")

        x, y = options.input if options.input is not None else individual.example_arguments
        example = f"EVALUATE F({x},{y})\nSTEP_LIMIT {options.max_steps}\n"
        context = EvaluationContext(options.max_steps)
        required_source = (ROOT / "functions/required.txt").read_text(encoding="utf-8")
        # Individuální předpis používá jména z povinné textové knihovny.
        library = parse_program(required_source)
        program = parse_program(individual.source, library.environment)
        function = program.environment["F"]
        result = evaluate(function, (x, y), context)
        if result.status is not Status.RESULT:
            raise ValueError(f"Ukázkový vstup ({x}, {y}) nebyl dopočítán.\n{format_result(result)}")

        # Druhý pokus ukáže hranici na stejném vstupu s rozpočtem o krok nižším.
        shorter = evaluate(function, (x, y), EvaluationContext(result.steps - 1))
        readme = _build_readme(options.name, individual, options.equality, (x, y), result, shorter)
        _write_archive(output, prefix, {
            "README.md": readme,
            "functions/required.txt": required_source,
            "functions/individual.txt": individual.source,
            "examples/input.txt": example,
            "examples/output.txt": format_result(result) + "\n",
        })
    except (OSError, ValueError) as error:
        parser.exit(1, f"Chyba: {error}\n")

    print(output.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
