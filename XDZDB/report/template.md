## 1. Úvod

> Olist: souvislosti zákaznických hodnocení a doby doručení

Projekt prochází celým procesem dobývání znalostí nad historickými objednávkami brazilského tržiště Olist. Cílem je připravit spolehlivá data, interaktivně prozkoumat jejich vlastnosti a vyřešit dvě odlišné analytické úlohy pomocí Python API CleverMineru.

### Cíl a rozsah projektu

Ze sedmi propojených tabulek vznikl pohled s {{ quality.view.rows|number }} unikátními objednávkami a {{ attribute_count }} datovými atributy bez identifikátorů. Jednotkou analýzy je jedna objednávka. Rozsah překračuje požadovaných 25 sloupců a 300 záznamů.

<!-- widths:110,235,166 -->
| Fáze zadání | Provedený postup | Výstup |
| --- | --- | --- |
| Data Preprocessing | Kontrola vstupů, čištění, agregace a vymezení populací. | SQLite a jeden objednávkový CSV pohled. |
| Interactive Analysis | Notebook s filtrem státu, grafy a kontrolou výběru recenzí. | Průzkum rozdělení a příprava kategorií. |
| Data Mining tasks | 4ft-Miner: asociační pravidla. CF-Miner: histogramové skupiny. | Úplné nálezy, metriky a časová kontrola. |

### Orientace ve zprávě

<!-- widths:185,326 -->
| Kapitola | Obsah |
| --- | --- |
| 1–2. Úvod a doména | Motivace, hranice řešení a dvě přesné analytické otázky. |
| 3. Databáze | ER diagram, sedm tabulek, šest vazeb a všech 45 zdrojových polí. |
| 4. Příprava dat | Čištění, bezpečné propojení, výběr recenzí a analytické populace. |
| 5. Analýza a příprava atributů | 33 atributů, kategorizace, časové dělení a interaktivní průzkum. |
| 6. Analytické úlohy | Příprava a řešení úloh 4ft-Miner a CF-Miner. |
| 7–8. Interpretace a závěr | Časová kontrola, omezení, odpovědi na otázky a reprodukce. |

Dokument popisuje vztahy pozorované v dokončeném exportu. Výsledky slouží k pochopení souvislostí mezi objednávkami, hodnocením a logistikou. Nepředstavují predikční model ani důkaz příčiny.

<!-- page -->

## 2. Doména a analytické otázky

### 2.1 Oblast řešení

Olist propojuje zákazníky s více prodejci. Jedna objednávka může obsahovat několik položek, plateb a recenzí. Zákaznické hodnocení může vzniknout během čekání na doručení. Při interpretaci proto rozlišujeme skutečnou dobu doručení, zpoždění proti slibu a čas odpovědi.

Datový základ: {{ source.get('dataset', 'Olist') }}. Období nákupů v pohledu: {{ purchase_period|join(' až ') }}. Používáme objednávky, zákazníky, položky, produkty, prodejce, platby a recenze. Texty recenzí nejsou vstupem dobývání. Zrušené objednávky nejsou součástí populací obou analytických úloh.

### 2.2 AO1: souvislosti nízkého hodnocení

> Které kombinace 1–{{ config.ft.max_length }} vlastností objednávky souvisejí s hodnocením 1–2 hvězdičky?

<!-- widths:150,361 -->
| Položka | Vymezení AO1 |
| --- | --- |
| Typ úlohy | 4ft-Miner, v API proc='4ftMiner'. |
| Populace a cíl | P_review.discovery. Pevný následek low_rating=ano, tedy skóre 1–2. |
| Minimální společná četnost | Base ≥ {{ config.ft.quantifiers.Base }} objednávek splňujících podmínku i nízké skóre. |
| Minimální podíl a síla vztahu | Confidence ≥ {{ config.ft.quantifiers.conf|percent }}, lift ≥ {{ (1 + config.ft.quantifiers.aad)|decimal }}. |
| Smysl výsledku | Popsat skupiny s vyšším podílem nízkých skóre oproti celé způsobilé populaci. |

### 2.3 AO2: skupiny s koncentrovanou dobou doručení

> Ve kterých skupinách doručených objednávek převažuje jedno pásmo doby doručení výrazněji než v celé referenční populaci?

