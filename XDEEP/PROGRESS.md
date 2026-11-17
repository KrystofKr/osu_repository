# XDEEP — stav a průběh práce

Aktualizováno: 2026-11-17. Tento soubor je stručná návaznost mezi session
a jediný projektový Markdown. Požadavky určuje externí
[ZADANI.md](/home/grogy/.codex/skills/xdeep-project/references/ZADANI.md),
provedení externí [PLAN.md](/home/grogy/.codex/skills/xdeep-project/references/PLAN.md).
Instrukce jsou ve [skillu xdeep-project](/home/grogy/.codex/skills/xdeep-project/SKILL.md)
mimo repozitář; při jiné instalaci použij jejich skutečné místní umístění.

## Aktuální stav

- Fáze: první celek 0.0 + 0.1 byl na výslovný pokyn uživatele přepracován
  podle původního pevného číselníku XLLMA. Zachovává 89 kategorií a 15 skupin,
  nové definice a audit proveditelnosti. Taxonomie je draft, finální dělení
  není implementované a ML modely zatím nejsou. Nový návrh commitu čeká
  na souhlas; předchozí návrh s 20 kategoriemi se nesmí commitnout.
- Hotové podklady mimo projekt: zadání, aktualizovaný plán a skill s metodikou,
  pravidly spolupráce a pomocnými nástroji. V XDEEP nyní vznikl Python balíček,
  pět konfigurací, malý veřejný katalog, zdrojové číselníky, dokumentace
  a 47 testů. Žádný
  projektový commit se dosud neprovedl.
- Vzniklo izolované XDEEP/.venv a 120 technických vývojových řádků se štítky
  oddělenými od sedmi vstupních polí. Nejde o finální train/test, pilot 1.1
  ani ML měření; zachovaná cache XLM-R není natrénovaná klasifikační hlava.
- Uživatel 2026-11-17 předal přímý feedback vyučujícího se schválením tématu
  a podmínkami pro syntetická data. Na následný výslovný pokyn zahrnout vše
  do plánu jsou F01–F04 a implementační kroky nyní v PLAN.md, projektové
  části ZADANI.md a metodické kontrole. Konkrétní kvóty a redakční pravidla
  se teprve uzavřou v příslušných etapách; nejsou hotovým datovým protokolem.
- Původní reálné exporty byly následně nalezeny v uživatelem určené složce
  na Windows (cesta v posledním záznamu historie): pět CSV, 1 625 řádků,
  1 592 různých identifikátorů transakcí. Uživatel zvolil celý tento soubor
  pro reálný test, bez výběru několika set příkladů. Očištěná kopie a ruční
  anotace zatím nevznikly; zdrojové soubory zůstaly beze změny.
- Větev při založení záznamu: `main`; výchozí HEAD `f910e1c`.
  Oba původní dokumenty byly dosud untracked. V repozitáři existují také změny
  README a dalších projektů; do XDEEP commitu nepatří automaticky.
- Nyní čeká na souhlas první konkrétní celek 0.0 + 0.1; viz stav commitu.
  Po jeho schválení/commitu navazuje 0.2: rozšířit ověřený katalog o další
  skutečné obchodníky, velké i menší firmy, doložit velikosti a podporu
  kategorií pro budoucí rezervované identity. Další celek zatím nezačínat.
  Plné ML prostředí přijde po ověření dat; reálný test má samostatnou 1.2.

## Potvrzená rozhodnutí

| Rozhodnutí | Důvod a původ |
|---|---|
| Syntetické české bankovní transakce | Schválení tématu a syntetických dat je zaznamenáno v ZADANI.md a PLAN.md. |
| Navázat na původní číselník XLLMA a provést všechny čtyři navržené kroky | Výslovný pokyn uživatele 2026-11-17: původní základ, zdůvodněná omezení, úplné definice/hranice a audit podpory i oddělení obchodníků. Aktuální revize zachovává všech 89 názvů, kódů a vazeb; nejde o schválení konkrétního commitu. |
| Podmínky vyučujícího pro syntetická data | Feedback předaný uživatelem 2026-11-17: test s novými obchodníky a formulacemi, předem definované kategorie, popis generátoru, macro-F1, matice záměn a vyzkoušení znakových n-gramů TF-IDF. Malá reálná ručně anotovaná sada je doporučena, pokud bude proveditelná. |
| Pro reálný test použít všechny původní transakce | Výslovné rozhodnutí uživatele 2026-11-17: všech 1 625 řádků místo navrženého vzorku. Plán 1.2 používá bankovní řádek jako jednotku predikce a skórování, zachovává 33 dvojic a vykazuje i 1 592 ID a pokrytí taxonomie. |
| Zahrnout celý feedback, návrh opatření a jeho validaci do plánu | Výslovný pokyn uživatele 2026-11-17. Externí PLAN.md nyní mapuje F01–F04 na etapy, akceptační kritéria a skutečné důkazy; realizace dat a modelů tím nebyla spuštěna. |
| Oddělené novinky ve validaci a společný test generalizace | Plán po tomto pokynu obsahuje validation_joint s jinými rezervovanými obchodníky a rodinami než test_joint; test_main, test_new_merchants a test_new_templates zůstávají diagnostické podmínky. |
| Stejné čištění všech vstupů a skutečně měřené slovní i znakové TF-IDF | Zahrnuto v externím plánu na pokyn uživatele. Naučené transformace jen na train; D1 má šest validačních konfigurací a finální D1_word/D1_char vybrané bez testu. |
| Skutečné veřejně ověřené protistrany, velké i menší firmy | Výslovný požadavek uživatele v této konverzaci 2026-11-15. Fiktivní poskytovatelé ani osobní protistrany se používat nemají. |
| Transakce a jejich modelované texty zůstávají syntetické | Reálný název poskytovatele nedokládá uskutečněnou platbu. |
| A: vlastní BiGRU s numerickou větví; B: zmrazený XLM-R s učenou hlavou | Dosavadní schválená konkretizace v obou dokumentech. |
| D0/D1, E1 množství anotací, E2 CE/WCE/focal, tři seedy | Dosavadní plán; nový datový záměr tyto experimenty sám nemění. |
| Funkční celky a výslovné schválení každého konkrétního commitu | Výslovný požadavek uživatele 2026-11-15; platí i pro dokumentaci a tento skill. |
| Průběžný souhrn a vysvětlení co/jak/proč | Výslovný požadavek uživatele 2026-11-15 pro návaznost a porozumění. |
| Z Markdown souborů patří do projektu jen PROGRESS.md | Upřesnění uživatele 2026-11-15. Zadání, plán, skill a pracovní instrukce se ukládají mimo projekt; nevytvářet jejich kopie ani další projektové .md soubory. Povinnou reprodukční dokumentaci lze psát jako README.rst. |
| Robustní generátor je první implementovaná část | Výslovný pokyn uživatele 2026-11-15. Externí PLAN.md nyní řadí etapy 0.1–0.4 před pilot, ML prostředí a modely. |
| Oddělené události a jejich zápisy, rozmanité texty, víceúčeloví obchodníci, překrývající se částky a audit určitelných štítků | Principy předchozího návrhu zapracované na pokyn uživatele do etapy 0; konkrétní kvóty a parametry se uzavřou po vývojovém pilotu. |

