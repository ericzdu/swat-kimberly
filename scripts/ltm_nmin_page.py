"""Build runs/ltm_nmin_calibration.html: the published N mineralization calibration page.

    uv run python scripts/ltm_nmin_page.py

Runs model/ltm/TxtInOut (monthly release, control N flows and stress, the P comparison) and reads
model/ltm/n_cycle.json (fit, 52A by year, treatment totals) and runs/ltm_validation.json
(sugarbeet, soil-NO3 contrast). PREVIOUS holds the 2026-11-20 setup (0 deg C engine, rtof 0.5,
orgn_min 0.000512) for comparison, from that day's runs (PROVENANCE "Changes of 2026-11-20").
TRADEOFF is the rtof sweep of 2026-11-21 (PROVENANCE "Changes of 2026-11-21").
"""
from __future__ import annotations

import json
import sys
from html import escape
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from swat_gym.fastrunner import FastRunner  # noqa: E402
from build_ltm import set_bsn_col  # noqa: E402
from ltm_validate import mgt_out  # noqa: E402

TIO = ROOT / "model" / "ltm" / "TxtInOut"
OUT = ROOT / "runs" / "ltm_nmin_calibration.html"

PREVIOUS = {  # 2026-11-20: 0 deg C, f 0.25, orgn_min 0.000512, rtof 0.5, soil_p 1
    "monthly_52A": [20, 40, 61, 46, 41, 42, 37, 38, 34, 61, 86, 29],
    "sugarbeet": {"52A": 17.25, "fert": 16.90, "control": 10.79},
    "no3": {"control": 0.119, "fert": 0.262},
    "r": 0.54, "rmse": 61,
}
TRADEOFF = [  # rtof, by-year r, NO3 control/52A, fert/52A, control sugarbeet (t/ha)
    (0.0, 0.89, 0.302, 0.627, 10.3), (0.05, 0.89, 0.278, 0.586, 10.0), (0.2, 0.82, 0.210, 0.455, 9.0),
    (0.4, 0.64, 0.122, 0.286, 6.7), (0.5, 0.54, 0.080, 0.213, 5.2)]

BLUE, ORANGE, AQUA, GRAY = "#2a78d6", "#eb6834", "#1baf7a", "#9a9a96"
INK, INK2, GRID = "#0b0b0b", "#52514e", "#e6e6e3"
FONT = "Calibri, sans-serif"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


# -- model runs ------------------------------------------------------------------------------
def gather() -> dict:
    def p_case(mg: pd.DataFrame, ls: pd.DataFrame) -> dict:
        ss = pd.read_csv(ROOT / "data/ltm/soil_series.csv")
        t4 = ss[(ss.year == 0) & (ss["var"] == "olsen_p_mg_kg_0_30")].set_index("treatment").value
        pr = mg[(mg.name == "elem_n") & (mg.op_var == 0)]
        dates = pd.to_datetime(["2014-03-18", "2016-03-08", "2018-04-04", "2020-04-01"])
        s = pr[pr.date.isin(dates)].groupby("hru").soil_solp.mean()
        lo = ls[ls.yr.between(2013, 2020)].groupby("unit")[["lchlabp", "surqsolp"]].sum()
        return {"solp_52A": float(s[1]), "ctrl_52A": float(s[3] / s[1]), "fert_52A": float(s[2] / s[1]),
                "meas_ctrl_52A": float(t4["control"] / t4["52A"]),
                "meas_fert_52A": float(t4["fert"] / t4["52A"]),
                "leach_52A": float(lo.loc[1, "lchlabp"]), "runoff_52A": float(lo.loc[1, "surqsolp"])}

    with FastRunner(TIO, trim_outputs=False, editable=frozenset({"codes.bsn"})) as fr:
        fr.run()
        nb, pw, nby = fr.read("hru_nb_day.txt"), fr.read("hru_pw_day.txt"), fr.read("hru_nb_yr.txt")
        p_now = p_case(mgt_out(fr.workdir / "mgt_out.txt"), fr.read("hru_ls_yr.txt"))
        fr.run({"codes.bsn": set_bsn_col((TIO / "codes.bsn").read_text(), "soil_p", "1")})
        p_old = p_case(mgt_out(fr.workdir / "mgt_out.txt"), fr.read("hru_ls_yr.txt"))
    nb = nb.assign(tot=nb.act_nit_n + nb.rsd_nitorg_n)
    y = nb[nb.yr.between(2013, 2020)]
    c = nby[(nby.unit == 3) & nby.yr.between(2013, 2020)].set_index("yr")
    stress = pw[(pw.unit == 3) & pw.yr.between(2013, 2020) & (pw.lai > 0.05)].groupby("yr").strsn.mean()
    return {"monthly_52A": [float(v) for v in (y[y.unit == 1].groupby("mon").tot.sum() / 8)],
            "control": {"years": [int(v) for v in c.index], "humus": c.act_nit_n.tolist(),
                        "residue": c.rsd_nitorg_n.tolist(), "stress": stress.reindex(c.index).tolist()},
            "p_now": p_now, "p_soilp1": p_old}