<!-- widths:150,361 -->
| Položka | Vymezení AO2 |
| --- | --- |
| Typ úlohy | CF-Miner, v API proc='CFMiner'. |
| Populace a cíl | P_delivery.discovery. Histogram cíle delivery_band. |
| Rozsah podmínky a četnost | Konjunkce 1–{{ config.cf.max_length }} vlastností. Base ≥ {{ config.cf.quantifiers.Base }} objednávek v celé skupině. |
| Koncentrace a rozdíl | RelMax ≥ {{ config.cf.quantifiers.RelMax|percent }}. Převaha stejného pásma nad referencí ≥ {{ (100 * config.cf.min_difference)|decimal }} procentních bodů. |
| Smysl výsledku | Najít dostatečně velké skupiny s odlišným rozdělením doby doručení. |

Prahy a populace jsou před kontrolním vyhodnocením pevně dané. Na pozdějších objednávkách ověřujeme stejné podmínky. Podle jejich výsledků nehledáme nové skupiny ani neupravujeme zadání úloh.

<!-- page -->

## 3. Databáze

### 3.1 ER diagram a tabulky

<!-- image-height:375 -->
![Obr. 1: Šest ověřených vazeb. Uvedená maxima potomků jsou pozorována v exportu.](../figures/er_diagram.png)

<!-- widths:100,70,341 -->
| Tabulka | Řádků | Úloha a logický klíč |
| --- | --- | --- |
| orders | {{ quality.sources.orders.rows|number }} | Objednávky a termíny. Klíč: {{ quality.sources.orders.primary_key|join(', ') }} |
| customers | {{ quality.sources.customers.rows|number }} | Zákaznické záznamy. Klíč: {{ quality.sources.customers.primary_key|join(', ') }} |
| order_items | {{ quality.sources.order_items.rows|number }} | Položky a ceny. Klíč: {{ quality.sources.order_items.primary_key|join(', ') }} |
| products | {{ quality.sources.products.rows|number }} | Produkty a jejich vlastnosti. Klíč: {{ quality.sources.products.primary_key|join(', ') }} |
| sellers | {{ quality.sources.sellers.rows|number }} | Prodejci a lokality. Klíč: {{ quality.sources.sellers.primary_key|join(', ') }} |
| order_payments | {{ quality.sources.order_payments.rows|number }} | Platební záznamy. Klíč: {{ quality.sources.order_payments.primary_key|join(', ') }} |
| order_reviews | {{ quality.sources.order_reviews.rows|number }} | Hodnocení a odpovědi. Klíč: {{ quality.sources.order_reviews.primary_key|join(', ') }} |

Vazby propojují orders.customer_id s customers.customer_id, order_items.order_id s orders.order_id, order_items.product_id s products.product_id, order_items.seller_id s sellers.seller_id a order_id v platbách i recenzích s orders.order_id.

Vazba customers→orders je přes customer_id v tomto exportu 1:1. Opakované nákupy téže osoby určuje customer_unique_id. Identifikátor review_id není globálně unikátní. Recenze proto zachovává technický klíč review_row_id. Ostatní vazby jsou 1:N, rodič může mít nula potomků.

<!-- page -->

### 3.2 Sloupce objednávek, zákazníků a položek

Zdrojová vrstva raw_* v SQLite zachovává původní textové hodnoty. Prázdné pole je null. Doslovné hodnoty NA nebo NULL se automaticky neztrácejí. Následující dvě strany popisují všech 45 zdrojových polí sedmi hlavních tabulek.

<!-- widths:198,313 -->
| Tabulka.sloupec | Význam |
| --- | --- |
| orders.order_id | Identifikátor objednávky. Propojuje položky, platby a recenze. |
| orders.customer_id | Identifikátor zákaznického záznamu dané objednávky. |
| orders.order_status | Stav objednávky. Doručené objednávky mají delivered. |
| orders.order_purchase_timestamp | Místní čas nákupu bez přiřazené časové zóny. |
| orders.order_approved_at | Čas schválení platby. |
| orders.order_delivered_carrier_date | Čas předání objednávky dopravci. |
| orders.order_delivered_customer_date | Čas skutečného doručení zákazníkovi. |
| orders.order_estimated_delivery_date | Slíbené datum doručení. Porovnává se kalendářní den. |
| customers.customer_id | Identifikátor zákaznického záznamu dané objednávky. |
| customers.customer_unique_id | Identita zákazníka napříč objednávkami. Je odlišná od customer_id. |
| customers.customer_zip_code_prefix | Prefix PSČ zákazníka. Pracovní vrstva má pětimístný text včetně nul. |
| customers.customer_city | Město zákazníka. |
| customers.customer_state | Zkratka brazilského státu zákazníka. |
| order_items.order_id | Identifikátor objednávky. Propojuje položky, platby a recenze. |
| order_items.order_item_id | Kladné pořadí položky uvnitř objednávky. Je součástí složeného klíče. |
| order_items.product_id | Identifikátor produktu. |
| order_items.seller_id | Identifikátor prodejce. |
| order_items.shipping_limit_date | Termín předání položky dopravci. |
| order_items.price | Cena jedné položky bez dopravy, v BRL. |
| order_items.freight_value | Dopravné jedné položky, v BRL. |

