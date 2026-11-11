"""07_stress_test.py -- severe norovirus scenarios replayed as issued (a stress test of the norovirus chain).

Two synthetic surges are injected into every plant's weekly series from the first Olympic week of the 2026 calendar,
the scheme is rerun as issued with the chain's configuration and the decision forecast it already reads (no
retuning), the bands are the chain's own rule applied to the scenario series as issued (percentiles of the plant's
preceding 52 weeks), and the decision forecast's bands are read against the scenario's own bands.
  S1  the winter peak in July: a six-week rise (geometric) from the plant's level to its own record weekly median,
      held three weeks, a six-week fall
  S2  twice the record: the same shape to twice the plant's record weekly median
Both start in the week of 13 July 2026 (the Olympic dates run 14-30 July on the 2026 calendar).
Inputs   data/processed/series_long.csv, decision_selection.json; config.yaml
Outputs  data/processed/stress_scenarios.csv (one row per plant and scenario), stress_summary.json,
         tex/tab_stress.tex, tex/numbers_stress.tex
"""
from __future__ import annotations
import json, sys, time
import numpy as np, pandas as pd
from common import load_config, PROCESSED, TEX, provenance
from stress_test import episode_path, inject, replay, score, summarize, macro, fmt_lead

cfg = load_config(); p = cfg["forecast"]; B = cfg["decision_bands"]; hu = p["horizon_used"]
dm = json.load(open(PROCESSED / "decision_selection.json"))["decision_forecast"]
series = pd.read_csv(PROCESSED / "series_long.csv")
dates = sorted(series.date.unique())
record = series.groupby("loc_id").aqi.max()
NAMES = {"hyperion": "Hyperion", "jwpcp": "JWPCP", "pointloma": "Point Loma", "ontario": "Ontario", "riverside": "Riverside", "indio": "Indio"}
fmt_week = lambda d: pd.Timestamp(d).strftime("%-d %B %Y")

SCEN = {"S1": dict(label="the winter peak in July", start="2026-07-13", ramp_up=6, plateau=3, ramp_down=6, times=1.0),
        "S2": dict(label="twice the record", start="2026-07-13", ramp_up=6, plateau=3, ramp_down=6, times=2.0)}


def thresholds_as_issued(scn: pd.DataFrame) -> dict:
    """{(plant, issue): (verify, act)} from the scenario series: percentiles of the preceding lookback weeks."""
    out = {}
    look, mh = B["lookback_weeks"], B["min_history_weeks"]
    for loc, g in scn.groupby("loc_id"):
        v = g.sort_values("date").aqi.to_numpy(float); ds = g.sort_values("date").date.tolist()
        for i, d in enumerate(ds):
            hist = v[max(0, i - look): i]
            out[(loc, d)] = (float(np.percentile(hist, B["q_verify"])), float(np.percentile(hist, B["q_act"]))) if len(hist) >= mh else (np.inf, np.inf)
    return out


FROM_CSV = "--from-csv" in sys.argv   # recompute the summaries, table and macros from stress_scenarios.csv without the engine
rows, summ, decs = [], {}, []
for key, sc in SCEN.items():
    if FROM_CSV:
        S = pd.read_csv(PROCESSED / "stress_scenarios.csv"); S = S[S.scenario == key].copy()
        summ[key] = dict(sc, **summarize(S))
        continue
    paths, episode = {}, {}
    for loc in series.loc_id.unique():
        base = float(series[(series.loc_id == loc) & (series.date < sc["start"])].aqi.iloc[-1])
        peak = float(record[loc] * sc["times"])
        path = episode_path(dates, sc["start"], sc["ramp_up"], sc["plateau"], sc["ramp_down"], base, peak, geometric=True)
        paths[loc] = path; episode[loc] = (min(path), max(path))
    scn = inject(series, paths)
    thr = thresholds_as_issued(scn)
    t0 = time.time()
    dec = replay(scn, p, dm, hu)
    print(f"{key}: engine {time.time()-t0:.0f}s, {len(dec)} decision forecasts")
    band = lambda v, t: "ACT" if v >= t[1] else ("VERIFY" if v >= t[0] else "ROUTINE")
    S = score(dec, lambda r: band(r.yhat, thr[(r.loc_id, r.issue)]), lambda r: band(r.y_obs, thr[(r.loc_id, r.issue)]), episode, step_days=7)
    dec.insert(0, "scenario", key); decs.append(dec)
    S.insert(0, "scenario", key); S.insert(1, "peak_rule", f"{sc['times']:.0f} x the plant's record weekly median"); rows.append(S)
    summ[key] = dict(sc, **summarize(S))
