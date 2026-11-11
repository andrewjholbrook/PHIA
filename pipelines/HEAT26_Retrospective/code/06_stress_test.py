"""06_stress_test.py -- severe heat scenarios replayed as issued (a stress test of the heat chain).

Two synthetic heat waves are injected into every station's daily maximum heat-index series over the LA28 Olympic
dates on the 2026 calendar, the scheme is rerun as issued with the chain's configuration and the decision forecast it
already reads (no retuning), and the decision forecast's bands are read against the scenario's own bands.
  S1  a heat wave:     two-day rise to the station's own 2026 maximum plus 5 F, held seven days, two-day fall
  S2  a record heat dome: two-day rise to the station's 2026 maximum plus 10 F, held ten days, two-day fall
Both start on 20 July 2026 (the Olympic dates run 14-30 July on the 2026 calendar).
Inputs   data/processed/series_long.csv, decision_selection.json; config.yaml
Outputs  data/processed/stress_scenarios.csv (one row per station and scenario), stress_summary.json,
         tex/tab_stress.tex, tex/numbers_stress.tex
"""
from __future__ import annotations
import json, sys, time
import numpy as np, pandas as pd
from common import load_config, PROCESSED, TEX, provenance, fmt_day
from stress_test import episode_path, inject, replay, score, summarize, macro, fmt_lead

cfg = load_config(); p = cfg["forecast"]; B = cfg["decision_bands"]; hu = p["horizon_used"]
dm = json.load(open(PROCESSED / "decision_selection.json"))["decision_forecast"]
series = pd.read_csv(PROCESSED / "series_long.csv")
dates = sorted(series.date.unique())
station_max = series.groupby("loc_id").aqi.max()

SCEN = {"S1": dict(label="heat wave", start="2026-07-20", ramp_up=2, plateau=7, ramp_down=2, plus=5.0),
        "S2": dict(label="record heat dome", start="2026-07-20", ramp_up=2, plateau=10, ramp_down=2, plus=10.0)}
band = lambda v: "ACT" if v >= B["act"] else ("VERIFY" if v >= B["verify"] else "ROUTINE")
FROM_CSV = "--from-csv" in sys.argv   # recompute the summaries, table and macros from stress_scenarios.csv without the engine
rows, summ, decs = [], {}, []
for key, sc in SCEN.items():
    if FROM_CSV:
        S = pd.read_csv(PROCESSED / "stress_scenarios.csv"); S = S[S.scenario == key].copy()
        summ[key] = dict(sc, **summarize(S), peak_min=float(min(station_max) + sc["plus"]), peak_max=float(max(station_max) + sc["plus"]))
        continue
    paths, episode = {}, {}
    for loc in series.loc_id.unique():
        base = float(series[(series.loc_id == loc) & (series.date < sc["start"])].aqi.iloc[-1])
        peak = float(station_max[loc] + sc["plus"])
        path = episode_path(dates, sc["start"], sc["ramp_up"], sc["plateau"], sc["ramp_down"], base, peak)
        paths[loc] = path; episode[loc] = (min(path), max(path))
    scn = inject(series, paths)
    t0 = time.time()
    dec = replay(scn, p, dm, hu)
    print(f"{key}: engine {time.time()-t0:.0f}s, {len(dec)} decision forecasts")
    S = score(dec, lambda r: band(r.yhat), lambda r: band(r.y_obs), episode, step_days=1)
    dec.insert(0, "scenario", key); decs.append(dec)
    S.insert(0, "scenario", key); S.insert(1, "peak_rule", f"station 2026 maximum + {sc['plus']:.0f} F"); rows.append(S)
    summ[key] = dict(sc, **summarize(S), peak_min=float(min(station_max) + sc["plus"]), peak_max=float(max(station_max) + sc["plus"]))
if not FROM_CSV:
    R = pd.concat(rows, ignore_index=True)
    R.to_csv(PROCESSED / "stress_scenarios.csv", index=False)
    pd.concat(decs, ignore_index=True).to_csv(PROCESSED / "stress_forecasts.csv.gz", index=False, compression="gzip")
json.dump(dict(decision_forecast=dm, horizon=hu, thresholds=dict(verify=B["verify"], act=B["act"]), scenarios=summ), open(PROCESSED / "stress_summary.json", "w"), indent=1)

