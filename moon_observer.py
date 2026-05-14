#!/usr/bin/env python3
"""Oblicza najlepsza date i godzine obserwacji Ksiezyca dla koordynatow."""

from __future__ import annotations

import argparse
import json
import math
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from astral import Observer
from astral.moon import elevation as moon_elevation
from astral.moon import phase as moon_phase
from astral.sun import elevation as sun_elevation


@dataclass
class ObservationResult:
    when: datetime
    moon_altitude_deg: float
    sun_altitude_deg: float
    moon_illumination: float
    score: float
    dark_sky: bool
    cloud_cover_pct: float | None = field(default=None)


POLAND_LOCATIONS: list[tuple[str, float, float]] = [
    ("Swinoujscie", 53.9105, 14.2470),
    ("Szczecin", 53.4285, 14.5528),
    ("Gdansk", 54.3520, 18.6466),
    ("Olsztyn", 53.7784, 20.4801),
    ("Bialystok", 53.1325, 23.1688),
    ("Bydgoszcz", 53.1235, 18.0084),
    ("Poznan", 52.4064, 16.9252),
    ("Warszawa", 52.2297, 21.0122),
    ("Lodz", 51.7592, 19.4550),
    ("Lublin", 51.2465, 22.5684),
    ("Wroclaw", 51.1079, 17.0385),
    ("Opole", 50.6751, 17.9213),
    ("Katowice", 50.2649, 19.0238),
    ("Krakow", 50.0647, 19.9450),
    ("Rzeszow", 50.0412, 21.9991),
    ("Zakopane", 49.2992, 19.9496),
]


def illumination_from_phase(phase_value: float) -> float:
    """Przyblizenie oswietlenia tarczy Ksiezyca na podstawie fazy 0..28."""
    return (1.0 - math.cos(2.0 * math.pi * (phase_value / 28.0))) / 2.0


def score_observation(moon_alt: float, sun_alt: float, illum: float) -> tuple[float, bool]:
    dark_sky = sun_alt <= -6.0
    if moon_alt <= 0:
        return (-10_000.0, dark_sky)
    score = moon_alt + illum * 15.0
    if not dark_sky:
        score -= 40.0
    return score, dark_sky


def evaluate_at(observer: Observer, current: datetime) -> ObservationResult:
    m_alt = moon_elevation(observer, current)
    s_alt = sun_elevation(observer, current)
    phase_val = moon_phase(current.date())
    illum = illumination_from_phase(phase_val)
    score, dark_sky = score_observation(m_alt, s_alt, illum)
    return ObservationResult(
        when=current,
        moon_altitude_deg=m_alt,
        sun_altitude_deg=s_alt,
        moon_illumination=illum,
        score=score,
        dark_sky=dark_sky,
    )


def find_best_observations(
    latitude: float,
    longitude: float,
    timezone_name: str,
    days_ahead: int,
    step_minutes: int,
    top_n: int,
    min_moon_altitude: float,
    max_sun_altitude: float,
) -> list[ObservationResult]:
    tz = ZoneInfo(timezone_name)
    now = datetime.now(tz).replace(second=0, microsecond=0)
    end = now + timedelta(days=days_ahead)
    observer = Observer(latitude=latitude, longitude=longitude)

    all_candidates: list[ObservationResult] = []
    current = now
    step = timedelta(minutes=step_minutes)

    while current <= end:
        candidate = evaluate_at(observer, current)
        if (
            candidate.moon_altitude_deg >= min_moon_altitude
            and candidate.sun_altitude_deg <= max_sun_altitude
        ):
            all_candidates.append(candidate)
        current += step

    if not all_candidates:
        raise RuntimeError(
            "Nie udalo sie znalezc terminu spelniajacego zadane filtry."
        )

    dark_candidates = [c for c in all_candidates if c.dark_sky]
    pool = dark_candidates if dark_candidates else all_candidates
    pool_sorted = sorted(pool, key=lambda c: c.score, reverse=True)
    selected = pool_sorted[: max(top_n * 3, top_n)]

    if len(selected) < top_n:
        already = {c.when for c in selected}
        for candidate in sorted(all_candidates, key=lambda c: c.score, reverse=True):
            if candidate.when in already:
                continue
            selected.append(candidate)
            already.add(candidate.when)
            if len(selected) >= top_n:
                break

    refined: list[ObservationResult] = []
    for coarse in selected:
        best_local = coarse
        current = coarse.when - step
        refine_end = coarse.when + step
        while current <= refine_end:
            candidate = evaluate_at(observer, current)
            if candidate.score > best_local.score:
                best_local = candidate
            current += timedelta(minutes=1)
        refined.append(best_local)

    by_when: dict[datetime, ObservationResult] = {}
    for cand in refined:
        existing = by_when.get(cand.when)
        if existing is None or cand.score > existing.score:
            by_when[cand.when] = cand

    refined_unique = list(by_when.values())
    refined_dark = [c for c in refined_unique if c.dark_sky]
    final_pool = refined_dark if refined_dark else refined_unique
    final_sorted = sorted(final_pool, key=lambda c: c.score, reverse=True)

    if len(final_sorted) < top_n:
        existing = {c.when for c in final_sorted}
        for candidate in sorted(all_candidates, key=lambda c: c.score, reverse=True):
            if candidate.when in existing:
                continue
            final_sorted.append(candidate)
            existing.add(candidate.when)
            if len(final_sorted) >= top_n:
                break

    return final_sorted[:top_n]