## Návrhy a otevřená rozhodnutí

Základní principy robustního generátoru jsou nyní součástí schváleného pořadí
práce v externím plánu. Následující konkrétní hodnoty a pravidla ještě nejsou
uzamčeným datovým protokolem; upřesní se při vývojovém pilotu před finálními
daty a HPO. Neoznačovat je za školní minima ani hotová měření.

- Rozsah a výběrové kvóty katalogu: počet subjektů, velikostní pásma, regiony,
  doklady skutečných služeb a četnosti plateb. Podíl v katalogu není tržní podíl.
- Aktuální pracovní taxonomie v configs/taxonomy.json zachovává 89 kategorií
  v 15 skupinách XLLMA. Žádná kategorie nebyla sloučena, odstraněna ani
  přejmenována; návrh 20 kategorií je překonaný. Z 89 položek je 87 kandidátů,
  K039 je pouze evidenční fallback a K047 je mimo firemní syntetický train.
  Nové definice a konvence jsou návrh k vývojové revizi, ne uzamčené třídy.
  Technický průchod generuje pouze K052/K020/K009; finální podpory se neurčily.
- K018 důchod a K063 rodičovský příspěvek mají ve starém katalogu po jedné
  veřejné instituci. Rozhodnout slučitelnost s firemním rozsahem a možnost
  nezávislých identit; instituce ani její pobočky se nesmějí přejmenovat na
  několik firem. Mzda, nájem, podnikatelské příjmy a stipendium/brigáda
  vyžadují samostatné ověření skutečné protistrany a druhu plnění.
- Úprava hranic kategorií podle určitelnosti ze vstupů a pokrytí skutečnými
  protistranami; zvlášť osobní převody a skryté kontexty „dárek/dovolená“.
- Počet účtů a finálních řádků; 12 000 řádků je výchozí návrh, nikoli povinnost.
- Konkrétní alokace celých účtů do hlavních řezů, velikosti rezervovaných sad
  nových obchodníků/formulací a rozdělení katalogu a rodin šablon. Základní
  cíl přenosu na nové účty a oddělené testovací podmínky už popisuje plán.
- Pilot přibližně 2 000 řádků a ruční kontrola přibližně 150 vývojových příkladů
  byly návrhem, nikoli již provedeným ověřením.
- Společný test i oddělená validační podmínka jsou nyní součástí plánu.
  Konkrétní registry obchodníků a rodin, kvóty, podpory každé třídy a počty
  řádků zůstávají k uzavření na syntetickém vývojovém pilotu před finálními
  daty. F01 není splněno pouhým napsáním tohoto plánu.
- Zdroj reálných transakcí je nyní dostupný v původních Windows exportech.
  Uživatel zvolil všechny řádky, takže návrh výběru několika set byl překonán.
  Otevřené zůstávají rozsah sdílení, konkrétní pravidla očištění a definice
  kategorií a nejednoznačnosti; ruční anotace všech řádků se teprve provede.
  Jednotkou primárního skórování je podle plánu řádek a pravidla podporované
  části a pokrytí jsou vymezena v etapách 0.0 a 1.2. Soukromá pseudonymizace
  sama neprokazuje splnění anonymizace F02. XLLMA/data/transactions/data_all.csv
  zůstává syntetickou referencí.

## Pokrytí školního zadání

„Plánováno“ neznamená implementováno ani ověřeno. Doplňuj konkrétní důkazy.

| ID | Stav | Podklad / co chybí |
|---|---|---|
| R01 | Téma schváleno přímým feedbackem předaným uživatelem | ZADANI.md §9, PLAN.md F01–F04; podmínky zatím nejsou realizované. |
| R02 | Rozpracováno | configs/taxonomy.json zachovává 89 kategorií s definicemi; taxonomy_decisions.json popisuje omezení. taxonomy.py kontroluje původ a coverage.py audit podpory/rezervací. Obě testovací sady ověřují reprodukci a negativní případy. Chybí úplný katalog, finální rezervované řezy, pilot a reálná chráněná/anotovaná sada. |
| R03 | Plánováno | PLAN.md §4 má D0 a šest slovních/znakových D1 konfigurací; chybí implementace a měření. |
| R04 | Plánováno | Chybí implementace a učení A. |
| R05 | Plánováno | Zachovaná veřejná cache encoderu; chybí nová hlava a měření B. |
| R06 | Plánováno | Chybí nový Python/PyTorch projekt. |
| R07 | Plánováno | Chybí trénovací pipeline, konfigurace, křivky a checkpointy. |
| R08 | Plánováno | Chybí HPO a evidence všech pokusů. |
| R09 | Plánováno | E1/E2 jsou definovány rámcově; chybí realizace a výsledky. |
| R10 | Plánováno | Focal loss je zvolená technika; chybí implementace a měření účinku. |
| R11 | Plánováno | Chybí matematický popis skutečné implementace. |
| R12 | Plánováno | Chybí finální opakování a souhrny tří seedů. |
| R13 | Plánováno | Chybí porovnání kvality a efektivity D0/D1/A/B. |
| R14 | Plánováno | Proběhla předběžná diagnostika generátoru; chybí analýza nové studie. |
| R15 | Rozpracováno | README.rst, pyproject.toml a data/README.rst existují; ověřena instalace balíčku a CLI. První konkrétní commit čeká na souhlas; ML reprodukce zatím není. |
| R16 | Nezahájeno | Chybí nová LaTeX zpráva 5–8 stran. |
| R17 | Nezahájeno | Chybí prezentace; průběžná vysvětlení nejsou hotová obhajoba. |
| R18 | Rozpracováno | AI pomáhá s návrhem a nástroji; chybí finální popis využití a ověřování. |

