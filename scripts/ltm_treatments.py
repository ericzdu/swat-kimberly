#!/usr/bin/env python3
"""Do the eight LTM treatments still make sense? Runs model/ltm/TxtInOut_trt8 once. Fits nothing.

The soil-N fit (scripts/ltm_calibrate_n.py) was made on 52A alone; the other seven treatments
are out of sample. Compared per treatment (P1 = Leytem et al. 2024 SSSAJ 88:71):

* net seasonal N mineralisation over the buried-bag windows (act_nit_n + rsd_nitorg_n, as the
  fit), vs data/ltm/nmin_fig4.csv: PROVISIONAL, the user's pixel ratios to 52A from P1 Fig. 4
  x the measured 52A (user decision 2026-12-15; replace with the authors' values when received);
* the treatment ranking of 8-yr Nmin (P1 3.5: 52A > 52B = 36A = 36B = 18A > 18B > F = C);
* 8-yr Nmin as % of N added, P1 Table 2 manure + residue N (P1 3.5: annual 24-46 %,
  biennial 40-60 %), for the provisional measured and the simulated Nmin alike;
* 2014 residue N (beets tilled in whole: simulated = plant N at the kill) vs P1 Table 2.
  2016/2018 residue N is not output by the engine (mgt_harvtuber.f90): residue DM only;
* spring-2020 soil NO3 (probe 2020-04-01) as a ratio to 52A vs P1 Table 5 (0-60 cm);
* harvested yield and N stress per crop-year; NO3 leaching and P losses (no measurement).

    uv run python scripts/ltm_treatments.py   # -> runs/ltm_treatments.json, .html
"""
from __future__ import annotations

import html
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from swat_gym.fastrunner import FastRunner  # noqa: E402
from ltm_calibrate_n import seasonal  # noqa: E402
from ltm_validate import mgt_out, pearson  # noqa: E402

TIO = ROOT / "model" / "ltm" / "TxtInOut_trt8"
DATA = ROOT / "data" / "ltm"
OUT = ROOT / "runs"
CROP = {"barl": "barley", "sgbt": "sugarbeet", "wwht": "wheat", "pota": "potato"}
#: P1 Table 2: residue N (kg N/ha) returned after the broadleaf crops
RESIDUE_N_P1 = {2014: {"18A": 341, "36A": 408, "52A": 463, "18B": 280, "36B": 294, "52B": 370,
                       "fert": 202, "control": 137},
                2016: {"18A": 78, "36A": 90, "52A": 149, "18B": 88, "36B": 89, "52B": 91,
                       "fert": 143, "control": 34},
                2018: {"18A": 113, "36A": 129, "52A": 198, "18B": 117, "36B": 118, "52B": 183,
                       "fert": 79, "control": 20}}
#: P1 3.5 ranking of mean Nmin ("=" = not significantly different), and % of N added
RANK_P1 = "52A > 52B = 36A = 36B = 18A > 18B > F = C"
PCT_P1 = {"annual": (24, 46), "biennial": (40, 60)}
ORDER = ["52A", "36A", "18A", "52B", "36B", "18B", "fert", "control"]


def run() -> dict:
    with FastRunner(TIO, trim_outputs=False) as fr:
        fr.run()
        mg = mgt_out(fr.workdir / "mgt_out.txt")
        out = {t: fr.read(t) for t in ("hru_nb_day.txt", "hru_nb_yr.txt", "hru_ls_yr.txt",
                                        "hru_wb_yr.txt", "hru_pw_day.txt")}
    out["mgt"] = mg
    return out


