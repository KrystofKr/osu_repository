# Olist — analýza objednávek

Python projekt pro analýzu objednávek brazilského tržiště Olist pomocí
Python API CleverMineru. Balíček stahuje a kontroluje zdrojová data, ověřuje
schémata a vazby a vytváří databázi SQLite s auditem. Analytický pohled
obsahuje jeden řádek na přijatou objednávku a 33 datových atributů.
Asociační pravidla pro nízká hodnocení vyhledává a ověřuje procedura
`4ftMiner`. Skupiny objednávek s odlišným rozdělením doby doručení
vyhledává a ověřuje procedura `CFMiner`.
Společný běh znovu připraví data, ověří nalezené podmínky na kontrolní
kohortě a uloží konfiguraci i výsledky pod společným identifikátorem.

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
.venv/bin/olist-guha mine-ft
.venv/bin/olist-guha mine-cf
.venv/bin/olist-guha run
.venv/bin/olist-guha run --no-documents
```

Příkazy spouštějte z adresáře `XDZDB`, případně předejte `--root /cesta/k/XDZDB`.
Kořen lze uvést před názvem příkazu i za ním. Příkaz `import` sestaví pouze
zdrojovou vrstvu `raw_*`; `prepare` navíc vytvoří analytický pohled,
pět CSV pohledů v `data/processed/`, kategorizaci a rozšířený audit. Oba příkazy znovu sestaví
`data/olist.sqlite` a `outputs/quality.json` po kontrole vstupů.
Pro obnovení všech dosavadních datových výstupů použijte `prepare`.
Pro úplnou aktuální analýzu včetně obou minerů, kontroly a notebooku použijte
`run`; `--no-documents` vynechá provedení notebooku.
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

Připravená data jsou podkladem pro dvě úlohy CleverMineru:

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
Ruční spouštění buněk pouze zobrazuje průzkum a nepřepisuje projektové výstupy.
Příkaz `notebook` ukládá diagnostiku až po úspěšném provedení všech buněk.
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

## Asociační pravidla pro nízká hodnocení

Analytická otázka zní: které kombinace 1–3 vlastností objednávky souvisejí
s hodnocením 1–2 hvězdičky při alespoň 100 společných výskytech,
confidence alespoň 25 % a liftu alespoň 1,5?

Po přípravě dat spusťte:

```bash
.venv/bin/olist-guha mine-ft
# Vlastní konfigurace, relativně ke kořeni projektu:
.venv/bin/olist-guha mine-ft --config config/analysis.yaml
```

Stejný běh lze spustit z Pythonu:

```python
from pathlib import Path
from olist_project.mining import run_ft

