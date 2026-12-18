"""The sequential experiments' building blocks (user decisions 2026-11-06, 2026-12-16/17).

Scenario: one trial treatment's manure and fertiliser as a *recipe per crop* -- the same crop
gets the same dates and rates in every season it is grown, so a search cannot gain by placing a
crop in a lucky calendar year. Urea + MAP = the treatment's mean over the trial years of that crop
(Leytem et al. 2024 Table 2 / S1, data/ltm/management_trt8.csv); alfalfa gets none; silage corn
see ``CORN_N``. Manure = the treatment's rate and falls (target-rate basis).

Pivot: every generated irrigation is at most PIVOT_MM on one day, all of it reaching the soil
(eff 1.0: over-application drains and leaches, it never vanishes). 10 mm/day is the top of
"most center pivot irrigation systems in southern Idaho are designed to apply 6.5-7.5
gallons/minute/acre" (Hines & Neibling, Univ. of Idaho Extension BUL 881), x 1.347 mm/day per
gpm/acre = 8.8-10.1 mm/day gross. The measured replay keeps the trial's logged events.

Case: one step's decision problem (lever, scenario, rotation, irrigation), accepted wherever
env / es take a lever letter.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from functools import lru_cache

import numpy as np
import pandas as pd

from . import practice as pr
from .practice import (ALFA_STAND, CROPS, DATA, MANURE_DAY, MANURE_TARGET_MG, MAP, MAP_N, MAP_P,
                       N_PRODUCT, TRIAL_ROTATION, Decision, Season, crop_season)
from .windows import SEASONS

PIVOT_MM = 10.0
TRIGGER = 0.80                              #: base operator; step 2 also reports 0.90 / 0.95
TRIGGERS = (0.80, 0.90, 0.95)
TREATMENTS = ("52A", "36A", "18A", "52B", "36B", "18B", "fert", "control")
SCENARIOS = ("52A", "18A", "52B", "fert")   #: steps 1-2 run under each

LB_AC = 1.12085
#: Silage corn N, kg/ha: PNW 615 (Brown, Hart, Horneck & Moore 2010) Table 1, 25 ton/acre column
#: (the model's ~20 t DM/ha at 35 % DM), interpolated at each treatment's measured 0-60 cm
#: NO3-N + NH4-N in spring 2020 (Leytem et al. 2024 Table 5). The table is for non-manured soil;
#: one spring's soil test stands for every year.
PNW615_PPM = (0, 10, 20, 30, 40, 50, 60)
PNW615_LB = (225, 185, 145, 105, 65, 25, 0)
SOIL_N_PPM = {"18A": 65.1 + 5.1, "36A": 74.9 + 7.0, "52A": 124.0 + 7.7, "18B": 43.0 + 6.1,
              "36B": 41.6 + 3.4, "52B": 47.6 + 4.2, "fert": 36.2 + 5.6, "control": None}
CORN_N = {t: 0.0 if v is None else float(np.interp(v, PNW615_PPM, PNW615_LB)) * LB_AC
          for t, v in SOIL_N_PPM.items()}
CORN_N_MAX = PNW615_LB[0] * LB_AC
CORN_N_LEAD_DAYS = 2                        #: before planting, as the trial's preplant N


@lru_cache(maxsize=None)
def _trt8() -> pd.DataFrame:
    m = pd.read_csv(DATA / "management_trt8.csv")
    return m.assign(plant=m.crop.map(pr.CROP_NAME))


@lru_cache(maxsize=None)
def recipe_n_p(scenario: str, crop: str) -> tuple[float, float]:
    """(total synthetic N, synthetic P) kg/ha per season of ``crop`` under ``scenario``."""
    if scenario not in TREATMENTS:
        raise ValueError(f"unknown scenario {scenario}")
    if crop == "alfa" or scenario == "control":
        return 0.0, 0.0
    if crop == "corn":
        return CORN_N[scenario], 0.0
    m = _trt8()
    r = m[(m.treatment == scenario) & (m.op == "fert") & (m.plant == crop)]
    return float(r.n_kg_ha.mean()), float(r.p_kg_ha.mean())


@lru_cache(maxsize=None)
def urea_days(crop: str) -> tuple[tuple[int, int], ...]:
    """Days the season's urea goes on, in equal parts: the crop's trial dates (template year)."""
    if crop == "alfa":
        return ()
    if crop == "corn":
        d = date(2015, *crop_season(crop).plant) - timedelta(days=CORN_N_LEAD_DAYS)
        return ((d.month, d.day),)
    if crop == "pota":
        return ((4, 20), (5, 25), (7, 12))
    m = _trt8()
    r = m[(m.year == pr.TEMPLATE_YEAR[crop]) & (m.treatment == "fert") & (m.op == "fert")].iloc[0]
    d = date.fromisoformat(r.date)
    return ((d.month, d.day),)


@lru_cache(maxsize=None)
def urea_cap(crop: str) -> float:
    """Upper end of the urea lever: 1.5 x the trial's highest N rate for the crop (any treatment
    and year); corn: PNW 615's highest rate at the yield; alfalfa none."""
    if crop == "alfa":
        return 0.0
    if crop == "corn":
        return CORN_N_MAX
    m = _trt8()
    return 1.5 * float(m[(m.op == "fert") & (m.plant == crop)].n_kg_ha.max())