if not FROM_CSV:
    R = pd.concat(rows, ignore_index=True)
    R.to_csv(PROCESSED / "stress_scenarios.csv", index=False)
    pd.concat(decs, ignore_index=True).to_csv(PROCESSED / "stress_forecasts.csv.gz", index=False, compression="gzip")
json.dump(dict(decision_forecast=dm, horizon=hu, bands=dict(q_verify=B["q_verify"], q_act=B["q_act"], lookback_weeks=B["lookback_weeks"]), scenarios=summ),
          open(PROCESSED / "stress_summary.json", "w"), indent=1)

L = ["\\begin{tabular}{@{}llrrrrrr@{}}", "\\toprule",
     "Scenario & Peak & Plants & Plant-weeks $\\geq$VERIFY (flagged) & $\\geq$ACT (flagged at ACT) & Lead to VERIFY, median [range] & Lead to ACT, median [range] & Standing after \\\\", "\\midrule"]
for key, s in summ.items():
    lv = f"{fmt_lead(s['lead_verify_median'])} [{fmt_lead(s['lead_verify_min'])}, {fmt_lead(s['lead_verify_max'])}]"
    la = f"{fmt_lead(s['lead_act_median'])} [{fmt_lead(s['lead_act_min'])}, {fmt_lead(s['lead_act_max'])}]" if s["lead_act_median"] is not None else "--"
    L.append(f"{key}, {s['label']} & {s['times']:.0f}$\\times$ the plant's record, {s['ramp_up']}-week rise & {s['n_with_episode']} & {s['n_high']} ({s['hits']}) & {s['n_act']} ({s['act_hits']}) & {lv} & {la} & {s['standing_after']} \\\\")
L += ["\\bottomrule", "\\end{tabular}"]
(TEX / "tab_stress.tex").write_text("\n".join(L) + "\n")
M = [macro("norostressDecName", {"mean_all": "mean of the twenty-four models", "median_all": "median of the twenty-four models", "champion": "champion", "mix_softmax": "softmax mixture", "mix_invsq": "inverse-squared-error mixture", "mix_top3": "top-three mixture", "comb": "Comb"}.get(dm, dm))]
for key, s in summ.items():
    k = "norostress" + {"S1": "One", "S2": "Two"}[key]
    M += [macro(k + "Times", f"{s['times']:.0f}"), macro(k + "Rise", s["ramp_up"]), macro(k + "Plateau", s["plateau"]), macro(k + "Start", fmt_week(s["start"])),
          macro(k + "OnsetFirst", fmt_week(s["onset_first"]) if s["onset_first"] else "--"), macro(k + "Plants", s["n_with_episode"]), macro(k + "High", s["n_high"]), macro(k + "Act", s["n_act"]),
          macro(k + "Hits", s["hits"]), macro(k + "Misses", s["misses"]), macro(k + "Standing", s["standing_after"]),
          macro(k + "LeadMedian", fmt_lead(s["lead_verify_median"])), macro(k + "LeadMin", fmt_lead(s["lead_verify_min"])), macro(k + "LeadMax", fmt_lead(s["lead_verify_max"])),
          macro(k + "Before", s["lead_verify_before"]), macro(k + "On", s["lead_verify_on"]), macro(k + "After", s["lead_verify_after"]),
          macro(k + "ActLeadMedian", fmt_lead(s["lead_act_median"])), macro(k + "ActLeadMin", fmt_lead(s["lead_act_min"])), macro(k + "ActLeadMax", fmt_lead(s["lead_act_max"])),
          macro(k + "ActBefore", s["lead_act_before"]), macro(k + "ActAfter", s["lead_act_after"]), macro(k + "WithAct", s["n_with_act"]),
          macro(k + "FlaggedAct", s["flagged_act"]), macro(k + "ActHits", s["act_hits"]), macro(k + "ActMisses", s["act_misses"]), macro(k + "FlaggedVerify", s["flagged_verify"]),
          macro(k + "NeverAct", s["n_with_act"] - s["flagged_act"]), macro(k + "ActLateMax", (-s["lead_act_min"]) if (s["lead_act_min"] is not None and s["lead_act_min"] < 0) else 0),
          macro(k + "LateMax", (-s["lead_verify_min"]) if (s["lead_verify_min"] is not None and s["lead_verify_min"] < 0) else 0)]
(TEX / "numbers_stress.tex").write_text("% written by code/07_stress_test.py\n" + "\n".join(M) + "\n")
print(json.dumps({k: {kk: v for kk, v in s.items() if kk.startswith(("lead", "hits", "misses", "standing", "n_high", "n_act"))} for k, s in summ.items()}, indent=1))
provenance("code/07_stress_test.py", ["data/processed/stress_scenarios.csv", "data/processed/stress_forecasts.csv.gz", "data/processed/stress_summary.json", "tex/tab_stress.tex", "tex/numbers_stress.tex"])