## Stručná historie

### 2026-11-15 — metodická diskuse a audit původního generátoru

- Přečteny oba dokumenty, generátor XLLMA a jeho běžná syntetická sada
  `data_synthetic.csv` s odpovídajícími scénářovými metadaty. Starý rezervovaný
  test nebyl použit.
- Popisná kontrola: 9 000 řádků, 68 scénářových kategorií, 12 profilů,
  106 názvů protistran; 98 názvů patří jen jedné kategorii a zahrnuje
  7 662 řádků (85,1 %). Jde o audit původních dat, nikoli novou testovou metriku.
- V kódu byly nalezeny pevné dny kategorií pravidelných plateb a další
  konstrukční zkratky. Navržena revize generátoru a oddělené hodnocení přenosu.
- Uživatel následně výslovně požadoval skutečné protistrany včetně velkých
  a menších firem. Ověřena dostupnost veřejných zdrojů ARES/RES a firemních webů;
  nový katalog ještě sestaven nebyl.

### 2026-11-15 — skill a pravidla spolupráce

- Uživatel požádal o skill pro postupnou realizaci, metodickou kontrolu,
  vysvětlení, souhrn návaznosti a schvalování každého commitu.
- Původně vytvořen `skills/xdeep-project/`, projektový `AGENTS.md` a tento souhrn.
  V PLAN.md a projektové části ZADANI.md jsou promítnuty skutečně potvrzené
  požadavky; dosavadní návrhy datového protokolu zůstávají označené jako návrhy.
- Ověřeno: validátor skill-creator hlásí `Skill is valid!`; místní odkazy
  v instrukcích a souhrnu existují.
- Spuštěno `python3 -B -m unittest discover -s XDEEP/skills/xdeep-project/tests -v`:
  **10 testů prošlo** v dočasných repozitářích. Pokrývají shodu schváleného
  obsahu s indexem, změnu obsahu/zprávy/HEAD/režimu, nové a smazané soubory,
  odmítnutí cizích staged změn a zachování indexu. Výchozí kontrola neprovádí
  staging ani commit; uložený JSON sám nepředstavuje souhlas uživatele.
- Skill byl nejprve na tomto stroji registrován symlinkem
  `/home/grogy/.codex/skills/xdeep-project` na zdroj v tomto projektu.
  Registrace byla povolena zvlášť kvůli zápisu mimo pracovní prostor; toto
  oprávnění není souhlasem s commitem.
- Jde o ověření nástroje a dokumentace, nikoli ML pipeline ani úplnou
  behaviorální záruku rozhodování agenta. Metodické chování dále hodnotit
  při skutečných etapách projektu.

### 2026-11-15 — oddělení instrukcí od projektu

- Uživatel upřesnil, že z Markdown souborů má být součástí projektu pouze
  průběžný záznam. Toto pravidlo je výslovně v externím skillu i plánu.
- Skill s metodikou, pomocným skriptem a testy je nyní skutečně uložen v
  `/home/grogy/.codex/skills/xdeep-project/`, nikoli jako symlink do projektu.
  Zadání a plán jsou v jeho `references/`; školní části zadání 1–8 se nezměnily.
- Z XDEEP byly odstraněny zachované kopie PLAN.md, ZADANI.md, AGENTS.md
  a celý adresář skillu. Pravidla původního AGENTS.md převzal externí skill.
- Ve vnějším plánu byly budoucí README.md změněny na README.rst, aby zůstala
  splněna reprodukční dokumentace bez dalších projektových Markdown souborů.
- Externí uspořádání prošlo validací skillu a všemi 10 testy kontroly commitů;
  místní odkazy byly ověřeny. Přesun byl povolen kvůli zápisu mimo pracovní
  prostor; nejde o souhlas s commitem.
- Původní návrh commitu s 10 soubory byl zrušen. Do nového návrhu nesmí být
  zahrnuty externí instrukce ani jiné projekty.

### 2026-11-15 — generátor jako první implementační etapa

- Uživatel požádal upravit pořadí plánu tak, aby práce začala implementací
  robustního generátoru podle společně probraných návrhů. Tato žádost se týká
  úpravy plánu; implementace ani vytváření dat se v tomto kroku nespustily.
- Externí PLAN.md má nyní první funkční kroky 0.1 základ generování s malým
  ověřeným katalogem, 0.2 rozšířený katalog velkých i menších skutečných firem,
  0.3 rozmanité scénáře a textové zápisy a 0.4 skupiny, splity a datové audity.
- Doplněny kontrakty sedmi vstupních polí, oddělená metadata, seedy,
  manifesty, offline generování z ověřeného snapshotu, pozorovatelnost štítků
  a konkrétní akceptační kritéria. Každý funkční celek má návrh commitu,
  který bude nutné samostatně ověřit, shrnout a nechat schválit.
