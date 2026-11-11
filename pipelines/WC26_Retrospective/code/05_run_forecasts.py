"""
05_run_forecasts.py -- run the forecasting scheme on every country's measles series.

Input   data/processed/measles_cumulative.csv   (script 03)
Outputs
    data/processed/forecasts_all.csv.gz   every as-issued forecast: series (ISO3), issue,
                                          horizon, target, model, pred, truth, increment
                                          errors, 80 % intervals (static and adaptive),
                                          champion chosen at that issue (combination rows)
    data/processed/forecast_skill.csv     model x horizon skill table (mean absolute log
                                          error of the increment, share of forecasts
                                          beating persistence, 80 % coverage, interval
                                          score), over resolved forecasts
    data/processed/champion_shares.csv    how often each model was champion, by horizon
    data/processed/forecast_scenarios.csv the two forecasts the importation index uses,
                                          per country: the decision forecast issued at
                                          forecast.wc26_issue and at forecast.latest_issue
                                          for horizon forecast.horizon_used, with the
                                          realised increment where it exists (WC26 only)
    data/processed/decision_selection.json the decision forecast (the combination the index reads), selected out of
                                          sample on the targets of forecast.selection_window, with the ranking
    data/interim/classical_forecasts.csv.gz the ETS / ARIMA / Theta forecasts (M18-M22), cached for the sensitivity rerun

The engine itself is in forecast_engine.py; this script only feeds it and
summarises its output.  Runtime is a few minutes (the pooled random forest and
gradient boosting learners are re-fitted at every issue month).
"""
from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd

import forecast_engine as fe
from common import index_to_period, load_config, log, period_to_index, write_csv

CFG = load_config()
PROC = CFG["paths"]["processed"]
FC = CFG["forecast"]


def build_series() -> dict:
    cum = pd.read_csv(PROC / "measles_cumulative.csv")
    series = {}
    for iso3, g in cum.groupby("iso3"):
        g = g.sort_values("month_idx")
        if len(g) < FC["min_points"] + 1:
            continue
        series[iso3] = pd.DataFrame({"month_idx": g.month_idx.to_numpy(), "value": g.cum_cases.to_numpy()})
    return series


def skill_table(ALL: pd.DataFrame) -> pd.DataFrame:
    res = ALL[ALL.truth.notna()]
    comp = fe.MODELS + fe.COMBOS + [fe.ORACLE]
    out = []
    for (m, h), g in res[res.model.isin(comp)].groupby(["model", "horizon"]):
        out.append(dict(model=m, horizon=h, n=len(g), male_inc=g.ale.mean(),
                        median_ale_inc=g.ale.median(),
                        beats_persistence=(g.ale < g.ale_pers).mean(),
                        ties_persistence=(g.ale == g.ale_pers).mean(),
                        wis_log=g.wis_log.mean(), rel_wis=g.wis_log.mean() / g.wis_pers.mean(),
                        cov50=g.in50.mean(), cov80=g.in80.mean(), cov80_aci=g.in80_aci.mean(),
                        is80=g.is80.mean(), is80_aci=g.is80_aci.mean()))
    T = pd.DataFrame(out)
    T["model_order"] = T.model.map({m: i for i, m in enumerate(comp)})
    return T.sort_values(["horizon", "model_order"]).drop(columns="model_order")


def select_decision(T: pd.DataFrame) -> dict:
    """The combination the importation index reads: lowest MALE at horizon_used over the selection window's targets."""
    h = FC["horizon_used"]; s0, s1 = [period_to_index(x) for x in FC["selection_window"]]
    return dict(rule=FC["decision_forecast"], horizon=h, selection_window=list(FC["selection_window"]),
                ranking=T[(T.horizon == h) & T.model.isin(FC["decision_candidates"])]
                .sort_values("male_inc")[["model", "male_inc", "wis_log", "cov80", "n"]].round(4).to_dict("records"))


def decision_name(sel: dict) -> str:
    return sel["ranking"][0]["model"] if FC["decision_forecast"] == "auto" else FC["decision_forecast"]