Položka znamená položkový řádek objednávky. Opakovaný produkt se do počtu položek započítá znovu, do počtu různých produktů jednou. Měnou cen a plateb je brazilský real (BRL).

<!-- page -->

### 3.3 Sloupce produktů, prodejců, plateb a recenzí

<!-- widths:198,313 -->
| Tabulka.sloupec | Význam |
| --- | --- |
| products.product_id | Identifikátor produktu. |
| products.product_category_name | Původní kód kategorie. Překlad se nepoužívá pro dobývání. |
| products.product_name_lenght | Délka názvu produktu. Původní pravopis pole je zachovaný. |
| products.product_description_lenght | Délka popisu produktu. Původní pravopis pole je zachovaný. |
| products.product_photos_qty | Počet fotografií. Platné je nezáporné celé číslo včetně nuly. |
| products.product_weight_g | Hmotnost produktu v gramech. Nekladná hodnota je v pracovní vrstvě neznámá. |
| products.product_length_cm | Délka produktu v cm. Pro odvození objemu musí být kladná. |
| products.product_height_cm | Výška produktu v cm. Pro odvození objemu musí být kladná. |
| products.product_width_cm | Šířka produktu v cm. Pro odvození objemu musí být kladná. |
| sellers.seller_id | Identifikátor prodejce. |
| sellers.seller_zip_code_prefix | Prefix PSČ prodejce. Pracovní vrstva zachovává pětimístný text. |
| sellers.seller_city | Město prodejce. |
| sellers.seller_state | Zkratka brazilského státu prodejce. |
| order_payments.order_id | Identifikátor objednávky. Propojuje položky, platby a recenze. |
| order_payments.payment_sequential | Kladné pořadí platebního záznamu. Je součástí složeného klíče. |
| order_payments.payment_type | Původní označení typu platby. |
| order_payments.payment_installments | Počet splátek. Platné je nezáporné celé číslo, nula se zachovává. |
| order_payments.payment_value | Částka platebního záznamu v BRL. |
| order_reviews.review_id | Identifikátor recenze. Není globálně unikátní, nepoužívá se jako samostatný klíč. |
| order_reviews.order_id | Identifikátor objednávky. Propojuje položky, platby a recenze. |
| order_reviews.review_score | Původní známka zákazníka. Pro analýzu je přípustné celé skóre 1–5. |
| order_reviews.review_comment_title | Volitelný nadpis recenze. Není vstupem dobývání. |
| order_reviews.review_comment_message | Volitelný text recenze. Není vstupem dobývání. |
| order_reviews.review_creation_date | Čas vytvoření dotazníku, nikoli čas zákazníkovy odpovědi. |
| order_reviews.review_answer_timestamp | Čas odpovědi rozhodující při výběru poslední recenze. |

Technické review_row_id není 46. zdrojové pole. Původní názvy obsahující lenght zůstávají zachované. Volitelný překlad kategorií slouží jen pro zobrazení. Geolokační tabulka není do analýzy zahrnuta.

<!-- page -->

## 4. Příprava dat

Fáze zadání: Data Preprocessing

### 4.1 Kontrola a čištění vstupů

Import ověřuje kontrolní součty, schémata, unikátnost klíčů a šest cizích klíčů. Konflikt klíče nebo neplatná povinná vazba import zastaví. Státy se oříznou a převedou na velká písmena, PSČ zůstanou textem s počátečními nulami. Časy se parsují formátem YYYY-MM-DD HH:MM:SS bez domýšlení časové zóny.

Přesných duplicit bylo odstraněno {{ duplicate_count|number }}. Záporná cena nebo doprava vyřadí celou objednávku do karantény, zde {{ quality.quarantine.orders|number }} objednávek. Neplatná měření a časy jsou neznámé. Neúplné agregáty se nenahrazují součtem jen známých částí. Úpravy probíhají v pandas. SQLite uchovává původní raw data i výsledné analytické vrstvy.

### 4.2 Bezpečné spojení a kontrola částek

Položky se obohatí o produkt a prodejce a agregují na order_id. Platby se agregují odděleně. Recenze se vybere samostatně. Až potom se vše připojí k objednávce. Přímý join dvou položek a dvou plateb by vytvořil čtyři řádky a zdvojnásobil částky.