- Etapa 1 nově pokrývá pilot a uzavření datového protokolu; etapa 2 doplnění
  ML závislostí a konfigurace studie. Datová kvalita tak předchází výpočtům
  a obtížnost generátoru se nebude ladit podle vítězství konkrétního modelu.
- A/B, HPO a E1/E2 v etapách 3–9 zůstaly beze změny, včetně rozpočtu
  38 řádných neuronových běhů. Etapa 10 nově výslovně vykáže odděleně hlavní
  test, nové obchodníky a nové rodiny formulací se stejnými checkpointy.
- Ověřeno: číslování etap 0–11, zachování celého obsahu etap 3–9, odkazy,
  konzistence kódových bloků a pravidlo jediného projektového Markdown.
  Školní zadání zůstalo nezměněné. Neproběhly nové ML testy ani měření.

### 2026-11-17 — důsledky feedbacku vyučujícího

- Zdroj: uživatelem předaná zpráva Davida Adamczyka v této konverzaci.
  Téma je výslovně schváleno; reálná testovací sada má podmínku
  proveditelnosti, ostatní body jsou požadavky pro další realizaci.
- Ověřen skutečný stav na `main`, HEAD `684cd6a`: XDEEP obsahuje jen
  PROGRESS.md a .gitignore mimo ignorované artefakty; bez generátoru a modelů.
  Index je prázdný, existující změna kořenového README nebyla upravena.
- Plán již navrhuje skupinové dělení, oddělené testy nových obchodníků
  a rodin formulací a primární macro-F1. D1 zatím zkouší slovní unigramy
  a bigramy; znakové n-gramy a matice záměn nejsou výslovně rozepsány.
- Doporučené, dosud neschválené provedení: společný rezervovaný test s oběma
  novinkami a oddělené diagnostické podmínky, kontrola aliasů a rodin šablon,
  vývojová validace obdobného přenosu bez použití finálního testu.
- Kategorie a anotační hranice stanovit předem; případnou revizi z vývojového
  pilotu zdokumentovat a uzamknout před finálními daty a učením. Zajistit
  dostatek obchodníků v jednotlivých třídách pro oddělené řezy.
- Reálný test, bude-li dostupný, vyhodnotit odděleně po uzamčení modelů;
  skutečné názvy firem v syntetických datech jej nenahrazují. U malé sady
  zveřejnit podporu tříd a omezení pokrytí, nepoužívat ji k ladění.
- Vazba na zadání: R01 schválení, R02 data a leakage, R03 znakový baseline,
  R13–R14 generalizace a chyby, R16 popis kategorií a generátoru.
- Proběhla metodická kontrola místních podkladů, bez implementace nebo ML
  měření. Aktualizován jen tento průběžný záznam; konkrétní návrhy protokolu
  nejsou vydávány za souhlas uživatele a nevznikl návrh commitu.

### 2026-11-17 — ověření původu kandidáta na reálný test

- Uživatel uvedl, že XLLMA/data/transactions/data_all.csv jsou jeho
  anonymizované transakce. Zjištěn rozpor se současnou dokumentací a kódem;
  samotný prefix REF- nebyl považován za důkaz původu.
- XLLMA/data/README.md uvádí nahrazení soukromých transakcí nezávisle
  generovanými platbami dne 2026-10-09. Provedena přímá kontrola pomocí
  XLLMA/project/scripts/recover_reference_scenarios.py: generátor se seedem
  20261010 a výběr se seedem 20261011 přesně reprodukovaly všech 1 625 řádků
  současného CSV včetně všech bankovních sloupců.
- SHA-256 ověřeného CSV:
  `5bc82c9ad62e7d30f82f6a560a3d96ec8e0a7287d5a3c0e91dc40b8a63b8ecd0`.
  Stručný lokální audit: /tmp/xdeep-reference-provenance-20261117.json;
  soubor v /tmp není přenosným projektovým artefaktem.
- Reprodukce běžela výhradně v dočasných adresářích. Zdrojové CSV zůstalo
  beze změny, jednotlivé transakce nebyly vypisovány. Současný soubor proto
  nelze použít jako nezávislý reálný test; dostupnost původního exportu
  nebo jeho jiné anonymizované kopie byla předložena uživateli k upřesnění.
- Metodický závěr pro R01–R02 a R14: skutečné anonymizované platby mohou
  tvořit reálný test, pokud úpravy zachovávají informace pro zvolenou úlohu,
  štítky jsou ručně ověřené a test neslouží k ladění. Nahrazení obsahu
  generátorem takový doklad neposkytuje. Externí plán ani kód se neměnily.

### 2026-11-17 — nalezení původních reálných bankovních exportů

- Uživatel poskytl původní data ve složce
  `C:\Users\kryst\Desktop\OSU\LLMA - Aplikované použití jazykových modelů - v\data`;
  místní cesta je
  `/mnt/c/Users/kryst/Desktop/OSU/LLMA - Aplikované použití jazykových modelů - v/data`.
  Reálný původ vychází z jeho potvrzení; kontrola níže ověřuje strukturu
  a vazby záznamů, nikoli bankovní autenticitu.
- Pět CSV v CP1250, oddělovač středník, shodných 19 sloupců. Počty podle
  roku: 2022 — 42, 2023 — 278, 2024 — 293, 2025 — 525, 2026 — 487;
  celkem 1 625 řádků od 2022-06-03 do 2026-10-05. Bez chybně širokých
  řádků a bez přesných duplicit celých řádků.
- Obsahují všech sedm plánovaných vstupních polí, nikoli sloupec kategorií.
  Část textových polí je přirozeně prázdná. Žádné ID nezačíná REF- ani SYN-;
  samotné prefixy nejsou důkazem původu.
- Celkem 1 592 různých ID; 33 ID má dvě související řádky. U všech dvojic
  ověřeny různé měny, opačná znaménka částek a typ vyrovnávací úhrady.
  Nejde o přesné duplicity k prostému smazání; při výběru a dělení držet
  celou operaci pohromadě a předem určit jednotku hodnocení.