def scenario_extract(ALL: pd.DataFrame, meta: pd.DataFrame, model: str = "Champion (winner-take-all)") -> pd.DataFrame:
    """The decision forecast per country at each scenario's issue month (or the latest earlier issue)."""
    h = FC["horizon_used"]
    ch = ALL[(ALL.model == model) & (ALL.horizon == h)]
    rows = []
    for scen, key in [("wc26", "wc26_issue"), ("latest", "latest_issue")]:
        want = period_to_index(FC[key])
        for iso3, g in ch.groupby("series"):
            g = g[g.issue <= want]
            if g.empty:
                continue
            r = g.sort_values("issue").iloc[-1]
            rows.append(dict(scenario=scen, iso3=iso3, issue=index_to_period(r.issue),
                             issue_requested=FC[key], stale_months=int(want - r.issue),
                             horizon=h, target=index_to_period(r.target), champion=r.champion,
                             n_scored=int(r.n_scored), last=r["last"], pred=r.pred,
                             pred_inc=r.pred_inc, pred_rate_per_month=r.pred_inc / h,
                             lo80_inc=r.lo80 - r["last"], hi80_inc=r.hi80 - r["last"],
                             lo80_aci_inc=r.lo80_aci - r["last"], hi80_aci_inc=r.hi80_aci - r["last"],
                             truth_inc=r.truth_inc, ale_inc=r.ale, in80=r.in80, in80_aci=r.in80_aci))
    S = pd.DataFrame(rows)
    S = S.merge(meta[["iso3", "country", "who_region"]], on="iso3", how="left")
    return S


def main() -> None:
    series = build_series()
    log(f"{len(series)} country series; horizons {FC['horizons']}; windows short={FC['short_window']} "
        f"long={FC['long_window']} months")
    t0 = time.time()
    CL = fe.classical_forecasts(series, FC, log=log)
    CL.to_csv(CFG["paths"]["interim"] / "classical_forecasts.csv.gz", index=False, compression="gzip")
    log(f"classical fits finished in {time.time() - t0:.0f} s; cached in data/interim/classical_forecasts.csv.gz")
    ALL = fe.run(series, FC, log=log, classical=CL)
    log(f"engine finished in {time.time() - t0:.0f} s; {len(ALL):,} rows")
    ALL["issue_period"] = ALL.issue.map(index_to_period)
    ALL["target_period"] = ALL.target.map(index_to_period)
    # floats rounded to 4 decimals: the file is for inspection, every downstream step
    # works from the in-memory frame, and the rounding halves the compressed size
    ALL.round(4).to_csv(PROC / "forecasts_all.csv.gz", index=False, compression="gzip")
    log(f"wrote data/processed/forecasts_all.csv.gz ({len(ALL):,} rows)")
    T = skill_table(ALL)
    write_csv(T, PROC / "forecast_skill.csv", "model x horizon skill over resolved forecasts")
    pd.set_option("display.width", 220)
    log("skill (mean absolute log error of the h-month increment; 80% coverage):\n" +
        T.pivot(index="model", columns="horizon", values="male_inc").round(3).to_string() + "\n" +
        T.pivot(index="model", columns="horizon", values="cov80").round(2).to_string())
    ch = ALL[(ALL.model == "Champion (winner-take-all)") & ALL.truth.notna()]
    shares = ch.groupby("horizon").champion.value_counts(normalize=True).rename("share").reset_index()
    write_csv(shares, PROC / "champion_shares.csv", "share of issues at which each model was champion")
    sel = select_decision(T); dec = decision_name(sel); sel["decision_forecast"] = dec
    with open(PROC / "decision_selection.json", "w") as fh:
        json.dump(sel, fh, indent=1)
    log(f"decision forecast: {dec} | selection on targets {FC['selection_window']}: " +
        ", ".join(f"{r['model']} {r['male_inc']:.3f}" for r in sel["ranking"]))
    meta = pd.read_csv(PROC / "measles_series_meta.csv")
    S = scenario_extract(ALL, meta, dec)
    write_csv(S, PROC / "forecast_scenarios.csv", f"decision forecasts ({dec}) at the two scenario issue months")
    v = S[(S.scenario == "wc26") & S.truth_inc.notna()]
    log(f"WC26 verification over {len(v)} countries: coverage of the 80% interval "
        f"{v.in80.mean():.2f} (ACI {v.in80_aci.mean():.2f}); median ALE {v.ale_inc.median():.2f}")
    top = S[S.scenario == "wc26"].sort_values("pred_inc", ascending=False).head(12)
    log("largest WC26 forecast increments:\n" + top[["iso3", "issue", "champion", "pred_inc", "truth_inc",
                                                     "lo80_inc", "hi80_inc"]].round(0).to_string(index=False))


if __name__ == "__main__":
    main()
