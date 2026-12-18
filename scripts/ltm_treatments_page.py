#!/usr/bin/env python3
"""Large comparison graphs, all eight treatments on each graph, from runs/ltm_treatments.json.

Hue = manure rate (52 / 36 / 18 Mg DM/ha, fertilizer-only, control); solid line or plain bar =
annual (A), dashed line or hatched bar = biennial (B). Barebones: white, Calibri.

    uv run python scripts/ltm_treatments.py && uv run python scripts/ltm_treatments_page.py
    # -> runs/ltm_treatments_graphs.html
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "runs" / "ltm_treatments.json"
OUT = ROOT / "runs" / "ltm_treatments_graphs.html"

PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>LTM treatment comparison</title>
<meta name="claude:search" content="Graphs comparing eight manure and fertilizer treatments of a long-term field trial as simulated by a SWAT+ crop and soil model: nitrogen mineralisation, residue nitrogen, soil nitrate, yield, nitrogen stress and nitrate leaching. Each large interactive graph puts all treatments together, with measured values beside simulated ones. Plain white page.">
<style>
:root{color-scheme:light}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:#fff;color:#191919;font:16px/1.5 Calibri,Carlito,"Segoe UI",sans-serif;overflow-x:clip}
main{max-width:1100px;margin:0 auto;padding:24px 16px 64px}
h1{margin:0 0 8px}
h2{margin:40px 0 4px}
p{max-width:75ch;margin:6px 0}
.note{color:#555}
.chart{width:100%;height:440px}
h2+p+.chart,h2+.chart{margin-top:4px}
.key{display:flex;flex-wrap:wrap;gap:6px 20px;margin:12px 0}
.key span{display:inline-flex;align-items:center;gap:6px}
.key i{display:inline-block;width:28px;height:0;border-top:3px solid}
</style></head><body><main>
<h1>LTM: eight treatments under the 52A soil-N fit</h1>
<h2>What was done</h2>
<p>The SWAT+ model of the Kimberly long-term manure trial was calibrated for soil N on one treatment only: 52A, which gets 52 Mg/ha of dairy manure (dry weight) every fall. The calibration matched 52A's measured buried-bag N mineralisation (209.8 kg N/ha a year, 2013–2020). To test whether that calibration holds for the rest of the trial, the model was rebuilt with all eight treatments of Leytem et al. (2024), one field unit each, in a single run: manure every fall at 52, 36 or 18 Mg/ha (52A, 36A, 18A); the same rates every other fall, 2012–2018 (52B, 36B, 18B); synthetic fertilizer only; and an unfertilized control. Each treatment's manure uses the same yearly composition as 52A, scaled to its rate. Its spring urea and fertilizer P are the amounts the trial applied (the paper's Table 2 and Table S1): lower manure rates mineralise less N, so they received more urea. Every treatment has the same crops, dates, tillage and measured irrigation as 52A, and <b>nothing was refit</b>. Crop residue N is computed by the model at harvest. The first three units reproduce the existing 3-treatment model exactly. The simulated results are then compared with the trial's measurements wherever they exist (N mineralisation, residue N, spring-2020 soil nitrate). Yield, N stress and leaching have no per-treatment measurements here and are shown for comparison between treatments only.</p>
<p>Hover any graph for values; click a legend entry to hide a treatment, double-click to show it alone.</p>
<p class="note">Measured N mineralisation for every treatment except 52A is <b>provisional</b>: pixel ratios to 52A read from Leytem et al. 2024 Fig. 4, times the measured 52A buried-bag values (0–60 cm). Colour = manure rate; solid or plain = annual (A), dashed or hatched = biennial (B).</p>
<div class="key" id="key"></div>

<h2>1. Net seasonal N mineralisation by year, simulated</h2>
<p class="note">Sum of humus + residue mineralisation over each year's buried-bag window (kg N/ha).</p>
<div class="chart" id="c1"></div>

<h2>2. Net seasonal N mineralisation by year, measured (provisional)</h2>
<p class="note">Same axis as graph 1.</p>
<div class="chart" id="c2"></div>

<h2>3. Simulated vs measured, every treatment-year</h2>
<p class="note">Points on the grey line are exact. Above it the model over-mineralises.</p>
<div class="chart" id="c3"></div>

<h2>4. 2013–2020 total N mineralisation</h2>
<p class="note">Bars simulated, black diamonds measured (provisional).</p>
<div class="chart" id="c4"></div>

<h2>5. Total mineralisation as % of N added (manure + residue N, Table 2)</h2>
<p class="note">Bars simulated, black diamonds measured. Leytem et al. 2024 report 24–46 % for annual and 40–60 % for biennial treatments (grey bands).</p>
<div class="chart" id="c5"></div>

<h2>6. 2014 residue N (sugarbeet tilled in whole)</h2>
<p class="note">Simulated = plant N on the day before the kill; measured = Table 2 residue N (kg N/ha). Every manured treatment grows the same N-saturated crop in the model.</p>
<div class="chart" id="c6"></div>

<h2>7. Spring 2020 soil NO₃, as a ratio to 52A</h2>
<p class="note">Bars simulated (probe 2020-04-01), black diamonds measured (Table 5, 0–60 cm). Ratios, because depth and units differ.</p>
<div class="chart" id="c7"></div>

<h2>8. Harvested yield by season (t DM/ha)</h2>
<p class="note">2014 beets were not harvested (tilled in), so 2014 is zero for all.</p>
<div class="chart" id="c8"></div>

<h2>9. N stress by year</h2>
<p class="note">Sum of daily N stress over growing days (0 = none).</p>
<div class="chart" id="c9"></div>

<h2>10. NO₃-N leached by year (kg N/ha)</h2>
<p class="note">Not validated on site.</p>
<div class="chart" id="c10"></div>

<h2>11. Cumulative NO₃-N leached (kg N/ha)</h2>
<div class="chart" id="c11"></div>

<h2>12. Plant N uptake by year (kg N/ha)</h2>
<div class="chart" id="c12"></div>
</main>
<script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
<script>
{
const D = __DATA__;
const T = ["52A","36A","18A","52B","36B","18B","fert","control"];
const NAME = {"52A":"52A","36A":"36A","18A":"18A","52B":"52B","36B":"36B","18B":"18B","fert":"Fertilizer","control":"Control"};
const HUE = {"52":"#257de0","36":"#f47230","18":"#00b894","fert":"#f2a600","control":"#ee7fac"};
const col = t => HUE[t.replace(/[AB]$/,"")];
const bi = t => t.endsWith("B");
const FONT = {family:"Calibri, Carlito, Segoe UI, sans-serif", size:12, color:"#191919"};
const base = (xt, yt, extra={}) => Object.assign({
  font:FONT, paper_bgcolor:"#fff", plot_bgcolor:"#fff", margin:{l:80,r:20,t:20,b:60},
  hovermode:"closest", legend:{orientation:"h", y:-0.28, yanchor:"top"},
  xaxis:{title:{text:xt}, gridcolor:"#eee", zeroline:false, automargin:true},
  yaxis:{title:{text:yt}, gridcolor:"#e6e6e6", zerolinecolor:"#999", automargin:true}}, extra);
const cfg = {responsive:true, displaylogo:false};
const line = (x, y, t, extra={}) => Object.assign({x, y, name:NAME[t], type:"scatter", mode:"lines+markers",
  line:{color:col(t), width:3, dash:bi(t)?"dash":"solid"}, marker:{size:9, color:col(t)},
  hovertemplate:NAME[t]+" %{x}: %{y:.1f}<extra></extra>"}, extra);
const bars = (vals, fmt=".0f") => ({x:T.map(t=>NAME[t]), y:T.map(t=>vals[t]), type:"bar", name:"simulated",
  marker:{color:T.map(col), pattern:{shape:T.map(t=>bi(t)?"/":""), fgcolor:"#fff", fillmode:"overlay", solidity:0.3}},
  hovertemplate:"%{x} simulated: %{y:"+fmt+"}<extra></extra>"});
const meas = (vals, fmt=".0f") => ({x:T.map(t=>NAME[t]), y:T.map(t=>vals[t]), type:"scatter", mode:"markers",
  name:"measured", marker:{symbol:"diamond", size:16, color:"#191919", line:{color:"#fff", width:2}},
  hovertemplate:"%{x} measured: %{y:"+fmt+"}<extra></extra>"});

document.getElementById("key").innerHTML = T.map(t =>
  `<span><i style="border-top-color:${col(t)};border-top-style:${bi(t)?"dashed":"solid"}"></i>${NAME[t]}</span>`).join("");

const nb = D.nmin_bag, yrs = Object.keys(nb["52A"].by_year);
const ymax = 1.08 * Math.max(...T.flatMap(t => yrs.flatMap(y => [nb[t].by_year[y].sim, nb[t].by_year[y].meas])));
Plotly.newPlot("c1", T.map(t => line(yrs, yrs.map(y => nb[t].by_year[y].sim), t)),
  base("Season", "kg N/ha", {yaxis:{title:{text:"kg N/ha"}, range:[0,ymax], gridcolor:"#e6e6e6"}}), cfg);
Plotly.newPlot("c2", T.map(t => line(yrs, yrs.map(y => nb[t].by_year[y].meas), t)),
  base("Season", "kg N/ha", {yaxis:{title:{text:"kg N/ha"}, range:[0,ymax], gridcolor:"#e6e6e6"}}), cfg);

const sc = T.map(t => ({x:yrs.map(y=>nb[t].by_year[y].meas), y:yrs.map(y=>nb[t].by_year[y].sim), text:yrs,
  name:NAME[t], type:"scatter", mode:"markers",
  marker:{size:13, color:bi(t)?"#fff":col(t), line:{color:col(t), width:3}, symbol:t==="fert"?"square":t==="control"?"triangle-up":"circle"},
  hovertemplate:NAME[t]+" %{text}: measured %{x:.0f}, simulated %{y:.0f}<extra></extra>"}));
sc.unshift({x:[0,ymax], y:[0,ymax], mode:"lines", line:{color:"#aaa", width:2}, hoverinfo:"skip", showlegend:false});
Plotly.newPlot("c3", sc, base("Measured, kg N/ha (provisional)", "Simulated, kg N/ha",
  {xaxis:{title:{text:"Measured, kg N/ha (provisional)"}, range:[0,ymax], gridcolor:"#eee"},
   yaxis:{title:{text:"Simulated, kg N/ha"}, range:[0,ymax], gridcolor:"#e6e6e6"}}), cfg);

const pick = (o, k) => Object.fromEntries(T.filter(t => o[t]).map(t => [t, o[t][k]]));
Plotly.newPlot("c4", [bars(pick(nb,"sum_sim")), meas(pick(nb,"sum_meas"))], base("", "kg N/ha, 2013–2020"), cfg);

const pc = D.pct_of_n_added, T6 = T.slice(0,6);
Plotly.newPlot("c5", [
  {x:T6.map(t=>NAME[t]), y:T6.map(t=>pc[t].pct_sim), type:"bar", name:"simulated",
   marker:{color:T6.map(col), pattern:{shape:T6.map(t=>bi(t)?"/":""), fgcolor:"#fff", fillmode:"overlay", solidity:0.3}},
   hovertemplate:"%{x} simulated: %{y:.1f} %<extra></extra>"},
  {x:T6.map(t=>NAME[t]), y:T6.map(t=>pc[t].pct_meas), type:"scatter", mode:"markers", name:"measured",
   marker:{symbol:"diamond", size:16, color:"#191919", line:{color:"#fff", width:2}},
   hovertemplate:"%{x} measured: %{y:.1f} %<extra></extra>"}],
  base("", "% of N added", {shapes:[
    {type:"rect", xref:"x", yref:"y", x0:-0.5, x1:2.5, y0:24, y1:46, fillcolor:"#000", opacity:0.07, line:{width:0}, layer:"below"},
    {type:"rect", xref:"x", yref:"y", x0:2.5, x1:5.5, y0:40, y1:60, fillcolor:"#000", opacity:0.07, line:{width:0}, layer:"below"}]}), cfg);

const r14 = D.residue_2014_n;
Plotly.newPlot("c6", [bars(pick(r14,"sim_plant_n_at_kill")), meas(pick(r14,"meas_p1"))], base("", "kg N/ha"), cfg);

const s20 = D.soil_no3_2020;
Plotly.newPlot("c7", [bars(pick(s20,"sim_ratio_52A"), ".2f"), meas(pick(s20,"meas_ratio_52A"), ".2f")],
  base("", "ratio to 52A"), cfg);

const yd = D.yield_dm_t, seasons = Object.keys(yd);
Plotly.newPlot("c8", T.map(t => ({x:seasons, y:seasons.map(s=>yd[s][t]), type:"bar", name:NAME[t],
  marker:{color:col(t), pattern:{shape:bi(t)?"/":"", fgcolor:"#fff", fillmode:"overlay", solidity:0.3}},
  hovertemplate:NAME[t]+" %{x}: %{y:.2f} t/ha<extra></extra>"})),
  base("", "t DM/ha", {barmode:"group", bargap:0.18, bargroupgap:0.06}), cfg);

const ns = D.n_stress_days, nyr = Object.keys(ns["52A"]);
Plotly.newPlot("c9", T.map(t => line(nyr, nyr.map(y=>ns[t][y]), t)), base("Year", "N stress (sum of daily values)"), cfg);

const Y = D.yearly, yy = Y.years;
Plotly.newPlot("c10", T.map(t => line(yy, Y.no3_leached[t], t)), base("Year", "kg N/ha"), cfg);
const cum = a => { let s = 0; return a.map(v => s += v); };
Plotly.newPlot("c11", T.map(t => line(yy, cum(Y.no3_leached[t]), t)), base("Year", "kg N/ha, cumulative"), cfg);
Plotly.newPlot("c12", T.map(t => line(yy, Y.n_uptake[t], t)), base("Year", "kg N/ha"), cfg);
}
</script>
</body></html>
"""


def main() -> None:
    data = json.loads(SRC.read_text())
    keep = {k: data[k] for k in ("nmin_bag", "pct_of_n_added", "residue_2014_n", "soil_no3_2020",
                                 "yield_dm_t", "n_stress_days", "yearly")}
    blob = json.dumps(keep, separators=(",", ":")).replace("</", "<\\/")
    OUT.write_text(PAGE.replace("__DATA__", blob))
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
