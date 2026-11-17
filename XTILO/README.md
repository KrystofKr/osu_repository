# XTILO — interpret parciálně rekurzivních funkcí

Kryštof Kristuf - P26127

Projekt interpretu PRF v Pythonu 3.10+. Pro běh a testy používá pouze
standardní knihovnu. Balíček obsahuje neměnné uzly AST, odvozování arit
a validaci grafu. Evaluátor, parser a CLI dosud nejsou implementovány.
Osobní varianta vychází z číslic `(a, b, c) = (1, 2, 7)` s konvencí EQ.

## Práce bez instalace

Následující příkazy spouštěj z adresáře `XTILO/`.
Virtuální prostředí ani instalace balíčku nejsou potřeba.

Ověření importu lokálního balíčku v shellu Bash:

```bash
PYTHONPATH=src python3 -c 'import prf_interpreter; print(prf_interpreter.__file__)'
```

Standardní příkaz pro testy:

```bash
python3 -m unittest discover -s tests -t . -v
```

Soubor `tests/__init__.py` přidává lokální `src/` do vyhledávací cesty Pythonu.
Test importu spouští nový proces s vypnutými `site-packages` a ignorováním
proměnných prostředí Pythonu (`-E -S`). Kontroluje načtení místních zdrojů
bez instalace; vyhodnocování funkcí ještě netestuje.

## Struktura a instalace

- `src/prf_interpreter/`: zdrojový balíček s veřejným názvem `prf_interpreter`.
- `tests/`: automatizované testy, které budou přibývat s implementací.
- `pyproject.toml`: metadata a nastavení volitelné instalace balíčku.

Volitelně lze balíček instalovat do vlastního prostředí příkazem
`python3 -m pip install .`. Sestavení používá setuptools; balíček nemá
běhové závislosti.

## AST a evaluátor

AST je datový popis stavby funkce. Například zápis
`COMPOSITION(SUCCESSOR, SUCCESSOR)` popisuje složení následníka se sebou samým,
tedy matematicky `S(S(x))`. Samotný strom neprovádí výpočet.

Evaluátor bude strom procházet a aplikovat pravidla jeho uzlů na konkrétní
argumenty. Pro vstup `3` by nejprve vnitřní následník vytvořil `4` a vnější
následník potom `5`.