@lru_cache(maxsize=None)
def scenario_season(scenario: str, crop: str) -> Season:
    s = crop_season(crop)
    n, p = recipe_n_p(scenario, crop)
    map_kg = p / MAP_P
    urea = max(0.0, n - MAP_N * map_kg)
    days = urea_days(crop)
    fert = [(*days[0], MAP, map_kg)] if map_kg > 1e-9 else []
    if urea > 1e-9:
        fert += [(*d, N_PRODUCT, urea / len(days)) for d in days]
    return Season(s.crop, s.plant, s.harvest, s.harv_op, cuts=s.cuts, fert=tuple(fert),
                  irr_monthly=s.irr_monthly, irr_windows=s.irr_windows)


@lru_cache(maxsize=None)
def scenario_manure(scenario: str) -> tuple[float, ...]:
    """manure_x of falls 0..7 (share of 52 Mg DM/ha)."""
    m = _trt8()
    r = m[(m.treatment == scenario) & (m.op == "manure")].set_index("year").dm_mg_ha
    return tuple(float(r.get(pr.TRIAL_START + k, 0.0)) / MANURE_TARGET_MG for k in range(SEASONS))


# -- pivot schedules ---------------------------------------------------------------------------

@lru_cache(maxsize=None)
def slot_days(windows: tuple, year: int) -> dict[int, tuple[int, ...]]:
    """{month: days inside the season's irrigation window(s)}."""
    out: dict[int, list[int]] = {}
    for a, b in windows:
        for doy in range(a, b + 1):
            d = date(year, 1, 1) + timedelta(days=doy - 1)
            out.setdefault(d.month, []).append(d.day)
    return {m: tuple(v) for m, v in sorted(out.items())}


@lru_cache(maxsize=None)
def month_caps(windows: tuple) -> dict[int, float]:
    """The most a pivot can apply per month inside the windows (leap years shift a day)."""
    a, b = slot_days(windows, 2015), slot_days(windows, 2016)
    return {m: PIVOT_MM * min(len(a[m]), len(b[m])) for m in a if m in b}


def pivot_passes(windows: tuple, year: int, mon: int, mm: float) -> list[tuple[int, float]]:
    """``mm`` in a month as equal passes of <= PIVOT_MM on evenly spaced window days."""
    if mm <= 1e-9:
        return []
    days = slot_days(windows, year)[mon]
    n = int(np.ceil(mm / PIVOT_MM - 1e-9))
    if n > len(days):
        raise ValueError(f"{mm:.1f} mm in month {mon} exceeds the pivot ({len(days)} days)")
    return [(days[int(i * len(days) / n)], mm / n) for i in range(n)]


# -- plans and cases ------------------------------------------------------------------------------

def measured_plan():
    """The trial's 52A as recorded (the normaliser); only its spin-up beans use the pivot rule."""
    from .render import EpisodePlan
    return EpisodePlan(trigger=TRIGGER, irr_eff=1.0)