def main() -> None:
    build = json.loads((TIO.parent / "build_trt8.json").read_text())
    hru = {i + 1: t for i, t in enumerate(build["treatments"])}
    r = run()
    nbd, nby, ls, wb, pw, mg = (r[k] for k in ("hru_nb_day.txt", "hru_nb_yr.txt", "hru_ls_yr.txt",
                                               "hru_wb_yr.txt", "hru_pw_day.txt", "mgt"))
    for c in ("yr", "mon", "day", "unit", "bioms", "residue", "nplt", "strsn"):
        pw[c] = pd.to_numeric(pw[c], errors="coerce")
    for df in (nby, ls, wb, pw, mg):
        df["treatment"] = (df.unit if "unit" in df else df.hru).map(hru)
    rep: dict = {"model": str(TIO.relative_to(ROOT)), "build": build,
                 "provisional": "measured Nmin for treatments other than 52A = P1 Fig. 4 pixel "
                                "ratios x measured 52A (data/ltm/nmin_fig4.csv)"}

    # -- N mineralisation over the bag windows ----------------------------------------------
    f4 = pd.read_csv(DATA / "nmin_fig4.csv").pivot(index="year", columns="treatment",
                                                  values="net_in_kg_ha")
    sim = pd.DataFrame({t: seasonal(nbd, u, total=True) for u, t in hru.items()})
    nmin = {}
    for t in ORDER:
        s, m = sim[t], f4[t].reindex(sim.index)
        nmin[t] = {"by_year": {int(y): {"sim": round(float(s[y]), 1), "meas": round(float(m[y]), 1)}
                               for y in sim.index},
                   "sum_sim": round(float(s.sum()), 1), "sum_meas": round(float(m.sum()), 1),
                   "sum_ratio_sim_meas": round(float(s.sum() / m.sum()), 3),
                   "pearson_r": None if pearson(m, s) is None else round(pearson(m, s), 3)}
    rep["nmin_bag"] = nmin
    rep["nmin_rank"] = {"p1": RANK_P1,
                        "sim": " > ".join(sorted(ORDER, key=lambda t: -nmin[t]["sum_sim"])),
                        "meas_provisional": " > ".join(sorted(ORDER, key=lambda t: -nmin[t]["sum_meas"]))}

    # -- % of N added (P1 Table 2 manure + residue N) ------------------------------------------
    mgt = pd.read_csv(DATA / "management_trt8.csv")
    man_p1 = mgt[mgt.op == "manure"].groupby("treatment").n_applied_p1.sum()
    man_model = mgt[mgt.op == "manure"].groupby("treatment").n_kg_ha.sum()
    res_p1 = pd.DataFrame(RESIDUE_N_P1).sum(axis=1)
    pct = {}
    for t in ORDER[:6]:
        added = float(man_p1[t] + res_p1[t])
        pct[t] = {"n_added_p1": added, "manure_n_model": round(float(man_model[t]), 1),
                  "manure_n_p1": float(man_p1[t]),
                  "pct_meas": round(100 * nmin[t]["sum_meas"] / added, 1),
                  "pct_sim": round(100 * nmin[t]["sum_sim"] / added, 1),
                  "p1_range": PCT_P1["annual" if t.endswith("A") else "biennial"]}
    rep["pct_of_n_added"] = pct

    # -- residue -------------------------------------------------------------------------------
    def pw_on(u, y, mo, d, col):
        v = pw[(pw.unit == u) & (pw.yr == y) & (pw.mon == mo) & (pw.day == d)][col]
        return float(v.iloc[0])
    rep["residue_2014_n"] = {t: {"sim_plant_n_at_kill": round(pw_on(u, 2014, 10, 27, "nplt"), 1),
                                 "meas_p1": RESIDUE_N_P1[2014][t]} for u, t in hru.items()}
    hv = mg[(mg.operation == "HARV/KILL") & mg.date.dt.year.isin([2016, 2018])]
    rep["residue_dm_2016_2018"] = {
        t: {int(h.date.year): {"plant_n_before": round(pw_on(u, h.date.year, h.date.month,
                                                             h.date.day - 1, "nplt"), 1),
                               "surface_residue_added_kg": round(
                                   pw_on(u, h.date.year, h.date.month, h.date.day, "residue")
                                   - pw_on(u, h.date.year, h.date.month, h.date.day - 1, "residue"), 0),
                               "meas_residue_n_p1": RESIDUE_N_P1[h.date.year][t]}
            for h in hv[hv.hru == u].itertuples()} for u, t in hru.items()}

    # -- soil NO3 spring 2020 (P1 Table 5, 0-60 cm, mg/kg) ---------------------------------------
    t5 = {"18A": 65.1, "36A": 74.9, "52A": 124.0, "18B": 43.0, "36B": 41.6, "52B": 47.6,
          "fert": 36.2, "control": 14.9}
    pr = mg[(mg.name == "elem_n") & (mg.op_var == 0.0) & (mg.date == pd.Timestamp("2020-04-01"))]
    s20 = pr.set_index("treatment").soil_no3
    rep["soil_no3_2020"] = {t: {"meas_mg_kg": t5[t], "meas_ratio_52A": round(t5[t] / t5["52A"], 3),
                                "sim_kg_ha": round(float(s20[t]), 1),
                                "sim_ratio_52A": round(float(s20[t] / s20["52A"]), 3)} for t in ORDER}

    # -- yield, N stress, losses ------------------------------------------------------------------
    h = mg[(mg.operation == "HARV/KILL") & (mg.date.dt.year >= 2013)].copy()
    h["year"], h["crop"] = h.date.dt.year, h.name.map(CROP)
    yl = h.pivot_table(index=["year", "crop"], columns="treatment", values="op_var") / 1000
    rep["yield_dm_t"] = {f"{y} {c}": {t: round(float(v[t]), 2) for t in ORDER}
                         for (y, c), v in yl.iterrows()}
    pw["year"] = pw.yr
    ns = pw[pw.yr.between(2013, 2020) & (pw.bioms > 0)].groupby(["treatment", "year"]).strsn.sum()
    rep["n_stress_days"] = {t: {int(y): round(float(ns.get((t, y), 0.0)), 1)
                                for y in range(2013, 2021)} for t in ORDER}
    lsum = ls[ls.yr.between(2013, 2020)].groupby("treatment")[["percn", "lchlabp", "surqsolp",
                                                               "sedorgp", "sedminp"]].sum()
    up = nby[nby.yr.between(2013, 2020)].groupby("treatment")[["nuptake", "puptake"]].sum()
    rep["totals_2013_2020"] = {t: {**{k: round(float(v), 1) for k, v in lsum.loc[t].items()},
                                   **{k: round(float(v), 1) for k, v in up.loc[t].items()}}
                               for t in ORDER}

    yl_ = ls[ls.yr.between(2013, 2020)].pivot_table(index="yr", columns="treatment", values="percn")
    yu_ = nby[nby.yr.between(2013, 2020)].pivot_table(index="yr", columns="treatment", values="nuptake")
    rep["yearly"] = {k: {t: [round(float(v), 1) for v in d[t]] for t in ORDER}
                     for k, d in (("no3_leached", yl_), ("n_uptake", yu_))}
    rep["yearly"]["years"] = [int(y) for y in yl_.index]

    OUT.mkdir(exist_ok=True)
    (OUT / "ltm_treatments.json").write_text(json.dumps(rep, indent=2, default=float) + "\n")
    (OUT / "ltm_treatments.html").write_text(page(rep))
    print_summary(rep)


