"""Testy veřejného příkazového rozhraní v samostatných procesech.

Spouštějí `src/run.py` a `prf_interpreter.__main__`. Sledují návratový
kód, stdout, stderr a shodu běhu vlastního příkladu s `examples/output.txt`.
"""

import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory


PROJECT = Path(__file__).resolve().parents[1]
RUN = PROJECT / "src" / "run.py"
DECIMAL_LIMIT = ("-X", "int_max_str_digits=4300")


class CommandLineTests(unittest.TestCase):
    def run_cli(self, *arguments, source=None, cwd=PROJECT, python_options=()):
        """Předá text na stdin a zachytí oba výstupy pro samostatné kontroly."""
        return subprocess.run(
            [sys.executable, "-B", *python_options, str(RUN), *arguments],
            input=source, cwd=cwd, encoding="utf-8", capture_output=True, timeout=10,
        )

    def test_example_matches_saved_output(self):
        result = self.run_cli(
            "--load", "functions/required.txt", "--load", "functions/individual.txt",
            "examples/input.txt",
        )
        expected = (PROJECT / "examples" / "output.txt").read_text(encoding="utf-8")
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, expected, ""))

    def test_module_entry_point(self):
        environment = {**os.environ, "PYTHONPATH": str(PROJECT / "src")}
        result = subprocess.run(
            [sys.executable, "-B", "-m", "prf_interpreter", "-"],
            input="DEFINE F = ZERO(0) EVALUATE F()", cwd=PROJECT, env=environment,
            encoding="utf-8", capture_output=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "STATUS: RESULT\nVALUE: 0\nSTEPS: 1\nMAXIMUM_DEPTH: 1\n")

    def test_result_and_trace_use_separate_streams(self):
        result = self.run_cli("-", "--trace", source="DEFINE F = SUCCESSOR EVALUATE F(4)")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "STATUS: RESULT\nVALUE: 5\nSTEPS: 1\nMAXIMUM_DEPTH: 1\n")
        self.assertEqual(result.stderr, "STEP 1: depth=1 SUCCESSOR(4,)\n")
        nullary = self.run_cli("-", "--trace", source="DEFINE F = ZERO(0) EVALUATE F()")
        self.assertEqual(nullary.stderr, "STEP 1: depth=1 ZERO()\n")

    def test_single_vector_keeps_vector_output(self):
        result = self.run_cli("-", source="DEFINE F = COMBINE(PROJECTION(1,1)) EVALUATE F(3)")
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        self.assertEqual(result.stdout, "STATUS: RESULT\nVALUES: [3]\nSTEPS: 2\nMAXIMUM_DEPTH: 2\n")

    def test_runtime_argument_errors_on_stdout(self):
        prefix = "DEFINE F = SUCCESSOR EVALUATE F"
        for arguments, diagnostic in (
            ("(1,2)", "EXPECTED_ARITY: 1\nRECEIVED_ARITY: 2\nERROR: Nesprávný počet argumentů.\n"),
            ("(-1)", "ERROR: Argumenty musí být přirozená čísla včetně nuly.\n"),
        ):
            with self.subTest(arguments=arguments):
                result = self.run_cli("-", "--trace", source=prefix + arguments)
                self.assertEqual((result.returncode, result.stderr), (1, ""))
                expected = f"STATUS: INVALID_ARGUMENTS\n{diagnostic}STEPS: 0\nMAXIMUM_DEPTH: 0\n"
                self.assertEqual(result.stdout, expected)

    def test_invalid_program_on_stdout(self):
        for source, diagnostic in (
            (
                "DEFINE F = PROJECTION(2,3) EVALUATE F(1,2)",
                "Řádek 1, sloupec 26: Neplatná projekce P_3^2.",
            ),
            ("DEFINE F = ZERO(0)", "Vstup neobsahuje EVALUATE."),
        ):
            with self.subTest(source=source):
                result = self.run_cli("-", source=source)
                self.assertEqual((result.returncode, result.stderr), (2, ""))
                expected = (
                    f"STATUS: INVALID_FUNCTION\nERROR: {diagnostic}\n"
                    "STEPS: 0\nMAXIMUM_DEPTH: 0\n"
                )
                self.assertEqual(result.stdout, expected)

    def test_file_and_encoding_errors_on_stderr(self):
        with TemporaryDirectory() as directory:
            cwd = Path(directory)
            (cwd / "invalid.txt").write_bytes(b"\xff")
            for arguments, diagnostic in (
                (("missing.txt",), "missing.txt"),
                (("--load", "missing.txt", "-"), "missing.txt"),
                (("invalid.txt",), "'utf-8' codec can't decode"),
            ):
                with self.subTest(arguments=arguments):
                    result = self.run_cli(*arguments, cwd=cwd)
                    self.assertEqual((result.returncode, result.stdout), (2, ""))
                    self.assertTrue(result.stderr.startswith("ERROR: "))
                    self.assertIn(diagnostic, result.stderr)

    def test_load_resolves_dependencies_in_given_order(self):
        with TemporaryDirectory() as directory:
            cwd = Path(directory)
            (cwd / "first.txt").write_text("DEFINE A = SUCCESSOR", encoding="utf-8")
            (cwd / "second.txt").write_text("DEFINE B = REFERENCE(A)", encoding="utf-8")
            source = "EVALUATE B(3)"
            result = self.run_cli(
                "--load", "first.txt", "--load", "second.txt", "-", cwd=cwd, source=source,
            )
            self.assertEqual((result.returncode, result.stderr), (0, ""))
            self.assertEqual(result.stdout, "STATUS: RESULT\nVALUE: 4\nSTEPS: 1\nMAXIMUM_DEPTH: 1\n")
            reversed_order = self.run_cli(
                "--load", "second.txt", "--load", "first.txt", "-", cwd=cwd, source=source,
            )
            self.assertEqual((reversed_order.returncode, reversed_order.stderr), (2, ""))
            self.assertIn("Neznámá funkce 'A'", reversed_order.stdout)

    def test_load_rejects_evaluation_and_even_zero_step_limit(self):
        with TemporaryDirectory() as directory:
            cwd = Path(directory)
            for definitions in ("DEFINE F = SUCCESSOR EVALUATE F(0)", "STEP_LIMIT 0"):
                with self.subTest(definitions=definitions):
                    (cwd / "definitions.txt").write_text(definitions, encoding="utf-8")
                    result = self.run_cli("--load", "definitions.txt", "-", cwd=cwd, source="")
                    self.assertEqual((result.returncode, result.stderr), (2, ""))
                    expected = (
                        "STATUS: INVALID_FUNCTION\n"
                        "ERROR: Soubor --load definitions.txt smí obsahovat pouze DEFINE.\n"
                        "STEPS: 0\nMAXIMUM_DEPTH: 0\n"
                    )
                    self.assertEqual(result.stdout, expected)

    def test_limit_zero_and_command_line_precedence(self):
        prefix = "DEFINE F = ZERO(0) EVALUATE F() STEP_LIMIT "
        for arguments, source in (((), prefix + "0"), (("--max-steps", "0"), prefix + "10")):
            with self.subTest(arguments=arguments):
                result = self.run_cli(*arguments, "-", source=source)
                self.assertEqual((result.returncode, result.stderr), (1, ""))
                expected = "STATUS: STEP_LIMIT_EXCEEDED\nSTEP_LIMIT: 0\nSTEPS: 0\nMAXIMUM_DEPTH: 0\n"
                self.assertEqual(result.stdout, expected)
        overridden = self.run_cli("--max-steps", "1", "-", source=prefix + "0")
        self.assertEqual(overridden.returncode, 0)
        self.assertIn("VALUE: 0\n", overridden.stdout)

    def test_default_limit_with_unending_minimization(self):
        result = self.run_cli("-", source="DEFINE F = MINIMIZATION(SUCCESSOR) EVALUATE F()")
        self.assertEqual((result.returncode, result.stderr), (1, ""))
        expected = "STATUS: STEP_LIMIT_EXCEEDED\nSTEP_LIMIT: 100000\nSTEPS: 100000\nMAXIMUM_DEPTH: 2\n"
        self.assertEqual(result.stdout, expected)

    def test_argparse_rejects_negative_limit_and_missing_input(self):
        for arguments, diagnostic in (
            (("--max-steps", "-1", "-"), "--max-steps musí být nezáporné"),
            ((), "the following arguments are required: input"),
        ):
            with self.subTest(arguments=arguments):
                result = self.run_cli(*arguments)
                self.assertEqual((result.returncode, result.stdout), (2, ""))
                self.assertIn(diagnostic, result.stderr)

    def test_result_and_trace_can_print_4301_digits(self):
        # Vstup projde limitem 4300 číslic, výsledek po přičtení jedné ho přesáhne.
        argument = "9" * 4300
        value = "1" + "0" * 4300
        source = f"DEFINE F = COMPOSITION(PROJECTION(1,1), SUCCESSOR) EVALUATE F({argument})"
        result = self.run_cli("--trace", "-", source=source, python_options=DECIMAL_LIMIT)
        self.assertEqual(result.returncode, 0, result.stderr[-250:])
        self.assertEqual(result.stdout, f"STATUS: RESULT\nVALUE: {value}\nSTEPS: 3\nMAXIMUM_DEPTH: 2\n")
        trace = (
            f"STEP 1: depth=1 COMPOSITION({argument},)\n"
            f"STEP 2: depth=2 SUCCESSOR({argument},)\n"
            f"STEP 3: depth=2 PROJECTION({value},)\n"
        )
        self.assertEqual(result.stderr, trace)

    def test_vector_can_print_4301_digit_component(self):
        argument = "9" * 4300
        value = "1" + "0" * 4300
        source = f"DEFINE F = COMBINE(SUCCESSOR, ZERO(1)) EVALUATE F({argument})"
        result = self.run_cli("-", source=source, python_options=DECIMAL_LIMIT)
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        expected = f"STATUS: RESULT\nVALUES: [{value}, 0]\nSTEPS: 3\nMAXIMUM_DEPTH: 2\n"
        self.assertEqual(result.stdout, expected)

    @unittest.skipUnless(hasattr(sys, "get_int_max_str_digits"), "Python neomezuje desetinné literály.")
    def test_input_digit_limit_still_applies(self):
        source = "DEFINE F = SUCCESSOR EVALUATE F(" + "9" * 4301 + ")"
        result = self.run_cli("-", source=source, python_options=DECIMAL_LIMIT)
        self.assertEqual((result.returncode, result.stderr), (2, ""))
        self.assertIn("Číselný literál překračuje limit převodu Pythonu.", result.stdout)
