# Olist — analýza objednávek

Python projekt pro analýzu objednávek brazilského tržiště Olist pomocí
Python API CleverMineru. Balíček stahuje a kontroluje zdrojová data, ověřuje
schémata a vazby a vytváří databázi SQLite s auditem. Analytický pohled
a dobývání znalostí zatím nejsou implementovány.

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
.venv/bin/olist-guha download
.venv/bin/olist-guha import
```

Příkazy spouštějte z adresáře `XDZDB`, případně předejte `--root /cesta/k/XDZDB`.
Kořen lze uvést před názvem příkazu i za ním. Import znovu sestaví
`data/olist.sqlite` a `outputs/quality.json`; kontrola vstupů proběhne před
nahrazením těchto výstupů. Příkazy lze spouštět také přes
`.venv/bin/python -m olist_project.cli`.

## Zdroj dat

Projekt používá [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce),
s licencí CC BY-NC-SA 4.0. Místní datovou sadu projektu označujeme `v1`.
Verzi zdrojového datasetu na Kaggle, původ, datum získání a SHA-256 archivu
i jednotlivých CSV uvádí `data/raw/source.json`. Kontrolní součty jsou
pevně svázané s vybranou zdrojovou verzí také v kódu.

Stažení nejprve zapisuje `.part` a archiv zveřejní až po ověření jeho hashe.
Z archivu se rozbalí pouze sedm hlavních tabulek a překlad kategorií;
geolokační tabulka se vynechává. Existující soubor s odlišným hashem se
nepřepisuje. Opakovaný příkaz použije již ověřený místní archiv a zachová
původní datum získání.

Pokud je nutné získat ZIP ručně, lze stejný archiv ověřit a importovat takto:

```bash
.venv/bin/olist-guha download --archive /cesta/k/olist-v1.zip
.venv/bin/olist-guha import
```

## Kontroly importu

| Tabulka | Zdrojové řádky | Klíč pracovní tabulky |
|---|---:|---|
| orders | 99 441 | order_id |
| customers | 99 441 | customer_id |
| order_items | 112 650 | order_id + order_item_id |
| products | 32 951 | product_id |
| sellers | 3 095 | seller_id |
| order_payments | 103 886 | order_id + payment_sequential |
| order_reviews | 99 224 | technický review_row_id |

CSV se načítají jako text; prázdné pole představuje chybějící hodnotu,
doslovné `NA` a `NULL` zůstávají textem. Načítání podporuje UTF-8 BOM,
který obsahuje překlad kategorií. Původní názvy sloupců i jejich pořadí
se kontrolují přesně, včetně zdrojového pravopisu `product_name_lenght`.

Původní textové hodnoty uchovává sedm SQLite tabulek `raw_*`. Do recenzí
se přidává pouze technické číslo řádku `review_row_id`. Pracovní tabulky
vrácené funkcí `load_dataset` odstraňují přesné kopie, normalizují klíče,
časy, státy a PSČ a slouží k dalšímu zpracování. PSČ zůstává pětimístným
textem; chybné časy a státy jsou neznámé a jejich počty zachycuje audit.
Časy nemají přiřazenou časovou zónu.

Konfliktní primární klíč, chybějící povinný klíč nebo neexistující odkaz
na rodiče import zastaví. Pořadové klíče se kontrolují až po normalizaci,
takže například `1` a `01` označují stejnou položku objednávky.

Ověřuje se šest vazeb: objednávka → zákaznický záznam; položka → objednávka,
produkt a prodejce; platba → objednávka; recenze → objednávka. Audit uvádí
také největší počet potomků a počet rodičů bez potomků. U zdrojových dat
všech šest vazeb prošlo, bez přesných kopií řádků.

`customer_id` identifikuje zákaznický záznam objednávky; `customer_unique_id`
umožňuje rozpoznat zákazníka napříč objednávkami. `review_id` není globálně
unikátní: zdroj obsahuje 814 opakovaných výskytů nad první výskyt každého ID.
Takové recenze se podle tohoto ID neslučují ani neodstraňují.

Audit `outputs/quality.json` pokrývá zdrojový import. Odvození finančních
a časových atributů, výběr recenze a analytické populace budou následovat
při sestavení analytického pohledu.

## Ověření

```bash
.venv/bin/python -m pytest -q
.venv/bin/python -m pip check
```

Testy používají malou relační databázi a místní ZIP, bez přístupu k síti.
Ověřují zejména konflikty klíčů, chybné vazby, poškozené soubory, zachování
původních textů a ochranu existujících vstupů.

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