result = run_ft(Path.cwd())  # aktuální adresář je XDZDB
print(result["population_n"], result["rule_count"])
print(result["rules"][0]["condition"])
```

Konfigurace `config/analysis.yaml` deklaruje hlavní `P_review`, kohortu
`discovery`, numerickou toleranci `1e-12` a kvantifikátory
`Base: 100`, `conf: 0.25`, `aad: 0.50`. Používá sedm atributů:
`delay_band`, `goods_value_band`, `freight_ratio_band`, `item_count_band`,
`seller_count_band`, `main_category_group` a `cross_state_band`.
Podmínka je konjunkce, každý použitý atribut vybírá právě jednu kategorii.
Následek je vždy `low_rating=ano`. Skóre recenze ani čas jejího vyplnění
nejsou vysvětlujícími atributy.

Hledání provádí [Python API CleverMineru](https://www.cleverminer.org/doc/index.html)
procedurou `4ftMiner`, s atributy typu `subset` a pevným následkem typu
`one`. Podmínky se čtou ze strukturovaných výsledků API. Text pravidla
slouží jen k zobrazení; program jej nerozebírá. Pandas nezávisle ověřuje
četnosti již nalezených pravidel. Volba `aad=0.50` znamená `lift−1 >= 0.50`.
Ukazatel průběhu je vypnutý kvůli opakovanému přesměrování logu v jednom
procesu a knihovní cache výsledků se nepoužívá.

Vstupem hledání je pouze hlavní průzkumná populace: **76 644 objednávek**
nakoupených nejpozději 26. 5. 2018, z toho **10 417** s nízkým skóre
(13,59 %). Recenze před doručením zůstávají zahrnuté. Kontrolních 19 180
objednávek se do mineru nepředává. Příkaz ověřuje shodu počtů, kategorií
a časové hranice s metadaty vytvořenými při `prepare`.

Skutečný běh CleverMineru 1.2.8 nalezl **294 pravidel**: 6 s jednou
vlastností, 77 se dvěma a 211 se třemi. Jde o překrývající se skupiny,
jejichž počty objednávek nelze sčítat.

Například pravidlo `delay_band=late_8_plus => low_rating=ano` má tuto
čtyřpolní tabulku v průzkumné populaci:

| Skupina | Nízké skóre (`ano`) | Ostatní platná skóre (`ne`) |
|---|---:|---:|
| Zpoždění alespoň 8 dní | a = 2 098 | b = 526 |
| Ostatní objednávky | c = 8 319 | d = 65 701 |

Z tabulky vyplývá:

- **Base = a = 2 098**: počet objednávek splňujících podmínku i následek.
  Velikost celé skupiny je `a+b = 2 624`.
- **Confidence = a/(a+b) = 79,95 %**: podíl nízkých skóre ve skupině.
- **Support = a/N = 2,74 %**: podíl společných výskytů v celé populaci.
- **Reference = (a+c)/N = 13,59 %**: podíl nízkých skóre v celé populaci.
- **Lift = confidence/reference = 5,88**: poměr podílu ve skupině vůči
  celkové referenci. `aad = lift−1 = 4,88`.

Confidence není přesnost predikčního modelu. Pravidla popisují souvislosti
v minulých objednávkách, pro něž je doručení už známé; neprokazují příčinu
nízkého skóre. Část recenzí vznikla před skutečným doručením. Výsledky
jsou samostatně vyhodnoceny také na pozdější kontrolní kohortě. Splnění
původních prahů na kontrole uvádí `control.stable_thresholds`; výběr
v průzkumných datech sám tuto vlastnost nezaručuje.

Příkaz ukládá úplné výsledky:

- `outputs/ft.json`: podmínky a následky, všechny čtyři četnosti,
  přepočtené metriky i původní knihovní kvantifikátory. Obsahuje také
  konfiguraci API, definici populace, časovou hranici, verze knihoven,
  časy běhu a SHA-256 vstupního CSV, kategorií, konfigurace a manifestu.
- `outputs/ft.csv`: plochý export všech pravidel. `condition` a `conclusion`
  jsou JSON objekty; `a`, `b`, `c`, `d` mají samostatné sloupce.
- `outputs/ft.log`: skutečný textový výstup knihovny a počet ověřených pravidel.

Každé pravidlo musí mít přesně stejné čtyři četnosti jako CleverMiner.
Metriky `base`, `rel_base`, `conf` a `aad` se porovnávají s nezávislým
přepočtem a znovu se kontrolují prahy. Při neshodě příkaz skončí chybou
a zachová předchozí dokončené výstupy; dostupný log selhání uloží do
`.cache/ft-failed.log`. Úspěšný běh bez pravidel vytvoří prázdný seznam
v JSON a CSV se záhlavím. Vstup bez požadované cílové kategorie `ano`
není podporován knihovnou a příkaz jej odmítne s vysvětlením.

## Skupiny s odlišnou dobou doručení

Druhá analytická otázka zní: které skupiny alespoň 300 doručených objednávek
mají alespoň 70 % případů v jediném pásmu doby doručení a o alespoň
15 procentních bodů více než celá průzkumná populace ve stejném pásmu?

Po přípravě dat spusťte:

```bash
.venv/bin/olist-guha mine-cf
.venv/bin/olist-guha mine-cf --config config/analysis.yaml
```

Z Pythonu lze zavolat `run_cf(Path.cwd())` z modulu `olist_project.mining`,
stejně jako `run_ft` u první otázky. Oba příkazy podporují `--root`.
K hledání používají vlastní příslušnou populaci a vždy pouze `discovery`.

Sekce `cf` v `config/analysis.yaml` deklaruje populaci `P_delivery`,
kvantifikátory `Base: 300`, `RelMax: 0.70` a podmínku délky 1–2 vlastností.
Použité atributy jsou `customer_state`, `main_category_group`,
`goods_value_band`, `item_count_band`, `seller_count_band` a `cross_state_band`.
Cílem je `delivery_band` s explicitním pořadím pásem **0–7, 8–14, 15–21, 22+ dní**.
Skutečná doba doručení ani její kategorizace nesmí být vysvětlujícím atributem.
Horní `population: P_review` v konfiguraci nadále patří první otázce.

`CFMiner` hledá přes Python API podmínky s dostatečnou velikostí a dominantním
pásmem. `RelMax` je největší podíl některého pásma ve skupině.
**Base zde znamená celou skupinu**, nikoli pouze počet v dominantním pásmu.
Četnosti z `get_hist` se spojují s názvy z `get_dataset_category_list`;
program nepředpokládá pořadí vrácených indexů. Nepřítomná deklarovaná pásma
se doplní nulami. Při shodě maxim se zvolí první pásmo v deklarovaném pořadí.

Následně se pro nalezené podmínky nezávisle přepočítají histogramy, podíly
a shoda knihovních metrik `base`, `rel_base`, `max` a `rel_max`. Zvlášť se
vyhodnotí rozdíl mezi dominantním podílem skupiny a podílem stejného pásma
v celé průzkumné `P_delivery`. Nastavení `min_difference: 0.15` požaduje
rozdíl alespoň 15 procentních bodů; tolerance se uplatňuje na podíly.
Tento dodatečný výběr nastavuje `selected` a nemaže původní nálezy knihovny.
Zpřísnění rozdílu tedy může snížit počet vybraných skupin, aniž změní
počet nálezů `CFMineru`.

Skutečný běh nad **77 206** průzkumnými doručenými objednávkami nalezl
**jednu skupinu**, která splnila také následný rozdíl. Kontrolních 19 264
objednávek nebylo použito pro hledání ani výpočet reference.
Podmínka je `customer_state=RJ & cross_state_band=none`: zákazník ve státě
Rio de Janeiro a všechny položky od prodejců ze stejného státu.

| Doba doručení | Počet ve skupině | Podíl ve skupině | Podíl v celé průzkumné populaci |
|---|---:|---:|---:|
| 0–7 dní | 501 | 72,40 % | 27,08 % |
| 8–14 dní | 155 | 22,40 % | 39,75 % |
| 15–21 dní | 18 | 2,60 % | 18,91 % |
| 22+ dní | 18 | 2,60 % | 14,26 % |

Celá skupina má `Base = 692`. Dominantní pásmo je 0–7 dní a jeho podíl
je oproti celkové referenci vyšší o **45,32 procentního bodu**.
Jde o popis historické skupiny, nikoli záruku doručení konkrétní objednávky.
Na kontrolní kohortě má stejná podmínka 252 objednávek, z nichž 203
(80,56 %) patří do původního pásma 0–7 dní. Celková kontrolní reference
je 50,81 % a rozdíl činí 29,74 procentního bodu. Relativní podmínky zůstaly
splněné, ale velikost 252 nesplňuje původní `Base >= 300`.

Výsledky obsahují všechny nálezy, včetně případných `selected=false`:

- `outputs/cf.json`: úplné histogramy a podíly skupin i celé reference,
  dominantní pásmo, rozdíl v procentních bodech, `selected`, původní knihovní
  četnosti a kvantifikátory. Metadata uchovávají populaci, konfiguraci,
  pořadí pásem, verze, časy a SHA-256 vstupů stejně jako první úloha.
- `outputs/cf.csv`: tabulkový export s metrikami; podmínka, histogramy
  a podíly jsou JSON objekty s názvy kategorií. Nové CSV exporty používají
  UTF-8 a konce řádků LF.
- `outputs/cf.log`: skutečný výstup knihovny, počet nálezů a vybraných skupin.

Nulový nález je dokončený běh s prázdným seznamem a záhlavím CSV.
Při selhání kontroly zůstanou předchozí výsledky zachované; dostupný log
selhání se uloží do `.cache/cf-failed.log`.

## Výběr příkladů a grafy

Společný `run` ukládá `outputs/presentation.json`: nejvýše tři příklady
z každé úlohy, pravidla výběru, zdrojové hashe, tabulky pro grafy a přehled
obrázků. Úplných 294 FT pravidel a celý výstup CF zůstávají v původních
výsledkových souborech. Výběr nevytváří nové hypotézy ani nemění prahy.

FT příklady se řadí podle kratší podmínky, vyšší Base, vyššího liftu a
kanonické podmínky. Téměř totožné skupiny s Jaccardovou shodou nad 0,95
se nepřidávají; porovnávají se celé skupiny podmínky, nikoli jen nízká skóre.
CF příklady pocházejí pouze z `selected=true`; přednost má kratší podmínka
a větší skupina. Kontrolní metriky se do pořadí ani překryvu nezapočítávají.

Současný výběr FT tvoří zpoždění 8+ dní, dvě položky a zpoždění 4–7 dní.
U dvou položek klesne confidence z 25,92 % na 23,20 %, takže na kontrole
nesplní původní hranici 25 %, přestože splní Base i lift. Tento příklad
zůstává prezentovaný, protože se nevybírá podle příznivého výsledku kontroly.
CF má jeden vybraný příklad RJ se všemi položkami ze stejného státu;
počet tři je maximum, nikoli požadavek na počet nálezů.

| Soubor v `figures/` | Obsah a populace |
|---|---|
| `overview.png` | Skóre v P_review.discovery a doručení v P_delivery.discovery |
| `delay_rating.png` | Podíl nízkých skóre podle zpoždění v P_review.discovery, včetně četností |
| `price_freight.png` | Nízká skóre podle ceny v BRL a poměru dopravného v P_review.discovery |
| `states.png` | Medián doručení v kalendářních dnech a známé četnosti v P_delivery.discovery |
| `cf_histogram.png` | CF skupiny proti celé P_delivery.discovery; při nulovém výběru vysvětlující obrázek |
| `er_diagram.png` | Sedm zdrojových tabulek a šest vazeb nad celým exportem |

PNG obsahují identifikátor běhu, populaci a období také v metadatech.
ER diagram ukazuje pozorovaná maxima potomků, nikoli obecná obchodní
omezení: položek bylo nejvýše 21, plateb 29 a recenzí 3. Vazba
customers→orders přes `customer_id` je v exportu 1:1; opakovaného zákazníka
určuje `customer_unique_id`.

Notebook zachovává měnitelný filtr pro průzkum a doplňuje již nalezené
globální příklady, čtyřpolní tabulky, CF histogram a kontrolní metriky.
Filtr státu nemění předem vybranou prezentaci minerů. Čtení kontroluje
identitu běhu, vstupní hashe i obrázky; při zastaralých podkladech zobrazí
pokyn k novému `run`. Společný běh navíc ověřuje, že provedený notebook
opravdu načetl příklady právě zveřejňovaného běhu.

## Společný běh a kontrolní kohorta

```bash
.venv/bin/olist-guha run
.venv/bin/olist-guha run --no-documents
.venv/bin/olist-guha run --config config/analysis.yaml --root /cesta/k/XDZDB
```

Předpokladem jsou ověřené zdrojové CSV a manifest z příkazu `download`.
Běh provede import a agregace, odvození populací, časové rozdělení,
kategorizaci, oba skutečné minery, kontrolní výpočty, diagnostiku výběru
recenzí, výběr příkladů a šest grafických souborů. Standardně také vytvoří
a skutečně provede notebook s průzkumem a výsledky obou úloh.
`--no-documents` nastaví `notebook_executed=false`; starší notebook
se při této volbě neaktualizuje a nepatří k novému běhu. PDF zpráva dosud
není implementována.

Parametr `split_fraction` se použije už při přípravě dat. Časovou hranici
určí kumulativní podíl `P_delivery` po celých dnech nákupu. Cenová pásma
a hlavní kategorie se učí pouze z takto vymezené `P_delivery.discovery`.
Před kontrolním výpočtem se uloží `frozen.json`: konfigurace obou úloh,
všechny parametry kategorizace, časová hranice a kontrolní součty připravených
dat i kódu. Jeho SHA-256 svazuje oba výsledky se stejnými parametry.
Změna zmrazeného souboru během běhu kontrolu zastaví.

Na `control` se vyhodnocují **pouze stejné nalezené podmínky**. Nové skupiny
se nehledají a kategorie ani prahy se podle kontroly neupravují.
U první úlohy se znovu spočítá čtyřpolní tabulka a reference nízkého skóre
v celé kontrolní `P_review`. U druhé úlohy zůstává hodnoceným pásmem původní
dominantní pásmo z `discovery`, i kdyby na kontrole převládalo jiné pásmo;
reference se přepočítá v celé kontrolní `P_delivery`.

Každý nález má objekt `control` s četnostmi, metrikami, jednotlivými
`thresholds_passed` a příznakem `stable_thresholds`. Ten vyžaduje současné
splnění všech původních prahů:

- `4ftMiner`: společná četnost `Base`, confidence a `aad = lift−1`.
- `CFMiner`: velikost celé skupiny `Base`, podíl původního pásma `RelMax`
  a rozdíl proti referenci `min_difference`.

U CF znamená samotné `control.selected` jen splnění rozdílu proti referenci.
Pokud chybí celá kontrolní populace, výsledek má `status=unavailable`,
vysvětlení a `stable_thresholds=null`, bez smyšlených metrik. Pokud kontrolní
populace existuje, ale daná skupina je prázdná, četnost je skutečně nula
a podíly podmíněné skupinou jsou `null`.

Ve skutečné kontrolní `P_review` je **19 180 objednávek**, z toho 1 855
s nízkým skóre (9,67 %). Všech **294** průzkumných pravidel zůstává uložených.
Minimum Base splnilo 24 pravidel, confidence 225 a lift 290; celou sadu
současně splnilo **19 pravidel**. Tyto počty popisují splnění kritérií,
nikoli vyřazování objednávek nebo mazání pravidel.

| Příklad | Průzkumná kohorta | Kontrolní kohorta | Všechny prahy na kontrole |
|---|---|---|---|
| Zpoždění 8+ dní → nízké skóre | 2 098 / 2 624 = 79,95 %, lift 5,88 | 107 / 157 = 68,15 %, lift 7,05 | ano |
| Více prodejců → nízké skóre | 455 / 934 = 48,72 %, lift 3,58 | 140 / 327 = 42,81 %, lift 4,43 | ano |
| RJ a položky ze stejného státu, doručení do 7 dní | 501 / 692 = 72,40 % | 203 / 252 = 80,56 % | ne; Base je pod 300 |

Časové porovnání se týká nákupních kohort nad finálním zdrojovým exportem.
Nesimuluje informace dostupné v okamžiku nákupu nebo k časové hranici.
Splnění prahů není důkaz příčiny ani statistické významnosti po hledání
mnoha překrývajících se pravidel. Menší kontrolní vzorek může nesplnit
absolutní Base i při vysokém relativním podílu.

Každý běh má vlastní UTC `run_id` a archiv `outputs/runs/<run_id>/`:

- `metadata.json` zaznamenává stav `running`, `complete` nebo `failed`, fázi,
  časy, skutečné verze, počty, konfiguraci, hashe zdrojů/kódu/výstupů a chybu.
- `frozen.json`, `quality.json`, `categories.json` a `diagnostics.json`
  uchovávají parametry a audit příslušného běhu.
- `ft.json`, `cf.json`, jejich CSV a logy obsahují všechny nálezy včetně
  kontroly; `cleverminer.log` spojuje skutečné výpisy obou minerů.
- `analysis.yaml` a `source.json` uchovávají vstupní konfiguraci a původ dat.
  Při provedení notebooku se archivuje také `analysis.ipynb`.
- `presentation.json` a složka `figures/` uchovávají příklady i všech šest
  obrázků stejného běhu; vznikají také při `--no-documents`.

Aktuální soubory v `outputs/` odpovídají stejnému `run_id`; tento identifikátor
je také v řádcích výsledkových CSV a metadatech provedeného notebooku.
Archivy jsou lokální generované výstupy ignorované v Gitu. Samostatné
`import`, `prepare`, `mine-ft`, `mine-cf` a `notebook` slouží jednotlivým částem práce.
Před prvním přepsáním výstupů označí aktivní `metadata.json` stavem
`invalidated` a uloží příkaz i čas zneplatnění. Původní `run_id` a hashe
pak popisují dřívější dokončený běh, nikoli aktuální smíšené výstupy.
Historický archiv zůstává dokončený a nemění se. Společnou identitu všech
výstupů obnovuje úspěšný příkaz `run` s novým `run_id`. Selhání výpočtu před
zahájením přepisování zachová předchozí aktivní metadata i výstupy.

Celý výpočet vzniká v oddělené pracovní složce. Teprve po úspěšném ověření
se zveřejní datové vrstvy a výsledky, metadata jako poslední. Při chybě
publikace se původní soubory obnoví; pokud selže i obnovení, zpráva uvede
cestu k zachované záloze. Neúspěšný běh má vlastní archiv s `failed`
a nenahrazuje metadata posledního dokončeného běhu. Zámek v `.cache/run.lock`
brání souběžným zápisům společného běhu i dílčích příkazů v témže projektu.
Pokud po úspěšné publikaci selže jen odstranění zálohy, běh zůstává
`complete`. Program vypíše upozornění s cestou k ponechané záloze;
aktivní metadata a archiv nadále uvádějí shodný dokončený běh.

## Ověření

```bash
.venv/bin/python -m pytest -q
.venv/bin/python -m pip check
```

Testy používají malou relační databázi a místní ZIP, bez přístupu k síti.
Ověřují zejména konflikty klíčů, chybné vazby, poškozené soubory, zachování
původních textů a ochranu existujících vstupů.

Testy dobývání spouštějí skutečný CleverMiner nad tabulkou 1 000 objednávek
s ručně odvoditelnými četnostmi `[240, 160, 60, 540]`, confidence 60 %
a liftem 2. Ověřují také číselné názvy kategorií, konjunkce, nulový nález,
oddělení kontrolní kohorty, odmítnutí chybných metrik a zachování dřívějších
výsledků při chybě.

Testovací tabulka pro `CFMiner` obsahuje skupinu 400 objednávek s histogramem
`[320, 80, 0, 0]`, podílem 80 % v prvním pásmu a referencí 50 %.
Testy ověřují skutečný nález, rozdíl 30 procentních bodů, zachování nálezu
při zpřísnění následného výběru, doplnění nulových pásem a přiřazení
četností podle názvů místo předpokládaného pořadí indexů.

Testy kontrolního období ověřují nové reference, stejné podmínky i pevné
CF pásmo, úplnou sadu prahů a nedostupné či prázdné skupiny. Integrační
test společného běhu používá relační zdroje s 1 100 objednávkami a oba
skutečné minery. Ověřuje oddělení kohort, jednotnou identitu, zachování
archivů, zmrazení parametrů, selhání publikace i odmítnutí neprovedeného notebooku.
Testy prezentace ověřují deterministické pořadí, nezávislost na kontrolních
metrikách, přesnou hranici překryvu, odmítnutí změněných podkladů a nahrazení
starého CF obrázku při nulových nálezech. Notebook musí doložit identitu
načtených příkladů, nestačí pouze nenulové čítače provedení buněk.

## Soubory projektu

- `src/olist_project/` obsahuje verzované zdrojové soubory balíčku.
- `.venv/` obsahuje lokální interpret a instalované knihovny. Lze jej znovu
  vytvořit z instalačních příkazů.
- `data/raw/`, `data/processed/` a databáze v `data/` jsou určeny pro vstupní
  data a odvozené datové vrstvy. CSV, ZIP, rozpracovaná stažení a databáze
  se neukládají do Gitu; manifest původu `data/raw/source.json` je verzovatelný.
- `outputs/` je určen pro výsledky analýz a `report/` pro zprávu.

Příprava dat používá pandas a SQLite. Dobývání obou typů úloh provádí
CleverMiner procedurami `4ftMiner` a `CFMiner`.
