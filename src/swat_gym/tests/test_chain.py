"""Sequential experiments (ltm/chain.py): recipes, pivot limit, parity, conservation of water."""
from __future__ import annotations

import numpy as np
import pytest

from swat_gym.ltm import chain as c, econ
from swat_gym.ltm.env import run_policy
from swat_gym.ltm.es import forward, init_genome, n_params
from swat_gym.ltm.practice import TRIAL_ROTATION
from swat_gym.ltm.runner import LtmRunner
from swat_gym.ltm.score import TERMS, Reference, episode
from swat_gym.ltm.windows import SEASONS, TRAIN

START = TRAIN[0]
ALFA = ("alfa",) * 3 + TRIAL_ROTATION[3:]
KEYS = ("profit", "no3", "water", "p", "n2o", "mineral_n_kg", "manure_n_kg")


def case(lever, crops=TRIAL_ROTATION):
    n = len(c.Case(lever, crops=crops).decisions())
    x = c.n_start(crops, "18A") if lever == "N" else (0.4,) * n if lever == "I" else ()
    return c.Case(lever, "18A", crops, start_x=x)


@pytest.mark.parametrize("lever", ["R", "N", "I"])
def test_closed_loop_equals_open_loop(lever):
    cs = case(lever)
    rng = np.random.default_rng(1)
    g = init_genome(cs, rng)[None] + 0.3 * rng.standard_normal((1, n_params(cs)))
    with LtmRunner(1, batched="mixed" if lever == "R" else True) as r:
        plans, outs, _ = run_policy(lambda o: forward(cs, g, o), cs, r, 1, START)
        a = episode(plans[0], outs[0], econ.prices(), START)
        b = episode(plans[0], r.run([plans[0]], START)[0], econ.prices(), START)
    for k in KEYS:
        assert a[k] == pytest.approx(b[k], rel=0, abs=1e-9), k
    assert a["season_yield_t"] == b["season_yield_t"]


@pytest.mark.parametrize("crops", [TRIAL_ROTATION, ALFA])
def test_recipe_start_reproduces_scenario_n(crops):
    """The N lever's start applies the recipe's manure and total synthetic N (2 kg/ha lever
    resolution below n_amount's dead zone is the only slack)."""
    cs = case("N", crops)
    p = cs.plan(cs.x0())
    for k in range(SEASONS):
        want = c.recipe_n_p("18A", crops[k])[0]
        assert p.urea[k] == pytest.approx(want, abs=1e-6), (k, crops[k])


def test_pivot_never_exceeds_daily_limit():
    cs = case("I")
    full = cs.plan(np.ones(len(cs.decisions())))
    autos = [c.scenario_plan("52A", trigger=t) for t in c.TRIGGERS]
    with LtmRunner(4) as r:
        outs = r.run([full, *autos], START)
    for o in outs:
        ir = o["mgt"][(o["mgt"].operation == "IRRIGATE") & (o["mgt"].yr > START)]
        assert len(ir) and ir.groupby(["yr", "mon", "day"]).op_var.sum().max() <= c.PIVOT_MM + 1e-3


def test_schedule_depth_is_applied_and_reaches_the_soil():
    cs = case("I")
    p = cs.plan(cs.x0())
    with LtmRunner(1) as r:
        o = r.run([p], START)[0]
    want = sum(sum(s) for s in p.irr_mm)
    assert episode(p, o, econ.prices(), START)["water"] * SEASONS == pytest.approx(want, rel=1e-3)


def test_same_crop_same_recipe_every_year():
    """No lucky calendar years: a crop's inputs depend on the crop, not on its season."""
    from swat_gym.ltm.render import season_of
    p = c.scenario_plan("52B", ("barl", "wwht") * 4)
    assert len({season_of(p, k).fert for k in (1, 3, 5, 7)}) == 1


def test_thread_limited_singles_match():
    ps = [c.scenario_plan("52A", ALFA), c.scenario_plan("fert", ALFA), c.scenario_plan("18A")]
    with LtmRunner(3, batched="mixed", threads=1) as a, LtmRunner(3, batched=False) as b:
        oa, ob = a.run(ps, START), b.run(ps, START)
    for p, x, y in zip(ps, oa, ob):
        ex, ey = (episode(p, o, econ.prices(), START) for o in (x, y))
        for k in KEYS:
            assert ex[k] == pytest.approx(ey[k], rel=0, abs=1e-6), k


def test_per_window_floor_round_trips():
    ref = Reference(1.0, {k: 1.0 for k in TERMS}, {"barl": 10.0}, floor={"1979": 0.8})
    assert Reference.from_key(ref.key()) == ref
    ep = {"start": 1979, "crops": ["barl"], "season_yield_t": [7.0], **{k: 1.0 for k in TERMS}}
    assert ref.score(ep, 0.0) == pytest.approx(-1.0 - 10 * 0.1)


def test_beet_gap_filters_candidates_only():
    from swat_gym.experiments.chain import beet_ok
    assert not beet_ok(("barl", "sgbt") * 4)
    assert beet_ok(("barl", "corn", "barl", "sgbt") * 2)
    assert not beet_ok(TRIAL_ROTATION)          # why the rule is not in render.validate


def test_practical_rounding_respects_the_levers():
    from swat_gym.experiments.chain import practical
    rng = np.random.default_rng(0)
    for lever in ("I", "N"):
        cs = case(lever)
        p = practical(cs.plan(rng.random(len(cs.decisions()))))
        if lever == "I":
            assert all(mm % c.PIVOT_MM == 0 for s in p.irr_mm for mm in s)
        else:
            assert max(p.manure_x) <= 1.0 and all(u % 10 == 0 for u in p.urea)


@pytest.mark.parametrize("lever", ["I", "N"])
def test_one_shared_alfalfa_rotation_batches(lever):
    """What lets the searches batch alfalfa: with the same crops in every HRU the per-plant N/P
    demand leak (runner docstring) leaves at most 0.001 kg/ha."""
    cs = case(lever, ("barl", "alfa", "alfa", "alfa") * 2)
    rng = np.random.default_rng(0)
    ps = [cs.plan(rng.random(len(cs.decisions()))) for _ in range(8)]
    with LtmRunner(8) as a, LtmRunner(8, batched=False, threads=2) as b:
        oa, ob = a.run(ps, START), b.run(ps, START)
    for p, x, y in zip(ps, oa, ob):
        ex, ey = (episode(p, o, econ.prices(), START) for o in (x, y))
        for k in ("no3", "water", "p", "n2o"):
            assert ex[k] == pytest.approx(ey[k], rel=0, abs=1e-3), k
        assert ex["season_yield_t"] == pytest.approx(ey["season_yield_t"], rel=0, abs=1e-4)


def test_minimise_stops_on_a_plateau():
    from swat_gym.experiments.common import minimise
    _, n, _ = minimise(lambda x: float(((x - 0.3) ** 2).sum()), np.full(4, 0.9), evals=20_000,
                       patience=400)
    assert 400 < n < 5000