- Souhrnný strukturální audit a hashe pěti zdrojů jsou lokálně v
  /tmp/xdeep-original-bank-structure-20261117.json; tento dočasný soubor
  není přenosným projektovým artefaktem. Vstupy čteny bez zápisu, hashe
  po kontrole zůstaly stejné. Konkrétní transakce nebyly vypisovány ani
  kopírovány do repozitáře a nevznikly žádné predikce nebo testové metriky.
- Doporučený další postup, dosud neprovedený: definovat taxonomii, pevný
  výběr několika set celých operací a pravidla nejednoznačných příkladů,
  vytvořit soukromou anonymizovanou kopii se zachovaným významem a nechat
  uživatele ručně ověřit štítky. Bankovní identifikátory a soukromé údaje
  odstranit také z volných textů. Tuto sadu nepoužívat jako zdroj šablon,
  katalogu nebo ladění; výsledek interpretovat pro daný osobní účet.
- R01–R02: dostupný zdroj reálných dat a ověřené schéma/skupiny; R14:
  omezení na data jednoho účtu. Reálný benchmark ani R02 jako celek tím
  nejsou hotové. Aktualizován pouze souhrn, bez návrhu commitu.

### 2026-11-17 — celý reálný test a návrh ochrany identifikátorů

- Uživatel zvolil všechny původní transakce a požádal o vysvětlení správné
  anonymizace. Rozsah testu je potvrzený, konkrétní transformační pravidla
  jsou zatím doporučení, nikoli provedená úprava nebo schválený commit.
- Doporučeno zachovat soukromé originály a připravit minimální soukromou
  kopii sedmi vstupních polí s náhodnými technickými ID a oddělenými štítky
  a skupinami. Původní čísla účtů, karet, symboly, identifikátory a osobní
  údaje odstranit i z textů; názvy firem a význam textu v lokálním testu
  zachovat, osoby nahrazovat neutrálními konzistentními pseudonymy.
- Kontrola vzorů v původních textech: zpráva pro příjemce obsahuje vzor
  českého čísla účtu u 9 řádků, maskované karty u 540 řádků a alespoň
  osmimístného čísla u 92 řádků. Poslední vzor je jen kandidát identifikátoru,
  nikoli důkaz osobního údaje. Regexy nejsou úplným detektorem a nenahrazují
  ruční revizi všech neprázdných textů. Souhrn bez ukázek transakcí:
  /tmp/xdeep-redaction-pattern-audit-20261117.json (dočasný lokální artefakt).
- Pro věrné soukromé hodnocení navrženo zachovat částky, měny a data;
  transformace textů nesmí přidávat kategorii, domýšlet účel nebo sjednocovat
  formulace na šablony. Všech 1 625 řádků zachovat, u nejednoznačných a mimo
  taxonomii evidovat stav a předem vymezit hodnocení bez tichého vyřazování.
- Ověřen rozdíl pseudonymizace a anonymizace v primárním zdroji EDPB:
  https://www.edpb.europa.eu/sme/find-practical-info/faq_en
  (sekce o pseudonymised/anonymised data). Náhrada přímých identifikátorů
  nezaručuje neidentifikovatelnost podle jiných údajů. Soukromou očištěnou
  sadu proto nevydávat za bezpečně veřejnou; doporučení je zveřejnit kód,
  syntetická data a souhrnné výsledky, ne jednotlivé reálné platby.
- Rozsah sdílení byl položen uživateli jako otevřená otázka. Plná veřejná
  anonymizace vyžaduje samostatné posouzení rizika a dopadu na užitečnost.
  Žádný souhlas se zveřejněním nebo předáním dat nebyl udělen.
- Kontrola se týká R02 (transformace a test), R14 (omezení) a R16 (pravdivý
  popis dat). Zdrojová data nebyla přepisována a anonymizační kód ani
  dataset nevznikly; změněn pouze tento průběžný záznam.

### 2026-11-17 — vliv zástupných značek na testování

- Uživatel upozornil na možné zkreslení testu značkami typu [ÚČET].
  Předchozí návrh nezdůraznil nutnost stejného modelového preprocessingu
  syntetického train/validation/test i reálného testu a budoucí inference.
  Zavedení značek pouze v reálném testu může vytvářet dodatečný posun vstupů.
- Zpřesnění doporučení: před učením uzavřít jednotná pravidla odstraňování
  nebo neutrálního maskování technických identifikátorů. Sekvenční pseudonymy
  jednotlivých osob či účtů nejsou nutným vstupem modelu; případné vazby
  patří do soukromých metadat. Zástupné značky nejsou samy o sobě neplatné,
  jejich skutečný vliv zatím nebyl změřen.
- Konzistentní úprava všech řezů neopraví odstranění informace nezbytné pro
  kategorii. Obchodní názvy a význam služby zachovat v soukromém testu;
  pravidla nesmějí doplňovat label ani být laděna podle finálních skóre.
  Naučené transformace dále fitovat jen na train. Pravidla modelového
  vstupu odlišovat od přípravy kopie dat určené ke sdílení.
- Primární metodický zdroj:
  https://scikit-learn.org/stable/common_pitfalls.html#inconsistent-preprocessing
  (stejné transformace train/test, učení transformací pouze na train).
  Jde o metodické zpřesnění k R02/R07/R14, bez implementace či ML měření.

### 2026-11-17 — konkrétní návrh zapracování feedbacku

- Uživatel požádal o návrh kroků, nikoli o implementaci. Následující
  konkretizace zůstávají návrhem; nemění potvrzené A/B, E1/E2 a tři seedy.
- 1. Před finálními daty uzavřít verzi taxonomie s definicemi, hranicemi,
  příklady a pravidly nejednoznačných a nepokrytých plateb. Návrh výstupu:
  configs/taxonomy.json. Finální reálný test nepoužívat k volbě tříd.
- 2. Rezervovat oddělené identity obchodníků včetně značek/aliasů a rodiny
  formulací pro train, validation a test. K existujícím test_main,
  test_new_merchants a test_new_templates navrženo přidat test_joint
  (noví obchodníci i formulace) jako hlavní doklad generalizace. Validační
  protějšek používá jiné rezervované identity a rodiny než finální test.
