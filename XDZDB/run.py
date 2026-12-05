"""Provede celý projekt podle buněk analysis.ipynb ve stejném Python prostředí.

Volitelný místní archiv připraví olist.source. Notebook pak načte zdrojové
tabulky, zavolá jednotlivé moduly v olist a sestaví databázi, výsledky a PDF.
Tento skript nastaví kernel a uloží provedený notebook i s výstupy.
"""

import argparse
import os
from pathlib import Path
import sys

import nbformat
from jupyter_client import KernelManager
from jupyter_client.kernelspec import KernelSpecManager
from nbclient import NotebookClient

from olist.source import download_dataset, read_json, write_json


def main():
    """Spustí notebook z kořene projektu a zkontroluje jeho uložené výstupy."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, help='místní Olist ZIP místo stažení dat')
    parser.add_argument('--markdown', action='store_true', help='přidá vyplněný report/report.md')
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    runtime = root / '.cache/notebook'
    kernel = runtime / 'kernels/olist'
    kernel.mkdir(parents=True, exist_ok=True)
    # Kernel používá stejný Python a závislosti jako proces, který notebook spouští.
    write_json(kernel / 'kernel.json', {
        'argv': [sys.executable, '-m', 'ipykernel_launcher', '-f', '{connection_file}'],
        'display_name': 'Olist', 'language': 'python',
    })
    if args.archive:
        download_dataset(root, args.archive.resolve())
    manager = KernelManager(kernel_name='olist', kernel_spec_manager=KernelSpecManager(kernel_dirs=[str(kernel.parent)]))
    notebook = nbformat.read(root / 'analysis.ipynb', as_version=4)
    client = NotebookClient(notebook, km=manager, timeout=300, resources={'metadata': {'path': str(root)}})
    try:
        client.execute(env={**os.environ, 'MPLCONFIGDIR': str(runtime / 'matplotlib'),
                            'IPYTHONDIR': str(runtime / 'ipython'), 'JUPYTER_RUNTIME_DIR': str(runtime),
                            'MPLBACKEND': 'module://matplotlib_inline.backend_inline'})
        code = [cell for cell in notebook.cells if cell.cell_type == 'code']
        assert all(cell.execution_count is not None for cell in code)
        assert not any(output.output_type == 'error' for cell in code for output in cell.outputs)
        assert any('image/png' in output.get('data', {}) for cell in code for output in cell.outputs), 'V notebooku chybí vykreslené grafy.'
    except Exception:
        # Nedokončený notebook poslouží k diagnostice a výsledky dostanou stav failed.
        nbformat.write(notebook, runtime / 'failed-analysis.ipynb')
        write_json(root / 'outputs/results.json', {'status': 'failed'})
        raise
    nbformat.write(notebook, root / 'analysis.ipynb')
    if args.markdown:
        from olist.report import write_markdown

        write_markdown(root, read_json(root / 'outputs/results.json'))
        print('Textová zpráva: report/report.md')
    print(f'Hotovo. Provedeno {len(code)} buněk v analysis.ipynb.')
    print('Zpráva: report/Olist_GUHA_zprava.pdf')
    print('Výsledky: outputs/results.json, outputs/ft.csv, outputs/cf.csv')


if __name__ == '__main__':
    main()