<!-- widths:150,135,135,91 -->
| Součet v centavos | Před agregací | Po agregaci | Rozdíl |
| --- | --- | --- | --- |
| Cena položek | {{ financial.price_cents.before|number }} | {{ financial.price_cents.after|number }} | {{ financial.price_cents.difference|number }} |
| Dopravné | {{ financial.freight_value_cents.before|number }} | {{ financial.freight_value_cents.after|number }} | {{ financial.freight_value_cents.difference|number }} |

Převod přes Decimal uchovává celé centavos, 100 centavos = 1 BRL. Rozdíly plateb proti ceně s dopravou se evidují, nevyrovnávají se uměle. Příznak má {{ quality.quality_flags.payment_mismatch|number }} objednávek.

### 4.3 Výběr recenze a populací

Z odpovědí se známým časem se vybere poslední recenze. Shodu rozhoduje review_id a kanonický JSON původních polí. Teprve pak se ověří skóre 1–5. Nevyhovující poslední recenze se nenahrazuje starší.

<!-- widths:220,97,97,97 -->
| Populace | Celkem | Discovery | Control |
| --- | --- | --- | --- |
{% for name, counts in categories.counts.items() %}
| {{ name }} | {{ (counts.discovery + counts.control)|number }} | {{ counts.discovery|number }} | {{ counts.control|number }} |
{% endfor %}

P_delivery zahrnuje delivered, známý nákup a doručení a nezáporný interval. P_review přidává platné vybrané skóre a známý nezáporný slib. P_review_after_delivery je pouze doplňkový výběr odpovědí při doručení nebo později podle přesných časů. Hlavní analýza obsahuje i dřívější recenze.

<!-- page -->

## 5. Analýza a příprava atributů

### 5.1 Definice analytického pohledu

Každá objednávka má právě jeden řádek. Následující dvě strany definují všech 33 datových atributů. Identifikátory, přesné původní časy, kontrolní příznaky a technické peněžní sloupce *_cents se do tohoto počtu nezapočítávají. Null znamená neznámou nebo neplatnou hodnotu.

<!-- widths:140,91,280 -->
| Atribut | Typ/jednotka | Definice |
| --- | --- | --- |
| order_status | kategorie | Stav objednávky po oříznutí mezer. |
| purchase_year | celé číslo | Rok nákupu. |
| purchase_month | 1–12 | Měsíc nákupu. |
| purchase_weekday | 0–6 | Den nákupu: pondělí 0, neděle 6. |
| customer_state | kategorie | Oříznutá velká brazilská zkratka. Neplatná hodnota je neznámá. |
| approval_hours | hodiny | Přesný rozdíl schválení a nákupu. Záporný interval je null. |
| dispatch_days | kalendářní dny | Datum předání dopravci minus datum nákupu. Opačné pořadí časů je null. |
| delivery_days | kalendářní dny | Datum doručení minus datum nákupu. Opačné pořadí časů je null. |
| promised_days | kalendářní dny | Slíbené datum minus datum nákupu. Stejný den je přípustný, záporné dny jsou null. |
| delay_days | podepsané dny | Datum doručení minus slíbené datum. Záporná hodnota znamená dřívější doručení. |
| item_count | počet | Počet položkových řádků. Objednávka bez položek má null. |
| product_count | počet | Počet různých produktů v objednávce. |
| seller_count | počet | Počet různých prodejců v objednávce. |
| category_count | počet | Počet různých kategorií, pouze jsou-li známé všechny kategorie položek. |
| goods_value | BRL | Součet cen všech položek. Neúplnost zneplatní celý agregát. |
| freight_value | BRL | Součet dopravného všech položek. Neúplnost zneplatní celý agregát. |
| freight_ratio | podíl | Dopravné / cena zboží. Poměr se počítá pouze pro známou kladnou cenu zboží. |

Kalendářní dny jsou rozdílem dat po normalizaci na půlnoc. Atribut approval_hours používá přesný čas. Atribut promised_days připouští slib v den nákupu. Atribut delay_days je podepsaný, záporná hodnota znamená doručení před slibem.

<!-- page -->

### 5.2 Další atributy a ukázka řádku

