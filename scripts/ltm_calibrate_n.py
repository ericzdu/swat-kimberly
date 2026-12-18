#!/usr/bin/env python3
"""Fit the LTM scenario's soil N mineralisation (refit 2026-11-21 on the patched engine).

Soil parameters only; crop parameters are untouched (CLAUDE.md rule 11b).

Needs the patched engine (app/engine_patches, installed in model/ltm/engine 2026-11-20):
  * tillage_soil_residue_mix: stock rev 62 tillage deleted the mixed share of soil residue
    (manure is disked the day it is spread: ~190 kg N/ha/yr of 52A manure N destroyed) and
    double-counted surface residue;
  * residue_mineralisation_output: rsd_nitorg_n was always 0; it now reports residue N
    mineralised to the mineral pool, so TOTAL mineralisation = act_nit_n + rsd_nitorg_n;
  * tmin5_mineralization (2026-11-21, user): humus and residue N/P release only above 5 deg C
    soil temperature (stock 0). Winter release moves into spring, so the 52A bag-season value
    rose 210 -> 293 at the 2026-11-20 fit.
The previous fit (2026-10-25: f only, control humus-only act_nit_n = 72) matched the reported
humus part alone and is superseded (runs/ltm_n_balance.json, published N-mineralisation page).

Target (user decisions 2026-11-20):
  52A total mineralisation summed over each year's buried-bag window (P1 Table 4 dates),
  mean 2013-2020 = the measured mean net mineralisation, 209.8 kg N/ha (data/ltm/nmin.csv)
Bag windows end the day before a 52A manure application that falls inside them (2016 only:
bags out 11 Nov, manure 20 Oct; the sealed bags could not capture it; user 2026-11-21).
Knobs (2026-11-21, user): rtof = 0.05 (5 % of manure organic N to fresh residue, the rest to
active humus; with 5 deg C, refitting orgn_min alone at the default 0.5 needed 0.000106 and
starved the control: sugarbeet 4.4 t), f = 0.25, orgn_min root-found. Trade-off (user accepted):
the held-out spring-2020 soil-NO3 contrast is no longer matched (control/52A ~0.28 vs 0.12);
it is matched only near rtof 0.4, where control sugarbeet falls to -47 %. Second goal: control sugarbeet root DM
(measured 12.7 t/ha, P2 Table 5, 4-yr 2-field mean; simulated like for like over this field's
beet years 2014/2018/2020, ltm_validate.sugarbeet_root_dm). Along the curve where 52A matches,
control sugarbeet rises with f, so f sits at the top of Ai-SWAT-Plus's fr_hum_act range,
0.25 (option A, 2026-11-20). Control sugarbeet: reported, not fitted away. The script checks the
monotonicity at f = 0.20 and fails loud if it no longer holds.

Known bias: simulated = whole profile, measured = 0-60 cm bags.

    uv run python scripts/ltm_calibrate_n.py          # report
    uv run python scripts/ltm_calibrate_n.py --apply  # -> model/ltm/n_cycle.json; rebuild
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
from scipy.optimize import brentq

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from swat_gym.fastrunner import FastRunner  # noqa: E402
from build_ltm import set_active_fraction, set_orgn_min, set_rtof  # noqa: E402

TIO = ROOT / "model" / "ltm" / "TxtInOut"
DATA = ROOT / "data" / "ltm"
OUT_JSON = ROOT / "model" / "ltm" / "n_cycle.json"
HRU_52A, HRU_CONTROL = 1, 3
F_CAP = 0.25                    # top of Ai-SWAT-Plus's fr_hum_act range (0.010-0.250)
RTOF = 0.05                     # manure split (engine default 0.5); user 2026-11-21
F_CHECK = 0.20                  # monotonicity check point (control sugarbeet lower here)
ORGN_BOUNDS = (0.0001, 0.003)
SGBT_MEAS = 12.7   # P2 Table 5 control root DM
#: The superseded 2026-10-25 target (control, humus only, non-residue years); kept for the
#: report scripts that reproduce that analysis (scripts/ltm_nmin_joint.py).
TARGET, TARGET_YEARS = 72.0, (2013, 2014, 2016, 2018, 2020)
FILES = ("nutrients.sol", "calibration.cal", "cal_parms.cal", "parameters.bsn")


def manure_dates() -> dict[int, date]:
    m = pd.read_csv(DATA / "management.csv").query("treatment == '52A' and op == 'manure'")
    return {int(r.year): date.fromisoformat(r.date) for r in m.itertuples()}


def bag_windows(clip_manure: bool = True) -> dict[int, tuple[date, date]]:
    """Buried-bag windows (P1 Table 4). With clip_manure, a window that contains the fall
    manure application ends the day before it (2016): the bags, filled in spring and sealed,
    could not receive that manure, but a simulated sum over the full dates would."""
    nm = pd.read_csv(DATA / "nmin.csv").dropna(subset=["bag_in"])
    man = manure_dates() if clip_manure else {}
    out = {}
    for r in nm.itertuples():
        a, b = date.fromisoformat(r.bag_in), date.fromisoformat(r.bag_out)
        md = man.get(int(r.year))
        if md is not None and a <= md <= b:
            b = md - timedelta(days=1)
        out[int(r.year)] = (a, b)
    return out


def seasonal(nb: pd.DataFrame, hru: int, total: bool = False,
             clip_manure: bool = True) -> pd.Series:
    """Mineralisation summed over each bag window: humus only, or total (humus + residue)."""
    d = nb[nb.unit == hru].copy()
    d["date"] = pd.to_datetime(dict(year=d.yr, month=d.mon, day=d.day))
    v = d.act_nit_n + d.rsd_nitorg_n if total else d.act_nit_n
    return pd.Series({y: float(v[(d.date >= pd.Timestamp(a)) & (d.date <= pd.Timestamp(b))].sum())
                      for y, (a, b) in bag_windows(clip_manure).items()})


def measured_52a() -> pd.Series:
    return pd.read_csv(DATA / "nmin.csv").query("treatment == '52A'").set_index("year").net_in_kg_ha


class Model:
    def __init__(self) -> None:
        self.fr = FastRunner(TIO, trim_outputs=False, editable=frozenset(FILES))
        self.base = {n: (TIO / n).read_text() for n in FILES}
        self.cache: dict[tuple, tuple[pd.DataFrame, float]] = {}

    def run(self, orgn: float, f: float) -> tuple[pd.DataFrame, float]:
        key = (round(orgn, 9), round(f, 6))
        if key not in self.cache:
            nut, cal, cp = set_active_fraction(self.base["nutrients.sol"],
                                               self.base["calibration.cal"],
                                               self.base["cal_parms.cal"], f)
            cal, cp = set_rtof(cal, cp, RTOF)
            self.fr.run({"nutrients.sol": nut, "calibration.cal": cal, "cal_parms.cal": cp,
                         "parameters.bsn": set_orgn_min(self.base["parameters.bsn"], orgn)})
            nb = self.fr.read("hru_nb_day.txt")
            pw = self.fr.read("hru_pw_day.txt")
            if nb.rsd_nitorg_n.abs().sum() == 0:
                raise SystemExit("rsd_nitorg_n is all zero: model/ltm/engine is not the patched "
                                 "engine (app/engine_patches). Rebuild with it first.")
            self.cache[key] = (nb, control_sugarbeet(self.fr.workdir / "mgt_out.txt", pw))
        return self.cache[key]

    def a52(self, orgn: float, f: float) -> float:
        return float(seasonal(self.run(orgn, f)[0], HRU_52A, total=True).mean())

    def fit_orgn(self, f: float) -> float:
        return brentq(lambda o: self.a52(o, f) - measured_52a().mean(), *ORGN_BOUNDS, xtol=1e-8)


def control_sugarbeet(mgt_path: Path, pw: pd.DataFrame) -> float:
    """Control sugarbeet root DM, mean of 2014/2018/2020 (as ltm_validate)."""
    from ltm_validate import mgt_out, sugarbeet_root_dm
    ys = sugarbeet_root_dm(mgt_out(mgt_path), pw)["control"]
    return float(sum(ys.values()) / len(ys))


def summary(m: Model, orgn: float, f: float) -> dict:
    nb, sgbt = m.run(orgn, f)
    nb = nb.assign(tot=nb.act_nit_n + nb.rsd_nitorg_n)
    y = nb[nb.yr.between(2013, 2020)]
    per = {}
    for name, u in (("52A", 1), ("fert", 2), ("control", 3)):
        d = y[y.unit == u]
        per[name] = {"calendar_year_total": round(float(d.groupby("yr").tot.sum().mean()), 1),
                     "apr_oct_total": round(float(d[d.mon.between(4, 10)].groupby("yr").tot.sum().mean()), 1),
                     "calendar_year_humus": round(float(d.groupby("yr").act_nit_n.sum().mean()), 1),
                     "bag_total_mean": round(float(seasonal(nb, u, total=True).mean()), 1)}
    per["control"]["bag_total_non_residue_years"] = round(float(
        seasonal(nb, 3, total=True)[list(TARGET_YEARS)].mean()), 1)
    return {"per_treatment": per,
            "52A_bag_by_year": pd.DataFrame({"sim": seasonal(nb, 1, total=True).round(1),
                                             "meas": measured_52a().round(1)}).to_dict("index"),
            "control_sugarbeet_t": round(sgbt, 2), "control_sugarbeet_meas_t": SGBT_MEAS}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    if OUT_JSON.exists():
        raise SystemExit(f"{OUT_JSON.relative_to(ROOT)} exists: the model already carries a fit. "  # noqa
                         "Delete it and rebuild (scripts/build_ltm.py) to refit from the base.")
    m = Model()
    target = float(measured_52a().mean())
    orgn = m.fit_orgn(F_CAP)
    o_chk = m.fit_orgn(F_CHECK)
    s_cap, s_chk = m.run(orgn, F_CAP)[1], m.run(o_chk, F_CHECK)[1]
    if not s_cap > s_chk:
        raise SystemExit(f"control sugarbeet no longer rises with f along the 52A curve "
                         f"(f {F_CHECK}: {s_chk:.2f} t, f {F_CAP}: {s_cap:.2f} t): revisit the "
                         "compromise (OPEN_ITEMS L4)")
    res = summary(m, orgn, F_CAP)
    print(f"target 52A bag-window total {target:.1f} kg N/ha (measured mean)")
    print(f"fit: f {F_CAP} (cap), orgn_min {orgn:.6f} -> 52A {m.a52(orgn, F_CAP):.1f}; control "
          f"sugarbeet {s_cap:.2f} t (meas {SGBT_MEAS}; at f {F_CHECK}: {s_chk:.2f} t)")
    print(json.dumps(res["per_treatment"], indent=1))
    print(pd.DataFrame(res["52A_bag_by_year"]).T.to_string())
    rec = {"f_act": F_CAP, "orgn_min": round(orgn, 7), "rtof": RTOF, "engine_patches": [
               "lai_reset_on_cut", "residue_mineralisation_output", "tillage_soil_residue_mix",
               "tmin5_mineralization"],
           "target": {"what": "52A total mineralisation (act_nit_n + rsd_nitorg_n) over the "
                              "buried-bag windows (2016 ends the day before the 20 Oct manure), "
                              "mean 2013-2020", "kg_ha": round(target, 1),
                      "source": "data/ltm/nmin.csv (W1 N Min; windows P1 Table 4)"},
           "compromise": "option A (user 2026-11-20): 52A exact, f capped at 0.25 (Ai-SWAT-Plus "
                         "fr_hum_act range); rtof lowered (user 2026-11-21) under the 5 deg C "
                         "threshold, then rtof 0.05 (user); control sugarbeet left biased; soil-NO3 contrast "
                         "no longer matched",
           "result": res, "check": {"f": F_CHECK, "orgn_min": round(o_chk, 7),
                                    "control_sugarbeet_t": round(s_chk, 2)},
           "fitted": date.today().isoformat(), "engine_runs": m.fr.n_runs,
           "supersedes": "2026-11-20 fit (0 deg C engine; f 0.25, orgn_min 0.0005115, rtof 0.5)"}
    m.fr.close()
    if args.apply:
        OUT_JSON.write_text(json.dumps(rec, indent=2) + "\n")
        print(f"wrote {OUT_JSON.relative_to(ROOT)}; now run scripts/build_ltm.py")


if __name__ == "__main__":
    main()
