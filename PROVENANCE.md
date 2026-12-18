# Where every input of the LTM model came from

Every value in `model/ltm/TxtInOut` traced to the source it was ported from and the script that
did it. Each row of `data/ltm/*.csv` also names its own source. Bracketed tags ([W1]–[W4], [P1],
[P2]) are defined under *Sources* below. The paper (`PAPER.md`) cites values from here.

Build order (each step idempotent): `scripts/port_ltm.py` → `scripts/ltm_crop_params.py` →
`scripts/port_gridmet.py` → `scripts/build_ltm.py` → `scripts/ltm_calibrate_n.py --apply`
(then rebuild) → `scripts/ltm_validate.py`.

## The LTM scenario (built 2026-10-25)

`model/ltm/TxtInOut`, built by `scripts/build_ltm.py` from `data/ltm/` (`scripts/port_ltm.py`).
The retired GRACEnet rotation's record is `legacy/PROVENANCE.md`; it does not bind this model.

**Sources** (all in `~/Documents/Kimberly, Idaho/USDA Long-Term Manure/`): the collaborator's
workbooks *LT Manure Data Summary.xlsx* [W1], *LT Manure Properties & P adjustment.xlsx* [W2],
*LT Manure Soil Properties and P uptake data.xlsx* [W3]; Leytem et al. 2024, SSSAJ 88(1):71–88,
doi:10.1002/saj2.20599 [P1] (this field's rotation and N); Leytem et al. 2025, Crop Science
(sugarbeet years of both adjacent fields) [P2]. Every row of `data/ltm/*.csv` names its source.

**Precedence.** Manure nutrients are on the collaborator's **target-rate** basis ([W4]
*Long Term Manure Project Input Data.xlsx*, received 2026-10-25: 5,200 kg/ha × fractions, i.e.
52 Mg DM × that fall's concentration; user decision). [P1] Table 2's *applied* N is 2–33 %
higher every year (cumulative 6,305 vs 5,502 kg N/ha), and the applied-basis P reproduces [P2]
Table 2's independently reported P within 5.4 % (6 of 8 years within 2.1 %) while the target
basis is 5–25 % below it, so the target basis understates both; kept as
`n_applied_p1` for reference. Workbook columns that are outputs of the collaborator's earlier
SWAT model ([W1] NO3, SOL_P, DNIT, N leaching, PERC, NUP/PUP/BIOM, F_MN/A_MN) are not
measurements and are not ported. Irrigation 2013–2020 is [W4]'s (true calendar dates); [W1]
*Irrigation* has every 2016 and 2020 event exactly one day early (leap years: the series was
evidently built on day of year), so its 2012 events (history year, not in [W4]) are shifted one
day. Season totals reproduce [P1] §3.1 to ≤ 1.5 mm. The workbook label `30_Annual` is 52A.
Dates from [W4]: harvest = the bulk (field) harvest (barley 8/5 and 8/8, wheat 8/13 and 8/16,
potato 10/15, sugarbeet 10/9 and 10/12); 2014 beets killed unharvested 10/28; manure 10/20.
[W4] dates synthetic N on 3/20; [P1] §2.6's actual dates are kept. [W4]'s harvest index 1 /
efficiency 0.4 for sugarbeet and potato are not used: under rev 62 they cut sugarbeet root
yield from 17.2 to 6.9 t/ha (measured 17.2; tested 2026-10-25); the Ai-SWAT-Plus harvest ops
stay (rule 11b). [W4]'s soil row (BD 1.21, carbon 1.8/2.3 %) matches post-manure 2016 52A
samples and total (incl. carbonate) C, not the pre-study soil, and is not used.

**Fertiliser P.** [P1] Table S1 (`saj220599-sup-0001-tabless1-s2.docx`, the article's
open-access supplement, received 2026-10-26): 52A and control received no fertiliser P; the
fertiliser-only plots 39, 151, 19, 98, 16, 38, 20, 59 kg P/ha in 2013–2020, all as MAP, whose N
(0.485 kg per kg P) fits inside [P1] Table 2's N every year. [P2] Table 3 gives 66 for 2014; its
2014 N (107) does not match this field's 75 either, so S1 is used.

**Crop parameters** — Ai-SWAT-Plus, verbatim (CLAUDE.md rule 11b): `scripts/ltm_crop_params.py`
runs Ai-SWAT-Plus's builder (`copy_crop_models.copy_crop`) per crop in a temp dir and keeps its
`plants.plt` row, `calibration.cal` heat units and its tagged `harv.ops` row. barl/sgbt/wwht/
alfa/corn rows are byte-identical to `model/crops/*`. Shared hydrology from the same builds:
esco 0.48, epco 1.0, pet_co 1.0. Engine: the patched rev-62 build the fits ran on
(`model/ltm/engine/`, sha in `model/ltm/crop_params/_shared.json`).

**Engine quirk: `plant` conditions in `calibration.cal`.** rev 62 `cal_conditions.f90` tests a
`plant` condition against `pcom%pl(1)` only (it `exit`s the plant loop after one pass), so with
7 plants in one community only the first-listed crop's `phu_mat` applied. The LTM lines use the
condition variable `phu_plant`, which no filter case handles (so the condition passes) while the
`phu_mat` branch matches `cond%targc` to each plant by name. Drop test: removing one crop's line
changes that crop's first season (barl 2013, sgbt 2014, wwht 2015, pota 2016) and nothing before.
The GRACEnet rotation had no `calibration.cal`, so it was never affected.

**Weather.** gridMET at the trial's coordinates (42°33′4.5″ N, 114°21′14.7″ W, [P2] §2.2):
42.5513 N, 114.3541 W, the 4-km cell west of the GRACEnet point. `scripts/port_gridmet.py
--site ltm` (THREDDS NCSS; when the service stalls, `--from-chunks` assembles per-year
responses fetched by a resumable loop; same unpacking and checks).

**Soil.** SSURGO mukey 80295, Portneuf silt loam 0–2 % (USDA Soil Data Access, point query at the
field, 2026-10-25: Ap 0–28 cm awc 0.20 ksat 9 µm/s om 1.5 %; Bk 28–152 cm awc 0.18 ksat 2.82 om
0.75 % caco3 23 % ph 8.4) for hydraulics. Measured overrides (rule 11): texture per layer ([W3],
4 plots), bulk density 1.28 / 1.37 g cm⁻³ at 0–30 / 30–60 cm ([P1] §2.8), and the pre-study
0–30 cm OM 1.2 %, pH 8.0, CaCO3 5.9 %, EC 1.02, Olsen P 11.1 mg/kg → `lab_p` ([P2] §2.2). The
measured water retention ([W3], four 52A plots, 2016) is manure-affected and not used.
Initial nitrate keeps the Ai-SWAT-Plus value (no pre-study NO3 is reported).

**Management choices not in the record.** 2016 potato N split: equal thirds over the three
reported dates. 2012 pinto bean on Ai-SWAT-Plus's sheet dates (history only). The validation
build kills 2014's beets unharvested on 10/28 ([W4]); the environment's windows harvest them
on the sugarbeet template date (10/9).

**Auto-irrigation** (user decision 2026-10-25: every Exp 1 season, and an Exp 3 baseline;
"realistic, moderate, standard practice"): one decision table per HRU, one alternative per
season = profile plant-available water < 0.7236 × its field-capacity value (lim_op "*") AND
calendar year AND day of year in the season's window (trial crops: first measured event .. 7
days before harvest of the (template) year; alfalfa, silage: Ai-SWAT-Plus spec windows); one
25.4 mm pass at efficiency 1.0. 0.7236 is root-found to the trial's 2013–2020 total
(`model/ltm/auto_irr.json`). Conditioned on year and day, never on the plant (dtl plant
conditions resolve to plant 1). Ai-SWAT-Plus's table writes lim_op "-" (target = FC − 0.95 mm)
and is not used.