# -- chart helpers ---------------------------------------------------------------------------
def col(x, y0, y1, w, color, tip, round_top=True):
    h = y0 - y1
    if h <= 0:
        return ""
    r = min(4, h, w / 2) if round_top else 0
    d = (f"M{x},{y0} V{y1 + r} Q{x},{y1} {x + r},{y1} H{x + w - r} Q{x + w},{y1} {x + w},{y1 + r} "
         f"V{y0} Z") if r else f"M{x},{y0} V{y1} H{x + w} V{y0} Z"
    return f'<path d="{d}" fill="{color}"><title>{escape(tip)}</title></path>'


def axis_y(x0, x1, ys, vals):
    out = []
    for y, v in zip(ys, vals):
        out.append(f'<line x1="{x0}" x2="{x1}" y1="{y}" y2="{y}" stroke="{GRID}" stroke-width="1"/>')
        out.append(f'<text x="{x0 - 6}" y="{y + 4}" text-anchor="end" font-size="12" fill="{INK2}">{v}</text>')
    return "".join(out)


def legend(items, x, y):
    out, cx = [], x
    for color, label in items:
        out.append(f'<rect x="{cx}" y="{y - 9}" width="10" height="10" rx="2" fill="{color}"/>')
        out.append(f'<text x="{cx + 15}" y="{y}" font-size="13" fill="{INK}">{escape(label)}</text>')
        cx += 15 + 7.2 * len(label) + 18
    return "".join(out)


def svg(w, h, body, label):
    return (f'<svg viewBox="0 0 {w} {h}" width="100%" style="max-width:{w}px" role="img" '
            f'aria-label="{escape(label)}" font-family="{FONT}">{body}</svg>')


def pct(x):
    r = round(x)
    return "0 %" if r == 0 else f"{'+' if r > 0 else '−'}{abs(r)} %"


def paired_columns(labels, a, b, ca, cb, la, lb, vmax, step, unit, W=680, H=270):
    L, R, T, B = 48, 70, 34, 36
    sy = lambda v: T + (H - T - B) * (1 - v / vmax)  # noqa: E731
    band = (W - L - R) / len(labels)
    bw = min(20, band / 2 - 3)
    body = axis_y(L, W - R, [sy(v) for v in range(0, vmax + 1, step)], range(0, vmax + 1, step))
    for i, lab in enumerate(labels):
        cx = L + band * i + band / 2
        body += col(cx - bw - 1, sy(0), sy(a[i]), bw, ca, f"{lab} {la.lower()}: {a[i]:.0f} {unit}")
        body += col(cx + 1, sy(0), sy(b[i]), bw, cb, f"{lab} {lb.lower()}: {b[i]:.0f} {unit}")
        body += f'<text x="{cx}" y="{H - B + 18}" text-anchor="middle" font-size="12" fill="{INK2}">{lab}</text>'
    return body, sy, L, W, R


