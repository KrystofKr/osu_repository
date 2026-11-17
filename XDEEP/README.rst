XDEEP: první vývojový generátor
===============================

Aktuální celek pokrývá počáteční taxonomii a kontrakt dělení (0.0) a
spustitelný základ generátoru (0.1). Neobsahuje finální dataset, úplný
katalog, rezervované testy, ML modely ani výsledky klasifikace.

Pracovní taxonomie zachovává původních 89 kategorií a 15 hlavních skupin
XLLMA včetně kódů K001–K089 a G01–G14/G99. Každá kategorie má novou
definici, dostupné důkazy, pozitivní i nedostatečné příklady a pravidla
hranic. Příklady jsou vymyšlené, nikoli výpisy skutečných plateb.
Zůstává ve stavu ``draft``; finální cílové třídy uzavře syntetický pilot.
Původní reálné exporty se při této revizi neotevíraly. Převzatý historický
slovník a pravidla XLLMA nejsou tvrzením o zcela nezávislém návrhu úlohy.

Rychlé ověření ze zdrojů
------------------------

Požadavek: Python 3.12 nebo novější. Generátor používá pouze standardní
knihovnu, nepotřebuje PyTorch, modelové váhy ani síťové připojení.
Příkazy spouštěj ze složky ``XDEEP``:

.. code-block:: bash

   PYTHONPATH=src python3 -m deep_bank validate
   PYTHONPATH=src python3 -m deep_bank generate --output-dir artifacts/generator/smoke-v1
   PYTHONPATH=src python3 -m deep_bank audit-taxonomy --development-dir artifacts/generator/smoke-v1 --output-dir artifacts/taxonomy/smoke-v1
   PYTHONPATH=src python3 -m unittest discover -s tests -v

Výstupní adresář musí být nový: program existující data nepřepisuje.
Pro další zkoušku použij jiný adresář. Konfigurace lze předat přes
``--configs /cesta/ke/configs``; zdrojový katalog se hledá v sousední
složce ``data/source``. Žádný příkaz neotvírá původní bankovní exporty.

Instalace CLI do vlastního prostředí
------------------------------------

.. code-block:: bash

   python3 -m venv .venv
   .venv/bin/python -m pip install -e .
   .venv/bin/deep-bank validate --configs configs

Instalace může stáhnout build závislost setuptools; runtime závislosti
generátoru jsou prázdné. Konfigurace nejsou součástí instalovaného balíčku,
proto je předávej z tohoto zdrojového projektu. Instalace ML přijde později.

Tok dat a výstupy
-----------------

1. ``create_events`` vytvoří syntetickou událost: účel, ověřenou protistranu,
   datum, částku, interní účet a pozorovatelný předmět nákupu.
2. ``render_events`` nezávislým seedem zvolí rodinu zápisu a alias značky.
3. Společné čištění odstraní technické identifikátory z textů, nikoli význam,
   částku, měnu nebo datum. Žádné pravidlo nedostává správnou kategorii.
4. ``transactions.jsonl`` obsahuje spojovací ``row_id`` a vnořený ``inputs``
   s právě sedmi povolenými poli. ID není vstupním příznakem.
5. ``metadata.jsonl`` odděleně obsahuje štítky, účet, událost, protistranu,
   rodinu formulace a další auditní údaje. Model je nesmí číst.
6. ``manifest.json`` uchovává konfigurace, seedy, hash kódu a vstupních
   podkladů, hashe obou datových výstupů a omezení tohoto běhu.

Chybějící částka je JSON ``null``. Nulová částka je řetězec ``"0.00"``.
Částky jsou desetinné řetězce, aby se neztrácela přesnost převodem na float.
Datum zaúčtování používá ISO ``YYYY-MM-DD``.

Výchozí technický průchod má 120 řádků, šest interních účtů, tři aktivní
kategorie (K052 potraviny, K020 elektronika, K009 domácí potřeby), dvě firmy a tři vývojové
rodiny formulací. Alza může mít elektroniku i nádobí: konkrétní obsah je
v tomto malém průchodu vždy viditelný v popisu. Syntetické popisy nejsou
ověřené bankovní descriptory ani důkaz skutečného nákupu.

Stejné konfigurace a prostředí dávají stejné datové soubory i manifest
nezávisle na názvu výstupního adresáře a ``PYTHONHASHSEED``. Změna seedu
renderování nemění původní události. Seed splitu je zatím pouze rezervovaný:
finální dělení není implementované a program je nevydává za hotové.