def print_summary(rep: dict) -> None:
    print("Nmin over bag windows, 2013-2020 sum (kg N/ha): sim vs provisional meas")
    for t, v in rep["nmin_bag"].items():
        print(f"  {t:8s} sim {v['sum_sim']:7.0f}  meas {v['sum_meas']:7.0f}  "
              f"ratio {v['sum_ratio_sim_meas']:.2f}  r {v['pearson_r']}")
    for k, v in rep["nmin_rank"].items():
        print(f"  rank {k:17s} {v}")
    print("% of N added:", {t: (v["pct_meas"], v["pct_sim"]) for t, v in rep["pct_of_n_added"].items()})
    print("2014 residue N:", {t: (v["sim_plant_n_at_kill"], v["meas_p1"]) for t, v in rep["residue_2014_n"].items()})
    print("soil NO3 2020 ratio to 52A (meas, sim):",
          {t: (v["meas_ratio_52A"], v["sim_ratio_52A"]) for t, v in rep["soil_no3_2020"].items()})
    print("yield DM t/ha:")
    print(pd.DataFrame(rep["yield_dm_t"]).T[ORDER].to_string())
    print("N stress days:")
    print(pd.DataFrame(rep["n_stress_days"])[ORDER].to_string())
    print("totals 2013-2020:")
    print(pd.DataFrame(rep["totals_2013_2020"]).T.loc[ORDER].to_string())


