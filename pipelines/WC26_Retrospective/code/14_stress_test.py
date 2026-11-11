"""14_stress_test.py -- severe importation scenarios replayed as issued (a stress test of the measles chain).

The monthly case series of the three origins that carry the 2026 index (Guatemala, Mexico and the United States)
are replaced by synthetic ones, the scheme is rerun as issued on every country series with the chain's configuration
and the decision forecast it already reads (no retuning; the other countries' series are unchanged), and the
as-issued all-origins and domestic indices of 2026 are rebuilt with the chain's own landscape code (script 08) and
read against the realized scenario indices.
  S1  twice the 2026 epidemics:        monthly cases of the three origins doubled from January 2026
  S2  twice the epidemics, three months later: doubled and shifted so that the Guatemalan and Mexican peaks fall in
      the Olympic month (January-March 2026 held at the December 2025 level)
Reported: the first month in which the realized scenario index reaches VERIFY and ACT, the first issue at which the
as-issued forecast index does, the lead in months (positive: the forecast crossed before the realized series), and
the months the forecast stood in a band while the realized index was below it.
Inputs   data/processed/measles_cumulative.csv, measles_monthly.csv, forecasts_all.csv.gz, decision_selection.json,
         flows_monthly_attributed.csv, subnational_shares.csv, wastewater_state_shares.csv; data/interim/classical_forecasts.csv.gz
Outputs  data/processed/stress_scenarios.csv, stress_summary.json, tex/tab_stress.tex, tex/numbers_stress.tex
"""
from __future__ import annotations

import importlib.util
import json
import sys
import time

import numpy as np
import pandas as pd

import forecast_engine as fe
from common import ROOT, index_to_period, load_config, log, period_to_index

CFG = load_config()
PROC, INTERIM = CFG["paths"]["processed"], CFG["paths"]["interim"]
FC = CFG["forecast"]
TEX = ROOT / "tex"


def load_module(name: str, file: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "code" / file)
    mod = importlib.util.module_from_spec(spec); sys.modules[name] = mod; spec.loader.exec_module(mod)
    return mod


m05 = load_module("run_forecasts", "05_run_forecasts.py")
m08 = load_module("importation", "08_importation.py")

ORIGINS = ["GTM", "MEX", "USA"]
SCEN = {"S1": dict(label="twice the 2026 epidemics", times=2.0, shift=0),
        "S2": dict(label="twice the epidemics, three months later", times=2.0, shift=3)}
MONTHS = CFG["timeseries"]["months_2026"]
BANDS_ALL = CFG["timeseries"]["decision_bands_all_origins"]
BANDS_DOM = CFG["timeseries"]["decision_bands"]
THR = {"all": (BANDS_ALL[0]["upper"], BANDS_ALL[1]["upper"]), "dom": (BANDS_DOM[0]["upper"], BANDS_DOM[1]["upper"])}


def scenario_series(series: dict, monthly: pd.DataFrame, times: float, shift: int) -> dict:
    """Rebuild the cumulative series of the three origins from scenario monthly cases."""
    out = dict(series)
    for iso3 in ORIGINS:
        g = monthly[monthly.iso3 == iso3].sort_values("month_idx")
        idx = g.month_idx.to_numpy(); cases = g.cases.to_numpy(float).copy()
        i26 = int(np.searchsorted(idx, period_to_index("2026-01")))
        base = cases[i26 - 1]
        new = cases.copy()
        for k in range(i26, len(cases)):
            src = k - shift
            new[k] = (cases[src] * times) if src >= i26 else base
        cum = np.cumsum(new)
        d = series[iso3].copy()
        # the engine's series is the cumulative count on the month index; align by month_idx
        m = dict(zip(idx, cum))
        d["value"] = d.month_idx.map(m).to_numpy(float)
        out[iso3] = d
    return out


def decision_frame(ALL: pd.DataFrame, model: str, horizon: int) -> pd.DataFrame:
    C = ALL[(ALL.model == model) & (ALL.horizon == horizon)].copy()
    C["lo80_inc"] = C.lo80 - C["last"]; C["hi80_inc"] = C.hi80 - C["last"]
    return C.rename(columns={"series": "iso3"})[["iso3", "issue", "horizon", "model", "champion", "pred_inc", "truth_inc", "last", "lo80", "hi80", "lo80_inc", "hi80_inc", "n_scored"]]