# ---- table and macros -----------------------------------------------------------------------------------------------
L = []
L.append("\\begin{tabular}{@{}llrrrrrr@{}}")
L.append("\\toprule")
L.append("Scenario & Peak & Stations & Station-days $\\geq$VERIFY (flagged) & $\\geq$ACT (flagged at ACT) & Lead to VERIFY, median [range] & Lead to ACT, median [range] & Standing after \\\\")
L.append("\\midrule")
for key, s in summ.items():
    lv = f"{fmt_lead(s['lead_verify_median'])} [{fmt_lead(s['lead_verify_min'])}, {fmt_lead(s['lead_verify_max'])}]"
    la = f"{fmt_lead(s['lead_act_median'])} [{fmt_lead(s['lead_act_min'])}, {fmt_lead(s['lead_act_max'])}]" if s["lead_act_median"] is not None else "--"
    L.append(f"{key}, {s['label']} & 2026 max.\\ $+{s['plus']:.0f}$\\,$^\\circ$F, {s['plateau']} days & {s['n_with_episode']} & {s['n_high']} ({s['hits']}) & {s['n_act']} ({s['act_hits']}) & {lv} & {la} & {s['standing_after']} \\\\")
L.append("\\bottomrule"); L.append("\\end{tabular}")
(TEX / "tab_stress.tex").write_text("\n".join(L) + "\n")
M = [macro("heatstressDecName", {"mean_all": "mean of the twenty-four models", "median_all": "median of the twenty-four models", "champion": "champion", "mix_softmax": "softmax mixture", "mix_invsq": "inverse-squared-error mixture", "mix_top3": "top-three mixture", "comb": "Comb"}.get(dm, dm))]
for key, s in summ.items():
    k = "heatstress" + {"S1": "One", "S2": "Two"}[key]
    M += [macro(k + "Plus", f"{s['plus']:.0f}"), macro(k + "Plateau", s["plateau"]), macro(k + "Start", fmt_day(s["start"])),
          macro(k + "PeakMin", f"{s['peak_min']:.0f}"), macro(k + "PeakMax", f"{s['peak_max']:.0f}"),
          macro(k + "OnsetFirst", fmt_day(s["onset_first"])), macro(k + "Stations", s["n_with_episode"]), macro(k + "High", s["n_high"]), macro(k + "Act", s["n_act"]),
          macro(k + "Hits", s["hits"]), macro(k + "Misses", s["misses"]), macro(k + "Standing", s["standing_after"]),
          macro(k + "LeadMedian", fmt_lead(s["lead_verify_median"])), macro(k + "LeadMin", fmt_lead(s["lead_verify_min"])), macro(k + "LeadMax", fmt_lead(s["lead_verify_max"])),
          macro(k + "Before", s["lead_verify_before"]), macro(k + "On", s["lead_verify_on"]), macro(k + "After", s["lead_verify_after"]),
          macro(k + "ActLeadMedian", fmt_lead(s["lead_act_median"])), macro(k + "ActLeadMin", fmt_lead(s["lead_act_min"])), macro(k + "ActLeadMax", fmt_lead(s["lead_act_max"])),
          macro(k + "ActBefore", s["lead_act_before"]), macro(k + "ActAfter", s["lead_act_after"]), macro(k + "WithAct", s["n_with_act"]),
          macro(k + "FlaggedAct", s["flagged_act"]), macro(k + "ActHits", s["act_hits"]), macro(k + "ActMisses", s["act_misses"]), macro(k + "FlaggedVerify", s["flagged_verify"]),
          macro(k + "NeverAct", s["n_with_act"] - s["flagged_act"]), macro(k + "ActLateMax", (-s["lead_act_min"]) if (s["lead_act_min"] is not None and s["lead_act_min"] < 0) else 0),
          macro(k + "LateMax", (-s["lead_verify_min"]) if (s["lead_verify_min"] is not None and s["lead_verify_min"] < 0) else 0)]
(TEX / "numbers_stress.tex").write_text("% written by code/06_stress_test.py\n" + "\n".join(M) + "\n")
print(json.dumps({k: {kk: v for kk, v in s.items() if kk.startswith(("lead", "hits", "misses", "standing", "n_high", "n_act"))} for k, s in summ.items()}, indent=1))
provenance("code/06_stress_test.py", ["data/processed/stress_scenarios.csv", "data/processed/stress_forecasts.csv.gz", "data/processed/stress_summary.json", "tex/tab_stress.tex", "tex/numbers_stress.tex"])