# -- page (barebones: white, Calibri) ---------------------------------------------------------
def _table(head: list[str], rows: list[list]) -> str:
    th = "".join(f"<th>{html.escape(str(h))}</th>" for h in head)
    tr = "".join("<tr>" + "".join(f"<td>{html.escape('' if c is None else str(c))}</td>" for c in r)
                 + "</tr>" for r in rows)
    return f"<table><tr>{th}</tr>{tr}</table>"


def page(rep: dict) -> str:
    nb = rep["nmin_bag"]
    years = sorted(next(iter(nb.values()))["by_year"])
    parts = [
        "<h1>LTM: eight treatments under the 52A soil-N fit</h1>",
        f"<p>Model {rep['model']} (built {rep['build']['built']}), measured irrigation, "
        "nothing refit. Measured Nmin for treatments other than 52A is <b>provisional</b>: "
        "pixel ratios to 52A read from Leytem et al. 2024 Fig. 4, times the measured 52A "
        "(buried bags, 0-60 cm).</p>",
        "<h2>1. Net seasonal N mineralisation, bag windows (kg N/ha)</h2>",
        _table(["treatment", "8-yr sim", "8-yr meas", "sim / meas", "r by year"],
               [[t, v["sum_sim"], v["sum_meas"], v["sum_ratio_sim_meas"], v["pearson_r"]]
                for t, v in nb.items()]),
        "<h3>By year (sim / meas)</h3>",
        _table(["treatment"] + [str(y) for y in years],
               [[t] + [f"{v['by_year'][y]['sim']:.0f} / {v['by_year'][y]['meas']:.0f}" for y in years]
                for t, v in nb.items()]),
        "<h3>Ranking of 8-yr Nmin</h3>",
        _table(["source", "ranking"], [[k, v] for k, v in rep["nmin_rank"].items()]),
        "<h2>2. 8-yr Nmin as % of N added (Table 2 manure + residue N)</h2>",
        _table(["treatment", "N added (P1)", "% meas", "% sim", "P1 range"],
               [[t, v["n_added_p1"], v["pct_meas"], v["pct_sim"], f"{v['p1_range'][0]}-{v['p1_range'][1]}"]
                for t, v in rep["pct_of_n_added"].items()]),
        "<h2>3. 2014 residue N (beets tilled in whole), kg N/ha</h2>",
        _table(["treatment", "sim (plant N at kill)", "meas (Table 2)"],
               [[t, v["sim_plant_n_at_kill"], v["meas_p1"]] for t, v in rep["residue_2014_n"].items()]),
        "<h2>4. Spring 2020 soil NO3, ratio to 52A</h2>",
        _table(["treatment", "meas (Table 5, mg/kg)", "meas ratio", "sim (kg/ha)", "sim ratio"],
               [[t, v["meas_mg_kg"], v["meas_ratio_52A"], v["sim_kg_ha"], v["sim_ratio_52A"]]
                for t, v in rep["soil_no3_2020"].items()]),
        "<h2>5. Harvested yield, t DM/ha</h2>",
        _table(["season"] + ORDER, [[k] + [v[t] for t in ORDER] for k, v in rep["yield_dm_t"].items()]),
        "<h2>6. N stress (sum of daily stress, growing days)</h2>",
        _table(["treatment"] + [str(y) for y in range(2013, 2021)],
               [[t] + [v[y] for y in range(2013, 2021)] for t, v in rep["n_stress_days"].items()]),
        "<h2>7. Totals 2013-2020, kg/ha (losses unvalidated)</h2>",
        _table(["treatment", "NO3-N leached", "P leached", "soluble P runoff", "org P sed",
                "min P sed", "N uptake", "P uptake"],
               [[t, v["percn"], v["lchlabp"], v["surqsolp"], v["sedorgp"], v["sedminp"],
                 v["nuptake"], v["puptake"]] for t, v in rep["totals_2013_2020"].items()]),
    ]
    style = ("body{background:#fff;font-family:Calibri,sans-serif;margin:24px;max-width:1100px}"
             "table{border-collapse:collapse;margin:8px 0 16px}td,th{border:1px solid #999;"
             "padding:3px 8px;text-align:right}th{background:#fff}td:first-child{text-align:left}")
    return (f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>LTM eight treatments</title>"
            f"<style>{style}</style></head><body>{''.join(parts)}</body></html>\n")


if __name__ == "__main__":
    main()
