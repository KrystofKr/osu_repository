Veřejné podklady prvního vývojového průchodu
============================================

Katalog vznikl novým ověřením veřejných zdrojů dne 2026-11-17. Neobsahuje
soukromé bankovní exporty, skutečné platby ani původní textové poznámky.
Taxonomie navazuje na původní pevný číselník XLLMA; původ podkladů a jejich
omezení popisuje oddíl níže. Generátor nečte staré bankovní CSV ani predikce.

``source/registry_snapshot.json`` je minimální projekce odpovědí ARES:
IČO, právní název, stav registrace, aktualizace záznamu, datum kontroly a URL.
Ostatní údaje z registru nejsou pro první generátor potřebné a nekopírují se.
``source/merchant_catalog.json`` spojuje právní subjekt a značku s doloženou
nabídkou. Neprokazuje existenci skutečné platby ani skutečného bankovního
descriptoru. Ověření nabídky je aktuální k datu kontroly, nikoli univerzální
doklad každé historické dostupnosti.

Alza.cz
-------

* Právní subjekt: Alza.cz a.s., IČO 27082440.
* Registr: https://ares.gov.cz/ekonomicke-subjekty-v-be/rest/ekonomicke-subjekty/27082440
* Identita na oficiálním webu: https://www.alza.cz/obchodni-podminky-art10.htm
* Monitory: https://www.alza.cz/lcd-monitory/18842948.htm
* Nádobí a kuchyňské náčiní: https://www.alza.cz/dum-a-domaci-potreby/nase-znacky/18857643-e71.htm

Více doložených typů zboží umožňuje odlišné kategorie u stejného obchodníka.
Samotný název Alza se nepovažuje za důkaz elektroniky: generovaná událost
v první verzi uvádí konkrétní předmět nákupu v pozorovatelném poli.

Rohlik.cz
---------

* Právní subjekt: VELKÁ PECKA s.r.o., IČO 03024130.
* Registr: https://ares.gov.cz/ekonomicke-subjekty-v-be/rest/ekonomicke-subjekty/03024130
* Identita na oficiálním webu: https://www.rohlik.cz/stranka/kontakt
* Pečivo: https://www.rohlik.cz/c300101000-bakery
* Mléčné výrobky: https://www.rohlik.cz/c300105000-mlecne-a-chlazene?orderBy=price
* Oficiální popis sortimentu: https://cdn.rohlik.cz/files/finance/Rohlik_prospekt_publikace_v2.pdf

První generace používá výslovný potravinový obsah nákupu. Z názvu prodejce
nelze vyvozovat, že každá skutečná platba znamenala pouze potraviny.

Rozsah ověření
--------------

Velikostní ukazatele nebyly dosud doloženy: ``size_band`` je proto ``unknown``.
Žádná položka se neoznačuje za malou firmu jen podle lokální pobočky.
Vývojový katalog se rozšíří a rozdělí na oddělené identity před finálními
daty. Jeho současné položky se nesmějí vydávat za rezervované testové firmy.
Všechny částky, data, četnosti a zápisy plateb zůstávají modelované.

Generování z uloženého snapshotu funguje offline; ověřování nebo budoucí
aktualizace katalogu jsou samostatné přípravné kroky. Manifest každého běhu
obsahuje hashe konkrétních verzí těchto podkladů i úplné konfigurační snapshoty.

Převzaté číselníky XLLMA a historický inventář
----------------------------------------------

``source/xllma/`` obsahuje nezměněné kopie ``category_dictionary.csv``,
``main_category_dictionary.csv`` a ``category_mapping.csv`` z původního
projektu. První dvě tabulky mají 89 podkategorií a 15 skupin; mapování
sjednocuje také aliasy „kavárny“ a „poštovné“. ``manifest.json`` uchovává
SHA-256 kopií a původ příslušných skriptů. Ověření a generování funguje
bez dostupnosti původní složky XLLMA.
Kopie zachovávají i původní CRLF konce řádků. Úzce omezené pravidlo v
``.gitattributes`` brání jejich změně při checkoutu, aby zůstaly platné hashe.

Četnosti ``Cetnost originalni ...`` jsou historický název pro heuristické
štítky současné plně syntetické reference (1 625 řádků). Nejde o původní
soukromý výpis ani nezávisle ručně ověřené štítky. Syntetické četnosti
popisují 9 000 původních generovaných řádků. Ani jedna se nepovažuje za
podporu nových XDEEP dat. Čtrnáct položek má nulovou společnou četnost;
zůstaly zachovány kvůli úplnému slovníku a stabilním kódům.

``catalog_inventory.json`` je odvozený historický přehled 117 položek
v 67 kategoriích, ne schválený katalog. Původní soubor je identifikován
hashem. Jména pěti fiktivních osob a účetní označení nejsou přenesená jako
veřejné identity. Zamítnuté položky ponechávají jen důvody a metadata;
žádná se nepoužívá pro generování.

Devadesát položek splňuje filtr pro další kontrolu: dobové oficiální
ověření, potvrzená vazba k tehdejší kategorii, zdroj, veřejné jméno a
povolení ve starém projektu. Nejde o nové ověření podle přísnějších pravidel
XDEEP ani o 90 nezávislých firem. Sedm kategorií má alespoň tři různé
kandidátní názvy; před použitelností je nutné prověřit právní identity,
značky, dnešní nabídku a nové přesnější definice (například léčiva či
samostatné poštovné nelze odvodit jen z lékárny či kurýra).

Nové definice XDEEP v ``configs/taxonomy.json`` upřesňují původní názvy,
které neměly jednotnou definici každé položky. Pořadí důkazů a hraniční
konvence popisuje ``configs/taxonomy_decisions.json``. Experimentální
taxonomie 29 kategorií navržených Qwenem nebyla převzata.

Výsledky aktuálního auditu lze reprodukovat příkazem ``audit-taxonomy``
v hlavním README. Nulový počet hotových rezervací je pravdivý vývojový stav,
nikoli důvod domýšlet obchodníky nebo měnit třídy podle finálního testu.
