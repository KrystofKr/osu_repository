# Olist — analýza objednávek

Python projekt pro analýzu objednávek brazilského tržiště Olist pomocí
Python API CleverMineru. Balíček zatím poskytuje základní příkazové rozhraní
s nápovědou a verzí; import dat a analytické úlohy nejsou implementovány.

## Instalace

Projekt vyžaduje Python 3.12. Z adresáře `XDZDB` spusťte:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
.venv/bin/python -m pip install --no-deps --no-build-isolation -e .
.venv/bin/python -m pip check
```

`pyproject.toml` deklaruje balíček a jeho přímé závislosti.
`requirements.lock` obsahuje přesné verze ověřeného prostředí pro Python 3.12
na Linuxu, včetně vývojových a sestavovacích nástrojů.

## Spuštění

```bash
.venv/bin/olist-guha --help
.venv/bin/olist-guha --version
.venv/bin/python -m olist_project.cli --help
```

## Soubory projektu

- `src/olist_project/` obsahuje verzované zdrojové soubory balíčku.
- `.venv/` obsahuje lokální interpret a instalované knihovny. Lze jej znovu
  vytvořit z instalačních příkazů.
- `data/raw/`, `data/processed/` a databáze v `data/` jsou určeny pro vstupní
  data a odvozené datové vrstvy. CSV, ZIP, rozpracovaná stažení a databáze
  se neukládají do Gitu; manifest původu `data/raw/source.json` je verzovatelný.
- `outputs/` je určen pro výsledky analýz a `report/` pro zprávu.

Příprava dat používá pandas a SQLite. Dobývání znalostí bude provádět
CleverMiner procedurami `4ftMiner` a `CFMiner`.
