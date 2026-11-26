# Olist: hodnocení objednávek a doba doručení

**Začněte souborem [analysis.ipynb](analysis.ipynb).** Je v něm celý postup
od sedmi zdrojových tabulek po výsledky 4ft-Mineru, CF-Mineru a závěrečnou zprávu.
Jednotkou analýzy je jedna objednávka. Hledáme popisné souvislosti.

## Spuštění

Z kořene `XDZDB` s Pythonem 3.12:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py
```

Příkaz provede všechny buňky a uloží jejich výstupy přímo do notebooku.
Chybějící zdrojová data stáhne a ověří. Pro místní archiv lze použít
`run.py --archive /cesta/olist-v1.zip`.

Notebook můžete také otevřít v editoru s podporou Jupyteru a provádět buňky
shora dolů. Zvolte Python z `.venv`. Parametry obou úloh jsou v jedné buňce
`config`. Filtr `selected_state` mění pouze interaktivní průzkum.

## Kde co najít

```text
XDZDB/
├── README.md
├── requirements.txt
├── analysis.ipynb       # hlavní postup analýzy
├── run.py               # spuštění celého notebooku
├── olist/               # pomocný Pythonový kód
│   ├── __init__.py      # označení Pythonového balíčku
│   ├── source.py        # zdroje a soubory
│   ├── prepare.py       # čištění a objednávkový pohled
│   ├── categories.py    # populace a kategorie
│   ├── mining.py        # CleverMiner a kontrolní metriky
│   ├── plots.py         # průzkum a grafy
│   └── report.py        # sestavení PDF
├── data/                # původní data, pohled a SQLite
├── outputs/             # results.json, ft.csv a cf.csv
├── figures/             # obrázky výsledků a ER diagram
├── report/              # šablona, text zprávy, PDF a písma
└── tests/               # testy dat a minerů
```

| Soubor | Úloha |
|---|---|
| [analysis.ipynb](analysis.ipynb) | Hlavní postup, vysvětlení, grafy a skutečné spuštění minerů. |
| [olist/prepare.py](olist/prepare.py) | Načtení a kontrola tabulek, oddělené agregace, poslední recenze a 33 atributů. |
| [olist/categories.py](olist/categories.py) | Analytické populace a kategorizace atributů. |
| [olist/mining.py](olist/mining.py) | Volání Python API CleverMineru a kontrola metrik. |
| [olist/plots.py](olist/plots.py) | Průzkumné souhrny, výběr příkladů a grafy. |
| [olist/source.py](olist/source.py) | Získání a ověření zdrojů, čtení a zápis JSON. |
| [olist/report.py](olist/report.py) | Uložení výstupů, doplnění šablony a vytvoření PDF. |
| [run.py](run.py) | Provedení stejného notebooku z příkazové řádky. |

Pro pochopení analýzy čtěte notebook a podle potřeby první tři pomocné
soubory. Sazbu PDF ani stahování dat není nutné studovat před čtením výsledků.

## Výstupy

- [Závěrečné PDF](report/Olist_GUHA_zprava.pdf): 14 stran A4 v osmi kapitolách podle zadání.
- `data/olist.sqlite`: sedm původních tabulek, analytický a kategorizovaný pohled.
- `data/orders.csv`: jediný kategorizovaný datový pohled, 99 441 objednávek a 33 datových atributů plus technické sloupce a pásma.
- [ft.csv](outputs/ft.csv) a [cf.csv](outputs/cf.csv): přehledné výsledky obou úloh.
- [results.json](outputs/results.json): úplné nálezy, parametry, audit a metriky.
- `figures/`: šest obrázků pro notebook a zprávu.

Populace `P_delivery`, `P_review` a doplňková `P_review_after_delivery`
jsou filtry stejného pohledu. V SQLite jsou dostupné jako views.
Veškeré formulace zprávy upravuje [template.md](report/template.md).
Hodnoty a tabulky do ní doplní Jinja2. Standardní běh vytvoří PDF.
Značky `{{ ... }}` vkládají hodnoty, značky `{% ... %}` řídí podmínky a opakování řádků.
Vyplněný textový soubor `report/report.md` lze přidat volitelně:

```bash
.venv/bin/python run.py --markdown
```

Stav `complete` v `results.json` označuje dokončený výpočet,
`running` nebo `failed` nedokončený výpočet.

## Dosažené výsledky

Obě úlohy používají celé své způsobilé populace. Cenové kvartily a pět
nejčetnějších kategorií určujeme ze všech doručených objednávek v `P_delivery`.

4ft-Miner používá celé `P_review`, 95 824 objednávek. Při
Base ≥ 100, confidence ≥ 25 % a lift ≥ 1,5 nalezl **316 pravidel**.
CF-Miner používá celé `P_delivery`, 96 470 objednávek. Při
Base ≥ 300, RelMax ≥ 70 % a převaze ≥ 15 procentních bodů našel **2 skupiny**.

| Úloha a příklad | Velikost skupiny | Výsledek | Reference |
|---|---:|---|---|
| AO1: zpoždění alespoň 8 dní | 2 781 | 2 205 nízkých skóre, 79,29 % | 12,81 % nízkých skóre v P_review |
| AO2: všechny položky od prodejců ze stejného státu jako zákazník a stát zákazníka RJ | 944 | 704 doručení v pásmu 0-7 dnů, 74,58 % | 31,82 % ve stejném pásmu v P_delivery |
| AO2: všechny položky od prodejců ze stejného státu jako zákazník a alespoň dva různí prodejci | 341 | 252 doručení v pásmu 0-7 dnů, 73,90 % | 31,82 % ve stejném pásmu v P_delivery |

Při omezení recenzí na odpovědi až po doručení zůstane v celém exportu
ze zpoždění 8+ dní pouze 76 z 2 781 objednávek. Podíl nízkých skóre se změní
z 79,29 % na 30,26 % změnou složení skupiny. Známky se nemění.
Proto je tento přísnější výběr pouze doplňkovým srovnáním.

## Platnost a ověření

Výsledky popisují historické doručené objednávky nad finálním exportem.
Skutečné zpoždění není při nákupu známé. Platnost výsledků na nových
objednávkách nebyla ověřena. Chybějící recenze neznamená spokojenost.
Překrývající se pravidla nejsou nezávislé
objevy a prahy nejsou testem statistické významnosti po hledání podmínek.

Testy ověřují data, agregace, celé analytické populace, metriky obou skutečných minerů,
exporty a generování zprávy:

```bash
.venv/bin/python -m pytest -q
```

Zdroj: [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce),
licence CC BY-NC-SA 4.0. Původ a SHA-256 jsou v `data/raw/source.json`.
Dobývání používá výhradně [Python API CleverMineru](https://www.cleverminer.org/doc/index.html).
Písma DejaVu Sans a jejich licence jsou v `report/assets/`.
