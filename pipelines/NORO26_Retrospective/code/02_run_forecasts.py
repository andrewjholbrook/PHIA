"""02_run_forecasts.py -- run the scheme on every plant's weekly series; skill; the decision forecast two weeks ahead.

Inputs   data/processed/series_long.csv (primary), series_long_pmmov.csv (variant), weekly.csv, plants.csv
Outputs  data/processed/forecasts_all.csv.gz        every as-issued forecast of every model and combination, primary series
         data/processed/forecasts_all_pmmov.csv.gz  the same for the PMMoV-normalised variant
         data/processed/skill.csv, skill_pmmov.csv  MALE / MAE / beats / coverage by model and horizon over the analysis-period targets
         data/processed/skill_selection.csv         the same over the selection year's targets (the year before the analysis period)
         data/processed/champion_counts.csv         how often each model was champion, by horizon (analysis period)
         data/processed/issued_all_h.csv.gz         the combinations and persistence at every horizon
         data/processed/decision_h2.csv             the decision forecast at the decision horizon, one row per (plant, target week)
         data/processed/decision_selection.json
Rules    the decision forecast is the candidate with the lowest mean absolute log error at the decision horizon over the
         selection year's targets, chosen before any analysis-period target is seen; filled weeks are not scored.
"""
from __future__ import annotations
import json
import time
import pandas as pd
from common import load_config, PROCESSED, provenance
from level_engine import run_engine, skill_table, COMBOS

cfg = load_config(); p = cfg["forecast"]; hu = p["horizon_used"]
A0, A1 = cfg["period"]["analysis"]; S0, S1 = cfg["period"]["selection"]
weekly = pd.read_csv(PROCESSED / "weekly.csv")
filled = set(zip(weekly.plant[weekly.filled == 1], weekly.week[weekly.filled == 1]))

def scored(df):
    d = df[df.target.notna() & df.y_obs.notna()].copy()
    return d[~pd.Series(list(zip(d.loc_id, d.target)), index=d.index).isin(filled)]

for tag, fname in [("", "series_long.csv"), ("_pmmov", "series_long_pmmov.csv")]:
    series = pd.read_csv(PROCESSED / fname)
    t0 = time.time(); df = run_engine(series, p, verbose=(tag == "")); print(f"engine{tag}: {len(df):,} rows in {time.time()-t0:.0f}s")
    df.to_csv(PROCESSED / f"forecasts_all{tag}.csv.gz", index=False, compression="gzip")
    sc = scored(df)
    skill_table(sc[(sc.target >= A0) & (sc.target <= A1)]).to_csv(PROCESSED / f"skill{tag}.csv", index=False)
    if tag == "":
        skill_table(sc[(sc.target >= S0) & (sc.target <= S1)]).to_csv(PROCESSED / "skill_selection.csv", index=False)
        ch = sc[(sc.model == "champion") & (sc.target >= A0) & (sc.target <= A1)].groupby(["h", "chosen"]).size().reset_index(name="n")
        ch["share"] = ch.n / ch.groupby("h").n.transform("sum"); ch.to_csv(PROCESSED / "champion_counts.csv", index=False)
        ch_all = df[df.model.isin(COMBOS + ["M1"]) & df.target.notna()][["model", "h", "loc_id", "issue", "target", "chosen", "yhat", "lo", "hi", "lo_aci", "hi_aci", "y_obs", "alpha_aci", "n_resolved", "lo50", "hi50", "wis_log"]]
        ch_all.to_csv(PROCESSED / "issued_all_h.csv.gz", index=False, compression="gzip")
        sk_sel = pd.read_csv(PROCESSED / "skill_selection.csv")
        rank = sk_sel[(sk_sel.h == hu) & sk_sel.model.isin(p["decision_candidates"])].sort_values("MALE")
        dm = p["decision_forecast"] if p["decision_forecast"] != "auto" else rank.iloc[0].model
        sel = dict(decision_forecast=dm, rule="auto: lowest MALE at the decision horizon over the selection year's targets" if p["decision_forecast"] == "auto" else "fixed in config.yaml",
                   selection_window=[S0, S1], n_selection_forecasts=int(rank.iloc[0].n), selection_ranking=rank[["model", "MALE", "MAE", "cov"]].round(4).to_dict("records"))
        json.dump(sel, open(PROCESSED / "decision_selection.json", "w"), indent=1)
        dec = ch_all[(ch_all.model == dm) & (ch_all.h == hu)].drop(columns=["model", "h"]); dec.to_csv(PROCESSED / "decision_h2.csv", index=False)
        print("decision forecast:", dm, "| selection ranking:", ", ".join(f"{r.model} {r.MALE:.3f}" for r in rank.itertuples()))
        pd.set_option("display.width", 200)
        sk = pd.read_csv(PROCESSED / "skill.csv")
        print(sk[sk.model.isin(["M1", "M4", "M6", "M9", "M12", "M13", "champion", "mix_softmax", "median_all", "oracle"])].pivot(index="model", columns="h", values=["MALE", "cov", "beats"]).round(3).to_string())
provenance("code/02_run_forecasts.py", ["data/processed/forecasts_all.csv.gz", "data/processed/forecasts_all_pmmov.csv.gz", "data/processed/skill.csv", "data/processed/skill_pmmov.csv",
                                         "data/processed/skill_selection.csv", "data/processed/champion_counts.csv", "data/processed/issued_all_h.csv.gz",
                                         "data/processed/decision_h2.csv", "data/processed/decision_selection.json"])