- 3. V generátoru oddělit událost a zápis, doložit katalog, variabilitu
  částek/textů a pilot; audit musí ověřit skupiny, aliasy, rodiny šablon
  i nulové překryvy kanonických modelových vstupů po preprocessingu.
  Popis a reprodukční konfiguraci uložit do data/README.rst a manifestů.
- 4. Uzamknout společný preprocessing všech sad; technické identifikátory
  odstraňovat nebo neutrálně maskovat bez znalosti labelu, zachovat význam
  a naučené transformace fitovat pouze na train. Pravidla ověřovat na
  vývojových příkladech bez výběru podle finálních testových metrik.
- 5. Připravit a ručně označit všech 1 625 reálných řádků se zachováním
  33 měnových dvojic. U každého řádku doložit kategorii nebo stav podle
  předem určených pravidel; reportovat pokrytí a všechny vyřazené případy,
  nedávat modelům či generátoru testové labely ani textové vzory.
- 6. D1 rozšířit na slovní (1,1), slovní (1,2) a znakové (3,5) TF-IDF
  s LinearSVC; pro každé C v {0.5, 2}. Jde o návrh šesti konfigurací,
  jejich výběr pouze podle předem určené validační macro-F1.
- 7. Před závěrečnou evaluací zmrazit data, pravidla, varianty a checkpointy.
  Pro všechny metody/sady vykázat macro-F1 s pevným seznamem tříd,
  počty tříd, absolutní i řádkově normalizovanou matici záměn. Klíčové
  neuronové varianty průměr ± výběrová SD tří seedů; reálné výsledky
  oddělit od syntetických. Podle výsledků už neladit ani nepřejmenovávat
  úlohu; reportovat omezení jednoho účtu a známého generátoru.
- Vazba: R01–R03, R07–R08, R13–R16. Výstupy uvedené výše dosud nevznikly.
  Kontrola místního plánu a primární dokumentace scikit-learn; bez nového
  ML běhu nebo zásahu do dat. Externí PLAN.md zůstává zatím beze změny.

### 2026-11-17 — validace pokrytí feedbacku vyučujícího

- Porovnán každý ze čtyř bodů uživatelem předané zprávy s návrhem sedmi
  kroků. Žádný bod není bez opatření: bod 1 kroky 2–3, bod 2 kroky 4–5,
  bod 3 kroky 1 a 3, bod 4 kroky 6–7. Výsledek je kontrola úplnosti návrhu,
  nikoli důkaz hotové implementace, anonymizace nebo generalizace modelů.
- Zpřesnění návrhu: před finální generací stanovit podporu cílových tříd
  v jednotlivých syntetických testech a zajistit dost obchodníků a rodin
  formulací pro oddělenou validaci a test. Novost kontrolovat přes celé
  identity/rodiny i po společném preprocessingu; nepostačuje nový řetězec.
  U XLM-R jde o novost vůči učení této úlohy, nikoli zaručeně předtrénování.
- Taxonomii definovat před prvním generováním; případné revize vývojového
  pilotu zdokumentovat a konečnou verzi uzamknout před finálními daty,
  anotací reálného testu a HPO. Ve zprávě výslovně popsat generátor,
  předpoklady rozdělení, šum, chybějící pole, seedy, dělení a omezení.
- U všech 1 625 reálných řádků zůstává nutná ruční anotace nebo evidovaný
  stav, jasná jednotka metriky (1 592 ID, 33 dvojic) a zveřejněné pokrytí
  podle taxonomie. Nekombinovat jejich metriky se syntetickými a nepoužívat
  je k úpravám generátoru či modelů. Reálný test je v zadání doporučen
  podle proveditelnosti, nikoli bezpodmínečnou povinností získat nová data.
- Očištěná soukromá pseudonymizovaná kopie sama nedokládá plnou anonymizaci.
  Konkrétní redakce a rozsah sdílení ještě nejsou uzavřeny; bod 2 proto
  nelze označit za splněný. Přesný režim ochrany je nutné pravdivě popsat.
- Macro-F1: doplnit pevné labels a pravidlo zero_division=0, zveřejnit
  nulovou podporu a započítat chybějící predikce jako chyby. Součty matice
  musí odpovídat hodnoceným případům. Znakové TF-IDF skutečně spustit
  a jeho konfiguraci i výsledek ponechat v reportu i při prohře se slovním.
- Technické podmínky ověřeny v dokumentaci scikit-learn (common_pitfalls,
  f1_score) a rozlišení anonymizace/pseudonymizace v EDPB FAQ. Bez ML běhů,
  změn dat nebo commitu. Externí PLAN.md zatím není synchronizován se všemi
  novými návrhy; uživatel neudělil souhlas s konkrétním commitem.

### 2026-11-17 — celý feedback zahrnut do externího implementačního plánu

- Uživatel výslovně požádal zahrnout vše do plánu skillu. Dosavadní návrh
  a validace jsou nyní zapracované v externím references/PLAN.md; sladěna
  projektová část references/ZADANI.md a metodika references/ml-review.md.
- PLAN.md má mapu F01–F04 → etapy → důkazy, přípravnou 0.0 před generováním,
  společné čištění od 0.1, přesné registry a šest syntetických řezů v 0.4,
  uzamčení čtyř konfigurací v 1.1 a samostatnou přípravu reálného testu 1.2.
  Nové jsou explicitní pokrytí/nejednoznačnost, soukromý režim dat, jednotka
  řádku a evidence všech 1 625 řádků, 1 592 ID a 33 souvisejících dvojic.
- Etapy 3–4 a 10–11 doplňují přesné metriky, chyby predikcí v maticích,
  skutečné slovní/znakové TF-IDF, oba finální vítěze reprezentací a jejich
  validační výběr; zpráva musí doložit fungování generátoru i všechny F-body.
