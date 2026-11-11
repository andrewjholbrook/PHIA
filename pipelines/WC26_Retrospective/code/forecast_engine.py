"""
forecast_engine.py -- the PHIA as-issued forecasting scheme on a monthly time axis (version 3, twenty-four models).

This is the count engine of WC26_Retrospective: one step = one month, the series are cumulative counts, and errors are
scored on the horizon *increment* (cases accrued between the issue month and the target month), because the level depends
on the arbitrary month at which cumulation starts and because the increment is the quantity the importation index uses.

Every forecast is made "as issued": a forecast issued at month t uses only observations up to and including t, and a
model's track record at t contains only forecasts whose target month is <= t (i.e. that have resolved).

Models (all operate on the cumulative series y_0 .. y_t; x = months relative to t; r = monthly increments)
  Family B, baselines (the benchmarks of Hyndman & Athanasopoulos: naive, seasonal naive, mean, and drift)
    M1  persistence            no new cases
    M15 seasonal naive         the increments of the same calendar months one year earlier (M1 before a year exists)
    M16 seasonal mean          the mean over earlier years of the increments of the same calendar months (M1 before a year exists)
    M17 mean rate (drift)      the mean monthly increment over the whole history, continued
  Family T, transparent extrapolators (the scheme of version 2, unchanged)
    M2  last-rate linear       last month's increment continues
    M3  linear short           OLS slope over the short window (config short_window)
    M4  linear long            OLS slope over the long window (config long_window)
    M5  exp trend short        Poisson regression of the monthly rate on time, short window
    M6  exp trend long         same, long window
    M7  damped exp long        M6 with growth damped by phi^k (phi = 0.85)
    M8  quadratic long         quadratic in time over the long window
    M9  theta blend            average of M4 and M6
    M10 ensemble median        median of M1-M9
  Family S, classical statistical models fitted by maximum likelihood at every issue on the log monthly rates
           u_j = log(1 + r_j) (statsmodels); the forecast rates are summed into the increment
    M18 ETS simple (rate)      simple exponential smoothing, ETS(A,N,N)
    M19 ETS Holt (rate)        Holt's linear trend, ETS(A,A,N)
    M20 ETS damped (rate)      damped Holt, ETS(A,Ad,N), phi estimated
    M21 ARIMA (rate)           order chosen by AICc over p,q in {0,1}, d in {0,1}, re-selected every `arima_reselect_every` issues
    M22 Theta (rate)           the Theta method (Assimakopoulos & Nikolopoulos 2000)
    These need `classical_min_points` monthly rates (M10 is issued before that).
  Family L, pooled learners trained on resolved forecasts from all series pooled together; features are relative rates,
           acceleration, log level, horizon, history length; target = log ratio of realised to short-linear increment
    M11 ridge, M12 random forest, M13 gradient boosting, M14 k-NN, M23 LightGBM, M24 extra-trees
Guards: no model may project more than 6 x the largest monthly increment ever observed x h, and no model may project a
decrease in the cumulative count.

Combinations formed at every (series, horizon, issue) from the trailing scores
    Champion (winner-take-all)   the model with the lowest trailing mean absolute log error over its last k_trail resolved forecasts
    Mixture: inverse-squared-error weights, softmax weights, mean of top 3
    Median of all 24, Mean of all 24
    Comb (ETS simple, Holt, damped)   the mean of M18-M20, the M4 competition's benchmark
    Oracle (best single, hindsight)  the model with the lowest error over the whole record -- not available in real time

Intervals and scores
    50 % and 80 % conformal intervals from the model's own resolved absolute log errors at that series and horizon
    (quantiles 0.5 and 0.8); pooled across the transparent models when fewer than three own errors exist; a default width
    before that. An adaptive version (ACI, Gibbs & Candes 2021) of the 80 % interval moves the nominal level after each
    miss / hit with step gamma. The weighted interval score (WIS, Bracher et al. 2021) is computed on the log increment
    from the median and the two intervals.

Public API
    classical_forecasts(series, cfg, log) -> DataFrame (series, issue, horizon, model, pred) of M18-M22, cached by the caller
    run(series, cfg, log, classical=None)  -> DataFrame of every forecast row with scores and intervals
    forecast_models(x, y, h, short, long, clip) -> dict of the ten transparent forecasts
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesRegressor, GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.neighbors import KNeighborsRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")

BASE = ["M1 persistence", "M2 last-rate linear", "M3 linear short", "M4 linear long",
        "M5 exp trend short", "M6 exp trend long", "M7 damped exp long", "M8 quadratic long",
        "M9 theta blend", "M10 ensemble median"]
BASELINE = ["M15 seasonal naive", "M16 seasonal mean", "M17 mean rate"]
CLASSICAL = ["M18 ETS simple (rate)", "M19 ETS Holt (rate)", "M20 ETS damped (rate)", "M21 ARIMA (rate)", "M22 Theta (rate)"]
ML = ["M11 ridge (pooled)", "M12 random forest (pooled)", "M13 gradient boosting (pooled)",
      "M14 k-NN (pooled)", "M23 LightGBM (pooled)", "M24 extra-trees (pooled)"]
MODELS = BASE + BASELINE + CLASSICAL + ML
DISPLAY_ORDER = [BASE[0]] + BASELINE + BASE[1:] + CLASSICAL + ML
FAMILY = {**{m: "baseline" for m in [BASE[0]] + BASELINE}, **{m: "extrapolator" for m in BASE[1:]},
          **{m: "classical" for m in CLASSICAL}, **{m: "learner" for m in ML}}
COMBOS = ["Champion (winner-take-all)", "Mixture: inverse-squared-error weights",
          "Mixture: softmax weights", "Mixture: mean of top 3", "Median of all 24", "Mean of all 24",
          "Comb (ETS simple, Holt, damped)"]
ORACLE = "Oracle (best single, hindsight)"
PHI = 0.85
SEASON = 12
ARIMA_ORDERS = [(p_, d_, q_) for d_ in (0, 1) for p_ in (0, 1) for q_ in (0, 1)]
WIS_ALPHAS = (0.5, 0.2)


# --------------------------------------------------------------------------- #
# transparent models
# --------------------------------------------------------------------------- #
def _ols_slope(x: np.ndarray, y: np.ndarray) -> float:
    X = np.column_stack([np.ones_like(x), x])
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    return float(beta[1])


def _poisson_trend(x: np.ndarray, y: np.ndarray, window: int, clip: float):
    """Weighted Poisson regression of the monthly rate on time (IRLS); None when it cannot be fitted."""
    dt, dv = np.diff(x), np.diff(y)
    mid = (x[1:] + x[:-1]) / 2
    sel = (dt > 0) & (dv >= 0) & (mid >= -window)
    if sel.sum() < 3 or dv[sel].sum() <= 0:
        return None
    rate, w, xx = dv[sel] / dt[sel], dt[sel], mid[sel]
    X = np.column_stack([np.ones_like(xx), xx])
    beta = np.array([np.log(max(rate.mean(), 1e-6)), 0.0])
    for _ in range(50):
        eta = X @ beta
        mu = np.exp(np.clip(eta, -30, 30))
        W = w * mu
        z = eta + (rate - mu) / np.maximum(mu, 1e-12)
        try:
            new = np.linalg.solve(X.T @ (W[:, None] * X), X.T @ (W * z))
        except np.linalg.LinAlgError:
            return None
        if not np.all(np.isfinite(new)):
            return None
        done = np.max(np.abs(new - beta)) < 1e-8
        beta = new
        if done:
            break
    else:
        return None
    a, b = float(beta[0]), float(np.clip(beta[1], -clip, clip))
    return a, b


def _cap(x: np.ndarray, y: np.ndarray, h: int) -> float:
    dt, dv = np.diff(x), np.diff(y)
    rmax = (dv[dt > 0] / dt[dt > 0]).max() if (dt > 0).any() else 0.0
    return float(y[-1] + max(6 * rmax * h, 1.0))


def forecast_models(x: np.ndarray, y: np.ndarray, h: int, short: int, long: int,
                    clip: float) -> dict:
    """Ten transparent forecasts of the cumulative count h months after the issue.

    x: months relative to the issue month (last element is 0); y: cumulative counts.
    """
    x, y = np.asarray(x, float), np.asarray(y, float)
    last = y[-1]
    out = {"M1 persistence": last}
    r_last = max((y[-1] - y[-2]) / (x[-1] - x[-2]), 0) if len(y) >= 2 and x[-1] > x[-2] else 0.0
    out["M2 last-rate linear"] = last + r_last * h
    for name, win in [("M3 linear short", short), ("M4 linear long", long)]:
        sel = x >= -win
        out[name] = last + max(_ols_slope(x[sel], y[sel]), 0) * h if sel.sum() >= 3 \
            else out["M2 last-rate linear"]
    k = np.arange(1, h + 1)
    for name, win, fb in [("M5 exp trend short", short, "M3 linear short"),
                          ("M6 exp trend long", long, "M4 linear long")]:
        f = _poisson_trend(x, y, win, clip)
        out[name] = out[fb] if f is None else last + np.exp(f[0] + f[1] * k).sum()
    f = _poisson_trend(x, y, long, clip)
    out["M7 damped exp long"] = out["M4 linear long"] if f is None else \
        last + np.exp(f[0] + f[1] * np.cumsum(PHI ** k)).sum()
    sel = x >= -long
    if sel.sum() >= 4:
        p = np.polyfit(x[sel], y[sel], 2)
        out["M8 quadratic long"] = last + max(np.polyval(p, h) - np.polyval(p, 0), 0)
    else:
        out["M8 quadratic long"] = out["M4 linear long"]
    out["M9 theta blend"] = 0.5 * (out["M4 linear long"] + out["M6 exp trend long"])
    cap = _cap(x, y, h)
    for m in BASE[:9]:
        if not np.isfinite(out[m]) or out[m] > cap:
            out[m] = cap
    out["M10 ensemble median"] = float(np.median([out[m] for m in BASE[:9]]))
    return {m: max(float(out[m]), last) for m in BASE}


# --------------------------------------------------------------------------- #
# baselines on the calendar: seasonal naive, seasonal mean, mean rate
# --------------------------------------------------------------------------- #
def baseline_models(xi_abs: np.ndarray, y: np.ndarray, h: int) -> dict:
    """xi_abs: absolute month indices of the history (last = issue month); y: cumulative counts."""
    last = float(y[-1]); t = int(xi_abs[-1])
    rate = {int(xi_abs[j]): float(y[j] - y[j - 1]) for j in range(1, len(y)) if xi_abs[j] - xi_abs[j - 1] == 1}
    out = {}
    inc_naive, inc_mean, ok_naive, ok_mean = 0.0, 0.0, True, True
    for k in range(1, h + 1):
        T = t + k
        if T - SEASON in rate:
            inc_naive += max(rate[T - SEASON], 0.0)
        else:
            ok_naive = False
        prev = [max(rate[T - SEASON * n], 0.0) for n in range(1, 10) if (T - SEASON * n) in rate]
        if prev:
            inc_mean += float(np.mean(prev))
        else:
            ok_mean = False
    out["M15 seasonal naive"] = last + inc_naive if ok_naive else last
    out["M16 seasonal mean"] = last + inc_mean if ok_mean else last
    span = float(xi_abs[-1] - xi_abs[0])
    out["M17 mean rate"] = last + h * max((y[-1] - y[0]) / span, 0.0) if span > 0 else last
    cap = _cap(xi_abs.astype(float) - t, y, h)
    return {m: float(min(max(v, last), cap)) for m, v in out.items()}


# --------------------------------------------------------------------------- #
# classical models on the log monthly rates
# --------------------------------------------------------------------------- #
def _classical_one_series(xi_abs: np.ndarray, yv: np.ndarray, cfg: dict) -> list:
    """Rows (issue, horizon, model, pred) of M18-M22 for every issue of one series."""
    import warnings as _w
    _w.filterwarnings("ignore")
    from statsmodels.tsa.arima.model import ARIMA
    from statsmodels.tsa.forecasting.theta import ThetaModel
    from statsmodels.tsa.holtwinters import ExponentialSmoothing
    H = list(cfg["horizons"]); hmax = max(H); nmin = cfg.get("classical_min_points", 8)
    every = cfg.get("arima_reselect_every", 6)
    rows = []; state = {}
    for i in range(cfg["min_points"], len(yv) + 1):
        t = int(xi_abs[i - 1]); y = yv[:i]; last = float(y[-1])
        r = np.maximum(np.diff(y), 0.0)   # consecutive months (no gaps in the record)
        u = np.log1p(r)
        if len(u) < nmin:
            continue
        cap = {h: _cap(xi_abs[:i].astype(float) - t, y, h) for h in H}
        fits = {}
        for key, kw in [("M18 ETS simple (rate)", dict(trend=None)), ("M19 ETS Holt (rate)", dict(trend="add")),
                        ("M20 ETS damped (rate)", dict(trend="add", damped_trend=True))]:
            try:
                fits[key] = np.asarray(ExponentialSmoothing(u, initialization_method="estimated", **kw).fit(optimized=True).forecast(hmax))
            except Exception:
                pass
        try:
            if state.get("order") is None or i - state.get("chosen_at", -10 ** 9) >= every:
                best, best_aicc, best_fit = None, np.inf, None
                for order in ARIMA_ORDERS:
                    try:
                        res = ARIMA(u, order=order, trend="c" if order[1] == 0 else "n",
                                    enforce_stationarity=False, enforce_invertibility=False).fit()
                        if np.isfinite(res.aicc) and res.aicc < best_aicc:
                            best, best_aicc, best_fit = order, res.aicc, res
                    except Exception:
                        continue
                if best is not None:
                    state["order"], state["chosen_at"] = best, i
                    fits["M21 ARIMA (rate)"] = np.asarray(best_fit.forecast(hmax))
            else:
                order = state["order"]
                res = ARIMA(u, order=order, trend="c" if order[1] == 0 else "n",
                            enforce_stationarity=False, enforce_invertibility=False).fit()
                fits["M21 ARIMA (rate)"] = np.asarray(res.forecast(hmax))
        except Exception:
            pass
        try:
            seasonal = len(u) >= 2 * SEASON + 2
            fits["M22 Theta (rate)"] = np.asarray(ThetaModel(u, period=SEASON if seasonal else 1, deseasonalize=seasonal, use_test=True).fit().forecast(hmax))
        except Exception:
            pass
        for key, fc in fits.items():
            if not np.all(np.isfinite(fc)):
                continue
            rates = np.maximum(np.expm1(np.clip(fc, -30, 30)), 0.0)
            for h in H:
                pred = last + float(rates[:h].sum())
                rows.append((t, h, key, float(min(max(pred, last), cap[h]))))
    return rows


def classical_forecasts(series: dict, cfg: dict, log=print) -> pd.DataFrame:
    """M18-M22 for every series and issue; parallel over series when cfg['classical_jobs'] > 1."""
    items = [(name, d.month_idx.to_numpy(), d.value.to_numpy(float)) for name, d in series.items()]
    jobs = int(cfg.get("classical_jobs", 1))
    if jobs > 1:
        from joblib import Parallel, delayed
        parts = Parallel(n_jobs=jobs)(delayed(_classical_one_series)(xi, yv, cfg) for _, xi, yv in items)
    else:
        parts = [_classical_one_series(xi, yv, cfg) for _, xi, yv in items]
    rows = []
    for (name, _, _), part in zip(items, parts):
        rows += [dict(series=name, issue=t, horizon=h, model=m, pred=p) for t, h, m, p in part]
    df = pd.DataFrame(rows, columns=["series", "issue", "horizon", "model", "pred"])
    log(f"classical fits: {len(df):,} rows for {len(series)} series")
    return df


# --------------------------------------------------------------------------- #
# ML learners
# --------------------------------------------------------------------------- #
def features(x: np.ndarray, y: np.ndarray, h: int, short: int, long: int) -> tuple[dict, float]:
    x, y = np.asarray(x, float), np.asarray(y, float)
    last = y[-1]

    def rate(win):
        sel = x >= -win
        if sel.sum() >= 2 and (x[sel][-1] - x[sel][0]) > 0:
            return (y[sel][-1] - y[sel][0]) / (x[sel][-1] - x[sel][0])
        return (y[-1] - y[-2]) / max(x[-1] - x[-2], 1) if len(y) >= 2 else 0.0

    r1 = (y[-1] - y[-2]) / max(x[-1] - x[-2], 1) if len(y) >= 2 else 0.0
    rs, rl = rate(short), rate(long)
    f = dict(rel_r1=r1 / (last + 1), rel_rs=rs / (last + 1), rel_rl=rl / (last + 1),
             accel=np.log((rs + 0.5) / (rl + 0.5)), log_last=np.log(last + 1), h=float(h),
             npts=float(len(y)), span=float(x[-1] - x[0]))
    return f, rs


def ml_target(truth, last, rs, h):
    return np.log((max(truth - last, 0) + 1.0) / (max(rs, 0) * h + 1.0))


def ml_invert(yhat, last, rs, h):
    return last + (max(rs, 0) * h + 1.0) * np.exp(yhat) - 1.0


def make_learner(name: str):
    if name.startswith("M11"):
        return make_pipeline(StandardScaler(), Ridge(alpha=3.0))
    if name.startswith("M12"):
        return RandomForestRegressor(n_estimators=200, min_samples_leaf=3, random_state=0, n_jobs=-1)
    if name.startswith("M13"):
        return GradientBoostingRegressor(n_estimators=150, max_depth=2, learning_rate=0.05,
                                         subsample=0.8, random_state=0)
    if name.startswith("M14"):
        return make_pipeline(StandardScaler(), KNeighborsRegressor(n_neighbors=7, weights="distance"))
    if name.startswith("M23"):
        from lightgbm import LGBMRegressor
        return LGBMRegressor(n_estimators=300, learning_rate=0.05, num_leaves=15, min_child_samples=10, subsample=0.8,
                             subsample_freq=1, colsample_bytree=0.9, random_state=0, n_jobs=1, verbose=-1)
    if name.startswith("M24"):
        return ExtraTreesRegressor(n_estimators=300, min_samples_leaf=3, random_state=0, n_jobs=-1)
    raise ValueError(name)


# --------------------------------------------------------------------------- #
# scoring helpers
# --------------------------------------------------------------------------- #
def ale_inc(pred, truth, last):
    """Absolute log error of the horizon increment, with a +1 offset."""
    return np.abs(np.log((np.maximum(pred - last, 0) + 1.0) / (np.maximum(truth - last, 0) + 1.0)))


def wis_log(pred_inc, truth_inc, q50, q80):
    """WIS on the log increment from the median (log(pred_inc + 1)) and symmetric intervals of half-widths q50, q80."""
    m = np.log(np.maximum(pred_inc, 0) + 1.0); y = np.log(np.maximum(truth_inc, 0) + 1.0)
    total = 0.5 * np.abs(y - m)
    for a_k, q in zip(WIS_ALPHAS, (q50, q80)):
        lo, hi = m - q, m + q
        total += (a_k / 2) * ((hi - lo) + (2 / a_k) * np.maximum(lo - y, 0) + (2 / a_k) * np.maximum(y - hi, 0))
    return total / (len(WIS_ALPHAS) + 0.5)


# --------------------------------------------------------------------------- #
# main driver
# --------------------------------------------------------------------------- #
def run(series: dict, cfg: dict, log=print, classical: pd.DataFrame | None = None) -> pd.DataFrame:
    """Run the full scheme.

    series: {name: DataFrame(month_idx, value)} cumulative counts on the integer month axis
    cfg:    the 'forecast' block of config.yaml
    classical: the frame of classical_forecasts() if already computed (it does not depend on k_trail or the intervals)
    Returns one row per (series, issue, horizon, model) with pred, truth, scores and intervals; combination rows carry
    the chosen champion and the number of scored models. Rows whose target lies beyond the data have truth = NaN.
    """
    H = list(cfg["horizons"]); short, long = cfg["short_window"], cfg["long_window"]
    clip = cfg["exp_slope_clip"]; alpha = cfg["alpha"]; gamma = cfg["aci_gamma"]
    k_trail, min_res, default_model = cfg["k_trail"], cfg["min_resolved"], cfg["default_model"]
    if classical is None:
        classical = classical_forecasts(series, cfg, log)
    CL = {(r.series, int(r.issue), int(r.horizon), r.model): r.pred for r in classical.itertuples(index=False)}
    # ---- pass 1: transparent models, baselines, classical rows and feature rows -------------
    rows = []
    for sname, d in series.items():
        xi = d.month_idx.to_numpy(); yv = d.value.to_numpy(float)
        n = len(d)
        for i in range(cfg["min_points"], n + 1):
            t = int(xi[i - 1]); x = xi[:i] - t; y = yv[:i]
            for h in H:
                T = t + h
                pos = np.searchsorted(xi, T)
                truth = float(yv[pos]) if pos < n and xi[pos] == T else np.nan
                f = forecast_models(x, y, h, short, long, clip)
                f.update(baseline_models(xi[:i], y, h))
                for m in CLASSICAL:
                    f[m] = CL.get((sname, t, h, m), f["M10 ensemble median"])
                fx, rs = features(x, y, h, short, long)
                base = dict(series=sname, issue=t, horizon=h, target=T, last=float(y[-1]),
                            truth=truth, rs=rs, **{"f_" + k: v for k, v in fx.items()})
                for m in BASE + BASELINE + CLASSICAL:
                    rows.append(dict(base, model=m, pred=f[m]))
    F = pd.DataFrame(rows)
    fcols = [c for c in F.columns if c.startswith("f_")]
    log(f"pass 1: {len(F):,} rows of the transparent, baseline and classical models, {F.series.nunique()} series, "
        f"{F.issue.nunique()} issue months")
    # ---- pass 2: pooled ML learners -------------------------------------------
    key = F[F.model == "M1 persistence"].copy()
    key["ml_y"] = [ml_target(r.truth, r["last"], r.rs, r.horizon) if np.isfinite(r.truth) else np.nan
                   for _, r in key.iterrows()]
    med = F[F.model == "M10 ensemble median"].set_index(["series", "issue", "horizon"]).pred
    ml_rows = []
    for t, g in key.groupby("issue"):
        train = key[(key.target <= t) & key.ml_y.notna()]
        for name in ML:
            if len(train) >= cfg["min_train_ml"]:
                mdl = make_learner(name)
                mdl.fit(train[fcols].to_numpy(), train.ml_y.to_numpy())
                yhat = mdl.predict(g[fcols].to_numpy())
                preds = [ml_invert(yh, r["last"], r.rs, r.horizon) for yh, (_, r) in zip(yhat, g.iterrows())]
            else:
                preds = [med[(r.series, r.issue, r.horizon)] for _, r in g.iterrows()]
            for p, (_, r) in zip(preds, g.iterrows()):
                rr = r.drop("ml_y").to_dict(); rr["model"] = name
                rr["pred"] = float(min(max(p, r["last"]), r["last"] + 1e12))
                ml_rows.append(rr)
    F = pd.concat([F, pd.DataFrame(ml_rows)], ignore_index=True)
    log(f"pass 2: ML learners added; {len(F):,} rows")
    F["ale"] = ale_inc(F.pred, F.truth, F["last"])
    F["ape_inc"] = np.abs((F.pred - F.truth) / np.maximum(F.truth - F["last"], 1.0))
    # ---- pass 3: trailing scores, champion, mixtures ---------------------------
    comb = []
    i_m10 = MODELS.index("M10 ensemble median"); i_comb = [MODELS.index(m) for m in CLASSICAL[:3]]
    for (s, h), g in F.groupby(["series", "horizon"], sort=False):
        P = g.pivot(index="issue", columns="model", values="pred")[MODELS]
        E = g.pivot(index="issue", columns="model", values="ale")[MODELS]
        meta = g[g.model == "M1 persistence"].set_index("issue")
        issues = P.index.to_numpy(); Pv = P.to_numpy(); Ev = E.to_numpy()
        for j, t in enumerate(issues):
            res = np.where((issues + h <= t) & np.isfinite(Ev[:, 0]))[0]
            res = res[-k_trail:] if len(res) else res
            scores = np.array([Ev[res, m].mean() if len(res) >= min_res else np.nan
                               for m in range(len(MODELS))])
            preds = Pv[j]
            ok = np.where(np.isfinite(scores))[0]
            base = dict(series=s, horizon=h, issue=int(t), target=int(t + h),
                        last=float(meta.loc[t, "last"]), truth=float(meta.loc[t, "truth"]))
            vals = {"Median of all 24": float(np.median(preds)), "Mean of all 24": float(np.mean(preds)),
                    "Comb (ETS simple, Holt, damped)": float(np.mean(preds[i_comb]))}
            if len(ok) == 0:
                champ = default_model; pc = preds[MODELS.index(champ)]
                vals.update({"Champion (winner-take-all)": pc, "Mixture: inverse-squared-error weights": pc,
                             "Mixture: softmax weights": pc, "Mixture: mean of top 3": pc})
            else:
                S, Pk = scores[ok], preds[ok]
                champ = MODELS[ok[np.argmin(S)]]; pc = preds[MODELS.index(champ)]
                w = 1 / np.maximum(S, 1e-4) ** 2
                tau = max(np.median(S), 1e-3); w2 = np.exp(-(S - S.min()) / tau)
                vals.update({"Champion (winner-take-all)": pc,
                             "Mixture: inverse-squared-error weights": float((w * Pk).sum() / w.sum()),
                             "Mixture: softmax weights": float((w2 * Pk).sum() / w2.sum()),
                             "Mixture: mean of top 3": float(Pk[np.argsort(S)[:3]].mean())})
            for name in COMBOS:
                comb.append(dict(base, model=name, pred=vals[name], champion=champ, n_scored=len(ok)))
    C = pd.DataFrame(comb)
    C["ale"] = ale_inc(C.pred, C.truth, C["last"])
    C["ape_inc"] = np.abs((C.pred - C.truth) / np.maximum(C.truth - C["last"], 1.0))
    orc = []
    for (s, h), g in F.groupby(["series", "horizon"], sort=False):
        best = g.groupby("model").ale.mean().idxmin()
        o = g[g.model == best].copy(); o["model"] = ORACLE; o["champion"] = best; orc.append(o)
    ALL = pd.concat([F, C, pd.concat(orc)], ignore_index=True)
    log(f"pass 3: combinations and oracle added; {len(ALL):,} rows")
    # ---- pass 4: conformal and adaptive conformal intervals on the increment ----
    ALL = ALL.sort_values(["series", "horizon", "model", "issue"]).reset_index(drop=True)
    q_static = np.full(len(ALL), np.nan); q_half = np.full(len(ALL), np.nan)
    q_adapt = np.full(len(ALL), np.nan); a_used = np.full(len(ALL), np.nan)
    pooled = {k: g for k, g in ALL[ALL.model.isin(BASE)].groupby(["series", "horizon"])}
    for (s, h, m), g in ALL.groupby(["series", "horizon", "model"], sort=False):
        idx = g.index.to_numpy(); iss = g.issue.to_numpy(); tgt = g.target.to_numpy(); ale = g.ale.to_numpy()
        pool = pooled[(s, h)]; p_tgt = pool.target.to_numpy(); p_ale = pool.ale.to_numpy()
        a = alpha
        for j in range(len(idx)):
            own = ale[(tgt <= iss[j]) & np.isfinite(ale)]
            if len(own) >= 3:
                src = own
            else:
                pl = p_ale[(p_tgt <= iss[j]) & np.isfinite(p_ale)]
                src = pl if len(pl) >= 6 else None
            if src is not None:
                qs = np.quantile(src, 1 - alpha); q5 = np.quantile(src, 0.5)
                qa = np.quantile(src, min(max(1 - a, 0.05), 0.99))
            else:
                qs = qa = cfg["default_q"] * np.sqrt(h); q5 = 0.5 * qs
            q_static[idx[j]] = qs; q_half[idx[j]] = q5; q_adapt[idx[j]] = qa; a_used[idx[j]] = a
            if np.isfinite(ale[j]):
                err = 0.0 if ale[j] <= qa else 1.0
                a = float(np.clip(a + gamma * (alpha - err), 0.02, 0.5))
    inc = np.maximum(ALL.pred - ALL["last"], 0) + 1.0
    ALL["lo80"] = ALL["last"] + np.maximum(inc * np.exp(-q_static) - 1.0, 0)
    ALL["hi80"] = ALL["last"] + inc * np.exp(q_static) - 1.0
    ALL["lo50"] = ALL["last"] + np.maximum(inc * np.exp(-q_half) - 1.0, 0)
    ALL["hi50"] = ALL["last"] + inc * np.exp(q_half) - 1.0
    ALL["lo80_aci"] = ALL["last"] + np.maximum(inc * np.exp(-q_adapt) - 1.0, 0)
    ALL["hi80_aci"] = ALL["last"] + inc * np.exp(q_adapt) - 1.0
    ALL["alpha_aci"] = a_used
    ALL["in80"] = ((ALL.truth >= ALL.lo80) & (ALL.truth <= ALL.hi80)).astype(float)
    ALL["in50"] = ((ALL.truth >= ALL.lo50) & (ALL.truth <= ALL.hi50)).astype(float)
    ALL["in80_aci"] = ((ALL.truth >= ALL.lo80_aci) & (ALL.truth <= ALL.hi80_aci)).astype(float)
    ALL.loc[ALL.truth.isna(), ["in80", "in50", "in80_aci"]] = np.nan   # unresolved: not scored
    tinc = np.maximum(ALL.truth - ALL["last"], 0) + 1.0
    for suf in ["", "_aci"]:
        lo, hi = ALL["lo80" + suf] - ALL["last"] + 1.0, ALL["hi80" + suf] - ALL["last"] + 1.0
        ALL["is80" + suf] = ((hi - lo) + (2 / alpha) * np.maximum(lo - tinc, 0)
                             + (2 / alpha) * np.maximum(tinc - hi, 0)) / tinc
    ALL["wis_log"] = wis_log(ALL.pred - ALL["last"], ALL.truth - ALL["last"], q_half, q_static)
    ALL.loc[ALL.truth.isna(), "wis_log"] = np.nan
    pers = ALL[ALL.model == "M1 persistence"][["series", "issue", "horizon", "ale", "wis_log"]].rename(columns={"ale": "ale_pers", "wis_log": "wis_pers"})
    ALL = ALL.merge(pers, on=["series", "issue", "horizon"], how="left")
    ALL["pred_inc"] = ALL.pred - ALL["last"]; ALL["truth_inc"] = ALL.truth - ALL["last"]
    ALL = ALL.drop(columns=[c for c in ALL.columns if c.startswith("f_")] + ["rs"])
    log("pass 4: intervals done")
    return ALL