def scenario_plan(scenario: str, crops: tuple = TRIAL_ROTATION, *, trigger: float = TRIGGER,
                  manure_x=None, urea=None, irr_mm=None, probes=()):
    from .render import EpisodePlan
    return EpisodePlan(
        crops=tuple(crops), scenario=scenario, trigger=trigger, irr_eff=1.0,
        manure_x=tuple(scenario_manure(scenario) if manure_x is None else manure_x),
        urea=(None,) * SEASONS if urea is None else tuple(urea),
        irr_auto=irr_mm is None, irr_mm=(None,) * SEASONS if irr_mm is None else tuple(irr_mm),
        probes=tuple(probes))


@dataclass(frozen=True)
class Case:
    """lever "R" (rotation), "I" (monthly irrigation) or "N" (fall manure + one urea total)."""
    lever: str
    scenario: str = "52A"
    crops: tuple[str, ...] = TRIAL_ROTATION
    irr_mm: tuple | None = None             #: lever N: fixed schedule (None = auto)
    start_x: tuple[float, ...] = ()         #: the practice the search and the policy start from

    def decisions(self) -> tuple[Decision, ...]:
        return _decisions(self.lever, self.crops)

    def x0(self) -> np.ndarray:
        if self.lever == "R":
            return np.array([float(CROPS.index(c)) for c in TRIAL_ROTATION])
        if len(self.start_x) != len(self.decisions()):
            raise ValueError("start_x does not match the case's decisions")
        return np.array(self.start_x, float)

    def plan(self, x, t_done: int | None = None):
        from .env import fill_rotation
        ds = self.decisions()
        t_done = len(ds) if t_done is None else t_done
        if self.lever == "R":
            return scenario_plan(self.scenario, fill_rotation([CROPS[int(v)] for v in x[:t_done]]),
                                 probes=ds)
        v = [float(np.clip(x[i], 0.0, 1.0)) if i < t_done else 0.0 for i in range(len(ds))]
        if self.lever == "I":
            irr = []
            for k in range(1, SEASONS + 1):
                caps = month_caps(scenario_season(self.scenario, self.crops[k - 1]).irr_windows)
                irr.append(tuple(v[i] * caps[d.mon] for i, d in enumerate(ds) if d.k == k))
            return scenario_plan(self.scenario, self.crops, irr_mm=irr, probes=ds)
        manure, urea = [0.0] * SEASONS, [0.0] * SEASONS
        for i, d in enumerate(ds):
            if d.kind == "manure":
                manure[d.k] = v[i]
            else:
                urea[d.k - 1] = float(pr.n_amount(v[i], urea_cap(self.crops[d.k - 1])))
        return scenario_plan(self.scenario, self.crops, manure_x=manure, urea=urea,
                             irr_mm=self.irr_mm, probes=ds)


@lru_cache(maxsize=None)
def _decisions(lever: str, crops: tuple[str, ...]) -> tuple[Decision, ...]:
    from .render import stand_year
    if lever == "R":
        return tuple(Decision(k, "crop", 1, 2) for k in range(1, SEASONS + 1))
    out: list[Decision] = []
    for k in range(0, SEASONS + 1):
        if k >= 1:
            crop = crops[k - 1]
            if lever == "I":
                out += [Decision(k, "irr", m, 1) for m in month_caps(crop_season(crop).irr_windows)]
            elif urea_cap(crop) > 0:
                d = date(2015, *urea_days(crop)[0]) - timedelta(days=1)
                out.append(Decision(k, "n", d.month, d.day))
        standing = k >= 1 and crops[k - 1] == "alfa" and stand_year(crops, k) < ALFA_STAND
        if lever == "N" and k < SEASONS and not standing:
            out.append(Decision(k, "manure", MANURE_DAY[0], MANURE_DAY[1] - 1))
    return tuple(out)


def n_start(crops: tuple, scenario: str) -> tuple[float, ...]:
    """Lever-N decision vector of a scenario's recipe (its MAP-N counted as urea)."""
    man = scenario_manure(scenario)
    return tuple(man[d.k] if d.kind == "manure" else
                 float(pr.n_unit(recipe_n_p(scenario, crops[d.k - 1])[0], urea_cap(crops[d.k - 1])))
                 for d in _decisions("N", tuple(crops)))


def lever_of(lever) -> str:
    return lever if isinstance(lever, str) else lever.lever
