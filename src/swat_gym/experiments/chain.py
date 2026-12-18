"""The sequential experiments (user decisions 2026-12-16/17; blocks in ltm/chain.py).

  0 response   no optimiser: one input varied at a time on the trial rotation, and the trial's
               eight treatments. Shows what the engine does before anything searches it.
  1 rotation   every repeating crop cycle of length 1-4 (exhaustive; BEET_GAP), pivot auto-irrigation at 0.80,
               under each scenario 52A / 18A / 52B / fert
  2 water      monthly pivot depths on step 1's rotation (CMA-ES), same scenarios; compared with
               the auto triggers 0.80 / 0.90 / 0.95
  3 nitrogen   fall manure 0-52 Mg/ha each year + one urea total per season (CMA-ES) on step 1's 52A
               rotation, auto-irrigated; compared with the eight treatments and uniform manure rates
  4 final      step 3 again under step 2's 52A irrigation
  5 economics  nothing optimised: costs and profit are in every episode

Each strategy (yield / balanced / sustainability) has its own chain. A step hands on its best
open-loop plan on TRAIN; everything quoted is on TEST. The closed-loop ES policies
(``--steps es``; 52A cases of steps 2-4) feed nothing and so run last.

Two checks that a winner is not an engine artefact: ``practical`` re-scores it with amounts rounded
to what a farm can apply (whole 10 mm passes, 5 Mg/ha manure, 10 kg/ha urea), and the simple rules
above show what an untuned plan already gets.

Score: normalised by measured 52A for every scenario. Yield floor (w = 0): the scenario's default
(trial rotation, auto 0.80) in the same window.

    uv run python -m swat_gym.experiments.chain                # steps 0-4
    uv run python -m swat_gym.experiments.chain --steps es     # the policies
    SMOKE=1 uv run python -m swat_gym.experiments.chain
"""
from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from multiprocessing import util as mp_util

import numpy as np

from ..fastrunner import PROJECT_ROOT, model_hash
from ..ltm import chain as ch, econ
from ..ltm.es import ES, es_seed
from ..ltm.practice import MANURE_TARGET_MG, TRIAL_ROTATION, TXTINOUT
from ..ltm.render import season_of
from ..ltm.runner import LtmRunner
from ..ltm.score import STRATEGIES, Reference, episode, relative_yield
from ..ltm.windows import SEASONS, TEST, TEST_ESS, TRAIN, TRAIN_ESS
from .common import load_stage, minimise, save_stage
from .ltm import (CMA_VERSION, _with_score, compare, cycles, sign_label, substitutions)

CHAIN_VERSION = 1           #: bump when the meaning of a plan, term or score changes
OUT = PROJECT_ROOT / "runs"
#: Worker processes: two cores are left for the rest of the machine. One pool serves every step
#: and all searches (idle extra pools pushed a 16 GB Mac into swap, 2026-12-17).
#: WORKERS overrides it (4 were as fast as 8 while other apps had the Mac swapping).
CORES = int(os.environ.get("WORKERS", max(1, (os.cpu_count() or 1) - 2)))
BATCH = 16
PATIENCE = 3000             #: evaluations without progress before a search stops early
SEARCHES = 3                #: CMA-ES searches at once, sharing the pool
#: Sugarbeet at most once in any 3 years in the searched rotations: "A minimum of a three-year
#: rotation should be used" (Univ. of Idaho Extension, Rhizoctonia root and crown rot). SWAT+ has
#: no disease, so without it the yield strategy picks beet every other year (found 2026-12-17;
#: that winner stays reported as ``unrestricted``). Not in render.validate: the trial's own
#: rotation grows beet in 2018 and 2020.
BEET_GAP = 3
_POOL_RUNNERS: dict = {}


def beet_ok(crops) -> bool:
    at = [i for i, c in enumerate(crops) if c == "sgbt"]
    return all(b - a >= BEET_GAP for a, b in zip(at, at[1:]))


def _runner(k: int, batched="mixed") -> LtmRunner:
    """This pool worker's runner for k plans (closed when the worker exits)."""
    if (k, batched) not in _POOL_RUNNERS:
        r = _POOL_RUNNERS[k, batched] = LtmRunner(k, batched=batched, threads=1)
        mp_util.Finalize(None, r.close, exitpriority=10)
    return _POOL_RUNNERS[k, batched]


def _episodes(task, batched="mixed") -> list[dict]:
    plans, start, prices = task
    return [episode(p, o, prices, start)
            for p, o in zip(plans, _runner(len(plans), batched).run(plans, start))]


