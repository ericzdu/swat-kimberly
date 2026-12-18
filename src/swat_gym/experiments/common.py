"""Experiment machinery shared by the drivers: parallel CMA-ES and reusable stage files.

A stage (one ES seed, one CMA-ES search, a reference run, ...) is saved as
``{"config": ..., "result": ...}`` and reused only while its config matches exactly, so a
changed model, price, setting or code version recomputes it instead of mixing results.
"""
from __future__ import annotations

import json
import multiprocessing as mp
import os
import time
import traceback
from pathlib import Path

import numpy as np


# -- CMA-ES ---------------------------------------------------------------------------

#: Abort a search once this share of evaluations has raised (and at least MIN_FAILURES).
MAX_FAILURE_FRAC = 0.01
MIN_FAILURES = 3
#: Objective assigned to a failed evaluation so CMA-ES ranks it last.
FAILED = 1e30
#: ``patience``: the smallest gain that counts as progress (score units, where practice is ~1).
PLATEAU = 1e-4


def _guarded(task):
    """Pool task: (fn, x, window) -> (value, traceback or None)."""
    fn, x, w = task
    try:
        return float(fn(x) if w is None else fn(x, w)), None
    except Exception:
        return FAILED, traceback.format_exc()


def _guarded_batch(task):
    """Pool task: (fn, xs, window) -> ([values], traceback or None); one call per window."""
    fn, xs, w = task
    try:
        return [float(v) for v in fn(xs, w)], None
    except Exception:
        return [FAILED] * len(xs), traceback.format_exc()


def default_workers() -> int:
    return os.cpu_count() or 1


def minimise(fn, x0, *, evals: int, windows=None, batched: bool = False, seed: int = 0,
             workers: int = 1, sigma0: float = 0.25, label: str = "CMA-ES", pool=None,
             patience: int | None = None):
    """Minimise a picklable objective over [0, 1]^n, evaluating each generation in parallel.

    ``fn(x)``, or with ``windows`` ``fn(x, window)`` averaged over windows; each
    (candidate, window) pair is its own pool task so all workers stay busy. ``batched``:
    ``fn(xs, window) -> [values]`` scores the whole generation on one window per task (crop
    models run it as one multi-HRU engine run). Evaluations that raise are counted and
    ranked last; past MAX_FAILURE_FRAC the search aborts with the first traceback.
    ``x0`` is scored first and kept unless a candidate is strictly better, so a flat objective
    returns x0, not a random first candidate (its evaluation is not told to CMA-ES, so the
    search path is unchanged; it adds one candidate to the evaluation count).
    ``pool``: use this running pool (shared between searches, left open) instead of ``workers``.
    ``patience``: also stop once the best value has gained < PLATEAU over that many evaluations.
    Returns (best_x, n_evals, history of {evals, best_f, failed}). Deterministic given seed.
    """
    if batched and windows is None:
        raise ValueError("batched evaluation needs windows")
    import warnings
    warnings.filterwarnings("ignore", message="Could not import matplotlib")
    import cma

    x0 = np.clip(np.asarray(x0, dtype=float), 0.0, 1.0)
    es = cma.CMAEvolutionStrategy(list(x0), sigma0, {"bounds": [0.0, 1.0], "maxfevals": evals,
                                                     "seed": seed + 1, "verbose": -9})
    ws = [None] if windows is None else list(windows)
    best_x, best_f, history, failed, first_tb = x0, float("inf"), [], 0, None
    own = pool is None and workers > 1
    if own:
        pool = mp.get_context("spawn").Pool(workers)
    t0 = time.time()

    def scores(xs):
        """Per-candidate objective over all windows; FAILED for a candidate that raised."""
        nonlocal failed, first_tb
        if batched:
            tasks = [(fn, [np.asarray(x) for x in xs], w) for w in ws]
            out = pool.map(_guarded_batch, tasks) if pool else list(map(_guarded_batch, tasks))
            # Re-shape to the per-(candidate, window) layout below.
            res = [(vals[i], tb) for i in range(len(xs)) for vals, tb in out]
        else:
            tasks = [(fn, np.asarray(x), w) for x in xs for w in ws]
            if pool:
                res = pool.map(_guarded, tasks, chunksize=max(1, len(tasks) // (4 * workers)))
            else:
                res = list(map(_guarded, tasks))
        fs = []
        for i in range(len(xs)):
            part = res[i * len(ws):(i + 1) * len(ws)]
            bad = [tb for _, tb in part if tb is not None]
            if bad:
                failed += 1
                first_tb = first_tb or bad[0]
                fs.append(FAILED)
            else:
                fs.append(float(np.mean([v for v, _ in part])))
        return fs

    try:
        best_f = scores([x0])[0]
        n_extra = 1
        history.append({"evals": n_extra, "best_f": best_f, "failed": failed})
        while not es.stop():
            xs = es.ask()
            fs = scores(xs)
            if failed >= max(MIN_FAILURES, MAX_FAILURE_FRAC * evals):
                raise RuntimeError(f"{label}: {failed} of {es.countevals + n_extra + len(xs)} "
                                   f"evaluations raised; first:\n{first_tb}")
            for x, f in zip(xs, fs):
                if f < best_f:
                    best_f, best_x = f, np.asarray(x).copy()
            es.tell(xs, fs)
            history.append({"evals": int(es.countevals) + n_extra, "best_f": best_f,
                            "failed": failed})
            print(f"  {label}: {es.countevals}/{evals} evals  best objective {best_f:.6g}  "
                  f"failed {failed}  {time.time() - t0:.0f}s", flush=True)
            if patience:
                then = [h["best_f"] for h in history
                        if h["evals"] <= history[-1]["evals"] - patience]
                if then and then[-1] - best_f < PLATEAU:
                    break
    finally:
        if own:
            # join, not just close: a pool collected while its workers exit terminates them
            # before their runners delete their temp copies (2026-10-31: ~670 dirs leaked)
            pool.close()
            pool.join()
    if failed:
        print(f"  {label}: {failed} failed evaluation(s); first:\n{first_tb}", flush=True)
    return best_x, int(es.countevals) + n_extra, history


# -- stage reuse ------------------------------------------------------------------------

def load_stage(path: Path, cfg: dict):
    """Stage result if ``path`` exists and was produced with the same config."""
    if path.is_file():
        d = json.loads(path.read_text())
        if d.get("config") == cfg:
            print(f"  reusing {path.name}", flush=True)
            return d["result"]
        print(f"  {path.name} has a different config; recomputing", flush=True)
    return None


def save_stage(path: Path, cfg: dict, result) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"config": cfg, "result": result}, indent=2))
