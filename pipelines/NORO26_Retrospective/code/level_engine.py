"""level_engine.py -- the PHIA forecasting scheme on level series, as issued (version 3; shared by AQI26, HEAT26 and NORO26).

Models work on z = log(1 + y) and forecast the level h steps ahead (a step is a day or a week). At every (series,
horizon, issue) twenty-four models are issued in four families; the champion is the model with the lowest mean absolute
log error over its last k resolved forecasts; the mixtures, the medians and means and the hindsight oracle are formed from
the same scores; 50 % and 80 % intervals are conformal from the forecast's own resolved log errors (models and combinations
alike), with the adaptive variant (ACI) at 80 % for the combinations. Nothing issued at step t uses an observation after t.

Family B, baselines (the four benchmarks of Hyndman & Athanasopoulos: naive, seasonal naive, mean, and drift as M2)
M1  persistence                 z_t
M15 seasonal naive              z_{t+h-m}, m the seasonal period (7 for daily series, 52 for weekly); M1 before one period exists
M16 seasonal mean               mean of z at the same seasonal position over the history (M1 before one period exists)
M17 historical mean             mean of z_0..z_t

Family T, transparent extrapolators (the scheme of version 2, unchanged)
M2  last change continued        z_t + h (z_t - z_{t-1})
M3  linear trend, short window   z_t + h b_s      (OLS slope over the last `short` steps)
M4  linear trend, long window    z_t + h b_l      (OLS slope over the last `long` steps)
M5  moving mean, short window    mean of the last `short` steps
M6  moving mean, long window     mean of the last `long` steps
M7  damped long trend            z_t + b_l sum_{k=1..h} phi^k   (phi fixed)
M8  quadratic, long window       quadratic fit over the last `long` steps, extrapolated
M9  theta blend                  (M4 + M6) / 2
M10 ensemble median              median of M1..M9

Family S, classical statistical models fitted by maximum likelihood at every issue on z_0..z_t (statsmodels)
M18 ETS(A,N,N)                   simple exponential smoothing
M19 ETS(A,A,N)                   Holt's linear trend
M20 ETS(A,Ad,N)                  damped Holt (phi estimated)
M21 ARIMA                        order chosen by AICc over p,q in {0,1,2}, d in {0,1}, re-selected every `arima_reselect_every` issues
                                 and refitted at every issue
M22 Theta                        the Theta method (Assimakopoulos & Nikolopoulos 2000; deseasonalised when the seasonality test passes)
These need `classical_min_points` observations (M10 is issued before that); their implied step is clipped like the trend models'.

Family L, pooled learners trained on the resolved forecasts of all series (features at issue; target: change of z over the
horizon), refitted every `ml_refit_days`, used once `ml_min_rows` resolved rows exist (else M10)
M11 ridge, M12 random forest, M13 gradient boosting, M14 k-NN, M23 LightGBM, M24 extra-trees

Slopes are clipped to +/- `slope_clip` per step; no forecast exceeds `level_cap_factor` x the largest value seen so far in
the series, or falls below zero.

Combinations (from the trailing scores, as issued): champion (winner-take-all); mixtures with inverse-squared-error,
softmax and top-3 weights; the median and the equal-weight mean of all models; Comb, the mean of M18-M20 (the M4
competition's benchmark); and the hindsight oracle.

Scores: absolute log error; the weighted interval score (WIS) on the log scale from the median and the 50 % and 80 %
intervals (Bracher et al. 2021), also on the natural scale; coverage at 50 % and 80 %.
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

TRANSPARENT = ["M1", "M2", "M3", "M4", "M5", "M6", "M7", "M8", "M9", "M10"]
BASELINE = ["M15", "M16", "M17"]
CLASSICAL = ["M18", "M19", "M20", "M21", "M22"]
ML = ["M11", "M12", "M13", "M14", "M23", "M24"]
MODELS = TRANSPARENT + BASELINE + CLASSICAL + ML
DISPLAY_ORDER = ["M1", "M15", "M16", "M17"] + TRANSPARENT[1:] + CLASSICAL + ML
FAMILY = {**{m: "baseline" for m in ["M1"] + BASELINE}, **{m: "extrapolator" for m in TRANSPARENT[1:]},
          **{m: "classical" for m in CLASSICAL}, **{m: "learner" for m in ML}}
MODEL_NAMES = {"M1": "persistence", "M15": "seasonal naive", "M16": "seasonal mean", "M17": "historical mean",
               "M2": "last change", "M3": "linear short", "M4": "linear long", "M5": "moving mean short",
               "M6": "moving mean long", "M7": "damped trend long", "M8": "quadratic long", "M9": "theta blend", "M10": "ensemble median",
               "M18": "ETS simple", "M19": "ETS Holt", "M20": "ETS damped Holt", "M21": "ARIMA (AICc)", "M22": "Theta method",
               "M11": "ridge", "M12": "random forest", "M13": "gradient boosting", "M14": "k-NN", "M23": "LightGBM", "M24": "extra-trees"}
COMBOS = ["champion", "mix_invsq", "mix_softmax", "mix_top3", "median_all", "mean_all", "comb", "oracle"]
COMBO_NAMES = {"champion": "Champion (winner-take-all)", "mix_invsq": "mixture: inverse-squared-error weights",
               "mix_softmax": "mixture: softmax weights", "mix_top3": "mixture: mean of top 3", "median_all": "Median of all 24",
               "mean_all": "Mean of all 24", "comb": "Comb (mean of ETS simple, Holt, damped)", "oracle": "Oracle (best single, hindsight)"}
FEATURES = ["z", "dz1", "dev_s", "dev_l", "slope_s", "slope_l", "dist_max_l", "h", "season"]
ARIMA_ORDERS = [(p_, d_, q_) for d_ in (0, 1) for p_ in (0, 1, 2) for q_ in (0, 1, 2)]
WIS_ALPHAS = (0.5, 0.2)


def _slope(zw: np.ndarray) -> float:
    n = len(zw)
    if n < 2:
        return 0.0
    x = np.arange(n) - (n - 1) / 2
    return float((x * (zw - zw.mean())).sum() / (x * x).sum())


def transparent_forecasts(z: np.ndarray, t: int, h: int, p: dict) -> dict:
    """Point forecasts of M1..M10 for z[t+h] from z[:t+1]."""
    s, l, phi, clip = p["short_window"], p["long_window"], p["damping_phi"], p["slope_clip"]
    zt = z[t]
    zs, zl = z[max(0, t - s + 1): t + 1], z[max(0, t - l + 1): t + 1]
    bs = float(np.clip(_slope(zs), -clip, clip))
    bl = float(np.clip(_slope(zl), -clip, clip))
    f = {}
    f["M1"] = zt
    f["M2"] = zt + h * float(np.clip(zt - z[t - 1] if t >= 1 else 0.0, -clip, clip))
    f["M3"] = zt + h * bs
    f["M4"] = zt + h * bl
    f["M5"] = float(zs.mean())
    f["M6"] = float(zl.mean())
    f["M7"] = zt + bl * sum(phi ** k for k in range(1, h + 1))
    if len(zl) >= 4:
        x = np.arange(len(zl))
        c = np.polyfit(x, zl, 2)
        q = float(np.polyval(c, len(zl) - 1 + h))
        q = float(np.clip(q, zt - clip * h, zt + clip * h))
        f["M8"] = q
    else:
        f["M8"] = f["M4"]
    f["M9"] = 0.5 * (f["M4"] + f["M6"])
    f["M10"] = float(np.median([f[m] for m in TRANSPARENT[:9]]))
    return f


def baseline_forecasts(z: np.ndarray, t: int, h: int, m: int) -> dict:
    """M15 seasonal naive, M16 seasonal mean, M17 historical mean for z[t+h] from z[:t+1], seasonal period m."""
    f = {"M17": float(z[: t + 1].mean())}
    j = t + h - m
    if j >= 0:
        f["M15"] = float(z[j])
        f["M16"] = float(np.mean(z[j::-m]))   # j, j-m, j-2m, ... >= 0
    else:
        f["M15"] = f["M16"] = float(z[t])
    return f


def _fit_classical(zh: np.ndarray, H: list, m: int, p: dict, state: dict, t: int) -> dict:
    """M18..M22 forecasts for every horizon from the history zh = z[:t+1]; returns {model: {h: zhat}} (NaN on failure).
    `state` carries the ARIMA order chosen for this series and the issue at which it was chosen."""
    import warnings as _w
    _w.filterwarnings("ignore")
    from statsmodels.tsa.arima.model import ARIMA
    from statsmodels.tsa.forecasting.theta import ThetaModel
    from statsmodels.tsa.holtwinters import ExponentialSmoothing
    hmax = max(H)
    out = {k: {h: np.nan for h in H} for k in CLASSICAL}

    def put(key, fc):
        fc = np.asarray(fc, float)
        for h in H:
            out[key][h] = float(fc[h - 1]) if np.isfinite(fc[h - 1]) else np.nan

    for key, kw in [("M18", dict(trend=None)), ("M19", dict(trend="add")), ("M20", dict(trend="add", damped_trend=True))]:
        try:
            put(key, ExponentialSmoothing(zh, initialization_method="estimated", **kw).fit(optimized=True).forecast(hmax))
        except Exception:
            pass
    try:
        every = p.get("arima_reselect_every", 7)
        if state.get("order") is None or t - state.get("chosen_at", -10 ** 9) >= every:
            best, best_aicc = None, np.inf
            for order in ARIMA_ORDERS:
                try:
                    r = ARIMA(zh, order=order, trend="c" if order[1] == 0 else "n",
                              enforce_stationarity=False, enforce_invertibility=False).fit()
                    if np.isfinite(r.aicc) and r.aicc < best_aicc:
                        best, best_aicc, best_fit = order, r.aicc, r
                except Exception:
                    continue
            if best is not None:
                state["order"], state["chosen_at"] = best, t
                put("M21", best_fit.forecast(hmax))
        else:
            order = state["order"]
            r = ARIMA(zh, order=order, trend="c" if order[1] == 0 else "n",
                      enforce_stationarity=False, enforce_invertibility=False).fit()
            put("M21", r.forecast(hmax))
    except Exception:
        pass
    try:
        seasonal = m > 1 and len(zh) >= 2 * m + 2
        tm = ThetaModel(zh, period=m if seasonal else 1, deseasonalize=seasonal, use_test=True).fit()
        put("M22", tm.forecast(hmax))
    except Exception:
        pass
    return out


def features_at(z: np.ndarray, t: int, h: int, p: dict, dow: int) -> list[float]:
    s, l, clip = p["short_window"], p["long_window"], p["slope_clip"]
    zs, zl = z[max(0, t - s + 1): t + 1], z[max(0, t - l + 1): t + 1]
    return [z[t], (z[t] - z[t - 1]) if t >= 1 else 0.0, z[t] - zs.mean(), z[t] - zl.mean(),
            float(np.clip(_slope(zs), -clip, clip)), float(np.clip(_slope(zl), -clip, clip)), zl.max() - z[t], float(h), float(dow)]


def _make_ml():
    from lightgbm import LGBMRegressor
    return {"M11": make_pipeline(StandardScaler(), Ridge(alpha=1.0)),
            "M12": RandomForestRegressor(n_estimators=200, min_samples_leaf=5, random_state=0, n_jobs=1),
            "M13": GradientBoostingRegressor(n_estimators=150, max_depth=2, learning_rate=0.05, subsample=0.8, random_state=0),
            "M14": make_pipeline(StandardScaler(), KNeighborsRegressor(n_neighbors=15, weights="distance")),
            "M23": LGBMRegressor(n_estimators=300, learning_rate=0.05, num_leaves=15, min_child_samples=10, subsample=0.8,
                                 subsample_freq=1, colsample_bytree=0.9, random_state=0, n_jobs=1, verbose=-1),
            "M24": ExtraTreesRegressor(n_estimators=300, min_samples_leaf=5, random_state=0, n_jobs=1)}


def _classical_pass(Z: dict, locs: list, T: int, t0: int, H: list, m: int, p: dict, verbose: bool) -> dict:
    """Classical forecasts for every (loc, t >= t0): {(loc, t): {model: {h: zhat}}}; series are independent, so this
    pass can run in parallel over series (joblib) when `classical_jobs` > 1."""
    nmin = p.get("classical_min_points", 12)

    def one(loc):
        z = Z[loc]; state = {}; res = {}
        for t in range(t0, T):
            res[(loc, t)] = _fit_classical(z[: t + 1], H, m, p, state, t) if t + 1 >= nmin else None
        return res

    jobs = int(p.get("classical_jobs", 1))
    if jobs > 1:
        from joblib import Parallel, delayed
        parts = Parallel(n_jobs=jobs)(delayed(one)(loc) for loc in locs)
    else:
        parts = []
        for i, loc in enumerate(locs):
            parts.append(one(loc))
            if verbose and (i + 1) % 5 == 0:
                print(f"  classical fits: {i+1}/{len(locs)} series")
    out = {}
    for part in parts:
        out.update(part)
    return out


def run_engine(series: pd.DataFrame, p: dict, verbose: bool = True) -> pd.DataFrame:
    """series: columns loc_id, date (ISO), aqi; all series on the same calendar of equal steps.
    Returns one row per (loc_id, h, issue, model/combination) with point forecast, intervals, scores and outcome."""
    series = series.sort_values(["loc_id", "date"]).reset_index(drop=True)
    dates = sorted(series.date.unique())
    locs = list(series.loc_id.unique())
    Z = {loc: np.log1p(series.loc[series.loc_id == loc, "aqi"].to_numpy(dtype=float)) for loc in locs}
    Y = {loc: series.loc[series.loc_id == loc, "aqi"].to_numpy(dtype=float) for loc in locs}
    if p.get("season_feature") == "isoweek":   # weekly series: the week of the year in place of the day of the week
        dows = [pd.Timestamp(d).isocalendar()[1] / 52.0 for d in dates]
    else:
        dows = [pd.Timestamp(d).dayofweek for d in dates]
    m = int(p.get("season_period", 7))
    T = len(dates)
    H = p["horizons"]
    k, a, g = p["k_trail"], p["conformal_alpha"], p["aci_gamma"]
    clip = p["slope_clip"]
    t0 = p["min_history"] - 1

    if verbose:
        print(f"  classical fits for {len(locs)} series x {T - t0} issues ...")
    CL = _classical_pass(Z, locs, T, t0, H, m, p, verbose)

    fc = {}
    ml_models = None
    pooled_rows = []  # (loc, h, issue t, features, target) appended once resolved
    for t in range(t0, T):
        if (t - t0) % p["ml_refit_days"] == 0:
            resolved = [r for r in pooled_rows if r[2] + r[1] <= t]
            if len(resolved) >= p["ml_min_rows"]:
                X = np.array([r[3] for r in resolved]); y = np.array([r[4] for r in resolved])
                ml_models = _make_ml()
                for mm in ML:
                    ml_models[mm].fit(X, y)
            else:
                ml_models = None
        for loc in locs:
            z = Z[loc]
            cap = np.log1p(p["level_cap_factor"] * np.max(Y[loc][: t + 1]))
            cl = CL.get((loc, t))
            for h in H:
                f = transparent_forecasts(z, t, h, p)
                f.update(baseline_forecasts(z, t, h, m))
                for mm in CLASSICAL:
                    v = cl[mm][h] if cl is not None else np.nan
                    f[mm] = float(np.clip(v, z[t] - clip * h, z[t] + clip * h)) if np.isfinite(v) else f["M10"]
                x = features_at(z, t, h, p, dows[t])
                if ml_models is not None:
                    xa = np.array([x])
                    for mm in ML:
                        f[mm] = z[t] + float(np.clip(ml_models[mm].predict(xa)[0], -clip * h, clip * h))
                else:
                    for mm in ML:
                        f[mm] = f["M10"]
                for mm in MODELS:
                    f[mm] = float(np.clip(f[mm], 0.0, cap))
                fc[(loc, h, t)] = f
                if t + h < T:
                    pooled_rows.append((loc, h, t, x, z[t + h] - z[t]))
        if verbose and (t - t0) % 20 == 0:
            print(f"  issue step {t+1}/{T} ({dates[t]}), pooled resolved rows {sum(1 for r in pooled_rows if r[2]+r[1] <= t)}, ML {'on' if ml_models else 'off'}")

    # ---- scoring, champions, mixtures, intervals (all as issued) ----------------------------------
    out = []
    for loc in locs:
        z, y = Z[loc], Y[loc]
        for h in H:
            issues = [t for t in range(t0, T) if (loc, h, t) in fc]
            err = {mm: {} for mm in MODELS}
            for t in issues:
                if t + h < T:
                    for mm in MODELS:
                        err[mm][t] = abs(fc[(loc, h, t)][mm] - z[t + h])
            overall = {mm: (np.mean(list(err[mm].values())) if err[mm] else np.inf) for mm in MODELS}
            oracle_m = min(MODELS, key=lambda mm: overall[mm])
            cerr = {c: {} for c in COMBOS}
            alpha = {c: a for c in COMBOS}
            aci_pending = {c: {} for c in COMBOS}
            for t in issues:
                res_issues = [s for s in issues if s + h <= t]
                trail = {mm: [err[mm][s] for s in res_issues[-k:]] for mm in MODELS}
                scores = {mm: (float(np.mean(trail[mm])) if trail[mm] else np.nan) for mm in MODELS}
                any_resolved = len(res_issues) > 0
                if any_resolved:
                    champ = min(MODELS, key=lambda mm: scores[mm])
                    sc = np.array([scores[mm] for mm in MODELS])
                    w_inv = 1.0 / np.maximum(sc, 1e-6) ** 2; w_inv /= w_inv.sum()
                    tau = max(float(np.mean(sc)) * p["softmax_tau_mult"], 1e-6)
                    w_sm = np.exp(-sc / tau); w_sm /= w_sm.sum()
                    top3 = [mm for mm in sorted(MODELS, key=lambda mm: scores[mm])[:3]]
                else:
                    champ, w_inv, w_sm, top3 = "M10", None, None, ["M10"]
                f = fc[(loc, h, t)]
                pts = {mm: f[mm] for mm in MODELS}
                pts["champion"] = f[champ]
                pts["mix_invsq"] = float(np.dot(w_inv, [f[mm] for mm in MODELS])) if w_inv is not None else f["M10"]
                pts["mix_softmax"] = float(np.dot(w_sm, [f[mm] for mm in MODELS])) if w_sm is not None else f["M10"]
                pts["mix_top3"] = float(np.mean([f[mm] for mm in top3]))
                pts["median_all"] = float(np.median([f[mm] for mm in MODELS]))
                pts["mean_all"] = float(np.mean([f[mm] for mm in MODELS]))
                pts["comb"] = float(np.mean([f["M18"], f["M19"], f["M20"]]))
                pts["oracle"] = f[oracle_m]
                chosen = {"champion": champ, "oracle": oracle_m}

                def q_of(key, level):
                    src = err[key] if key in MODELS else err[champ] if key == "champion" else err[oracle_m] if key == "oracle" else cerr[key]
                    e = [src[s] for s in res_issues if s in src]
                    if len(e) < p["conformal_min"]:
                        e = [err[mm][s] for mm in TRANSPARENT for s in res_issues]
                    if len(e) < p["conformal_min"]:
                        return np.nan
                    return float(np.quantile(e, min(max(level, 0.5), 0.999)))

                for c in COMBOS:
                    for s_ in sorted([s for s in aci_pending[c] if s + h <= t]):
                        lo_, hi_ = aci_pending[c].pop(s_)
                        inside = lo_ <= z[s_ + h] <= hi_
                        alpha[c] = float(np.clip(alpha[c] + g * (a - (0.0 if inside else 1.0)), 0.01, 0.5))
                resolved_now = t + h < T
                if resolved_now:
                    for c in COMBOS:
                        cerr[c][t] = abs(pts[c] - z[t + h])
                for key in MODELS + COMBOS:
                    zhat = pts[key]
                    q = q_of(key, 1 - a)
                    q50 = q_of(key, 0.5)
                    lo, hi = (zhat - q, zhat + q) if np.isfinite(q) else (np.nan, np.nan)
                    lo50, hi50 = (zhat - q50, zhat + q50) if np.isfinite(q50) else (np.nan, np.nan)
                    if key in COMBOS:
                        q_aci = q_of(key, 1 - alpha[key])
                        lo_aci, hi_aci = (zhat - q_aci, zhat + q_aci) if np.isfinite(q_aci) else (np.nan, np.nan)
                    else:
                        lo_aci, hi_aci = np.nan, np.nan
                    if resolved_now and np.isfinite(q) and np.isfinite(q50):
                        zo = z[t + h]
                        wis_log = _wis(zhat, [(lo50, hi50), (lo, hi)], zo)
                        wis_nat = _wis(np.expm1(zhat), [(np.expm1(lo50), np.expm1(hi50)), (np.expm1(lo), np.expm1(hi))], y[t + h])
                    else:
                        wis_log = wis_nat = np.nan
                    out.append(dict(loc_id=loc, h=h, issue=dates[t], target=dates[t + h] if resolved_now else None,
                                    model=key, chosen=chosen.get(key, ""), zhat=zhat, yhat=float(np.expm1(zhat)),
                                    lo=_e(lo), hi=_e(hi), lo50=_e(lo50), hi50=_e(hi50), lo_aci=_e(lo_aci), hi_aci=_e(hi_aci),
                                    y_obs=float(y[t + h]) if resolved_now else np.nan,
                                    abs_log_err=float(abs(zhat - z[t + h])) if resolved_now else np.nan,
                                    abs_err=float(abs(np.expm1(zhat) - y[t + h])) if resolved_now else np.nan,
                                    pers_abs_log_err=float(abs(f["M1"] - z[t + h])) if resolved_now else np.nan,
                                    wis_log=wis_log, wis=wis_nat,
                                    alpha_aci=alpha[key] if key in COMBOS else np.nan,
                                    n_resolved=len(res_issues)))
                    if key in COMBOS and resolved_now and np.isfinite(lo_aci):
                        aci_pending[key][t] = (lo_aci, hi_aci)
    df = pd.DataFrame(out)
    df["covered"] = ((df.y_obs >= df.lo) & (df.y_obs <= df.hi)).astype(float)
    df["covered50"] = ((df.y_obs >= df.lo50) & (df.y_obs <= df.hi50)).astype(float)
    df["covered_aci"] = ((df.y_obs >= df.lo_aci) & (df.y_obs <= df.hi_aci)).astype(float)
    df.loc[df.y_obs.isna() | df.lo.isna(), "covered"] = np.nan
    df.loc[df.y_obs.isna() | df.lo50.isna(), "covered50"] = np.nan
    df.loc[df.y_obs.isna() | df.lo_aci.isna(), "covered_aci"] = np.nan
    return df


def _e(v):
    return float(np.expm1(v)) if np.isfinite(v) else np.nan


def _wis(median: float, intervals: list, y: float) -> float:
    """Weighted interval score from the median and central intervals at levels 1 - alpha, alpha in WIS_ALPHAS
    (Bracher et al. 2021): (1/(K + 1/2)) [ |y - m| / 2 + sum_k (alpha_k / 2) IS_alpha_k ], with
    IS_alpha = (u - l) + (2/alpha)(l - y)_+ + (2/alpha)(y - u)_+ ."""
    K = len(intervals)
    total = 0.5 * abs(y - median)
    for alpha_k, (lo, hi) in zip(WIS_ALPHAS, intervals):
        is_k = (hi - lo) + (2 / alpha_k) * max(lo - y, 0.0) + (2 / alpha_k) * max(y - hi, 0.0)
        total += (alpha_k / 2) * is_k
    return float(total / (K + 0.5))


def skill_table(df: pd.DataFrame) -> pd.DataFrame:
    """By model and horizon over resolved forecasts: MALE, MAE, share beating persistence, WIS (log and natural scale),
    WIS relative to persistence, coverage at 50 % and 80 % (static) and 80 % adaptive, n."""
    r = df[df.y_obs.notna()].copy()
    r["beats"] = r.abs_log_err < r.pers_abs_log_err
    g = r.groupby(["model", "h"]).agg(MALE=("abs_log_err", "mean"), MAE=("abs_err", "mean"), beats=("beats", "mean"),
                                     WIS_log=("wis_log", "mean"), WIS=("wis", "mean"), cov50=("covered50", "mean"),
                                     cov=("covered", "mean"), cov_aci=("covered_aci", "mean"), n=("abs_log_err", "size")).reset_index()
    pers = g[g.model == "M1"].set_index("h").WIS_log
    g["relWIS"] = [row.WIS_log / pers[row.h] if np.isfinite(pers.get(row.h, np.nan)) and pers[row.h] > 0 else np.nan for row in g.itertuples()]
    return g
