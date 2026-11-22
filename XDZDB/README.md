# Olist — analýza objednávek

Python projekt pro analýzu objednávek brazilského tržiště Olist pomocí
Python API CleverMineru. Balíček stahuje a kontroluje zdrojová data, ověřuje
schémata a vazby a vytváří databázi SQLite s auditem. Analytický pohled
obsahuje jeden řádek na přijatou objednávku a 33 datových atributů.
Dobývání znalostí zatím není implementováno.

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
.venv/bin/olist-guha prepare
.venv/bin/olist-guha notebook
```

Příkazy spouštějte z adresáře `XDZDB`, případně předejte `--root /cesta/k/XDZDB`.
Kořen lze uvést před názvem příkazu i za ním. Příkaz `import` sestaví pouze
zdrojovou vrstvu `raw_*`; `prepare` navíc vytvoří analytický pohled,
pět CSV pohledů v `data/processed/`, kategorizaci a rozšířený audit. Oba příkazy znovu sestaví
`data/olist.sqlite` a `outputs/quality.json` po kontrole vstupů.
Pro obnovení všech dosavadních datových výstupů použijte `prepare`.
Příkazy lze spouštět také přes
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

## Analytický pohled

Příkaz `prepare` provede také zdrojové kontroly. Položky obohatí o produkt,
prodejce a stát zákazníka validovanými vazbami many-to-one. Položky a platby
agreguje samostatně na `order_id`; vybranou recenzi připojí až potom.
Výsledná tabulka `orders_analytical` má unikátní index `order_id`.

33 atributů popisuje stav a datum nákupu, stát zákazníka, časové intervaly,
počty a hodnoty položek, kategorie, hmotnost a objem zboží, fotografie,
mezistátní zasílání, platby a hodnocení. Identifikátory, původní časy,
celočíselné částky v centavos a příznaky kvality jsou další technické sloupce.

Peněžní částky se převádějí přes `Decimal` na celé centavos. Nečíselné,
nekonečné a necelé centavos se odmítají. Záporná cena nebo dopravné položky
vyřadí celou objednávku do evidované karantény. Záporná platba je neznámá.
Součty a další agregáty vyžadující úplné podklady jsou při neúplnosti neznámé.
Žádný platební záznam znamená počet 0 a neznámou částku. Nula fotografií
a nula splátek jsou platné; hmotnost a rozměry musí být kladné.

Hlavní kategorie a typ platby vycházejí z největšího součtu příslušných částek;
shodu řeší lexikograficky nejmenší původní kód. Finanční audit porovnává
součty před a po agregaci úplných objednávek. Známé dílčí částky neúplných
objednávek eviduje samostatně, aniž by je vydával za úplnou cenu objednávky.

Recenze se vybírá jako poslední podle známého času odpovědi, poté ID recenze
a kanonického zápisu původních polí. Teprve vybraný záznam se kontroluje:
skóre musí být celé číslo 1–5. Neplatná poslední recenze se nenahrazuje starší.
Skóre 1–2 dává `low_rating=ano`, 3–5 `ne`; neznámé skóre zůstává neznámé.

Dny jsou rozdíly kalendářních dat, schválení platby se počítá v přesných
hodinách. Záporné intervaly jsou neznámé; zpoždění vůči slibu zůstává
podepsané, protože záporná hodnota znamená dřívější doručení. Slib v den
nákupu je platný i při půlnoci před přesným časem nákupu. Doba do recenze
vyžaduje odpověď ve stejném okamžiku doručení nebo později.

Audit rozlišuje chybějící záznamy, neúplné částky, nesoulad plateb větší než
jedno centavo a časové rozpory. Příznaky kvality se překrývají a samy o sobě
nevyřazují celé objednávky. Zdrojový export dal 99 441 řádků bez karantény;
součty cen 1 359 164 370 a dopravného 225 190 954 centavos se zachovaly přesně.

## Analytické otázky a populace

Připravená data budou podkladem pro dvě úlohy CleverMineru:

- Které kombinace 1–3 vlastností objednávky souvisejí s hodnocením 1–2
  hvězdičky při alespoň 100 společných případech, confidence alespoň 0,25
  a lift alespoň 1,5? Úloha používá `P_review` a pevný cíl `low_rating=ano`.
- Které skupiny vymezené 1–2 vlastnostmi mají nejméně 300 doručených
  objednávek, alespoň 70 % případů v jediném pásmu doby doručení a alespoň
  o 15 procentních bodů více než referenční `P_delivery` daného období?
  Cílem je `delivery_band`.

`P_delivery` vyžaduje stav `delivered`, známý nákup a doručení a nezápornou
dobu doručení. Hlavní `P_review` navíc vyžaduje platné vybrané skóre 1–5
a známý slib s nezáporným kalendářním intervalem. Zahrnuje také odpovědi
před doručením, které mohou vyjadřovat nespokojenost během čekání.
Doplňková `P_review_after_delivery` přidává podmínku odpovědi při doručení
nebo později a slouží ke srovnání vlivu tohoto časového filtru.
Audit zaznamenává zbývající a odebrané objednávky po každém filtru.

| Populace | Celkem | Průzkumná část | Kontrolní část |
|---|---:|---:|---:|
| P_delivery | 96 470 | 77 206 | 19 264 |
| P_review | 95 824 | 76 644 | 19 180 |
| P_review_after_delivery | 91 171 | 72 359 | 18 812 |

Časová hranice je první datum nákupu zahrnující alespoň 80 % `P_delivery`.
Ve zdrojových datech vychází `2018-05-26`. Nákupy včetně tohoto dne patří
do `discovery`, pozdější do `control`; všechny populace používají stejné datum.
Nákupy jednoho dne se nerozdělují. Prázdná kontrola je v metadatech
označena jako nedostupná a nevytvářejí se pro ni smyšlené metriky.
Souhrnná `stability_available` se týká hlavních `P_delivery` a `P_review`;
dostupnost doplňkové kontroly je uvedena zvlášť ve `stability_by_population`.

`review_timing` rozlišuje `before_delivery`, `at_or_after_delivery`
a `Missing` podle přesných časů odpovědi a doručení. Při rovnosti časů
patří recenze do druhé kategorie. Neznámý čas se nedoplňuje. Příznak
`review_before_delivery` eviduje časovou souvislost a sám nedokazuje chybu
recenze. `review_lag_days` nadále vyjadřuje pouze nezápornou dobu od doručení
k odpovědi; u odpovědi před doručením je neznámý.

## Zmrazená kategorizace

Kvartily ceny a pět nejčetnějších známých kategorií se učí pouze z průzkumné
`P_delivery`. Funkce `fit_categories` vrací parametry, `transform_categories`
je používá beze změny také na kontrolních datech. `outputs/categories.json`
obsahuje časovou hranici, počty, pořadí kategorií a přesné hranice intervalů.

| Atribut | Pásma |
|---|---|
| delivery_band | 0–7, 8–14, 15–21, 22+ kalendářních dnů |
| delay_band | před slibem, v den slibu, zpoždění 1–3, 4–7, 8+ dnů |
| goods_value_band | kvartily; hranice 45,9 / 86,9 / 149,9 BRL |
| freight_ratio_band | 0–10 %, nad 10–20 %, nad 20–30 %, nad 30 % |
| item_count_band | 1, 2, 3+ položek |
| seller_count_band | 1, 2+ prodejců |
| installments_band | 0–1, 2–3, 4–6, 7+ splátek |
| cross_state_band | žádná, část nebo všechny položky z jiného státu |
| main_category_group | pět nejčetnějších kategorií, Other, Missing |

Intervaly zahrnují pravou hranici. Shodné cenové hrany se odstraňují;
konstantní cena vytváří jediné známé pásmo. Při samých neznámých cenách
v průzkumné části metadata uvádějí nulový počet cen pro učení a žádné naučené
hrany. Chybějící vysvětlující hodnota má kategorii `Missing`; chybějící cíl
zůstává neznámý. Neznámé hodnocení se nedoplňuje jako spokojenost.
Původní kódy `Other`, `Missing` a kódy začínající `raw:` se při zachování
mezi hlavními kategoriemi escapují prefixem `raw:`, aby nekolidovaly s popisky.

SQLite obsahuje `orders_analytical`, `orders_categorized` a views
`P_delivery`, `P_review` a `P_review_after_delivery`. Jejich obsah odpovídá pěti stejnojmenným CSV
exportům (`orders.csv` odpovídá `orders_analytical`). Analytický pohled
obsahuje příznaky `delivery_eligible`, `review_eligible`,
`review_after_delivery_eligible` a kategorii `review_timing`;
kategorizovaný pohled navíc časovou kohortu a pásma.

Pro načítání kategorií z CSV použijte explicitní čtečku, která zachová
číselné názvy jako `1`, `2` nebo skóre `5` ve formě textu:

```python
from pathlib import Path
from olist_project.features import read_categorized_csv