# -- page ------------------------------------------------------------------------------------
def build(d: dict) -> str:
    fit = json.loads((ROOT / "model/ltm/n_cycle.json").read_text())
    val = json.loads((ROOT / "runs/ltm_validation.json").read_text())
    pt = fit["result"]["per_treatment"]
    by = fit["result"]["52A_bag_by_year"]
    years = sorted(by, key=int)
    sim = np.array([by[y]["sim"] for y in years])
    meas = np.array([by[y]["meas"] for y in years])
    r_now = float(np.corrcoef(sim, meas)[0, 1])
    rmse_now = float(np.sqrt(((sim - meas) ** 2).mean()))
    sb, no3 = val["sugarbeet_root_dm"], val["soil_52A"]["no3_2020_contrast"]
    pn, po = d["p_now"], d["p_soilp1"]

    # chart 1: 52A by year
    body, sy, L, W, R = paired_columns(years, sim, meas, BLUE, ORANGE, "Simulated", "Measured",
                                       350, 100, "kg N/ha")
    mm = meas.mean()
    body += (f'<line x1="{L}" x2="{W - R}" y1="{sy(mm)}" y2="{sy(mm)}" stroke="{INK2}" stroke-width="1"/>'
             f'<text x="{W - R + 6}" y="{sy(mm) + 4}" font-size="12" fill="{INK2}">mean {mm:.0f}</text>')
    body += legend([(BLUE, "Simulated"), (ORANGE, "Measured (buried bags)")], L, 16)
    chart1 = svg(680, 270, body, "52A net N mineralization per bag season, simulated vs measured")

    # chart 2: monthly release, previous vs now
    body, sy, L, W, R = paired_columns(MONTHS, PREVIOUS["monthly_52A"], d["monthly_52A"], GRAY, BLUE,
                                       "Previous (0 °C)", "Now (5 °C)", 100, 25, "kg N/ha")
    body += legend([(GRAY, "Previous (0 °C threshold)"), (BLUE, "Now (5 °C threshold)")], L, 16)
    chart2 = svg(680, 270, body, "52A N mineralization by month, previous vs current model")

    # chart 3: sugarbeet dot plot
    names = {"52A": "Manure (52A)", "fert": "Fertilizer", "control": "Control"}
    W3, H3, L3, R3, T3 = 680, 230, 110, 20, 40
    xmin, xmax = 5, 20
    sx = lambda v: L3 + (W3 - L3 - R3) * (v - xmin) / (xmax - xmin)  # noqa: E731
    body = ""
    for v in range(xmin, xmax + 1, 5):
        body += f'<line x1="{sx(v)}" x2="{sx(v)}" y1="{T3 - 6}" y2="{H3 - 26}" stroke="{GRID}" stroke-width="1"/>'
        body += f'<text x="{sx(v)}" y="{H3 - 8}" text-anchor="middle" font-size="12" fill="{INK2}">{v}</text>'
    for i, t in enumerate(("52A", "fert", "control")):
        y = T3 + 22 + i * 52
        body += f'<text x="{L3 - 10}" y="{y + 4}" text-anchor="end" font-size="13" fill="{INK}">{names[t]}</text>'
        for j, (v, c, lab) in enumerate([(PREVIOUS["sugarbeet"][t], GRAY, "previous model"),
                                         (sb[t]["meas_t"], ORANGE, "measured"),
                                         (sb[t]["sim_t"], BLUE, "current model")]):
            yy = y + (j - 1) * 13
            body += f'<line x1="{sx(xmin)}" x2="{sx(v)}" y1="{yy}" y2="{yy}" stroke="{GRID}" stroke-width="1"/>'
            body += (f'<circle cx="{sx(v)}" cy="{yy}" r="5" fill="{c}" stroke="#ffffff" stroke-width="2">'
                     f'<title>{names[t]}, {lab}: {v:.2f} t/ha</title></circle>')
    body += legend([(GRAY, "Previous model"), (ORANGE, "Measured"), (BLUE, "Current model")], L3, 16)
    chart3 = svg(W3, H3, body, "Sugarbeet root dry matter by treatment")

    # chart 4: control N supply + stress
    cy, hu, re, st = (d["control"][k] for k in ("years", "humus", "residue", "stress"))
    W4, H4, L4, R4, T4, B4 = 680, 300, 64, 10, 34, 56
    vmax4 = 400
    sy4 = lambda v: T4 + (H4 - T4 - B4) * (1 - v / vmax4)  # noqa: E731
    band4 = (W4 - L4 - R4) / len(cy)
    bw4 = 24
    body = axis_y(L4, W4 - R4, [sy4(v) for v in range(0, vmax4 + 1, 100)], range(0, vmax4 + 1, 100))
    for i, yr in enumerate(cy):
        cx = L4 + band4 * i + band4 / 2 - bw4 / 2
        body += col(cx, sy4(0), sy4(hu[i]), bw4, BLUE, f"{yr} humus: {hu[i]:.0f} kg N/ha", round_top=False)
        body += col(cx, sy4(hu[i]) - 2, sy4(hu[i] + re[i]), bw4, AQUA, f"{yr} residue: {re[i]:.0f} kg N/ha")
        body += f'<text x="{cx + bw4 / 2}" y="{H4 - B4 + 18}" text-anchor="middle" font-size="12" fill="{INK2}">{yr}</text>'
        body += (f'<text x="{cx + bw4 / 2}" y="{H4 - B4 + 40}" text-anchor="middle" font-size="12" fill="{INK}" '
                 f'font-weight="{"bold" if st[i] >= 0.2 else "normal"}">{st[i]:.2f}</text>')
    body += f'<text x="{L4 - 6}" y="{H4 - B4 + 40}" text-anchor="end" font-size="12" fill="{INK2}">N stress</text>'
    body += legend([(BLUE, "Humus mineralization"), (AQUA, "Residue mineralization")], L4, 16)
    chart4 = svg(W4, H4, body, "Control plots: N mineralized from humus and residue per year, with N stress")

    winter_prev = sum(PREVIOUS["monthly_52A"][i] for i in (11, 0, 1))
    winter_now = sum(d["monthly_52A"][i] for i in (11, 0, 1))
    trade = "".join(
        f'<tr><td>{"<b>" if r == 0.05 else ""}{r:g}{" (applied)</b>" if r == 0.05 else ""}</td>'
        f'<td>{rr:.2f}</td><td>{c:.2f}</td><td>{f:.2f}</td><td>{s:.1f} ({pct(100 * (s / 12.7 - 1))})</td></tr>'
        for r, rr, c, f, s in TRADEOFF)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>N mineralization calibration: Kimberly long-term manure trial</title>