def find_best_places_in_poland(
    timezone_name: str,
    step_minutes: int,
    top_n: int,
    min_moon_altitude: float,
    max_sun_altitude: float,
) -> list[tuple[str, ObservationResult]]:
    ranked: list[tuple[str, ObservationResult]] = []
    for place_name, lat, lon in POLAND_LOCATIONS:
        try:
            best = find_best_observations_auto_range(
                latitude=lat,
                longitude=lon,
                timezone_name=timezone_name,
                step_minutes=step_minutes,
                top_n=1,
                min_moon_altitude=min_moon_altitude,
                max_sun_altitude=max_sun_altitude,
            )[0]
        except RuntimeError:
            continue
        ranked.append((place_name, best))

    if not ranked:
        raise RuntimeError("Nie znaleziono miejsca w Polsce spelniajacego zadane filtry.")

    ranked.sort(key=lambda item: item[1].score, reverse=True)
    return ranked[:top_n]


def find_best_observations_auto_range(
    latitude: float,
    longitude: float,
    timezone_name: str,
    step_minutes: int,
    top_n: int,
    min_moon_altitude: float,
    max_sun_altitude: float,
) -> list[ObservationResult]:
    """
    Gdy --days nie jest podane, skrypt automatycznie rozszerza zakres wyszukiwania.
    """
    horizons = [30, 90, 180, 365, 730, 1825, 3650]
    last_error: RuntimeError | None = None
    for days in horizons:
        try:
            return find_best_observations(
                latitude=latitude,
                longitude=longitude,
                timezone_name=timezone_name,
                days_ahead=days,
                step_minutes=step_minutes,
                top_n=top_n,
                min_moon_altitude=min_moon_altitude,
                max_sun_altitude=max_sun_altitude,
            )
        except RuntimeError as exc:
            last_error = exc

    raise RuntimeError(
        "Nie znaleziono terminu nawet przy automatycznym rozszerzeniu zakresu "
        "do 10 lat. Sprobuj zmniejszyc --min-moon-alt lub podniesc --max-sun-alt."
    ) from last_error


def fetch_cloud_cover(
    latitude: float, longitude: float, timezone_name: str
) -> dict[datetime, float]:
    url = (
        f"https://api.open-meteo.com/v1/forecast"
        f"?latitude={latitude}&longitude={longitude}"
        f"&hourly=cloudcover&timezone={timezone_name}&forecast_days=16"
    )
    try:
        with urllib.request.urlopen(url, timeout=10) as resp:
            data = json.loads(resp.read())
        tz = ZoneInfo(timezone_name)
        times = data["hourly"]["time"]
        covers = data["hourly"]["cloudcover"]
        return {
            datetime.fromisoformat(t).replace(tzinfo=tz): float(c)
            for t, c in zip(times, covers)
        }
    except Exception:
        return {}


