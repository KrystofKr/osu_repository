"""Test importu balíčku přímo ze zdrojového adresáře projektu.

Samostatný proces nejdřív načte `tests/__init__.py` a následně ověří,
odkud se při standardním testovacím spuštění importuje `prf_interpreter`.
"""

import subprocess
import sys
import unittest
from pathlib import Path


class PackageImportTests(unittest.TestCase):
    def test_import_from_local_sources_without_site_packages(self):
        project_root = Path(__file__).resolve().parents[1]
        # -E ignoruje nastavení Pythonu z prostředí a -S vypne načtení site.
        process = subprocess.run(
            [
                sys.executable,
                "-E",
                "-S",
                "-c",
                "import tests; import prf_interpreter; print(prf_interpreter.__file__)",
            ],
            cwd=project_root,
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertEqual(
            Path(process.stdout.strip()).resolve(),
            project_root / "src" / "prf_interpreter" / "__init__.py",
        )