Taxonomie, anotace a audit podpory
----------------------------------

``configs/taxonomy.json`` zachovává jména, kódy i hierarchii původního
pevného číselníku. ``configs/taxonomy_decisions.json`` vysvětluje nahrazení
nepřevzatého návrhu 20 kategorií, nové hraniční konvence a omezení rozsahu.
Žádná z 89 kategorií nebyla odstraněna, sloučena ani přejmenována.

* 87 kategorií je kandidátních. Jejich existence ve slovníku neznamená,
  že již mají dostatečný katalog, příklady či finální rezervace.
* K047 osobní převod zůstává evidovaný, ale je mimo syntetický train
  omezený na firemní protistrany. Nesmí se zaměnit za platbu firmě.
* K039 neurčeno je historický evidenční štítek, nikoli automatická cílová
  třída. Nejednoznačný řádek má ``annotation_status=ambiguous``,
  ``label=null`` a případně oddělený ``legacy_label=K039``.
* Jednoznačný podporovaný účel má ``in_scope``. Známý účel mimo předem
  uzamčené cílové třídy má ``out_of_scope`` a ``label=null``; známý původní
  kód se může zachovat v ``legacy_label``. Všechny řádky zůstávají v soupisu.
* Třídy K018 důchod a K063 rodičovský příspěvek vyžadují rozhodnutí o
  institucionálních protistranách a proveditelnosti nezávislých obchodníků.
  Instituce se neoznačuje jako firma a její pobočky nejsou nové identity.

Audit ukládá ``audit.json``, ``categories.csv`` a ``report.rst`` pro všech
89 kategorií. Odděluje staré heuristické a scénářové četnosti, historické
kandidáty z katalogu a skutečně ověřené nové protistrany. Staré názvy jsou
pouze horní mez kandidátů před ověřením identity, nabídky a velikosti.
Skript je nepovoluje pro generování. Novou podporu řádků načte až po ověření
hashů uloženého vývojového průchodu; bez něj je neznámá, nikoli nula.

Pro každou kandidátní třídu vyčíslí deficit nejméně jedné nezávislé identity
a jedné rodiny formulací v každém z train/validation/test poolů.
Vývojové položky se do těchto rezervací nezapočítávají. Tato minima jsou
nutnou strukturální podmínkou, ne doporučeným rozpočtem dat. Konkrétní
minima příkladů a finální třídy zůstávají neuzavřené do vývojového pilotu.
Audit slučuje IČO, značky a očištěné aliasy; rozpozná také shodné očištěné
šablony pod různými ID. Významovou nezávislost rodin musí doplnit revize.

Co ještě není dokončené
-----------------------

* Dvě firmy mají nově doloženou nabídku pro tři kategorie. Zbytek původního
  slovníku a nezávislí obchodníci pro rezervované řezy chybějí.
  Zastoupení velkých a menších firem a doložené velikosti doplní etapa 0.2.
* Ceny, vyvážení tří kategorií a 5 % chybějících částek jsou modelové
  předpoklady pro technickou zkoušku, nikoli odhad bankovní populace.
* Tři textové rodiny a záměrně viditelný obsah nákupu nepředstavují dokončenou
  rozmanitost; další scénáře, šum a audit určitelnosti přijdou v etapě 0.3.
* ``splits.json`` stanoví podmínky novosti a oddělení skupin. Finální registry
  jsou prázdné a podpory mají ``null``: nejsou ještě uzamčené. Nesmějí se
  interpretovat jako nulové podpory nebo hotový benchmark.
* ``deep-bank validate --require-final`` nyní záměrně končí kódem 2.
  Současná validace prověřuje vývojový kontrakt, nikoli úplnou připravenost
  budoucího finálního protokolu.
* Textové regexy nejsou úplnou anonymizací: osobní jména potřebují soukromě
  ověřený seznam; zahraniční identifikátory, adresy a plná čísla karet ještě
  vyžadují doplnění a ruční revizi v etapě 1.2. Reálný dataset zatím nevznikl.
* ``in_scope``, ``ambiguous`` a ``out_of_scope`` jsou anotační stavy,
  nikoli automaticky nové třídy modelu. Celý reálný soupis zůstane zachován,
  primární metriky budou mít vedle sebe výkaz pokrytí všech řádků.

Původ veřejných podkladů popisuje ``data/README.rst``. Průběžný stav a
rozhodnutí obsahuje ``PROGRESS.md``; plán a zadání jsou u externího skillu.