**Verifications (2026-10-25).** 0-kg `elem_n` probe ops are inert (hru nb/ls/wb/pw yearly
tables byte-identical with and without). Three treatments in one run equal each run alone
(max |diff| 0.0); mixed annual rotations likewise (`tests/test_ltm.py`). Irrigation gate:
simulated = measured 2013–2020 (`runs/ltm_validation.json`).

**Soil N fit — superseded 2026-11-20** (see "Changes of 2026-11-20" below; this paragraph
records the original method). (`scripts/ltm_calibrate_n.py`; user decision: soil parameters only). One
parameter, the active-humus fraction f (`fr_hum_act` and `n_act_frac`, so the pool starts at
equilibrium), root-found so the control HRU's humus mineralisation over the buried-bag
windows matches [P1] §3.5's 72 kg N/ha (control/fertilizer, non-residue years). `orgn_min`
stays 0.0008: at its 0.006 ceiling the default pool gives under half the target. rev 62 adds
residue/manure mineralisation (`nut_nminrl.f90`, 0.8 × decomposed residue N) to no output
counter, so manured plots have no reported comparator (cf. OPEN_ITEMS #12). The fitted f and
its before/after effect are in `model/ltm/n_cycle.json` and `runs/ltm_validation*.json`.

**Economics** (`swat_gym/ltm/econ.py`): Idaho NASS other-spring-wheat and potato prices
(Crop Values 2024 Summary, Feb 2025, for 2022–23; 2025 Summary, Feb 2026, for 2024 final);
University of Idaho Southcentral Idaho costs-and-returns estimates (2019; potato 2017) for
crop operating costs net of the levers' inputs, escalated to 2022–2024 dollars by NASS's
prices-paid index (×1.264 from 2019, ×1.303 from 2017). Potato tuber DM 0.214 (USDA-ARS FoodData
Central SR Legacy FDC 170027, russet, raw: water 78.6 g/100 g).

### Changes of 2026-10-27 (collaborator email chain; LTM_VERSION 3)

Source: email chain G. Richards / J. Li → E. Du (received 2026-10-27) with the [W4] workbook
(re-downloaded; `scripts/port_ltm.py` reproduces `data/ltm/` byte for byte).

- **Spin-up beans** as the collaborator set them up: 2012 pinto beans auto-irrigated with
  100 kg/ha N + 50 kg/ha P (elemental, `ltm_bnn`/`ltm_bnp`, at planting Jul 1: user decision),
  in the build and in every episode's spin-up year (`practice.SPINUP_*`). The 2012 measured
  events (W1) are no longer replayed. Effect (`runs/ltm_validation.json` vs the 2026-10-25
  record): 52A sugarbeet root DM +3.6 % unchanged, control +21.2 → +20.1 %; 2015 wheat yield
  −11.4 → −2.4 %; 2013–2020 leaching 52A 1,190 → 1,389, control 226 → 394 kg N/ha.
- **No additional calibration** (collaborator). The one soil-N fit (L4, f = 0.21556) is kept and
  not refitted after these changes: before it the control's sugarbeet came out −81.5 %
  (`runs/ltm_validation_before_nfit.json`), the "really off" case the collaborator allowed for.
- **Irrigation efficiency** (OPEN_ITEMS L13). Rev 62 `mgt_sched.f90`/`actions.f90`: applied =
  amt_mm × eff × (1 − surq), and `hru_wb irr` reports the applied amount; the water term and cost
  use gross = applied / eff (`score.episode`, `render.season_irr_eff`; pinned by
  `test_water_is_gross`). Values: Irmak, Odhiambo, Kranz & Eisenhauer 2011, *Irrigation
  Efficiency and Uniformity, and Crop Water Use Efficiency*, UNL Extension EC732, Table 2
  ("potential" application efficiencies): furrow (conventional) 45–65 %, center pivot 75–85 %,
  solid set 70–85 %, surface drip 85–95 % → midpoints 0.55 / 0.80 / 0.90. Measured replay at
  0.8 was tried and rejected: no percolation in 2013–2020, leaching 0, wheat yield −31/−46 %.
- **Rotation rules** (OPEN_ITEMS L9): Patterson & Bohl 1995, *Potato Production Practices in
  Southeastern Idaho*, UI A.E. Extension Series 95-4 ("The most common, potatoes followed by two
  years of grain, was used by 38 percent of the growers"); McDole & Dallimore 1973, *Potato
  Cropping Rotations on Coarse-Textured Soils in Southeastern Idaho*, UI Current Information
  Series 200 ("not more than one crop of potatoes in succession").
- **Not used:** the corrected 2020 sugarbeet P uptake (68.5 kg/ha) is the collaborator's SWAT
  output, not a measurement (OPEN_ITEMS L15). [W4]'s harvest index/efficiency columns stay
  unused (Ai-SWAT-Plus harvest ops kept, rule 11b).

### Changes of 2026-11-20 (engine patches; soil N refit on total mineralisation)

Collaborator request (2026-11-19): calibrate N mineralisation as act_nit_n + 0.8·rsd_nitorg_n,
~200 kg N/ha/yr under 52A. Findings, all verified in the 62.0.0 source and by sweeps
(`scripts/ltm_nmin_joint.py`, `scripts/ltm_n_balance.py`, published N-mineralisation page in
`ARTIFACTS.md`):

- `rsd_decomp` (bsn rsdco) is inert: it only fills `plnt_decomp` = 0, and every crop sets its own.
  `p_avail` is inert under `soil_p = 1` (Vadas & White computes psp itself).
- `rsd_nitorg_n` was always 0 (rsd_decomp.f90 fills it, nut_nminrl.f90 zeroes it; soil-residue
  decomposition never added). A mineral-N balance between soil probes showed ~190–240 kg N/ha/yr
  of unreported mineralisation in every HRU, so the 2026-10-25 humus-only fit matched the wrong
  quantity.
- **Tillage bug** (`mgt_newtillmix_cswat0.f90` line 166; same in 62.0.1 and main): the mixed
  residue pool was built from surface residue, then overwrote each tilled layer's soil residue.
  Soil residue in the mixed share (roots, manure) was deleted, surface residue counted twice.
  Manure is disked the day it is spread, so ~190 of the ~230 kg N/ha/yr that 52A manure's
  residue half should mineralise was destroyed (perturbation runs, `runs/ltm_n_balance.json`).

**Engine** (`model/ltm/engine`, both architectures): stock 62.0.0 + `app/engine_patches/`
`lai_reset_on_cut` (existing) + `residue_mineralisation_output` (output only) +
`tillage_soil_residue_mix`. Checks: rebuilding the existing engine from source reproduces every
output byte for byte (arm64 gfortran 16.1.0; Linux Debian gfortran 12.2.0 in Docker, as
built before); the output patch changes only `rsd_nitorg_n`/`rsd_laborg_p` (all other outputs
byte-identical); patched arm64 and x86-64 agree to print precision (as the previous pair did).
Reported residue mineralisation on the old physics (52A 224, fert 195, control 172 kg N/ha/yr)
matches the probe balance (237/211/189, which also absorbs ≤ 6 of NH3 volatilisation).
`scripts/ltm_crop_params.py` no longer copies the calibration/ engine over `model/ltm/engine`
(it records its hash instead); `calibration/` keeps its own, unpatched engine.

**Soil N refit** (`scripts/ltm_calibrate_n.py`, user decisions 2026-11-20). Target: 52A total
mineralisation (act_nit_n + rsd_nitorg_n) over the buried-bag windows, mean 2013–2020 = measured
209.8 kg N/ha (`data/ltm/nmin.csv`). The collaborator's calendar-year ~200 is unreachable
(fall manure mineralises outside the bag season; calendar total 589 on the fixed engine).
Second goal, control sugarbeet root DM 12.7 t/ha (P2 Table 5): no (orgn_min, f) meets both with
rtof at its 0.5 default. Compromise A: 52A exact, f at the top of Ai-SWAT-Plus's fr_hum_act range
(0.25), orgn_min root-found = 0.000512 (was f 0.21556, orgn_min 0.0008). Effect
(`runs/ltm_validation.json`): control sugarbeet 8.18 t/ha in 2018/2020 (was 15.25), 10.79 over
the like-for-like 2014/2018/2020 (−15 % vs measured 12.7; see below), fertilizer 16.90 (−5 %),
52A 17.25 (0 %); held-out 2020 soil-NO3 contrast control/52A
0.296 → 0.119 (measured 0.120), fert/52A 0.650 → 0.262 (0.292); 2013–2020 NO3 leached 52A
1,389 → 1,834, fert 1,012 → 644, control 394 → 152 kg N/ha. Auto-irrigation trigger refitted:
unchanged (sw_frac 0.7523). All v7 results predate this engine and fit.

**Control N-shortage diagnosis (2026-11-20).** Daily stress (`hru_pw_day`): water,
temperature and P stress are identical across treatments; only the control's N stress differs,
rising from none (2013–2016) to 0.23/0.42/0.31/0.63 (2017–2020). Control humus mineralisation
stays ~90–127 kg N/ha/yr while residue mineralisation falls 128/159/227 → 57/74/30/27/11 as the
2012 spin-up beans and the unharvested 2014 beets decompose. Simulated plant N concentration
matches measured 52A (1.6–1.9 % vs 1.5–2.0 %, except 2018's 0.82 % measured), and in-season
supply already exceeds the bags (85 vs 72), so neither crop demand nor bag-window supply
explains it. Most of the earlier −36 % was the comparison: P2 Table 5's 12.7 t/ha is the mean of
2014/2016/2018/2020 over both fields (P2 §2.1 rotations; 2016 = north field), while
`ltm_validate.py` used this field's 2018/2020 only. Now it uses 2014/2018/2020; 2014 = biomass on
the plot-harvest date (P2 §2.6, 3 Oct 2014) × the simulated root/biomass ratio at the
2018/2020 harvests (0.675–0.681). Result: 52A 17.25 (0 %), fert 16.90 (−5 %), control 10.79
(−15 %).

### Changes of 2026-11-21 (5 deg C mineralization threshold; refit with rtof 0.05)

User request: SWAT+ lets humus and residue mineralize at any soil temperature above 0 deg C, and
its temperature factor is floored at 0.1 (rate >= ~32 % of peak just above freezing). On the
2026-11-20 model, 30 % of 52A's annual mineralization (163 kg N/ha/yr) happened at soil 0-5 deg C,
and November (86 kg) and March (61) released more than July (37).

**Engine:** fourth patch `app/engine_patches/tmin5_mineralization.patch` (plain threshold, user
choice): humus mineralization, soil-residue decomposition (`nut_nminrl.f90`) and surface-residue
decomposition (`rsd_decomp.f90`) only above 5 deg C; the active<->stable transfer and
denitrification keep 0 deg C. Built with the threshold at 0 the patched code reproduces the
previous engine on all 228 outputs; Mac and Linux agree to print precision. Effect at the old
fit: winter release moved to spring (Dec-Feb 89 -> 19 kg/ha, Apr-Jun 129 -> 219), calendar total
535 -> 525, 52A bag season 210 -> 293.

**Bag windows:** the 2016 window (bags out 11 Nov) now ends the day before the 20 Oct manure,
which the sealed bags could not receive (+92 kg in 2016, +12 on the 8-yr mean; user decision).

**Refit** (`scripts/ltm_calibrate_n.py`; user decisions): f 0.25, rtof 0.05 (was the default 0.5),
orgn_min 0.000476. Why rtof: under 5 deg C, refitting orgn_min alone (0.000106) starved the
control (sugarbeet 4.4 t). Trade-off sweep, each refitted to 52A = 209.8:

| rtof | r (52A by year) | NO3 control/52A (0.120) | fert/52A (0.292) | control sugarbeet (12.7) |
|---|---|---|---|---|
| 0 | 0.89 | 0.302 | 0.627 | 10.3 |
| 0.05 (applied) | 0.89 | 0.278 | 0.586 | 10.0 |
| 0.2 | 0.82 | 0.210 | 0.455 | 9.0 |
| 0.4 | 0.64 | 0.122 | 0.286 | 6.7 |
| 0.5 | 0.54 | 0.080 | 0.213 | 5.2 |

The cause of the soil-NO3 change is rtof, not the threshold: at 5 deg C with rtof 0.5 and the old
orgn_min the contrast stays 0.127 / 0.265. Result (`runs/ltm_validation.json`): 52A by-year r 0.89,
RMSE 34 (was 0.54 / 61); sugarbeet 52A 0 %, fert −6 %, control −21 %; held-out 2020 soil-NO3
contrast **no longer matched** (0.278 / 0.586 vs 0.120 / 0.292; accepted by the user); NO3
leached 2013–2020 52A 899, fert 548, control 109 kg N/ha; calendar-year mineralization 52A 342,
fert 222, control 175. Auto-irrigation sw_frac 0.7523 -> 0.7531.

**Engine source (2026-11-21).** The patched SWAT+ source lives in
`~/Desktop/projects/swatplus-62-patched` (branch `ai-swat-plus`: tag 62.0.0 + one commit per
patch, commit message = patch header). `app/engine_patches/*.patch` are generated from it by
`scripts/sync_engine_patches.sh`, which checks that 62.0.0 + the generated patches reproduces the
branch's `src/` exactly. Regenerating changed only the headers: the code in all four patch files
is identical to the files the installed engines were built from.

### Changes of 2026-11-22 (soluble P model; calibration.cal entry count)

**P model (user note: "phosphorus availability index should be changed to 0.75 ish").**
`build_ltm.apply_p_model()` sets `codes.bsn` soil_p = 0 (classic P model, `nut_pminrl.f90`, the
only routine that reads p_avail) and `parameters.bsn` p_avail = 0.75 (was 0.3, inert under
soil_p = 1). 0.75 is above the editor's suggested 0.01-0.7; the classic routine has no cap.
Effect (`runs/ltm_validation.json`): 52A Olsen-P trajectory r 0.853 -> 0.902; 52A solution P at
the P2 Table 4 dates 304 -> 655 kg/ha; control/52A 0.45 -> 0.23 and fert/52A 0.50 -> 0.36
(measured Olsen ratios 0.04 / 0.08); P leached 2013-2020 1.08 -> 1.80 kg/ha in every treatment;
runoff soluble P 52A 0.13 -> 0.28. Yields, N and P uptake and all N results unchanged (52A bag
mean 209.82, so no N refit); auto-irrigation trigger unchanged.

**rsdco (user note):** no change. The basin `rsd_decomp` (rsdco) only fills `plnt_decomp` = 0 and
every crop sets its own (0.05; alfalfa 0.01; crop parameters, rule 11b). "Fast N mineralization
dialled down" is done by rtof 0.05 and the 5 deg C threshold (2026-11-21).

**Fix:** `build_ltm.set_active_fraction` counted calibration.cal entries from its phu_mat lines
only, so on a file already holding the manure_c_frac line the count excluded it and SWAT+ would
silently ignore rtof. Both helpers now count every entry (`cal_entries`); the built file is
byte-identical (9 entries).

### Changes of 2026-12-17 (sequential experiments: pivot, recipes, corn N)

- **Pivot 10 mm/day.** "Most center pivot irrigation systems in southern Idaho are designed to apply
  6.5-7.5 gallons/minute/acre" (Hines & Neibling, University of Idaho Extension BUL 881,
  https://objects.lib.uidaho.edu/uiext/uiext31492.pdf) = 8.8-10.1 mm/day gross. `chain.PIVOT_MM`.
- **Recipes.** Mean over the trial years of each crop of `data/ltm/management_trt8.csv` (Leytem et al.
  2024 Table 2 and Table S1). `chain.recipe_n_p`.
- **Silage corn N.** Brown, Hart, Horneck & Moore 2010, PNW 615, Table 1 (non-manured soil), 25 ton/acre
  column, at the spring-2020 0-60 cm NO3-N + NH4-N of Leytem et al. 2024. `chain.CORN_N`.
- **Sugarbeet break.** "A minimum of a three-year rotation should be used" (University of Idaho
  Extension, Rhizoctonia root and crown rot, https://www.uidaho.edu/extension/food/ipm/ag-pests/rhizoctonia;
  read in a search excerpt, page not opened). `experiments/chain.BEET_GAP`.