- Konkrétní velikosti syntetických sad a minimální podpory se uzavřou při
  pilotu. Konkrétní redakce a případné předání reálných dat zůstávají bránou
  etapy 1.2; není tím povoleno zveřejnění dat nebo předstírána anonymizace.
- Zkontrolovány úplné diffy tří dokumentů. Ověřeno: školní části ZADANI.md
  1–8 a architektury/trénování A/B i E1/E2 zůstaly shodné, etapy 0–11 a
  rozpočet 38 řádných neuronových běhů zachovány, místní odkazy existují,
  bloky jsou uzavřené a jediným projektovým Markdown zůstává PROGRESS.md.
- Externí zápis byl povolen nástrojem kvůli umístění mimo pracovní prostor;
  jde o oprávnění zapsat dokumenty, nikoli souhlas s Git commitem. Kontroly
  a pracovní diffy jsou v /tmp/xdeep-feedback-plan-20261117; dočasné soubory
  nejsou přenosnými projektovými artefakty. Kód generátoru a modelů ani
  reálné kopie/štítky nevznikly, bankovní data nebyla měněna, index je prázdný.
- Nejbližší věcný krok při implementaci: 0.0 a navazující funkční základ 0.1.
  Nový konkrétní návrh commitu nebyl předložen.

### 2026-11-17 — první funkční celek 0.0 + 0.1

- Na pokyn pokračovat vznikla první doménová taxonomie 20 kategorií v pěti
  skupinách s definicemi, důkazy, příklady a hranicemi. Zůstává draft;
  in_scope/ambiguous/out_of_scope jsou stavy anotace, nikoli nové třídy.
  Kategorie ani texty nebyly odvozeny z rezervovaných reálných transakcí.
- configs/splits.json má kontrakt šesti syntetických řezů a oddělení identit,
  rodin a skupin; finální registry jsou prázdné a podpory null = neuzavřeno.
  CLI --require-final záměrně vrací kód 2. Nejde o hotové řezy etapy 0.4.
- Vznikl balíček deep_bank se sedmi povolenými vstupy a oddělenými metadaty,
  událostmi a renderováním s nezávislými seedy. Částka null je chybějící,
  řetězec 0.00 je nula; float, NaN a podhaléřové částky kontrakt odmítá.
  Společné technické čištění nečte label a neprovádí se na částce či datu.
  Není úplnou anonymizací; osobní jména a soukromé texty vyžadují krok 1.2.
- Nově ověřeny veřejné identity Alza.cz a.s. (27082440) a VELKÁ PECKA s.r.o.
  (03024130) přes ARES a oficiální weby, nabídka monitorů/nádobí/potravin.
  Uložen jen minimální registrální snapshot, katalog a odkazy v data/README.rst.
  Aliasy jsou modelované, velikosti zatím unknown; etapa 0.2 není splněná.
- Průchod artifacts/generator/core-v1 má 120 řádků, šest interních účtů,
  po 40 pro C01 potraviny, C05 elektroniku a C06 domácnost; tři vývojové
  rodiny a dvě firmy. U Alzy se liší pozorovatelný obsah, takže její jméno
  samo neurčuje kategorii. Prohlédnuty syntetické ukázky všech tří tříd;
  nejde o formální audit pilotu ani o důkaz realistické četnosti poznámek.
- Ověřeno: PYTHONPATH=src python3 -B -m unittest discover -s tests -v —
  29 testů prošlo. Kontrakty brání vstupu štítků a ID, kontroly odmítají
  překryvy rezervovaných registrů, neověřený/fiktivní subjekt a špatnou
  společnou podmínku; změna renderovacího seedu nemění události. Dva nové
  procesy s jiným PYTHONHASHSEED dávají shodná data i manifest.
- Balíček sestaven z místního setuptools, bez stažení ML závislostí,
  nainstalován z wheelu do nového .venv (Python 3.12.3). pip check hlásí
  No broken requirements found. Nainstalované CLI vytvořilo v
  artifacts/generator/core-installed-v1 stejné tři soubory po bajtech jako
  běh ze zdrojů. Existující výstupní adresář se nepřepisuje.
- Souhrn ověření: artifacts/verification/core-v1.json; data/metadata/manifest
  jsou v uvedených ignorovaných výstupech. Zdrojový balíček nemá runtime
  závislosti; build prostředí a velké lokální artefakty nejsou v commitu.
- Dotčeno R01/R02 (pracovní data a pozorovatelnost), R15 (reprodukce), R18
  (AI návrh a ověřené výstupy), částečně F01/F03. F02 a F04 zatím nejsou
  realizované. Soukromé exporty nebyly v tomto celku otevírány ani měněny;
  kořenový README a jiné projekty nebyly upraveny, index zůstává prázdný.
- Připraven návrh prvního commitu o 19 konkrétních souborech. Souhlas s jeho
  obsahem dosud nebyl udělen; před další etapou počkat na schválení níže.

### 2026-11-17 — návaznost na XLLMA a aplikace všech čtyř kroků

- Po kontrole XLLMA uživatel výslovně zadal aplikovat všechny čtyři
  navržené kroky. Tím autorizoval přepracování rozpracovaného celku,
  nikoli provedení starého nebo nového konkrétního commitu.
- 1. Původní základ: přeneseny všechny tři číselníky do data/source/xllma/
  včetně manifestu/hashů. configs/taxonomy.json v0.2.0 zachovává přesně
  89 kódů/názvů/vazeb a 15 původních skupin. Nové G01 je opět Příjmy.
  Experimentálních 29 kategorií Qwenu se nepřebírá. runtime kontroluje
  identitu číselníku a hash kopií; původní XLLMA složku nepotřebuje.
