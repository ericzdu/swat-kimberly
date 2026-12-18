#!/usr/bin/env python3
"""Report-only N-mineralisation fit and soluble-P check (collaborator request 2026-11-19).

NOTE (2026-11-20): this analysed the STOCK rev 62 engine and the 2026-10-25 fit. model/ltm now
runs the patched engine and the refit (PROVENANCE "Changes of 2026-11-20"), so a rerun no longer
reproduces the published numbers: check out commit db8e4eb's model/ltm/engine to do that.

Edits no model file: every case runs on a FastRunner temp copy of model/ltm/TxtInOut.

N mineralisation (collaborator's definition): act_nit_n + 0.8 * rsd_nitorg_n, hru_nb_day.
In rev 62 rsd_nitorg_n is always 0 (rsd_decomp.f90 fills it, then nut_nminrl.f90 zeroes it
on the same day; soil-residue and manure decomposition is never reported), so the metric is
humus mineralisation only.

Targets (user decisions 2026-11-19):
  A  52A calendar-year mineralisation, mean 2013-2020 = 200 kg N/ha (collaborator, ~200)
  C  control buried-bag net mineralisation, non-residue years = 72 kg N/ha
     (Leytem et al. 2024 sec. 3.5; the existing L4 target, scripts/ltm_calibrate_n.py)
Knobs: orgn_min (basin rate) and f (active-humus fraction, fr_hum_act = n_act_frac).
rsd_decomp is inert: it only fills plants.plt plnt_decomp when that is 0, and every crop
row sets its own (plantparm_init.f90).

Soluble P: p_avail (psp) is read only by the classic P model (nut_pminrl.f90, soil_p = 0).
The scenario runs soil_p = 1 (Vadas & White, nut_pminrl2.f90), which computes psp itself.
Cases at the fitted N point: soil_p 1 (as built), soil_p 0 with p_avail 0.3 (as built),
0.4 (engine default) and 0.7 (collaborator).

    uv run python scripts/ltm_nmin_joint.py     # -> runs/ltm_nmin_joint.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import brentq

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from swat_gym.fastrunner import FastRunner  # noqa: E402
from build_ltm import set_active_fraction  # noqa: E402
from ltm_calibrate_n import TARGET as CONTROL_TARGET, TARGET_YEARS, seasonal  # noqa: E402
from ltm_validate import HRU, mgt_out, pearson  # noqa: E402

TIO = ROOT / "model" / "ltm" / "TxtInOut"
DATA = ROOT / "data" / "ltm"
OUT = ROOT / "runs" / "ltm_nmin_joint.json"
TARGET_52A_YEAR = 200.0
YEARS = range(2013, 2021)
F_BOUNDS = (0.01, 0.5)                     # cal_parms.cal n_act_frac range 0.001-0.5
ORGN_GRID = np.geomspace(0.0003, 0.006, 15)  # 0.0003 = editor default .. 0.006 ceiling
FILES = ("parameters.bsn", "codes.bsn", "nutrients.sol", "calibration.cal", "cal_parms.cal")


def set_col(text: str, col: str, val: str) -> str:
    """Set one column of a one-row SWAT+ table (title, header, values)."""
    lines = text.splitlines()
    hdr, vals = lines[1].split(), lines[2].split()
    vals[hdr.index(col)] = val
    lines[2] = "  ".join(vals)
    return "\n".join(lines) + "\n"


class Model:
    def __init__(self) -> None:
        self.base = {n: (TIO / n).read_text() for n in FILES}
        self.fr = FastRunner(TIO, trim_outputs=False, editable=frozenset(FILES))
        self.cache: dict[tuple, dict] = {}
        bsn = self.base["parameters.bsn"].splitlines()
        h, v = bsn[1].split(), bsn[2].split()
        self.orgn0, self.pavail0 = float(v[h.index("orgn_min")]), float(v[h.index("p_avail")])
        self.f0 = float(self.base["nutrients.sol"].splitlines()[2].split()[4])

    def run(self, orgn: float, f: float, soil_p: int = 1, p_avail: float | None = None) -> dict:
        key = (round(orgn, 9), round(f, 9), soil_p, p_avail)
        if key in self.cache:
            return self.cache[key]
        bsn = set_col(self.base["parameters.bsn"], "orgn_min", f"{orgn:.6f}")
        if p_avail is not None:
            bsn = set_col(bsn, "p_avail", f"{p_avail:.5f}")
        nut, cal, cp = set_active_fraction(self.base["nutrients.sol"],
                                           self.base["calibration.cal"],
                                           self.base["cal_parms.cal"], f)
        self.fr.run({"parameters.bsn": bsn, "nutrients.sol": nut, "calibration.cal": cal,
                     "cal_parms.cal": cp,
                     "codes.bsn": set_col(self.base["codes.bsn"], "soil_p", str(soil_p))})
        nb = self.fr.read("hru_nb_day.txt")
        rec = {"nb": nb, "nb_yr": self.fr.read("hru_nb_yr.txt"),
               "ls_yr": self.fr.read("hru_ls_yr.txt"),
               "mg": mgt_out(self.fr.workdir / "mgt_out.txt")}
        self.cache[key] = rec
        return rec

    def n_metrics(self, orgn: float, f: float) -> dict:
        nb = self.run(orgn, f)["nb"].copy()
        nb["minr"] = nb.act_nit_n + 0.8 * nb.rsd_nitorg_n
        nb = nb[nb.yr.isin(YEARS)]
        yearly = nb.groupby(["unit", "yr"]).minr.sum().unstack()
        aprokt = nb[nb.mon.between(4, 10)].groupby(["unit", "yr"]).minr.sum().unstack()
        bag = {u: seasonal(self.run(orgn, f)["nb"], u) for u in HRU}
        return {
            "year_mean": {HRU[u]: float(yearly.loc[u].mean()) for u in HRU},
            "aproct_mean": {HRU[u]: float(aprokt.loc[u].mean()) for u in HRU},
            "year": {HRU[u]: yearly.loc[u].round(1).to_dict() for u in HRU},
            "aproct": {HRU[u]: aprokt.loc[u].round(1).to_dict() for u in HRU},
            "bag": {HRU[u]: bag[u].round(1).to_dict() for u in HRU},
            "control_bag_target_years": float(bag[3][list(TARGET_YEARS)].mean()),
            "a52_bag_mean": float(bag[1].mean()),
            "rsd_nitorg_abs_sum": float(self.run(orgn, f)["nb"].rsd_nitorg_n.abs().sum()),
        }

    def a52(self, orgn: float, f: float) -> float:
        return self.n_metrics(orgn, f)["year_mean"]["52A"]

    def control(self, orgn: float, f: float) -> float:
        return self.n_metrics(orgn, f)["control_bag_target_years"]


def p_metrics(m: Model, orgn: float, f: float, soil_p: int, p_avail: float | None) -> dict:
    r = m.run(orgn, f, soil_p, p_avail)
    mg = r["mg"].assign(treatment=lambda d: d.hru.map(HRU))
    pr = mg[(mg.name == "elem_n") & (mg.op_var == 0.0)]
    ss = pd.read_csv(DATA / "soil_series.csv")
    meas = ss[(ss["plot"] == "mean") & (ss["var"] == "olsen_p_mg_kg_0_30")].dropna(subset=["date"])
    meas = meas.assign(date=pd.to_datetime(meas.date)).set_index("date").value
    s52 = pr[pr.treatment == "52A"].set_index("date").soil_solp
    both = pd.concat([meas.rename("meas"), s52.rename("sim")], axis=1, sort=True).dropna()
    # P2 Table 4 contrast: mean of the 2014/16/18/20 spring samples, by treatment
    t4 = ss[(ss.year == 0) & (ss["var"] == "olsen_p_mg_kg_0_30")].set_index("treatment").value
    dates = [d for d in both.index if d.year in (2014, 2016, 2018, 2020)]
    sim_t = pr[pr.date.isin(dates)].groupby("treatment").soil_solp.mean()
    nb, ls = r["nb_yr"], r["ls_yr"]
    nb, ls = nb[nb.yr.isin(YEARS)], ls[ls.yr.isin(YEARS)]
    up = pd.read_csv(DATA / "uptake.csv").set_index("year")
    p52 = nb[nb.unit == 1].set_index("yr").puptake
    yrs = [y for y in up.index if y in p52.index]
    return {
        "soil_p": soil_p, "p_avail": p_avail,
        "olsen_r_52A": pearson(both.meas, both.sim),
        "solp_52A_series": [dict(date=str(d.date()), meas_mg_kg=float(v.meas),
                                 sim_kg_ha=float(v.sim)) for d, v in both.iterrows()],
        "contrast_meas": {t: float(t4[t] / t4["52A"]) for t in ("fert", "control")},
        "contrast_sim": {t: float(sim_t[t] / sim_t["52A"]) for t in ("fert", "control")},
        "sim_solp_t4_dates": sim_t.round(1).to_dict(),
        "p_uptake_52A": {"meas": float(up.p_up_kg_ha[yrs].mean()), "sim": float(p52[yrs].mean())},
        "p_loss_8yr_52A": ls[ls.unit == 1][["lchlabp", "surqsolp", "sedorgp", "sedminp"]]
                          .sum().round(3).to_dict(),
        "yield_52A_t": harvest(r["mg"]),
    }


def harvest(mg: pd.DataFrame) -> dict:
    hv = mg[(mg.operation == "HARV/KILL") & (mg.hru == 1) & (mg.date.dt.year >= 2013)]
    return {f"{d.year} {n}": round(v / 1000, 2) for d, n, v in zip(hv.date, hv.name, hv.op_var)}


def main() -> None:
    m = Model()
    rep: dict = {"targets": {"52A_calendar_year_mean_2013_2020": TARGET_52A_YEAR,
                             "control_bag_non_residue_years": CONTROL_TARGET},
                 "as_built": {"orgn_min": m.orgn0, "f_act": m.f0, "p_avail": m.pavail0,
                              "soil_p": 1, **m.n_metrics(m.orgn0, m.f0)}}

    # 1. inert-knob checks (one-at-a-time on the as-built model)
    base = m.run(m.orgn0, m.f0)["nb"].act_nit_n.to_numpy()
    rep["inert_checks"] = {}
    for col, vals in (("rsd_decomp", (0.02, 0.1)), ("rsd_decay", (0.05,))):
        for v in vals:
            m.fr.run({"parameters.bsn": set_col(m.base["parameters.bsn"], col, f"{v:.5f}")})
            a = m.fr.read("hru_nb_day.txt").act_nit_n.to_numpy()
            rep["inert_checks"][f"{col}={v}"] = float(np.abs(a - base).max())

    # 2. along each orgn_min, the f that puts 52A at 200; record the control there
    curve = []
    for g in ORGN_GRID:
        lo, hi = (m.a52(g, b) - TARGET_52A_YEAR for b in F_BOUNDS)
        if lo > 0 or hi < 0:
            curve.append({"orgn_min": float(g), "f": None, "control_bag": None,
                          "note": f"52A {lo + 200:.0f}..{hi + 200:.0f} on f {F_BOUNDS}"})
            continue
        f = brentq(lambda v: m.a52(g, v) - TARGET_52A_YEAR, *F_BOUNDS, xtol=1e-5)
        curve.append({"orgn_min": float(g), "f": float(f), "control_bag": m.control(g, f)})
        print(f"orgn_min {g:.5f}  f {f:.4f}  control bag {curve[-1]['control_bag']:.1f}",
              flush=True)
    rep["curve_52A_eq_200"] = curve

    # 3. joint solution: where the control crosses 72 along that curve, else the closest point
    ok = [c for c in curve if c["f"] is not None]
    gap = [c["control_bag"] - CONTROL_TARGET for c in ok]
    cross = [i for i in range(len(ok) - 1) if gap[i] * gap[i + 1] <= 0]
    if cross:
        i = cross[0]

        def f_at(g: float) -> float:
            return brentq(lambda v: m.a52(g, v) - TARGET_52A_YEAR, *F_BOUNDS, xtol=1e-6)
        g = brentq(lambda g: m.control(g, f_at(g)) - CONTROL_TARGET,
                   ok[i]["orgn_min"], ok[i + 1]["orgn_min"], xtol=1e-7)
        best = {"orgn_min": float(g), "f": float(f_at(g)), "feasible": True}
    else:
        j = int(np.argmin(np.abs(gap)))
        best = {"orgn_min": ok[j]["orgn_min"], "f": ok[j]["f"], "feasible": False}
    best.update(m.n_metrics(best["orgn_min"], best["f"]))
    rep["joint_fit"] = best
    print(f"joint fit: orgn_min {best['orgn_min']:.6f}  f {best['f']:.5f}  feasible "
          f"{best['feasible']}  52A yr {best['year_mean']['52A']:.1f}  control bag "
          f"{best['control_bag_target_years']:.1f}")

    # 4. soluble P at the as-built and fitted N points
    rep["p_cases"] = {}
    for label, (g, f) in (("as_built_N", (m.orgn0, m.f0)),
                          ("joint_fit_N", (best["orgn_min"], best["f"]))):
        rep["p_cases"][label] = [p_metrics(m, g, f, sp, pa) for sp, pa in
                                 ((1, None), (0, m.pavail0), (0, 0.4), (0, 0.7))]
        for c in rep["p_cases"][label]:
            print(label, c["soil_p"], c["p_avail"], "r", c["olsen_r_52A"], c["contrast_sim"],
                  c["p_uptake_52A"])
    # yields at the fitted N vs as built (soil_p 1): the N change is not free for crops
    rep["yield_52A_t"] = {"as_built": harvest(m.run(m.orgn0, m.f0)["mg"]),
                          "joint_fit": harvest(m.run(best["orgn_min"], best["f"])["mg"])}
    rep["engine_runs"] = m.fr.n_runs
    m.fr.close()
    OUT.write_text(json.dumps(rep, indent=2, default=float) + "\n")
    print(f"wrote {OUT.relative_to(ROOT)} ({rep['engine_runs']} engine runs)")


if __name__ == "__main__":
    main()
