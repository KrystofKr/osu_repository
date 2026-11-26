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
| [olist/categories.py](olist/categories.py) | Populace, časové rozdělení a kategorizace. |
| [olist/mining.py](olist/mining.py) | Volání Python API CleverMineru, metriky a kontrolní období. |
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
- [ft.csv](outputs/ft.csv) a [cf.csv](outputs/cf.csv): přehledné výsledky obou úloh včetně časové kontroly.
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

## Co vysvětlit při obhajobě

1. **Zdroje a vazby.** Sedm tabulek a šest relací. Zákazník může mít více objednávek přes `customer_unique_id`, zatímco `customer_id` identifikuje záznam konkrétní objednávky.
2. **Přípravu dat.** Dvě položky a dvě platby se nespojí přímo do čtyř řádků. Nejprve se odděleně agregují. Peníze se počítají v celých centavos.
3. **Populace a kategorie.** Hlavní analýza zahrnuje i hodnocení před doručením. Hranice nákupů je 26. 5. 2018. Cenové kvartily vznikají jen z průzkumné části.
4. **4ft-Miner.** Base je počet objednávek splňujících podmínku i nízké skóre. Confidence je podíl nízkých skóre ve skupině. Lift tento podíl porovnává s celou populací.
5. **CF-Miner.** Base je velikost celé skupiny. RelMax vyjadřuje koncentraci v jednom pásmu doručení. Rozdíl proti referenci se měří v procentních bodech.
6. **Kontrolu a omezení.** V pozdějším období se vyhodnocují stejné podmínky. Vztah není příčina ani předpověď při nákupu.

## Dosažené výsledky

4ft-Miner používá hlavní `P_review.discovery`, 76 644 objednávek. Při
Base ≥ 100, confidence ≥ 25 % a lift ≥ 1,5 nalezl **294 pravidel**.
CF-Miner používá `P_delivery.discovery`, 77 206 objednávek. Při Base ≥ 300,
RelMax ≥ 70 % a převaze ≥ 15 procentních bodů našel **jednu skupinu**.

| Příklad | Discovery | Control |
|---|---|---|
| Zpoždění alespoň 8 dní | 2 098 nízkých skóre z 2 624 objednávek, 79,95 %. Reference 13,59 %. | 107 z 157, 68,15 %. Reference 9,67 %. Všechny prahy splněny. |
| Zákazník RJ a všechny položky od prodejců ze stejného státu | 501 z 692 objednávek do 7 dní, 72,40 %. Reference 27,08 %. | 203 z 252, 80,56 %. Reference 50,81 %. Base 300 nesplněno. |

Všechny původní prahy na kontrole splnilo 19 FT pravidel a žádná CF skupina.
Pravidla zůstávají v úplných výsledcích a objednávky se tím nevyřazují.

Při omezení recenzí na odpovědi až po doručení zůstane v celém exportu
ze zpoždění 8+ dní pouze 76 z 2 781 objednávek. Podíl nízkých skóre se změní
z 79,29 % na 30,26 % změnou složení skupiny. Známky se nemění.
Proto je tento přísnější výběr pouze doplňkovým srovnáním.

## Platnost a ověření

Výsledky popisují historické doručené objednávky nad finálním exportem.
Skutečné zpoždění není při nákupu známé. Časová kontrola porovnává nákupní
kohorty, není backtestem informací dostupných k danému dni. Chybějící
recenze neznamená spokojenost. Překrývající se pravidla nejsou nezávislé
objevy a prahy nejsou testem statistické významnosti po hledání podmínek.

Testy ověřují data, agregace, časové dělení, metriky obou skutečných minerů,
exporty a generování zprávy:

```bash
.venv/bin/python -m pytest -q
```

Zdroj: [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce),
licence CC BY-NC-SA 4.0. Původ a SHA-256 jsou v `data/raw/source.json`.
Dobývání používá výhradně [Python API CleverMineru](https://www.cleverminer.org/doc/index.html).
Písma DejaVu Sans a jejich licence jsou v `report/assets/`.