<!-- widths:140,91,280 -->
| Atribut | Typ/jednotka | Definice |
| --- | --- | --- |
| mean_item_price | BRL | Cena zboží / počet položkových řádků. |
| max_item_price | BRL | Maximum ceny položky, pouze jsou-li známé ceny všech položek. |
| main_category | kategorie | Kategorie s nejvyšším součtem cen položek. Při shodě rozhoduje nejmenší kód. Neúplné podklady dávají null. |
| main_category_share | podíl | Cena hlavní kategorie / známá kladná cena zboží. |
| total_weight_g | gramy | Součet hmotností všech položek. Každá musí být známá a kladná. |
| mean_item_volume_cm3 | cm³ | Průměr objemu délka × výška × šířka přes položky. Všechny rozměry musí být známé a kladné. |
| mean_product_photos | průměr | Průměr počtu fotografií přes položky. Vyžaduje úplnost, nula je platná. |
| cross_state_item_share | podíl 0–1 | Podíl položek od prodejce z jiného státu. Vyžaduje úplné lokality všech položek. |
| payment_value | BRL | Součet plateb. Záporná nebo chybějící částka zneplatní agregát. |
| payment_record_count | počet | Počet platebních řádků. Bez platebního záznamu je 0, částka zůstává null. |
| main_payment_type | kategorie | Typ s nejvyšším součtem plateb. Při shodě rozhoduje nejmenší kód. Vyžaduje úplné podklady. |
| max_installments | počet | Maximum splátek při úplných platných podkladech. Nula se zachovává. |
| payment_type_count | počet | Počet různých typů plateb, pouze jsou-li známé všechny typy. |
| review_score | celé 1–5 | Skóre poslední vybrané odpovědi. Nevyhovující odpověď se nenahrazuje starší. |
| low_rating | ano/ne/null | Pro skóre 1–2 má hodnotu ano, pro 3–5 hodnotu ne. Chybějící skóre není spokojenost. |
| review_lag_days | kalendářní dny | Datum odpovědi minus datum doručení. Přesný čas odpovědi musí být při doručení nebo později. |

#### Ukázka skutečné objednávky

Řádek pochází z P_review.discovery. Hodnota goods_value_cents je přesný technický součet v centavos. Podle order_id lze dohledat zdrojové položky, platby a recenze.

<!-- widths:180,331 -->
| Pole | Hodnota |
| --- | --- |
{% for name in sample_columns if name in sample %}
| {{ name }} | {{ sample[name] if sample[name] is not none else 'neznámé' }} |
{% endfor %}

<!-- page -->

### 5.3 Časové dělení a kategorizace

#### Oddělení hledání vztahů a kontroly

Hranice nákupů {{ categories.cutoff }} je první celý den zahrnující alespoň {{ categories.fraction_requested|percent }} P_delivery. Nákupy do tohoto dne včetně tvoří discovery, pozdější tvoří control. Nákupy téhož dne se nerozdělují. Hranice je společná pro všechny populace.

#### Převod atributů pro CleverMiner

Cenové kvartily a pět nejčetnějších známých kategorií se určí jen z P_delivery.discovery a potom zmrazí. Kontrolní data hranice neovlivní. Cenové řezy v BRL jsou {{ categories.price_cuts|map('decimal')|join(', ') or 'žádné' }}. Intervaly zahrnují pravou hranici. Missing značí neznámou vysvětlující hodnotu. Chybějící cíl se nedoplňuje jako spokojenost.

<!-- widths:145,366 -->
| Atribut | Kategorie |
| --- | --- |
{% for name in band_names %}
| {{ name }} | {{ categories.categories[name]|join(', ') }} |
{% endfor %}

<!-- image-height:165 -->
![Obr. 2: Rozdělení skóre a doby doručení v discovery. Každý graf uvádí vlastní populaci a počet.](../figures/overview.png)

Číselné hodnoty se převádějí na pásma vhodná pro hledání kategoriálních podmínek. Hranice pásem doby doručení a zpoždění jsou předem stanovené, cenová pásma vycházejí z průzkumných kvartilů.

<!-- page -->

### 5.4 Interaktivní analýza

Fáze zadání: Interactive Analysis

#### Průzkum v notebooku

Notebook analysis.ipynb zobrazuje skóre, doručování, ceny, dopravné a státy zákazníků. Změna selected_state, například na SP, přepočítá průzkum v discovery. Prázdný filtr má nedostupné podíly. Globální příklady minerů a diagnostika všech období zůstávají stejné.

<!-- image-height:175 -->
![Obr. 3: Podíl nízkých skóre podle zpoždění. Graf používá jen discovery a uvádí četnosti.](../figures/delay_rating.png)

#### Vliv výběru recenzí na závěry

Diagnostika níže zahrnuje celé období a pouze zpoždění 8+ dní. Filtr odpovědí až po doručení mění složení skupiny, původní známky se nemění. Na rozdíl od grafu nejde jen o discovery.