def simulate(pool, plans: list, windows, prices) -> list[list[dict]]:
    """eps[plan][window], open loop, spread over the pool."""
    chunks = [plans[i:i + BATCH] for i in range(0, len(plans), BATCH)]
    res = pool.map(_episodes, [(c, s, prices) for c in chunks for s in windows], chunksize=1)
    out, n = [], len(windows)
    for j, c in enumerate(chunks):
        rows = res[j * n:(j + 1) * n]
        out += [[r[i] for r in rows] for i in range(len(c))]
    return out


class Objective:
    """minimise()'s batched objective: - strategy score of each candidate on one window.

    Candidates share one rotation, so alfalfa ones are batched too: P differs by < 0.001 kg/ha from
    single runs (tests/test_chain.py). Every quoted number comes from ``simulate``, unbatched."""

    def __init__(self, case, prices, ref_key, w):
        self.case, self.prices, self.ref_key, self.w = case, prices, ref_key, w

    def __call__(self, xs, window):
        ref = Reference.from_key(self.ref_key)
        return [-ref.score(e, self.w)
                for e in _episodes(([self.case.plan(x) for x in xs], window, self.prices), batched=True)]


# -- plans without an optimiser --------------------------------------------------------------------

def response_plans() -> dict:
    """Step 0. One input at a time; everything else is the 52A recipe on the trial rotation."""
    sp = ch.scenario_plan
    caps = [ch.urea_cap(c) for c in TRIAL_ROTATION]
    out = {"measured": ch.measured_plan()}
    out |= {f"treatment {t}": sp(t) for t in ch.TREATMENTS}
    out |= {f"trigger {t:.2f}": sp("52A", trigger=t)
            for t in (0.5, 0.6, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95)}
    out |= {f"manure {m:.2f}": sp("52A", manure_x=(m,) * SEASONS, urea=(0.0,) * SEASONS)
            for m in (0, .1, .2, .35, .5, .69, .85, 1)}
    out |= {f"urea {u:.2f}": sp("control", urea=[u * c for c in caps])
            for u in (0, .1, .2, .35, .5, .65, .8, 1)}
    return out


def practical(plan):
    """The plan with farm-sized amounts: whole 10 mm passes, 5 Mg/ha manure, 10 kg/ha urea."""
    def near(v, step, top=np.inf):
        return float(min(round(v / step) * step, top))
    irr = plan.irr_mm if plan.irr_auto else tuple(
        tuple(near(mm, ch.PIVOT_MM) for mm in s) for s in plan.irr_mm)
    return replace(plan, irr_mm=irr,
                   manure_x=tuple(near(m * MANURE_TARGET_MG, 5.0, MANURE_TARGET_MG)
                                  / MANURE_TARGET_MG for m in plan.manure_x),
                   urea=tuple(u if u is None else near(u, 10.0) for u in plan.urea))


def irr_start(pool, scenario: str, crops: tuple, prices) -> tuple[float, ...]:
    """Lever I's start: what auto 0.80 applies per season-month, mean over TRAIN, as cap shares."""
    plan = ch.scenario_plan(scenario, crops)
    rows = pool.map(_monthly_irr, [(plan, s) for s in TRAIN], chunksize=1)
    mean = {k: float(np.mean([r.get(k, 0.0) for r in rows])) for k in set().union(*rows)}
    x = []
    for d in ch.Case("I", scenario, crops).decisions():
        cap = ch.month_caps(season_of(plan, d.k).irr_windows)[d.mon]
        x.append(min(1.0, mean.get((d.k, d.mon), 0.0) / cap))
    return tuple(x)


def _monthly_irr(task) -> dict:
    plan, start = task
    wb = _runner(1).run([plan], start)[0]["hru_wb_mon.txt"]
    return {(int(r.yr) - start, int(r.mon)): float(r.irr) for r in wb.itertuples() if r.irr > 0}


# -- the chain ---------------------------------------------------------------------------------------