def enrich_with_cloud_cover(
    results: list[ObservationResult],
    latitude: float,
    longitude: float,
    timezone_name: str,
) -> None:
    forecast = fetch_cloud_cover(latitude, longitude, timezone_name)
    if not forecast:
        return
    for result in results:
        rounded = result.when.replace(minute=0, second=0, microsecond=0)
        result.cloud_cover_pct = forecast.get(rounded)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Oblicza najlepsza date i godzine obserwacji Ksiezyca."
    )
    parser.add_argument("--lat", type=float, required=False, help="Szerokosc geograficzna.")
    parser.add_argument("--lon", type=float, required=False, help="Dlugosc geograficzna.")
    parser.add_argument(
        "--tz",
        type=str,
        default="Europe/Warsaw",
        help="Strefa czasowa IANA (np. Europe/Warsaw).",
    )
    parser.add_argument(
        "--days",
        type=int,
        default=None,
        help="Zakres wyszukiwania w dniach; bez tego parametr jest auto-rozszerzany.",
    )
    parser.add_argument("--step", type=int, default=5, help="Krok wyszukiwania w minutach.")
    parser.add_argument("--top", type=int, default=5, help="Liczba najlepszych terminow do zwrocenia.")
    parser.add_argument(
        "--min-moon-alt",
        type=float,
        default=0.0,
        help="Minimalna wysokosc Ksiezyca nad horyzontem (w stopniach).",
    )
    parser.add_argument(
        "--max-sun-alt",
        type=float,
        default=-6.0,
        help="Maksymalna wysokosc Slonca (w stopniach), np. -18 dla nocy astronomicznej.",
    )
    parser.add_argument(
        "--find-place-poland",
        action="store_true",
        help="Zamiast jednego punktu szuka najlepszego miejsca w Polsce.",
    )
    return parser


def _cloud_str(val: float | None) -> str:
    return f"{val:.0f}%" if val is not None else "n/d"


def main() -> None:
    args = build_parser().parse_args()
    if args.find_place_poland:
        places = find_best_places_in_poland(
            timezone_name=args.tz,
            step_minutes=args.step,
            top_n=args.top,
            min_moon_altitude=args.min_moon_alt,
            max_sun_altitude=args.max_sun_alt,
        )
        coords = {name: (lat, lon) for name, lat, lon in POLAND_LOCATIONS}
        for place_name, result in places:
            lat, lon = coords[place_name]
            enrich_with_cloud_cover([result], lat, lon, args.tz)
        print(f"{len(places)} najlepszych miejsc w Polsce dla zadanych filtrow:")
        for idx, (place_name, result) in enumerate(places, start=1):
            print(
                f"{idx}. {place_name}: {result.when.strftime('%Y-%m-%d %H:%M %Z')} | "
                f"Moon: {result.moon_altitude_deg:.2f} deg | "
                f"Sun: {result.sun_altitude_deg:.2f} deg | "
                f"Illum: {result.moon_illumination * 100:.1f}% | "
                f"Cloud: {_cloud_str(result.cloud_cover_pct)} | "
                f"Ciemne niebo: {'tak' if result.dark_sky else 'nie'}"
            )
        return

    if args.lat is None or args.lon is None:
        raise SystemExit("Dla pojedynczej lokalizacji podaj --lat oraz --lon.")

    if args.days is None:
        results = find_best_observations_auto_range(
            args.lat,
            args.lon,
            args.tz,
            args.step,
            args.top,
            args.min_moon_alt,
            args.max_sun_alt,
        )
    else:
        results = find_best_observations(
            args.lat,
            args.lon,
            args.tz,
            args.days,
            args.step,
            args.top,
            args.min_moon_alt,
            args.max_sun_alt,
        )

    enrich_with_cloud_cover(results, args.lat, args.lon, args.tz)
    print(f"{len(results)} najlepszych terminow obserwacji Ksiezyca:")
    for idx, result in enumerate(results, start=1):
        print(
            f"{idx}. {result.when.strftime('%Y-%m-%d %H:%M %Z')} | "
            f"Moon: {result.moon_altitude_deg:.2f} deg | "
            f"Sun: {result.sun_altitude_deg:.2f} deg | "
            f"Illum: {result.moon_illumination * 100:.1f}% | "
            f"Cloud: {_cloud_str(result.cloud_cover_pct)} | "
            f"Ciemne niebo: {'tak' if result.dark_sky else 'nie'}"
        )


if __name__ == "__main__":
    main()