<!-- widths:220,97,97,97 -->
| Skupina při zpoždění 8+ dní | Objednávky | Nízká skóre | Podíl |
| --- | --- | --- | --- |
| Hlavní P_review | {{ late.before_filter_n|number }} | {{ late.low_n_before|number }} | {{ late.low_share_before|percent }} |
| Doplňkový výběr po doručení | {{ late.retained_n|number }} | {{ late.low_n_retained|number }} | {{ late.low_share_retained|percent }} |
| Mimo doplňkový výběr | {{ late.excluded_n|number }} | {{ late.low_n_excluded|number }} | {{ late.low_share_excluded|percent }} |

> Proto hlavní P_review zahrnuje i odpovědi před doručením. Objednávky mimo doplňkový výběr zůstávají v hlavní analýze. Výsledek nelze označit za hodnocení zkušenosti výhradně po převzetí.

Průzkum cen a dopravného je v figures/price_freight.png. Zobrazuje neadjustované podíly, neprokazuje samostatný účinek ceny nebo dopravy. Mediány podle státu a velikosti skupin ukazuje figures/states.png. Rozdíl mediánů sám není důkazem příčiny.

<!-- page -->

## 6. Analytické úlohy

Fáze zadání: Data Mining tasks

### 6.1 AO1 — 4ft-Miner

### Příprava úlohy

Vstupem je P_review.discovery. Podmínka spojuje 1–{{ config.ft.max_length }} jednotlivé kategorie různých atributů a následek je pevně low_rating=ano. Vysvětlující atributy: {{ config.ft.attributes|join(', ') }}.

Prahy: Base ≥ {{ config.ft.quantifiers.Base }}, confidence ≥ {{ config.ft.quantifiers.conf|percent }}, lift ≥ {{ (1 + config.ft.quantifiers.aad)|decimal }} (aad ≥ {{ config.ft.quantifiers.aad|decimal }}).

### Řešení a úplný výsledek

Python API CleverMineru {{ cleverminer_version }} s proc='4ftMiner' nalezlo pravidel: {{ ft.rule_count|number }}. Populace má {{ ft.population_n|number }} objednávek. Nízkých skóre bylo {{ ft.positive_n|number }}, reference je {{ ft.reference|percent }}. Úplné podmínky a metriky jsou v outputs/results.json a ft.csv. Čtyřpolní tabulky a kvantifikátory z API se nezávisle ověřují.

<!-- widths:200,65,80,96,70 -->
| Vybraná podmínka | Base a | Skupina a+b | Confidence | Lift |
| --- | --- | --- | --- | --- |
{% for rule in presentation.ft %}
| {{ rule.condition|condition }} | {{ rule.base|number }} | {{ rule.segment_n|number }} | {{ rule.confidence|percent }} | {{ rule.lift|decimal }} |
{% endfor %}

Příklady vybírá pouze discovery: kratší podmínka, vyšší Base a lift. Jaccardova shoda nad 0,95 omezuje téměř totožné skupiny.

### Čtení jednoho pravidla

{% if ft_example %}
Podmínka A znamená: {{ ft_example.condition|describe }}. Následek S: skóre 1–2.

<!-- widths:170,170,171 -->
| | S: skóre 1–2 | ne S: skóre 3–5 |
| --- | --- | --- |
| A | {{ ft_example.fourfold[0]|number }} | {{ ft_example.fourfold[1]|number }} |
| ne A | {{ ft_example.fourfold[2]|number }} | {{ ft_example.fourfold[3]|number }} |

Ve skupině je {{ ft_example.base|number }} nízkých skóre z {{ ft_example.segment_n|number }} objednávek ({{ ft_example.confidence|percent }}), proti {{ ft_example.reference|percent }} v celé populaci. Lift {{ ft_example.lift|decimal }} udává poměr těchto podílů.
{% else %}
Žádné pravidlo nesplnilo průzkumné prahy.
{% endif %}

Význam metrik: Base = a, confidence = a/(a+b), support = a/N, reference = (a+c)/N, lift = confidence/reference, aad = lift−1. Písmena a, b, c, d odpovídají buňkám tabulky po řádcích. Pravidla se překrývají, jejich četnosti se nesčítají.

<!-- page -->

### 6.2 AO2 — CF-Miner

#### Příprava úlohy

Vstupem je P_delivery.discovery včetně objednávek bez recenze. Podmínka kombinuje 1–{{ config.cf.max_length }} kategorie. Vysvětlující atributy: {{ config.cf.attributes|join(', ') }}.