class Chain:
    def __init__(self, args, smoke: bool):
        self.args, self.smoke = args, smoke
        self.dir = OUT / ("ltm_chain_smoke" if smoke else "ltm_chain")
        self.dir.mkdir(parents=True, exist_ok=True)
        self.prices = econ.prices()
        self.base = {"chain": CHAIN_VERSION, "model": model_hash(TXTINOUT),
                     "prices": self.prices.key(), "train": TRAIN, "test": TEST,
                     "pivot_mm": ch.PIVOT_MM, "trigger": ch.TRIGGER,
                     "recipes": {s: {c: ch.recipe_n_p(s, c) for c in ch.CROPS}
                                 for s in ch.TREATMENTS}}
        self.base = json.loads(json.dumps(self.base))      # tuples -> lists, as stored
        self.pool = mp.get_context("spawn").Pool(CORES)
        self.report: dict = {"steps": {}}

    def stage(self, name: str, cfg: dict, make):
        cfg = json.loads(json.dumps({**self.base, "stage": name, **cfg}))
        path = self.dir / f"{name}.json"
        done = load_stage(path, cfg)
        if done is None:
            t0 = time.time()
            done = json.loads(json.dumps(make(), default=float))
            save_stage(path, cfg, done)
            print(f"  {name}: {(time.time() - t0) / 60:.1f} min", flush=True)
        return done

    def sim(self, plans: dict, windows) -> dict:
        eps = simulate(self.pool, list(plans.values()), windows, self.prices)
        return dict(zip(plans, eps))

    # references ---------------------------------------------------------------------------------
    def references(self) -> None:
        def crop_ref():
            subs = substitutions()
            eps = simulate(self.pool, [ch.scenario_plan("52A", cr) for _, _, cr in subs], TRAIN,
                           self.prices)
            per: dict = {}
            for (c, ks, _), row in zip(subs, eps):
                per.setdefault(c, []).extend(e["season_yield_t"][k - 1] for e in row for k in ks)
            return {c: float(np.mean(v)) for c, v in per.items()}
        self.crop_ref = self.stage("crop_ref", {}, crop_ref)
        plans = response_plans()
        self.resp = self.stage("response", {"plans": list(plans)},
                               lambda: self.sim(plans, TRAIN + TEST))
        n = len(TRAIN)
        meas = self.resp["measured"][:n]
        self.refs = {}
        for s in ch.SCENARIOS:
            floor = {str(e["start"]): relative_yield(e, self.crop_ref)
                     for e in self.resp[f"treatment {s}"]}
            self.refs[s] = Reference.from_episodes(meas, self.crop_ref, floor=floor)

    def scored(self, eps, scenario, w):
        return _with_score(eps, self.refs[scenario], w)

    def arms(self, plans: dict, scenario: str, w: float, against: tuple[str, ...]) -> dict:
        """Test means of each plan, and the paired difference of 'best' to each baseline."""
        eps = {k: self.scored(v, scenario, w) for k, v in self.sim(plans, TEST).items()}
        keys = [k for k, v in eps["best"][0].items() if isinstance(v, float)]
        return {"test": {a: {k: float(np.mean([e[k] for e in v])) for k in keys}
                         for a, v in eps.items()},
                "season_yield_t": {a: np.mean([e["season_yield_t"] for e in v], 0).tolist()
                                   for a, v in eps.items()},
                "best_vs": {a: compare(eps["best"], eps[a]) for a in against}}

    # step 1 -------------------------------------------------------------------------------------
    def rotation(self) -> None:
        cands = cycles(2 if self.smoke else 4)
        self.crops, out = {}, {}
        for sc in ch.SCENARIOS:
            rows = self.stage(f"cycles_{sc}", {"cands": [list(c) for c in cands]},
                              lambda sc=sc: simulate(self.pool, [ch.scenario_plan(sc, c) for c in cands],
                                                     TRAIN, self.prices))
            for s, w in STRATEGIES.items():
                sc_of = [float(np.mean([self.refs[sc].score(e, w) for e in r])) for r in rows]
                by_score = np.argsort(sc_of)[::-1]
                order = [i for i in by_score if beet_ok(cands[int(i)])]
                free = cands[int(by_score[0])]
                crops = self.crops[sc, s] = cands[int(order[0])]
                plans = {"best": ch.scenario_plan(sc, crops), "default": ch.scenario_plan(sc),
                         "second": ch.scenario_plan(sc, cands[int(order[1])]),
                         "unrestricted": ch.scenario_plan(sc, free)}
                out[f"{sc} {s}"] = {
                    "crops": crops, "n_candidates": len(order), "unrestricted": free,
                    "top10": [[cands[int(i)], sc_of[int(i)]] for i in order[:10]],
                    **self.stage(f"rot_{sc}_{s}", {"crops": crops, "unrestricted": free,
                                                        "ref": self.refs[sc].key()},
                                 lambda: self.arms(plans, sc, w, ("default", "unrestricted")))}
        self.report["steps"]["1 rotation"] = out

    # steps 2-4 ------------------------------------------------------------------------------------
    def search(self, name: str, jobs: dict) -> dict:
        """{key: (case, strategy)} -> {key: best x}, SEARCHES at a time."""
        def one(item):
            key, (case, s) = item
            ref = self.refs[case.scenario].key()
            def make():
                x, n, hist = minimise(
                    Objective(case, self.prices, ref, STRATEGIES[s]), case.x0(),
                    evals=max(10, self.args.budget // len(TRAIN)), windows=TRAIN, batched=True,
                    pool=self.pool, patience=PATIENCE,
                    label=f"{name} {key}")
                return {"x": [float(v) for v in x], "evals": n, "history": hist}
            return key, self.stage(f"{name}_{key}".replace(" ", "_"),
                                   {"case": asdict(case), "strategy": s, "ref": ref,
                                    "budget": self.args.budget, "cma": CMA_VERSION,
                                    "patience": PATIENCE}, make)
        with ThreadPoolExecutor(SEARCHES) as ex:
            return dict(ex.map(one, jobs.items()))

    def water(self) -> None:
        jobs = {}
        for (sc, s), crops in self.crops.items():
            x0 = self.stage(f"irr_start_{sc}_{s}", {"crops": crops},
                            lambda: irr_start(self.pool, sc, crops, self.prices))
            jobs[f"{sc} {s}"] = (ch.Case("I", sc, crops, start_x=tuple(x0)), s)
        found, out = self.search("water", jobs), {}
        for key, (case, s) in jobs.items():
            best = case.plan(found[key]["x"])
            plans = {"best": best, "practical": practical(best), "start": case.plan(case.x0()),
                     **{f"trigger {t:.2f}": ch.scenario_plan(case.scenario, case.crops, trigger=t)
                        for t in ch.TRIGGERS}}
            out[key] = {"crops": case.crops, "irr_mm": best.irr_mm, "evals": found[key]["evals"],
                        **self.stage(f"water_arms_{key}".replace(" ", "_"),
                                     {"x": found[key]["x"], "case": asdict(case)},
                                     lambda: self.arms(plans, case.scenario, STRATEGIES[s],
                                                       ("trigger 0.80", "trigger 0.95", "start")))}
            if case.scenario == "52A":
                self.irr[s] = best.irr_mm
        self.cases |= {("2 water", s): c for c, s in jobs.values() if c.scenario == "52A"}
        self.report["steps"]["2 water"] = out

    def nitrogen(self, name: str, use_irr: bool) -> None:
        jobs = {}
        for s in STRATEGIES:
            crops = self.crops["52A", s]
            jobs[s] = (ch.Case("N", "52A", crops, irr_mm=self.irr[s] if use_irr else None,
                               start_x=ch.n_start(crops, "52A")), s)
        tag = name.split()[1]
        found, out = self.search(tag, jobs), {}
        for s, (case, _) in jobs.items():
            best = case.plan(found[s]["x"])
            base = {"irr_mm": case.irr_mm}
            plans = {"best": best, "practical": practical(best),
                     **{f"treatment {t}": ch.scenario_plan(t, case.crops, **base)
                        for t in ch.TREATMENTS},
                     **{f"uniform manure {m:.2f}": ch.scenario_plan(
                         "52A", case.crops, manure_x=(m,) * SEASONS, urea=(0.0,) * SEASONS, **base)
                        for m in (.1, .2, .35, .5, .69)}}
            out[s] = {"crops": case.crops, "evals": found[s]["evals"],
                      "manure_mg": [m * MANURE_TARGET_MG for m in best.manure_x],
                      "urea_kg": best.urea,
                      **self.stage(f"{tag}_arms_{s}", {"x": found[s]["x"], "case": asdict(case)},
                                   lambda: self.arms(plans, "52A", STRATEGIES[s],
                                                     ("treatment 52A", "treatment 18A",
                                                      "treatment fert")))}
            self.cases[name, s] = case
        self.report["steps"][name] = out

    # the policies -----------------------------------------------------------------------------------
    def policies(self) -> None:
        seeds = [100 * i for i in range(self.args.seeds)]
        jobs = [(step, s, case, sd) for (step, s), case in self.cases.items() for sd in seeds]
        ref = self.refs["52A"].key()
        res, todo = {}, []
        for step, s, case, sd in jobs:
            cfg = json.loads(json.dumps({**self.base, "stage": "es", "case": asdict(case),
                                         "strategy": s, "seed": sd, "es": ES,
                                         "budget": self.args.budget, "ref": ref}))
            path = self.dir / f"es_{step.split()[1]}_{s}_s{sd}.json"
            done = load_stage(path, cfg)
            if done is None:
                todo.append(((step, s, sd), path, cfg,
                             (case, STRATEGIES[s], self.prices, ref, self.args.budget, sd)))
            else:
                res[step, s, sd] = done
        if todo:
            self.pool.close()
            self.pool.join()
            with mp.get_context("spawn").Pool(CORES, maxtasksperchild=1) as pool:
                for (key, path, cfg, _), r in zip(todo, pool.imap(es_seed, [t[3] for t in todo],
                                                                  chunksize=1)):
                    save_stage(path, cfg, r)
                    res[key] = json.loads(json.dumps(r, default=float))
                    print(f"  ES {key}: train score {r['picked_train_score']:.3f}, "
                          f"{r['generations']} gens, {r['train_seconds'] / 60:.0f} min", flush=True)
            self.pool = mp.get_context("spawn").Pool(CORES)
        out: dict = {}
        for (step, s), case in self.cases.items():
            w, d = STRATEGIES[s], {}
            fixed = case.plan(self.found_x[step, s])
            frozen = [case.plan(np.mean([e["x"] for e in res[step, s, sd]["train"]], 0))
                      for sd in seeds]
            fx, *fz = simulate(self.pool, [fixed, *frozen], TEST, self.prices)
            fx = self.scored(fx, "52A", w)
            for sd, z in zip(seeds, fz):
                pol = self.scored(res[step, s, sd]["test"], "52A", w)
                d[sd] = {"test_score": float(np.mean([e["score"] for e in pol])),
                         "vs_fixed": compare(pol, fx),
                         "vs_frozen": compare(pol, self.scored(z, "52A", w))}
            out[f"{step} / {s}"] = {
                "seeds": d, **{k: sign_label([v[k]["score"]["mean"] for v in d.values()])
                               for k in ("vs_fixed", "vs_frozen")}}
        self.report["policies"] = out

    def run(self) -> dict:
        t0 = time.time()
        self.irr: dict = {}
        self.cases: dict = {}
        self.references()
        self.rotation()
        if self.args.steps != "1":
            self.water()
            self.nitrogen("3 nitrogen", use_irr=False)
            self.nitrogen("4 final", use_irr=True)
        self.found_x = {}
        for step, s in self.cases:
            f = {"2 water": f"water_52A_{s}", "3 nitrogen": f"nitrogen_{s}",
                 "4 final": f"final_{s}"}[step]
            self.found_x[step, s] = json.loads((self.dir / f"{f}.json").read_text())["result"]["x"]
        if self.args.steps == "es":
            self.policies()
        n = len(TRAIN)
        self.report |= {
            "config": {**self.base, "budget": self.args.budget, "train_ess": TRAIN_ESS,
                       "test_ess": TEST_ESS, "reference": self.refs["52A"].key()},
            "0 response": {k: {"train": {m: float(np.mean([e[m] for e in v[:n]])) for m in v[0]
                                         if isinstance(v[0][m], float)},
                               "train_season_yield_t": np.mean([e["season_yield_t"]
                                                                for e in v[:n]], 0).tolist(),
                               "ry": float(np.mean([relative_yield(e, self.crop_ref)
                                                    for e in v[:n]]))}
                           for k, v in self.resp.items()}}
        path = OUT / f"{self.dir.name}.json"
        path.write_text(json.dumps(self.report, indent=1, default=float) + "\n")
        self.pool.close()
        self.pool.join()
        print(f"wrote {path.relative_to(PROJECT_ROOT)} ({(time.time() - t0) / 60:.1f} min)", flush=True)
        return self.report


def main(argv=None) -> dict:
    smoke = os.environ.get("SMOKE") == "1"
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--steps", choices=["1", "fixed", "es"], default="fixed",
                    help="1: steps 0-1 only; fixed: steps 0-4; es: also the policies")
    ap.add_argument("--budget", type=int, default=750 if smoke else 215_000)
    ap.add_argument("--seeds", type=int, default=1 if smoke else 4)
    return Chain(ap.parse_args(argv), smoke).run()


if __name__ == "__main__":
    main()