def index_2026(C: pd.DataFrame, sub, pop, airports) -> pd.DataFrame:
    """The as-issued and realized monthly indices of 2026, as script 08 builds them (next-30-day expected arrivals)."""
    TS = CFG["timeseries"]
    M = pd.read_csv(PROC / "flows_monthly_attributed.csv"); have = sorted(M.period.unique())
    rows = []
    for period in MONTHS:
        issue_idx = period_to_index(period) - 1
        fc = m08.forecast_dict_at(C, issue_idx)
        flows_period = period if period in have else have[-1]
        F = M[M.period == flows_period][["origin", "pax_per_day"]].copy()
        F["pax_window"] = F.pax_per_day * 30; F["window_days"] = 30; F["d_eff"] = np.nan; F["hops"] = np.nan
        snapshot = "wc26" if period <= TS["wc26_snapshot_through"] else "la28"
        L = m08.landscape(F, fc, snapshot, sub, pop, airports, period)
        d = L[L.domestic]
        rows.append(dict(period=period, issue=index_to_period(issue_idx), all_fc=L.exp_inf_arrivals.sum(), all_real=L.exp_inf_arrivals_realized.sum(min_count=1),
                         dom_fc=d.exp_inf_arrivals.sum(), dom_real=d.exp_inf_arrivals_realized.sum(min_count=1),
                         all_fc_lo=L.exp_inf_arrivals_lo.sum(), all_fc_hi=L.exp_inf_arrivals_hi.sum()))
    return pd.DataFrame(rows)


def band(v: float, thr: tuple) -> str:
    return "ACT" if v >= thr[1] else ("VERIFY" if v >= thr[0] else "ROUTINE")


def crossings(T: pd.DataFrame, which: str) -> dict:
    thr = THR[which]
    fc, real = T[f"{which}_fc"].to_numpy(), np.nan_to_num(T[f"{which}_real"].to_numpy(), nan=-np.inf)   # a month without truth never crosses
    out = {}
    for lvl, name in [(0, "verify"), (1, "act")]:
        r = next((i for i, v in enumerate(real) if v >= thr[lvl]), None)
        f = next((i for i, v in enumerate(fc) if v >= thr[lvl]), None)
        out[f"real_{name}"] = MONTHS[r] if r is not None else None
        out[f"fc_{name}_target"] = MONTHS[f] if f is not None else None
        out[f"fc_{name}_issue"] = T.issue.iloc[f] if f is not None else None
        # lead in months: the realized crossing month minus the issue month of the first forecast crossing
        out[f"lead_{name}"] = (period_to_index(MONTHS[r]) - period_to_index(T.issue.iloc[f])) if (r is not None and f is not None) else None
    out["fc_months_verify"] = int(sum(v >= thr[0] for v in fc)); out["real_months_verify"] = int(sum(v >= thr[0] for v in real))
    out["fc_months_act"] = int(sum(v >= thr[1] for v in fc)); out["real_months_act"] = int(sum(v >= thr[1] for v in real))
    out["standing"] = int(sum((v >= thr[0]) and (w < thr[0]) for v, w in zip(fc, real)))
    out["missed"] = int(sum((v < thr[0]) and (w >= thr[0]) for v, w in zip(fc, real)))
    out["peak_fc"] = float(np.nanmax(fc)); out["peak_real"] = float(np.nanmax(real[np.isfinite(real)]))
    ra = next((i for i, v in enumerate(real) if v >= thr[1]), None)
    out["fc_at_real_act"] = float(fc[ra]) if ra is not None else None      # the forecast that had been issued for the month of the realized ACT crossing
    out["real_at_real_act"] = float(real[ra]) if ra is not None else None
    rv = next((i for i, v in enumerate(real) if v >= thr[0]), None)
    out["fc_at_real_verify"] = float(fc[rv]) if rv is not None else None
    out["real_at_real_verify"] = float(real[rv]) if rv is not None else None
    return out


def main(from_csv: bool = False) -> None:
    if from_csv:
        R = pd.read_csv(PROC / "stress_scenarios.csv")
        dm = m08.decision_model()
        results = {}
        for key in ["real"] + list(SCEN):
            T = R[R.scenario == key].reset_index(drop=True)
            meta = dict(label="the 2026 record") if key == "real" else SCEN[key]
            results[key] = dict(meta, **{f"{w}_{k}": v for w in ["all", "dom"] for k, v in crossings(T, w).items()})
        write_outputs(R, results, dm)
        return
    airports, pop, sub, _ = m08.load_inputs()
    monthly = pd.read_csv(PROC / "measles_monthly.csv")
    series = m05.build_series()
    cache = pd.read_csv(INTERIM / "classical_forecasts.csv.gz")
    dm = m08.decision_model()
    results, tables = {}, []
    # the real index, rebuilt the same way, as the reference row
    ALL0 = pd.read_csv(PROC / "forecasts_all.csv.gz")
    T0 = index_2026(decision_frame(ALL0, dm, 1), sub, pop, airports); T0.insert(0, "scenario", "real"); tables.append(T0)
    results["real"] = dict(label="the 2026 record", **{f"{w}_{k}": v for w in ["all", "dom"] for k, v in crossings(T0, w).items()})
    for key, sc in SCEN.items():
        t0 = time.time()
        S = scenario_series(series, monthly, sc["times"], sc["shift"])
        cl_new = fe.classical_forecasts({k: S[k] for k in ORIGINS}, FC, log)
        cl = pd.concat([cache[~cache.series.isin(ORIGINS)], cl_new], ignore_index=True)
        ALL = fe.run(S, FC, log, classical=cl)
        log(f"{key}: engine {time.time()-t0:.0f}s")
        T = index_2026(decision_frame(ALL, dm, 1), sub, pop, airports); T.insert(0, "scenario", key); tables.append(T)
        results[key] = dict(sc, **{f"{w}_{k}": v for w in ["all", "dom"] for k, v in crossings(T, w).items()})
    R = pd.concat(tables, ignore_index=True)
    R.to_csv(PROC / "stress_scenarios.csv", index=False)
    write_outputs(R, results, dm)