Cílem je delivery_band s pořadím {{ config.cf.target_order|join(', ') }} kalendářních dnů. Base ≥ {{ config.cf.quantifiers.Base }} zde označuje celou skupinu. RelMax ≥ {{ config.cf.quantifiers.RelMax|percent }} požaduje koncentraci v jednom pásmu. Následný rozdíl proti referenci musí být alespoň {{ (100 * config.cf.min_difference)|decimal }} procentních bodů.

#### Řešení a úplný výsledek

Python API s proc='CFMiner' nalezlo skupin: {{ cf.rule_count|number }}. Dodatečný rozdíl splnilo skupin: {{ cf.selected_count|number }}. Četnosti se párují s názvy kategorií z API a nezávisle přepočítávají. Výstupy outputs/results.json a cf.csv obsahují i případné skupiny selected=false.

<!-- image-height:185 -->
![Obr. 4: Histogram vybrané CF skupiny proti P_delivery.discovery.](../figures/cf_histogram.png)

{% if cf_example %}
Podmínka skupiny: {{ cf_example.condition|condition }}. Věcně jde o: {{ cf_example.condition|describe }}.

<!-- widths:100,137,137,137 -->
| Doba doručení | Počet ve skupině | Podíl skupiny | Referenční podíl |
| --- | --- | --- | --- |
{% for band in cf.target_order %}
| {{ band }} | {{ cf_example.histogram[band]|number }} | {{ cf_example.shares[band]|percent }} | {{ cf_example.reference_shares[band]|percent }} |
{% endfor %}

Z {{ cf_example.segment_n|number }} objednávek spadá {{ cf_example.dominant_share|percent }} do pásma {{ cf_example.dominant_band }}. Reference je {{ cf_example.reference_share|percent }}, rozdíl {{ cf_example.difference_pp|decimal }} procentního bodu.
{% else %}
Žádná CF skupina nesplnila průzkumný výběr.
{% endif %}

Dodatečný filtr porovnává podíl dominantního pásma s podílem stejného pásma v celé referenční populaci. Hledání skupin provádí CleverMiner. Široké pásmo doby doručení nepředpovídá přesný termín jednotlivé objednávky.

<!-- page -->

## 7. Interpretace výsledků

### 7.1 Porovnání s pozdějším obdobím

Na control se vyhodnocují stejné průzkumné podmínky bez nového hledání. Kategorie a prahy zůstávají zmrazené. U CF je testovaným pásmem původní discovery maximum. Reference se přepočte pro celé příslušné kontrolní období.

<!-- widths:170,113,114,114 -->
| P_review | Objednávky | Nízká skóre | Podíl |
| --- | --- | --- | --- |
{% for cohort in ('discovery', 'control') %}
{% set profile = review_profiles[cohort] %}
| {{ cohort }} | {{ profile.n|number }} | {{ profile.low_n|number }} | {{ (profile.low_n / profile.n if profile.n else none)|percent }} |
{% endfor %}

Všechna původní kritéria splnilo na kontrole {{ ft.control.stable_rules|number }} z {{ ft.rule_count|number }} FT pravidel a {{ cf.control.stable_rules|number }} z {{ cf.rule_count|number }} CF skupin. Jde o splnění prahů, nikoli vyřazování objednávek.

<!-- widths:190,105,105,111 -->
| FT podmínka | Conf. discovery | Conf. control | Všechny prahy control |
| --- | --- | --- | --- |
{% for rule in presentation.ft %}
| {{ rule.condition|condition }} | {{ rule.confidence|percent }} | {{ rule.control.get('confidence')|percent }} | {{ rule.control.stable_thresholds|yes_no }} |
{% endfor %}

{% if cf_example %}
{% if cf_example.control.status == 'available' %}
Stejná CF skupina má na kontrole {{ cf_example.control.segment_n|number }} případů. Původní pásmo {{ cf_example.control.dominant_band }} tvoří {{ cf_example.control.dominant_share|percent }}, reference je {{ cf_example.control.reference_share|percent }}, rozdíl {{ cf_example.control.difference_pp|decimal }} procentního bodu. Nesplněné prahy: {{ cf_failed_thresholds|join(', ') or 'žádné' }}.
{% else %}
{{ cf_example.control.reason }}
{% endif %}
{% endif %}

> Absolutní Base se na menším kontrolním vzorku splňuje obtížněji. Vysoký relativní podíl sám neznamená splnění všech kritérií. Nedostupná kontrola se neinterpretuje jako nulový výskyt.

### 7.2 Platnost a omezení závěrů