<style>
  body {{ background: #fff; color: {INK}; font-family: {FONT}; max-width: 760px; margin: 2em auto; padding: 0 1em; line-height: 1.45; }}
  h1 {{ font-size: 1.7em; margin-bottom: 0.2em; }}
  h2 {{ margin-top: 1.8em; }}
  table {{ border-collapse: collapse; margin: 0.6em 0 1.2em; }}
  th, td {{ border: 1px solid #bbb; padding: 3px 9px; text-align: right; font-family: {FONT}; vertical-align: top; }}
  th:first-child, td:first-child {{ text-align: left; }}
  td.l, th.l {{ text-align: left; }}
  .sub {{ color: {INK2}; }}
  figure {{ margin: 1em 0 0.4em; }}
  figcaption {{ color: {INK2}; font-size: 0.95em; margin-top: 0.3em; }}
  details {{ border: 1px solid #bbb; padding: 0.4em 0.8em; margin: 0.6em 0; }}
  details details {{ border: none; border-top: 1px solid #ddd; padding: 0.3em 0; margin: 0; }}
  summary {{ cursor: pointer; font-weight: bold; }}
  .eq {{ font-family: {FONT}; margin: 0.4em 0 0.4em 1.2em; }}
</style>
</head>
<body>

<h1>N mineralization calibration: Kimberly long-term manure trial</h1>
<p class="sub">SWAT+ rev 62 model of the south field, 2013–2020, three treatments (52A manure, fertilizer, control). Updated 22 November 2026.</p>

<h2>Summary</h2>
<ul>
  <li><b>Settings now in the model:</b> orgn_min = <b>0.000476</b> per day, active-humus fraction f = <b>0.25</b>, manure split rtof = <b>0.05</b> (default 0.5), no N or P release below <b>5 °C</b> soil temperature, and the classic P model with p_avail = <b>0.75</b>. All terms are explained in the legend below.</li>
  <li><b>Manure plots:</b> simulated mineralization over the bag seasons averages {pt['52A']['bag_total_mean']:.1f} kg N/ha, the same as measured, and now tracks the measured years closely (r = {r_now:.2f}; previously {PREVIOUS['r']:.2f}).</li>
  <li><b>Winter release removed:</b> December–February mineralization in 52A fell from {winter_prev:.0f} to {winter_now:.0f} kg N/ha; release now peaks in summer.</li>
  <li><b>Trade-off:</b> the spring-2020 soil-nitrate differences between treatments, which matched before, no longer do (section 2). Control sugarbeet is {pct(sb['control']['pct_err'])}.</li>
  <li><b>Engine:</b> four changes to the SWAT+ code: a tillage bug fix (it deleted buried manure N), reporting of residue mineralization, the 5 °C threshold, and an existing hay-cut fix.</li>
</ul>

<details open>
<summary>Legend: equations, variables and units</summary>
<p>All calculations run once a day in each soil layer. "Pool" means an amount of N (or P) stored in the soil, in kg per hectare.</p>

<details open><summary>Equations</summary>
<p><b>1. Total N mineralization</b> (the number compared with the buried bags)</p>
<p class="eq">N mineralized = act_nit_n + rsd_nitorg_n</p>
<p>Nitrogen released from humus plus nitrogen released from residue and manure, in kg N/ha per day, summed over the period of interest.</p>

<p><b>2. Humus mineralization</b> (act_nit_n)</p>
<p class="eq">hmn = orgn_min × csf × N<sub>active</sub></p>
<p>Each day a small fraction (orgn_min) of the active humus pool turns into nitrate, scaled by how warm and moist the soil is (csf).</p>

<p><b>3. Soil conditions factor</b></p>
<p class="eq">csf = √(cdg × sut)</p>
<p class="eq">cdg = 0.9·T / (T + e<sup>9.93 − 0.312·T</sup>) + 0.1 &nbsp;(never below 0.1)</p>
<p class="eq">sut = 0.1 + 0.9·√(SW / FC) &nbsp;(never below 0.05)</p>
<p>cdg is the temperature effect and sut the moisture effect; both run from near 0 to 1. <b>Changed:</b> no release at all at soil temperature T ≤ 5 °C (stock SWAT+: 0 °C). Above 5 °C the 0.1 floor still applies, so the rate starts at about 30 % of its maximum.</p>

<p><b>4. Active ↔ stable humus</b></p>
<p class="eq">transfer = 0.00001 × (N<sub>active</sub> × (1/f − 1) − N<sub>stable</sub>) &nbsp;per day</p>
<p>Slowly moves N between the two humus pools so that the active pool stays near f (25 %) of all humus N. Stable humus never mineralizes directly.</p>

<p><b>5. Residue and manure decomposition</b> (rsd_nitorg_n)</p>
<p class="eq">decay rate = plnt_decomp × ca × csf &nbsp;(at least rsd_decay)</p>
<p class="eq">ca = min(e<sup>−0.693 (C:N − 25)/25</sup>, C:P factor, 1)</p>
<p>A share of the residue pool breaks down each day: faster for nitrogen-rich material (low C:N) and in warm, moist soil. Of the N released, <b>80 % becomes nitrate</b> (reported as rsd_nitorg_n) and 20 % joins the active humus pool.</p>

<p><b>6. Manure split</b> (when manure is applied)</p>
<p class="eq">to residue pool = rtof × manure organic N &nbsp;&nbsp; to active humus = (1 − rtof) × manure organic N</p>
<p>Decides how much manure behaves like fast-decaying residue versus slow humus. At rtof = 0.05, 95 % goes to humus, where most of it gradually moves to the stable pool.</p>

<p><b>7. Soluble P</b> (classic P model, soil_p = 0)</p>
<p class="eq">target ratio = p_avail / (1 − p_avail) &nbsp;&nbsp; flow = labile P − active P × ratio</p>
<p>Each day P moves between the soluble (labile) pool and the sorbed (active mineral) pool toward this ratio: 10 % of the gap per day from soluble to sorbed, 60 % per day the other way. At p_avail = 0.75 the ratio is 3, so more P stays soluble.</p>
</details>

<details open><summary>Variables and settings</summary>
<table>
<tr><th>Name (file)</th><th class="l">What it means</th><th>Units</th><th>Value now</th></tr>
<tr><td>orgn_min (parameters.bsn)</td><td class="l">Humus mineralization rate: share of the active humus pool released per day at ideal conditions</td><td>per day</td><td>0.000476</td></tr>
<tr><td>f: n_act_frac (calibration.cal), fr_hum_act (nutrients.sol)</td><td class="l">Share of humus N kept in the active pool</td><td>fraction</td><td>0.25</td></tr>
<tr><td>rtof: manure_c_frac (calibration.cal)</td><td class="l">Share of manure organic N and P sent to the fast residue pool</td><td>fraction</td><td>0.05 (default 0.5)</td></tr>
<tr><td>plnt_decomp (plants.plt)</td><td class="l">Residue decay rate of each crop at ideal conditions</td><td>per day</td><td>0.05 (alfalfa 0.01)</td></tr>
<tr><td>rsd_decomp (parameters.bsn)</td><td class="l">Basin default for plnt_decomp, used only for a crop whose own value is 0. <b>Not used in this model</b>: every crop sets its own.</td><td>per day</td><td>0.05</td></tr>
<tr><td>rsd_decay (parameters.bsn)</td><td class="l">Minimum residue decay rate</td><td>per day</td><td>0.01</td></tr>
<tr><td>Base temperature (engine code)</td><td class="l">Soil temperature at or below which no N or P is released</td><td>°C</td><td>5 (stock 0)</td></tr>
<tr><td>p_avail (parameters.bsn)</td><td class="l">Phosphorus availability index: how strongly soluble P is held against sorption</td><td>fraction</td><td>0.75 (was 0.3)</td></tr>
<tr><td>soil_p (codes.bsn)</td><td class="l">P model: 0 = classic (uses p_avail), 1 = Vadas &amp; White (ignores it)</td><td>switch</td><td>0 (was 1)</td></tr>
<tr><td>T</td><td class="l">Soil temperature of the layer</td><td>°C</td><td>simulated</td></tr>
<tr><td>SW, FC</td><td class="l">Soil water content and field capacity of the layer</td><td>mm</td><td>simulated</td></tr>
<tr><td>N<sub>active</sub>, N<sub>stable</sub></td><td class="l">Active and stable humus N pools</td><td>kg N/ha</td><td>simulated</td></tr>
<tr><td>act_nit_n (output)</td><td class="l">N released from humus</td><td>kg N/ha per day</td><td>simulated</td></tr>
<tr><td>rsd_nitorg_n (output)</td><td class="l">N released from residue and manure to the mineral pool</td><td>kg N/ha per day</td><td>simulated</td></tr>
<tr><td>N stress (output)</td><td class="l">How short of N the crop is: the share of that day's growth lost (0 = none)</td><td>fraction</td><td>simulated</td></tr>
</table>
</details>

<details open><summary>Units of measured data on this page</summary>
<table>
<tr><th>Quantity</th><th class="l">Units</th></tr>
<tr><td>Buried-bag mineralization</td><td class="l">kg N/ha over each bag season (roughly April–October; the exact dates differ by year)</td></tr>
<tr><td>Sugarbeet yield</td><td class="l">t/ha root dry matter</td></tr>
<tr><td>Soil nitrate ratio</td><td class="l">a treatment's spring-2020 soil nitrate (0–60 cm) divided by 52A's; no units</td></tr>
<tr><td>Olsen P ratio</td><td class="l">a treatment's Olsen P (0–30 cm, 2014/16/18/20 mean) divided by 52A's; no units</td></tr>
</table>
</details>
</details>

<h2>Questions for you</h2>
<ol>
  <li><b>Target.</b> We matched mineralization over the bag seasons (measured mean 210). Per calendar year the model gives {pt['52A']['calendar_year_total']:.0f}. Is the bag-season value what you meant by "~200 kg/ha/yr"?</li>
  <li><b>Metric.</b> In our patched engine rsd_nitorg_n already holds the 80 % that goes to nitrate, so total = act_nit_n + rsd_nitorg_n. Does that match your version?</li>
  <li><b>Engine changes.</b> Do you agree with the tillage fix and the 5 °C threshold? Should the tillage fix go to the SWAT+ developers?</li>
  <li><b>rtof trade-off.</b> rtof 0.05 gives the best fit to the bags but loses the soil-nitrate check; around 0.4 the check matches again, but control sugarbeet drops to −47 % (section 2). Which matters more to you?</li>
  <li><b>Control yields.</b> Is {pct(sb['control']['pct_err'])} acceptable for the control?</li>
  <li><b>Soluble P.</b> We switched to the classic P model with p_avail 0.75 (section 4). Is that what you intended?</li>
  <li><b>Data.</b> Could you share: per-year yields for every treatment and crop (both fields); per-year bag mineralization for the control and fertilizer plots; soil nitrate by treatment and year; and any leaching measurements?</li>
</ol>

<h2>1. Mineralization in the manured plots</h2>
<figure>{chart1}
<figcaption>Net N mineralization in 52A per buried-bag season (kg N/ha). Simulated = humus + residue mineralization over the same dates as the bags; 2016 ends the day before that year's manure application, which the sealed bags could not receive.</figcaption></figure>
<p>The model matches both the 8-year mean and the pattern between years (r = {r_now:.2f}, RMSE {rmse_now:.0f} kg N/ha; previously r = {PREVIOUS['r']:.2f}, RMSE {PREVIOUS['rmse']}). The largest misses are 2013 (too high) and 2019 (too low).</p>
<figure>{chart2}
<figcaption>52A N mineralization by month (kg N/ha, 2013–2020 mean), before and after the 5 °C threshold and the rtof change.</figcaption></figure>
<p>Before, the model released the most N in November and March, when soils are near freezing. Now release follows the growing season: low in winter, about 40 kg N/ha per month from April to October.</p>
<table>
<tr><th>kg N/ha, 2013–2020 mean</th><th>Bag seasons</th><th>April–October</th><th>Calendar year</th></tr>
<tr><td>Manure (52A)</td><td><b>{pt['52A']['bag_total_mean']:.0f}</b> (measured 210)</td><td>{pt['52A']['apr_oct_total']:.0f}</td><td>{pt['52A']['calendar_year_total']:.0f}</td></tr>
<tr><td>Fertilizer</td><td>{pt['fert']['bag_total_mean']:.0f}</td><td>{pt['fert']['apr_oct_total']:.0f}</td><td>{pt['fert']['calendar_year_total']:.0f}</td></tr>
<tr><td>Control</td><td>{pt['control']['bag_total_mean']:.0f} ({pt['control']['bag_total_non_residue_years']:.0f} in non-residue years; measured 72)</td><td>{pt['control']['apr_oct_total']:.0f}</td><td>{pt['control']['calendar_year_total']:.0f}</td></tr>
</table>

<h2>2. Soil nitrate by treatment: the trade-off</h2>
<p>Spring 2020 soil nitrate (0–60 cm), relative to 52A. These numbers were never used in the fit.</p>
<table>
<tr><th>Ratio to 52A</th><th>Previous model</th><th>Current model</th><th>Measured</th></tr>
<tr><td>Control</td><td>{PREVIOUS['no3']['control']:.2f}</td><td><b>{no3['control']['sim_ratio_to_52A']:.2f}</b></td><td>{no3['control']['meas_ratio_to_52A']:.2f}</td></tr>
<tr><td>Fertilizer</td><td>{PREVIOUS['no3']['fert']:.2f}</td><td><b>{no3['fert']['sim_ratio_to_52A']:.2f}</b></td><td>{no3['fert']['meas_ratio_to_52A']:.2f}</td></tr>
</table>
<p>The cause is the low rtof, not the 5 °C threshold. With 95 % of manure N sent to humus, much of it ends up in the stable pool, so 52A holds less soil nitrate and the treatments look too similar. Every row below is refitted to the same 52A bag mean:</p>
<table>
<tr><th>rtof</th><th>Bag fit by year (r)</th><th>Soil NO3 control / 52A (meas. 0.12)</th><th>Fertilizer / 52A (meas. 0.29)</th><th>Control sugarbeet, t/ha (meas. 12.7)</th></tr>
{trade}
</table>

<h2>3. Sugarbeet yield</h2>
<figure>{chart3}
<figcaption>Root dry matter, t/ha (axis starts at 5). Rows within each treatment: previous model, measured, current model. Measured: P2 Table 5, mean of 2014/16/18/20 over both fields; simulated: this field's beet years 2014/18/20.</figcaption></figure>
<table>
<tr><th>t/ha root DM</th><th>Measured</th><th>Current model</th><th>Previous model</th></tr>
<tr><td>Manure (52A)</td><td>{sb['52A']['meas_t']}</td><td>{sb['52A']['sim_t']:.1f} ({pct(sb['52A']['pct_err'])})</td><td>{PREVIOUS['sugarbeet']['52A']:.1f}</td></tr>
<tr><td>Fertilizer</td><td>{sb['fert']['meas_t']}</td><td>{sb['fert']['sim_t']:.1f} ({pct(sb['fert']['pct_err'])})</td><td>{PREVIOUS['sugarbeet']['fert']:.1f}</td></tr>
<tr><td>Control</td><td>{sb['control']['meas_t']}</td><td>{sb['control']['sim_t']:.1f} ({pct(sb['control']['pct_err'])})</td><td>{PREVIOUS['sugarbeet']['control']:.1f}</td></tr>
</table>
<p><b>Why the control runs short of N:</b></p>
<figure>{chart4}
<figcaption>Control plots: N mineralized per calendar year (kg N/ha), with the crop's mean N-stress factor (0 = none). Water, temperature and P stress are the same in all treatments.</figcaption></figure>
<p>Humus supplies a steady 75–107 kg N/ha a year. Residue mineralization is large early on, from the 2012 bean crop and the unharvested 2014 beets, then falls to under 30 kg once that store is used up. From 2017 the crop is N-stressed. The crop's N demand is realistic (plant N concentration matches the 52A measurements), and the control's in-season supply is already above the measured bags. Per-year control yields would show whether the real control declined the same way.</p>

<h2>4. Soluble P</h2>
<p>Applied: the classic P model with p_avail = 0.75. Olsen P is mg/kg in the 0–30 cm layer; the simulated value is soil solution P in kg/ha, so only the ratios are compared.</p>
<table>
<tr><th></th><th>52A solution P, kg/ha</th><th>Control / 52A</th><th>Fertilizer / 52A</th><th>P leached, 52A, 8 yr (kg/ha)</th></tr>
<tr><td>Before (soil_p = 1)</td><td>{po['solp_52A']:.0f}</td><td>{po['ctrl_52A']:.2f}</td><td>{po['fert_52A']:.2f}</td><td>{po['leach_52A']:.2f}</td></tr>
<tr><td><b>Now (soil_p = 0, p_avail 0.75)</b></td><td><b>{pn['solp_52A']:.0f}</b></td><td><b>{pn['ctrl_52A']:.2f}</b></td><td><b>{pn['fert_52A']:.2f}</b></td><td><b>{pn['leach_52A']:.2f}</b></td></tr>
<tr><td>Measured (Olsen P ratio)</td><td>—</td><td>{pn['meas_ctrl_52A']:.2f}</td><td>{pn['meas_fert_52A']:.2f}</td><td>—</td></tr>
</table>
<p>52A soluble P about doubles and the build-up over time matches the measured Olsen P trend better (r 0.85 → {val['soil_52A']['olsen_p_mg_kg_0_30']['pearson_r']:.2f}). The difference between treatments grows but stays far smaller than measured. Yields, N results and P uptake are unchanged.</p>

<h2>Engine changes</h2>
<ul>
  <li><b>Tillage fix:</b> SWAT+ rev 62 tillage (carbon = 0; mgt_newtillmix_cswat0.f90, line 166) mixed surface residue where it should mix the residue already in the soil. It deleted buried residue (including incorporated manure) and counted surface residue twice. Unchanged in 62.0.1 and on main.</li>
  <li><b>Residue mineralization reported:</b> rsd_nitorg_n was always 0 in rev 62; it now reports surface and soil residue N released to the mineral pool.</li>
  <li><b>5 °C threshold:</b> humus and residue release N and P only above 5 °C soil temperature (nut_nminrl.f90, rsd_decomp.f90). Denitrification and the active ↔ stable transfer keep 0 °C.</li>
  <li><b>Hay-cut fix</b> (existing, from the crop calibration): a hay cut resets leaf area to zero.</li>
  <li><b>Checks:</b> each change was built so that a neutral version reproduces the previous engine exactly; Mac and Linux builds agree.</li>
</ul>

<p class="sub">Reproduce: scripts/ltm_calibrate_n.py, scripts/ltm_validate.py, scripts/ltm_nmin_page.py. Engine source: SWAT+ 62.0.0 with the patches in app/engine_patches (generated from the patched source by scripts/sync_engine_patches.sh). Details: PROVENANCE.md, "Changes of 2026-11-20", "-21" and "-22".</p>

</body>
</html>
"""


if __name__ == "__main__":
    data = gather()
    OUT.write_text(build(data))
    print("wrote", OUT.relative_to(ROOT))