def write_outputs(R: pd.DataFrame, results: dict, dm: str) -> None:
    json.dump(dict(decision_forecast=dm, thresholds=THR, origins=ORIGINS, results=results), open(PROC / "stress_summary.json", "w"), indent=1)

    mon = lambda p: pd.Timestamp(p + "-01").strftime("%B") if p else "--"
    lead = lambda v: "--" if v is None else (f"{v:+d}" if v else "0")
    L = ["\\begin{tabular}{@{}llrrrrrrr@{}}", "\\toprule",
         "Scenario & Index & Peak, realized / forecast & Realized $\\geq$VERIFY & Forecast issued & Lead (months) & Realized $\\geq$ACT & Forecast issued & Lead (months) \\\\", "\\midrule"]
    for key, r in results.items():
        for w, wn in [("all", "all origins"), ("dom", "domestic")]:
            L.append(f"{key if key != 'real' else '2026'}, {r['label']} & {wn} & {r[w+'_peak_real']:.1f} / {r[w+'_peak_fc']:.1f} & {mon(r[w+'_real_verify'])} & {mon(r[w+'_fc_verify_issue'])} & {lead(r[w+'_lead_verify'])} & {mon(r[w+'_real_act'])} & {mon(r[w+'_fc_act_issue'])} & {lead(r[w+'_lead_act'])} \\\\")
    L += ["\\bottomrule", "\\end{tabular}"]
    (TEX / "tab_stress.tex").write_text("\n".join(L) + "\n")
    M = ["% written by code/14_stress_test.py", "\\newcommand{\\fcstressDecName}{%s}" % {"Median of all 24": "median of the twenty-four models", "Mean of all 24": "mean of the twenty-four models"}.get(dm, dm.lower())]
    for key, r in results.items():
        k = "fcstress" + {"real": "Real", "S1": "One", "S2": "Two"}[key]
        for w, W in [("all", "All"), ("dom", "Dom")]:
            M += ["\\newcommand{\\%s%s%s}{%s}" % (k, W, n, v) for n, v in [
                ("PeakReal", f"{r[w+'_peak_real']:.1f}"), ("PeakFc", f"{r[w+'_peak_fc']:.1f}"),
                ("RealVerify", mon(r[w+'_real_verify'])), ("FcVerifyIssue", mon(r[w+'_fc_verify_issue'])), ("FcVerifyTarget", mon(r[w+'_fc_verify_target'])), ("LeadVerify", lead(r[w+'_lead_verify'])),
                ("RealAct", mon(r[w+'_real_act'])), ("FcActIssue", mon(r[w+'_fc_act_issue'])), ("FcActTarget", mon(r[w+'_fc_act_target'])), ("LeadAct", lead(r[w+'_lead_act'])),
                ("FcMonthsVerify", r[w+'_fc_months_verify']), ("RealMonthsVerify", r[w+'_real_months_verify']), ("FcMonthsAct", r[w+'_fc_months_act']), ("RealMonthsAct", r[w+'_real_months_act']),
                ("Standing", r[w+'_standing']), ("Missed", r[w+'_missed']),
                ("FcAtAct", "--" if r[w+'_fc_at_real_act'] is None else f"{r[w+'_fc_at_real_act']:.1f}"), ("RealAtAct", "--" if r[w+'_real_at_real_act'] is None else f"{r[w+'_real_at_real_act']:.1f}"),
                ("FcAtVerify", "--" if r[w+'_fc_at_real_verify'] is None else f"{r[w+'_fc_at_real_verify']:.1f}"), ("RealAtVerify", "--" if r[w+'_real_at_real_verify'] is None else f"{r[w+'_real_at_real_verify']:.1f}")]]
        if key != "real":
            M += ["\\newcommand{\\%sTimes}{%s}" % (k, f"{r['times']:.0f}"), "\\newcommand{\\%sShift}{%s}" % (k, r["shift"])]
    (TEX / "numbers_stress.tex").write_text("\n".join(M) + "\n")
    print(R.round(2).to_string())
    print(json.dumps({k: {kk: v for kk, v in r.items() if 'lead' in kk or 'verify' in kk or 'act' in kk} for k, r in results.items()}, indent=1, default=str))


if __name__ == "__main__":
    main(from_csv="--from-csv" in sys.argv)
