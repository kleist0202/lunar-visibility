#!/usr/bin/env python3
"""Oblicza najlepsza date i godzine obserwacji Ksiezyca dla koordynatow."""

from __future__ import annotations

import argparse
import math
from dataclasses import dataclass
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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Oblicza najlepsza date i godzine obserwacji Ksiezyca."
    )
    parser.add_argument("--lat", type=float, required=True, help="Szerokosc geograficzna.")
    parser.add_argument("--lon", type=float, required=True, help="Dlugosc geograficzna.")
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
    return parser


def main() -> None:
    args = build_parser().parse_args()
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

    print(f"{len(results)} najlepszych terminow obserwacji Ksiezyca:")
    for idx, result in enumerate(results, start=1):
        print(
            f"{idx}. {result.when.strftime('%Y-%m-%d %H:%M %Z')} | "
            f"Moon: {result.moon_altitude_deg:.2f} deg | "
            f"Sun: {result.sun_altitude_deg:.2f} deg | "
            f"Illum: {result.moon_illumination * 100:.1f}% | "
            f"Ciemne niebo: {'tak' if result.dark_sky else 'nie'}"
        )


if __name__ == "__main__":
    main()