- AO1 popisuje doručené objednávky s platným vybraným skóre a potřebnými termíny. Chybějící recenze neznamená spokojenost.
- Skutečné zpoždění není při nákupu známé. Odpověď před doručením vytváří zpětnou souvislost s pozdějším výsledkem, nikoli predikci při nákupu.
- Pravidla se překrývají. Jejich počet není počet nezávislých objevů. Prahy nejsou testem statistické významnosti po hledání mnoha podmínek.
- Časová kontrola porovnává nákupní kohorty nad finálním exportem. Není to backtest údajů dostupných k datu rozdělení.
- Vztah není důkaz příčiny. Výsledky nelze bez dalších dat přenést na zrušené objednávky, všechny zákazníky nebo současný trh. AO2 neudává přesnou záruku doručení.

<!-- page -->

## 8. Závěr

### 8.1 Dosažené výsledky

Vznikl postup od sedmi tabulek přes {{ quality.view.rows|number }} objednávek a 33 atributů k interaktivní analýze a dvěma typům dobývání. 4ft-Miner nalezl pravidel: {{ ft.rule_count|number }}. CF-Miner nalezl skupin: {{ cf.rule_count|number }}, dodatečný výběr splnilo: {{ cf.selected_count|number }}.

{% if ft_example %}
- AO1 — {{ ft_example.condition|describe }}: {{ ft_example.base|number }} nízkých skóre z {{ ft_example.segment_n|number }} objednávek, tedy {{ ft_example.confidence|percent }} proti {{ ft_example.reference|percent }} v celé populaci. Lift {{ ft_example.lift|decimal }}. Na kontrole {{ ft_example.control.get('confidence')|percent }}.
{% else %}
- AO1 — žádné pravidlo nesplnilo průzkumné prahy.
{% endif %}
{% if cf_example %}
- AO2 — {{ cf_example.condition|describe }}: v pásmu {{ cf_example.dominant_band }} je {{ cf_example.dominant_share|percent }} z {{ cf_example.segment_n|number }} objednávek, o {{ cf_example.difference_pp|decimal }} procentního bodu nad referencí.{% if cf_example.control.status == 'available' %} V kontrolní skupině s {{ cf_example.control.segment_n|number }} případy je v původním pásmu {{ cf_example.control.dominant_share|percent }} objednávek.{% if not cf_example.control.thresholds_passed.Base %} Počet {{ cf_example.control.segment_n|number }} nesplňuje Base ≥ {{ config.cf.quantifiers.Base }}.{% elif not cf_example.control.stable_thresholds %} Původní prahy kontroly nejsou všechny splněné.{% endif %}{% else %} Kontrola není dostupná.{% endif %}
{% else %}
- AO2 — žádná CF skupina nesplnila průzkumný výběr.
{% endif %}

{% if ft_example or cf_example %}
Zjištění jsou popisná. Je nutné sledovat velikost skupin, čas odpovědi a změnu referenčních podílů mezi obdobími.
{% else %}
Žádný nález nesplnil průzkumný výběr. Nulový nález neprokazuje neexistenci jiných vztahů.
{% endif %}

### 8.2 Opakování postupu a podklady

Příkazy se spouštějí z kořene XDZDB s Pythonem 3.12. Hlavním postupem je analysis.ipynb. Obsahuje načtení a přípravu dat, interaktivní průzkum, spuštění obou minerů, kontrolní vyhodnocení a vytvoření této zprávy.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py
```

Databáze je data/olist.sqlite. Jediný CSV pohled je data/orders.csv. Úplné výsledky jsou v outputs/results.json, přehledná pravidla v outputs/ft.csv a cf.csv. Notebook lze také otevřít a provést po jednotlivých buňkách. Přepínač run.py --markdown přidá vyplněnou textovou verzi report/report.md.

### 8.3 Zdroje a prostředí

Data: {{ source.get('dataset_page', 'https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce') }}. Licence dle manifestu: {{ source.get('license', 'neuvedena') }}. Původ a kontrolní součty zdrojových CSV jsou v data/raw/source.json.

API a metodika: https://www.cleverminer.org/doc/index.html. Písma DejaVu Sans: https://dejavu-fonts.github.io/. Licence v report/assets/LICENSE-DejaVu.txt obsahuje podmínky Bitstream Vera a oznámení o úpravách DejaVu v public domain.

Prostředí: {{ versions }}. Závislosti jsou v requirements.txt. Tento dokument vznikl ze stejných výsledků jako tabulky notebooku.

### 8.4 Projekt na GitHubu

[https://github.com/KrystofKr/osu_repository/tree/main/XDZDB](https://github.com/KrystofKr/osu_repository/tree/main/XDZDB)
