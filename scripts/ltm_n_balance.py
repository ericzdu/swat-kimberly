#!/usr/bin/env python3
"""Mineral-N balance of the LTM scenario: the mineralisation rev 62 never reports.

NOTE (2026-11-20): this analysed the STOCK rev 62 engine and the 2026-10-25 fit. model/ltm now
runs the patched engine and the refit (PROVENANCE "Changes of 2026-11-20"), so a rerun no longer
reproduces the published numbers: check out commit db8e4eb's model/ltm/engine to do that.

Edits no model file (FastRunner temp copies). Over the probe window 2013-03-18 .. 2020-04-01
(mgt_out soil_no3 = NO3 + NH4 over all layers, sim_initday.f90):

  unreported = uptake + NO3 lost (perc, surq, lat, tile) + denit + d(mineral N)
               - act_nit_n (humus mineralisation, reported) - fertiliser/manure mineral N

i.e. the soil-residue and manure decomposition that nut_nminrl.f90 performs but never writes
(rsd_nitorg_n is zeroed every day), plus any unreported NH3 volatilisation (nut_nitvol.f90).

Perturbations (52A) attribute it:
  * manure org_n = 0             -> what manure organic N contributes, via humus and via residue
  * manure nh3_n = 0             -> size of NH3 volatilisation (manure NH4 made NO3)
  * tillage ltm_till mix_eff = 0 -> the rev 62 tillage bug: mgt_newtillmix_cswat0.f90 line 166
    builds the mixed residue from SURFACE residue (pl_mass%rsd) and line 193 overwrites each
    tilled layer's soil residue with it, deleting the mixed share of soil residue N. Manure is
    disked the same day it is spread, so most of its residue-pool N is destroyed.

    uv run python scripts/ltm_n_balance.py     # -> runs/ltm_n_balance.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from swat_gym.fastrunner import FastRunner  # noqa: E402
from build_ltm import set_active_fraction  # noqa: E402
from ltm_nmin_joint import set_col  # noqa: E402
from ltm_validate import HRU, mgt_out  # noqa: E402

TIO = ROOT / "model" / "ltm" / "TxtInOut"
OUT = ROOT / "runs" / "ltm_n_balance.json"
A, B = pd.Timestamp("2013-03-18"), pd.Timestamp("2020-04-01")   # first and last soil probes
FILES = ("fertilizer.frt", "tillage.til", "parameters.bsn", "nutrients.sol",
         "calibration.cal", "cal_parms.cal")
JOINT = (0.000603, 0.25076)   # runs/ltm_nmin_joint.json joint_fit, rounded
FRT_COL = {"min_n": 0, "org_n": 2, "nh3_n": 4}   # columns after the name


def edit_rows(text: str, match, col: int, val: float) -> str:
    lines = text.splitlines()
    for i, ln in enumerate(lines[2:], 2):
        t = ln.split()
        if t and match(t[0]):
            t[col + 1] = f"{val:.6f}"   # col counts from the first column after the name
            lines[i] = "  ".join(t)
    return "\n".join(lines) + "\n"


def frt_table(text: str) -> dict[str, list[float]]:
    return {ln.split()[0]: [float(x) for x in ln.split()[1:6]] for ln in text.splitlines()[2:]}


def balance(fr: FastRunner, edits: dict[str, str]) -> dict:
    fr.run(edits)
    frt = frt_table(edits.get("fertilizer.frt", (TIO / "fertilizer.frt").read_text()))
    nb, ls = fr.read("hru_nb_day.txt"), fr.read("hru_ls_day.txt")
    mg = mgt_out(fr.workdir / "mgt_out.txt")
    for d in (nb, ls):
        d["date"] = pd.to_datetime(dict(year=d.yr, month=d.mon, day=d.day))
    n = nb[(nb.date >= A) & (nb.date < B)].groupby("unit").sum(numeric_only=True)
    lo = ls[(ls.date >= A) & (ls.date < B)].groupby("unit").sum(numeric_only=True)
    fe = mg[(mg.operation == "FERT") & (mg.date >= A) & (mg.date < B) & (mg.op_var > 0)]
    min_n = pd.Series([r.op_var * frt[r.name][0] for r in fe.itertuples()], index=fe.hru.values)
    org_n = pd.Series([r.op_var * frt[r.name][2] for r in fe.itertuples()], index=fe.hru.values)
    pr = mg[(mg.name == "elem_n") & (mg.op_var == 0.0)]
    yrs = (B - A).days / 365.25
    out = {}
    for u, t in HRU.items():
        s = pr[pr.hru == u].set_index("date").soil_no3
        r = {"uptake": n.loc[u, "nuptake"] - n.loc[u, "fixn"],
             "no3_lost": lo.loc[u, ["percn", "surqno3", "lat3no3", "tileno3"]].sum(),
             "leached": lo.loc[u, "percn"], "denit": n.loc[u, "denit"],
             "d_mineral_n": s[B] - s[A], "humus_reported": n.loc[u, "act_nit_n"],
             "fert_mineral_n": min_n.groupby(level=0).sum().get(u, 0.0),
             "manure_org_n_applied": org_n.groupby(level=0).sum().get(u, 0.0)}
        r["unreported"] = (r["uptake"] + r["no3_lost"] + r["denit"] + r["d_mineral_n"]
                           - r["humus_reported"] - r["fert_mineral_n"])
        r["total_mineralisation"] = r["humus_reported"] + r["unreported"]
        out[t] = {k: round(float(v) / yrs, 1) for k, v in r.items()}
    return out


def main() -> None:
    base = {n: (TIO / n).read_text() for n in FILES}
    is_manure = lambda name: name.startswith("ltm20")   # noqa: E731
    no_org = edit_rows(base["fertilizer.frt"], is_manure, FRT_COL["org_n"], 0.0)
    no_nh3 = edit_rows(base["fertilizer.frt"], is_manure, FRT_COL["nh3_n"], 0.0)
    no_mix = edit_rows(base["tillage.til"], lambda nm: nm == "ltm_till", 0, 0.0)
    nut, cal, cp = set_active_fraction(base["nutrients.sol"], base["calibration.cal"],
                                       base["cal_parms.cal"], JOINT[1])
    joint = {"parameters.bsn": set_col(base["parameters.bsn"], "orgn_min", f"{JOINT[0]:.6f}"),
             "nutrients.sol": nut, "calibration.cal": cal, "cal_parms.cal": cp}
    cases = {"as_built": {}, "joint_fit": joint,
             "manure_org_n_0": {"fertilizer.frt": no_org},
             "manure_nh3_0": {"fertilizer.frt": no_nh3},
             "till_mix_0": {"tillage.til": no_mix},
             "till_mix_0_manure_org_n_0": {"tillage.til": no_mix, "fertilizer.frt": no_org}}
    with FastRunner(TIO, trim_outputs=False, editable=frozenset(FILES)) as fr:
        res = {k: balance(fr, v) for k, v in cases.items()}
    a = {k: v["52A"] for k, v in res.items()}
    res["attribution_52A"] = {
        "manure_org_n_applied": a["as_built"]["manure_org_n_applied"],
        "via_humus_reported": round(a["as_built"]["humus_reported"]
                                    - a["manure_org_n_0"]["humus_reported"], 1),
        "via_residue_unreported_with_tillage": round(a["as_built"]["unreported"]
                                                     - a["manure_org_n_0"]["unreported"], 1),
        "via_residue_unreported_no_tillage_mix": round(a["till_mix_0"]["unreported"]
                                                       - a["till_mix_0_manure_org_n_0"]["unreported"], 1),
        "nh3_volatilisation_upper": round(a["manure_nh3_0"]["unreported"]
                                          - a["as_built"]["unreported"], 1),
        "expected_residue_route": round(0.8 * 0.5 * a["as_built"]["manure_org_n_applied"], 1)}
    OUT.write_text(json.dumps(res, indent=2) + "\n")
    for k, v in res.items():
        print(k)
        print(pd.DataFrame(v).to_string() if k != "attribution_52A" else json.dumps(v, indent=1))
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
