# Obserwacja Księżyca — `moon_observer.py`

Program wyszukuje **do pięciu najlepszych terminów** (domyślnie), gdy Księżyc ma spełniać zadane warunki nad horyzontem i Słońce oświetla niebo nie mocniej niż ustawisz. Obliczenia opierają się na bibliotece [**astral**](https://github.com/sffjunkie/astral).

## Wymagania

- Python 3.9+ (potrzebne są m.in. `zoneinfo` i adnotacje typów)
- Pakiet z `requirements.txt`

## Instalacja

```bash
cd /ścieżka/do/astro_bodies
python3 -m venv env
source env/bin/activate   # Windows: env\Scripts\activate
pip install -r requirements.txt
```

Uruchamianie z wirtualnego środowiska:

```bash
./env/bin/python moon_observer.py --help
```

## Co program robi (w skrócie)

1. Przeszukuje czas od **„teraz”** w wybranej strefie (`--tz`), krokiem co `--step` minut.
2. Odrzuca terminy, które nie spełniają filtrów:
   - `--min-moon-alt` — minimalna wysokość Księżyca nad horyzontem (°),
   - `--max-sun-alt` — maksymalna wysokość Słońca (°); im niższa wartość, tym „ciemniejsze” niebo (np. `-6` to wieczór/morning civil twilight).
3. Z kandydatów wybiera najlepsze wg wewnętrznego **score** (wysokość Księżyca + bonus za oświetlenie tarczy z fazy, z karą gdy „nie jest ciemno” wg kryterium `Sun <= -6°` w score).
4. Dla każdego wybranego momentu **doprecyzowuje** czas co 1 minutę w okolicy trafienia.

## Parametry

| Parametr | Domyślnie | Opis |
|----------|-----------|------|
| `--lat`, `--lon` | — | Wymagane przy pojedynczej lokalizacji (nie używaj z `--find-place-poland`). |
| `--tz` | `Europe/Warsaw` | Strefa czasowa IANA. |
| `--days` | *(brak)* | Sztywny zakres w dniach. **Jeśli pominięty**, skrypt **sam rozszerza** przedział: 30 → 90 → 180 → 365 → 730 → 1825 → 3650 dni, aż znajdzie wyniki lub osiągnie limit. |
| `--step` | `5` | Krok przeszukiwania (minuty). |
| `--top` | `5` | Ile najlepszych terminów wypisać. |
| `--min-moon-alt` | `0` | Minimalna wysokość Księżyca (°). |
| `--max-sun-alt` | `-6` | Maksymalna wysokość Słońca (°). Przykłady: `-6` (świt/zmierzch cywilny), `-12` (nautical), `-18` (astronomiczna noc). |
| `--find-place-poland` | `False` | Zamiast `--lat`/`--lon` sprawdza **listę miast w Polsce** w kodzie i wypisuje najlepsze miejsca dla tych samych filtrów. |

## Przykłady poleceń

**Jedna lokalizacja (np. Warszawa), domyślne filtry, auto-rozszerzanie zakresu:**

```bash
./env/bin/python moon_observer.py --lat 52.2297 --lon 21.0122 --tz Europe/Warsaw
```

**Stały zakres 14 dni (bez auto-rozszerzania):**

```bash
./env/bin/python moon_observer.py --lat 52.2297 --lon 21.0122 --tz Europe/Warsaw --days 14
```

**Wysoki Księżyc i „noc” w sensie `Sun ≤ -6°` (może wymagać dłuższego auto-zakresu):**

```bash
./env/bin/python moon_observer.py --lat 54.51889 --lon 28.53188 --tz Europe/Warsaw --min-moon-alt 60 --max-sun-alt -6
```

**Dodatkowo wymusić ciemniejsze niebo (trudniejszy warunek — często trzeba poluzować próg lub liczyć na dłuższy zakres):**

```bash
./env/bin/python moon_observer.py --lat 52.2297 --lon 21.0122 --tz Europe/Warsaw --min-moon-alt 25 --max-sun-alt -12 --top 5
```

**Szukanie miejsca w Polsce przy tych samych filtrach (lista miast w `POLAND_LOCATIONS` w pliku):**

```bash
./env/bin/python moon_observer.py --find-place-poland --tz Europe/Warsaw --min-moon-alt 60 --max-sun-alt -6 --top 5
```

**Pomoc z linii poleceń:**

```bash
./env/bin/python moon_observer.py --help
```

## Uwagi praktyczne

- Bardzo ostre filtry (`--min-moon-alt` duży + bardzo niski `--max-sun-alt`) mogą **nie dać wyniku w krótkim horyzoncie** — bez `--days` skrypt spróbuje coraz dalszych dat; z `--days` dostaniesz błąd, jeśli w tym oknie nic nie pasuje.
- `--find-place-poland` nie przeszukuje całej mapy Polski — tylko **zdefiniowaną listę miast**. Możesz ją rozszerzyć w `moon_observer.py` w tablicy `POLAND_LOCATIONS`.
- Dla pól blisko wschodniej granicy sensowna bywa strefa `Europe/Minsk` zamiast `Europe/Warsaw` — to już kwestia dokładnej lokalizacji i zasad liczenia czasu lokalnego.