delivery = read_categorized_csv(Path("data/processed/P_delivery.csv"))
```

## Interaktivní průzkum

Po příkazu `prepare` vytvoří a skutečně provede příkaz `notebook` soubor
`notebooks/analysis.ipynb`. Používá Python aktuálního projektového prostředí;
kernel a jeho pracovní soubory drží v `.notebook-runtime/`. Při ručním
otevření notebooku zvolte Python z `.venv`.

Notebook ukazuje zdrojová schémata a počty, šest vazeb, finanční kontrolu,
výběr populací a časovou hranici. Průzkumné tabulky a grafy používají
výhradně `discovery`: rozdělení skóre a doby doručení, nízká hodnocení
podle zpoždění, ceny a poměru dopravného, mediány doručení podle státu
a porovnání mezistátního zasílání. Každý podíl a medián má uvedený počet
platných pozorování. Chybějící jmenovatel zůstává nedostupný.

Změňte buňku `selected_state = None` například na `selected_state = "SP"`
a proveďte znovu následující buňky. Filtr nemění uložené cenové hranice
ani členství v časových kohortách. Prázdný výběr má nulové četnosti,
nedostupné podíly a nevykresluje grafy bez pozorování.
Stejný průzkum lze provést příkazem:

```bash
.venv/bin/olist-guha notebook --state SP --output .cache/analysis-SP.ipynb
```

Samostatná diagnostika na konci notebooku nezávisí na filtru státu.
V `outputs/diagnostics.json` porovnává pro `all`, `discovery` a `control`
hlavní `P_review` s doplňkovou `P_review_after_delivery`. `before_filter_n`
je počet hlavní populace, `retained_n` počet doplňkové a `excluded_n`
jejich rozdíl; tyto objednávky zůstávají v hlavní analýze. U každého pásma
zpoždění uvádí počty, zachovaný podíl a zastoupení skóre 1–2 ve všech třech
skupinách. Uvádí také rozpad `review_timing` a samostatné počty bez platného
skóre či slibu před sestavením hlavní populace. Kontrolní období
zde slouží pouze k popisu výběru, nikoli k hledání hypotéz či změně prahů.

V celém exportu má zpoždění 8+ dnů 2 781 hodnocených doručených objednávek,
které hlavní `P_review` všechny zachovává; doplňkový časový filtr ponechá
jen 76 (2,73 %). Podíl nízkých skóre je v hlavní skupině 79,29 %, v doplňkové
30,26 %. V samotném `discovery` má hlavní pásmo 8+ dnů 2 624 objednávek,
doplňkové jen 68. Časový filtr mění složení skupiny, nikoli známky zákazníků.
Průzkumný graf zpoždění používá hlavní populaci a tabulka vedle něj ukazuje
doplňkové počty i podíly. Závěry nadále popisují doručené objednávky
s dostupným vybraným skóre a potřebnými termíny, nikoli všechny zákazníky.

Příkaz uloží notebook až po úspěšném provedení všech kódových buněk.
Při selhání zůstává rozpracovaný výstup v `.notebook-runtime/failed-analysis.ipynb`
a dřívější dokončený notebook se nepřepíše.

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