- 2. Omezení a rozhodnutí: taxonomy_decisions.json nezaznamenává žádná
  sloučení, odstranění ani přejmenování. K047 osobní převod zůstává
  v původním slovníku, ale je mimo syntetický train s firemními protistranami.
  K039 neurčeno je evidenční legacy_label pro ambiguous, nikoli automatický
  modelový target. label je pro ambiguous/out_of_scope null; všechny reálné
  řádky zůstanou ve výkazu. Zbývajících 87 kategorií je jen kandidátních;
  final_target_ids=null označuje neuzavřený výběr pro pilot, ne prázdný test.
- 3. Definice: všech 89 položek má nové pracovní definice, důkazy ze sedmi
  polí, pozitivní i nedostatečný příklad a hraniční pravidlo. Příklady jsou
  vymyšlené; reálný test nebyl otevřen ani použit k volbě kategorií.
  Historický slovník a heuristická pravidla XLLMA mohou odrážet dřívější
  návrh původního projektu; nepředstírá se zcela nezávislá historie úlohy.
  Revize upřesňuje například K083/K019, K020/K009, K072/K038 a význam K066.
  Domnělá dovolená/dárek, samotná lékárna a dobírka nejsou důkazem účelu.
- 4. Audit: coverage.py a příkaz audit-taxonomy vytvoří přehled všech
  89 kategorií v JSON/CSV/RST. Oddělují historickou heuristickou referenci,
  staré scénáře, kandidátní názvy a novou ověřenou podporu. Současný audit
  má 14 kategorií se starou nulovou četností. Inventář starého katalogu
  obsahuje 117 položek/67 kategorií; pět fiktivních osob a účetní označení
  nejsou převzaty jako veřejné identity ani jako poskytovatelé generátoru.
  Devadesát položek projde pouze filtrem pro další revizi; sedm kategorií
  má alespoň tři různé kandidátní názvy. To není důkaz nezávislých firem,
  aktuální nabídky, velikosti nebo souladu s novými definicemi.
- Nový katalog zůstává u dvou skutečně ověřených vývojových firem a nabídky
  pro tři kategorie. Žádná z 87 kandidátních tříd zatím nesplňuje rezervace
  train/validation/test. Požadavek nejméně jedné identity a rodiny na každý
  pool je strukturální nutnost, nikoli dostatečný počet příkladů; konkrétní
  minima příkladů jsou dál null a uzavře je syntetický pilot.
- Audit slučuje IČO i propojené očištěné názvy/značky/aliasy a nezapočítává
  vývojové identity do finálních poolů. Překryvy a shodné očištěné formulace
  jsou explicitní blokátory, ne nové entity. Významovou nezávislost rodin
  nelze touto přesnou kontrolou řetězců prokázat; doplní ji etapa 0.3/0.4.
- Generátor a katalog byly převedeny z C01/C05/C06 na K052/K020/K009,
  skupiny G03/G04/G02. Průchod artifacts/generator/taxonomy-v2 má 120 řádků,
  po 40 z každé třídy. Audit je v artifacts/taxonomy/xllma-v2/; metadata
  nejsou vstupní příznaky, žádné finální testové měření neproběhlo.
- 47 testů prošlo: zachování celého slovníku, porušení hashů či mapování,
  oddělené role K039/K047, přenositelnost bez XLLMA, záměna staré/nové
  podpory, duplicita IČO a aliasů, neimplementovaná či shodná očištěná
  rodina, hash vývojových výstupů, null versus nula, a dosavadní kontrakty.
  Strukturální test s umělými fixtures není přidáním fiktivních firem do
  skutečného katalogu a ani při splnění minim neprohlašuje benchmark za hotový.
- CSV snapshoty zachovávají původní CRLF i SHA-256. Projektové .gitattributes
  je omezené na tyto tři soubory a brání normalizaci při checkoutu; jiné
  projekty, zdrojové XLLMA soubory a kořenové README se nemění.
- Doklady aktuální instalace a reprodukce: artifacts/verification/taxonomy-v2.json.
  Wheel v0.2.0 se sestavil a nainstaloval offline; pip check prošel. Instalované
  CLI vytvořilo po bajtech shodné tři soubory generování i tři soubory auditu
  jako běh ze zdrojů; --require-final vrací očekávaný kód 2. Nové ML závislosti,
  modely, chráněná reálná sada a ruční anotace nejsou součástí tohoto celku.
- Dotčeno R01/R02/R14/R15/R18 a částečně F01/F03. Všechny čtyři kroky této
  revize mají konkrétní implementaci a audit; úplný feedback F01–F04 ani
  dokončenou etapu 0.2 tím neoznačujeme za splněné.

## Stav commitu

- Žádný XDEEP commit nebyl schválen ani proveden.
- Zrušené návrhy: původní 8c96d0b051dd… a návrh s 20 kategoriemi
  36e76be4d1617e5d7854824b12da2bea3cedd90ebc9e50a09736a41f47da2a05.
  Oba jsou archivované v ignorovaných commit-reviews jako superseded.
- Stav: čeká na souhlas s přepracovaným konkrétním obsahem 0.0 + 0.1
  a auditem návaznosti/pokrytí před plným rozšířením katalogu etapy 0.2.
- Zpráva: feat: add transaction generator with XLLMA taxonomy.
- Soubory: .gitattributes, .gitignore, PROGRESS.md, README.rst, pyproject.toml;
  configs/taxonomy.json, taxonomy_decisions.json, splits.json, preprocessing.json,
  generator.json; data/README.rst, data/source/merchant_catalog.json,
  registry_snapshot.json; data/source/xllma/category_dictionary.csv,
  main_category_dictionary.csv, category_mapping.csv, catalog_inventory.json,
  manifest.json; src/deep_bank/__init__.py, __main__.py, cli.py, contracts.py,
  generator.py, preprocessing.py, protocol.py, taxonomy.py, coverage.py;
  tests/test_generator_core.py, test_taxonomy_coverage.py
  (vše relativně k XDEEP, celkem 29).
- Otisk a úplný seznam cest: artifacts/commit-reviews/pending.json.
  Soubor sám není důkazem lidského souhlasu. Staging ani commit zatím
  neprovádět; po dokončení kontrol předložit konkrétní návrh uživateli.
