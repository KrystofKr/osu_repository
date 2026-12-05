"""Testy přenositelnosti výstupu skriptu `prepare.py`.

Spouštějí generátor z dočasného adresáře a kontrolují přesný obsah ZIPu.
V rozbaleném archivu pak spouštějí CLI a testy podle pokynů v README.
"""

import re
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile


PROJECT = Path(__file__).resolve().parents[1]
PACKAGE_MEMBERS = {
    "README.md",
    "examples/input.txt",
    "examples/output.txt",
    "functions/individual.txt",
    "functions/required.txt",
    "src/prf_interpreter/__init__.py",
    "src/prf_interpreter/__main__.py",
    "src/prf_interpreter/ast.py",
    "src/prf_interpreter/cli.py",
    "src/prf_interpreter/evaluator.py",
    "src/prf_interpreter/individual.py",
    "src/prf_interpreter/parser.py",
    "src/run.py",
    "tests/__init__.py",
    "tests/fixtures/individual-example.txt",
    "tests/test_cli.py",
    "tests/test_individual.py",
    "tests/test_interpreter.py",
}
EXAMPLE_COMMAND = (
    "src/run.py", "--load", "functions/required.txt", "--load",
    "functions/individual.txt", "examples/input.txt",
)


class SubmissionTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory(prefix="prf-submission-")
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name).resolve()

    def run_python(self, *arguments, cwd=None):
        return subprocess.run(
            [sys.executable, "-E", "-S", "-B", *arguments],
            cwd=self.directory if cwd is None else cwd,
            encoding="utf-8", capture_output=True, timeout=60,
        )

    def prepare(self, student_id, *arguments, name="Testovací Student"):
        return self.run_python(PROJECT / "prepare.py", student_id, "--name", name, *arguments)

    def test_personal_and_alternative_archives_run_without_repository(self):
        # Druhé ID a jiná konvence ověří, že archiv používá vlastní předpis.
        cases = (
            ("P26127", "Kryštof Kristuf", (), "EQ", (3, 1), 100_000, 16, 270, 11),
            ("P26016", "Testovací Student", ("--equality", "EQ0", "--max-steps", "548"),
             "EQ0", (6, 2), 548, 17, 548, 10),
        )
        for student_id, name, arguments, equality, (x, y), limit, value, steps, depth in cases:
            with self.subTest(student_id=student_id):
                prefix = f"PRF_{student_id}"
                destination = Path("archives") / f"{prefix}.zip"
                process = self.prepare(student_id, "--output", destination, *arguments, name=name)
                archive_path = self.directory / destination
                self.assertEqual((process.returncode, process.stderr), (0, ""), process.stderr)
                self.assertEqual(process.stdout, f"{archive_path}\n")
                with ZipFile(archive_path) as archive:
                    self.assertCountEqual(
                        archive.namelist(), [f"{prefix}/{path}" for path in PACKAGE_MEMBERS],
                    )
                    self.assertIsNone(archive.testzip())
                    archive.extractall(self.directory / "unpacked")
                root = self.directory / "unpacked" / prefix

                expected = f"STATUS: RESULT\nVALUE: {value}\nSTEPS: {steps}\nMAXIMUM_DEPTH: {depth}\n"
                self.assertEqual((root / "examples/output.txt").read_text(encoding="utf-8"), expected)
                self.assertEqual(
                    (root / "examples/input.txt").read_text(encoding="utf-8"),
                    f"EVALUATE F({x},{y})\nSTEP_LIMIT {limit}\n",
                )
                example = self.run_python(*EXAMPLE_COMMAND, cwd=root)
                self.assertEqual((example.returncode, example.stdout, example.stderr), (0, expected, ""))
                shorter = self.run_python(*EXAMPLE_COMMAND, "--max-steps", str(steps - 1), cwd=root)
                self.assertEqual((shorter.returncode, shorter.stderr), (1, ""))
                self.assertIn(f"STATUS: STEP_LIMIT_EXCEEDED\nSTEP_LIMIT: {steps - 1}\n", shorter.stdout)

                readme = (root / "README.md").read_text(encoding="utf-8")
                self.assertIn(f"{name} - {student_id}", readme)
                self.assertIn(f"Konvence rovnosti je `{equality}`", readme)
                self.assertIn(f"--max-steps {steps - 1}", readme)
                self.assertIn(expected, readme)
                self.assertIn(shorter.stdout, readme)
                self.assertNotIn("prepare.py", readme)
                for link in re.findall(r"\[[^\]]+\]\(([^ )]+)\)", readme):
                    self.assertTrue((root / link).is_file(), link)
                packaged_tests = self.run_python("-m", "unittest", "discover", "-s", "tests", "-t", ".", "-q", cwd=root)
                self.assertEqual(packaged_tests.returncode, 0, packaged_tests.stderr)
                self.assertRegex(packaged_tests.stderr, r"Ran [1-9][0-9]* tests")

    def test_default_destination_is_relative_to_script_and_sources_stay_intact(self):
        copy = self.directory / "project"
        paths = PACKAGE_MEMBERS | {"prepare.py"}
        originals = {path: (PROJECT / path).read_bytes() for path in paths}
        for path, data in originals.items():
            target = copy / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)

        process = self.run_python(copy / "prepare.py", "P26127", "--name", "Kryštof Kristuf")
        archive = copy / "dist" / "PRF_P26127.zip"
        self.assertEqual((process.returncode, process.stderr), (0, ""))
        self.assertEqual(process.stdout, f"{archive}\n")
        self.assertTrue(archive.is_file())
        self.assertEqual({path: (copy / path).read_bytes() for path in paths}, originals)

    def test_wrong_name_and_existing_destination_are_rejected(self):
        invalid = self.directory / "wrong.zip"
        process = self.prepare("P26127", "--output", invalid)
        self.assertEqual(process.returncode, 1)
        self.assertIn("Název archivu musí být PRF_P26127.zip", process.stderr)
        self.assertFalse(invalid.exists())

        occupied = self.directory / "PRF_P26127.zip"
        occupied.write_bytes(b"existing file")
        process = self.prepare("P26127", "--output", occupied)
        self.assertEqual(process.returncode, 1)
        self.assertIn("již existuje", process.stderr)
        self.assertEqual(occupied.read_bytes(), b"existing file")

    def test_unsuccessful_examples_leave_no_archive(self):
        cases = (
            (("--max-steps", "269"), "STEP_LIMIT_EXCEEDED"),
            (("--input", "-1", "0"), "INVALID_ARGUMENTS"),
        )
        output = self.directory / "PRF_P26127.zip"
        for arguments, status in cases:
            with self.subTest(arguments=arguments):
                process = self.prepare("P26127", "--output", output, *arguments)
                self.assertEqual((process.returncode, process.stdout), (1, ""))
                self.assertIn(f"STATUS: {status}", process.stderr)
                self.assertFalse(output.exists())

    def test_r89_and_custom_input_select_the_archived_function(self):
        prefix = "PRF_P26084"
        output = self.directory / f"{prefix}.zip"
        missing = self.prepare("P26084", "--output", output)
        self.assertEqual(missing.returncode, 1)
        self.assertIn("--r89", missing.stderr)
        self.assertFalse(output.exists())

        for r89, expected in (("formula", 12), ("recurrence", 4)):
            with self.subTest(r89=r89):
                output = self.directory / r89 / f"{prefix}.zip"
                process = self.prepare("P26084", "--output", output, "--r89", r89, "--input", "3", "1")
                self.assertEqual((process.returncode, process.stderr), (0, ""), process.stderr)
                with ZipFile(output) as archive:
                    readme = archive.read(f"{prefix}/README.md").decode("utf-8")
                    example_input = archive.read(f"{prefix}/examples/input.txt").decode("utf-8")
                    example_output = archive.read(f"{prefix}/examples/output.txt").decode("utf-8")
                self.assertIn(f"použita výslovná volba `{r89}`", readme)
                self.assertEqual(example_input, "EVALUATE F(3,1)\nSTEP_LIMIT 100000\n")
                self.assertIn(f"VALUE: {expected}\n", example_output)
