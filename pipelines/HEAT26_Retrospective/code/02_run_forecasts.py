"""02_run_forecasts.py -- run the scheme on every location series; skill tables; champion two-day forecasts.

Inputs   data/processed/series_long.csv, locations.csv
Outputs  data/processed/forecasts_all.csv.gz   every as-issued forecast of every model and combination
         data/processed/skill.csv              MALE / MAE / beats / coverage by model and horizon (all locations)
         data/processed/skill_LA.csv           the same over the LA-region locations
         data/processed/champion_counts.csv    how often each model was champion, by horizon
         data/processed/champion_h2.csv        the champion forecast at the decision horizon, one row per (location, target day)
"""
from __future__ import annotations
import time
import pandas as pd
from common import load_config, PROCESSED, provenance
from level_engine import run_engine, skill_table, MODELS, COMBOS

cfg = load_config()
p = cfg["forecast"]
series = pd.read_csv(PROCESSED / "series_long.csv")
locs = pd.read_csv(PROCESSED / "stations.csv").rename(columns={"station": "loc_id"})
t0 = time.time()
df = run_engine(series, p)
print(f"engine: {len(df):,} rows in {time.time()-t0:.0f}s")
df.to_csv(PROCESSED / "forecasts_all.csv.gz", index=False, compression="gzip")

sk = skill_table(df)
sk.to_csv(PROCESSED / "skill.csv", index=False)
la = set(locs.loc_id)
sk_la = skill_table(df[df.loc_id.isin(la)])
sk_la.to_csv(PROCESSED / "skill_LA.csv", index=False)
ch = df[(df.model == "champion") & df.y_obs.notna()].groupby(["h", "chosen"]).size().reset_index(name="n")
ch["share"] = ch.n / ch.groupby("h").n.transform("sum")
ch.to_csv(PROCESSED / "champion_counts.csv", index=False)

hu = p["horizon_used"]
c2 = df[(df.model == "champion") & (df.h == hu) & df.target.notna()].copy()
c2 = c2[["loc_id", "issue", "target", "chosen", "yhat", "lo", "hi", "lo_aci", "hi_aci", "y_obs", "alpha_aci", "n_resolved"]]
c2.to_csv(PROCESSED / "champion_h2.csv", index=False)
ch_all = df[df.model.isin(COMBOS + ["M1"]) & df.target.notna()][["model", "h", "loc_id", "issue", "target", "chosen", "yhat", "lo", "hi", "lo_aci", "hi_aci", "y_obs", "alpha_aci", "n_resolved", "lo50", "hi50", "wis_log"]]
ch_all.to_csv(PROCESSED / "issued_all_h.csv.gz", index=False, compression="gzip")
# the decision layer's forecast: selected out of sample on the warm-up (targets before the analysis window)
import json
A0 = cfg["period"]["analysis"][0]
warm = df[df.target.notna() & (df.target < A0)]
sk_warm = skill_table(warm)
sk_warm.to_csv(PROCESSED / "skill_warmup.csv", index=False)
cands = p["decision_candidates"]
rank = sk_warm[(sk_warm.h == hu) & sk_warm.model.isin(cands)].sort_values("MALE")
dm = p["decision_forecast"] if p["decision_forecast"] != "auto" else rank.iloc[0].model
sel = dict(decision_forecast=dm, rule="auto: lowest MALE at the decision horizon over targets before the analysis window" if p["decision_forecast"] == "auto" else "fixed in config.yaml",
           warmup_end=A0, n_warmup_forecasts=int(rank.iloc[0].n), warmup_ranking=rank[["model", "MALE", "MAE", "cov"]].round(4).to_dict("records"))
json.dump(sel, open(PROCESSED / "decision_selection.json", "w"), indent=1)
dec = ch_all[(ch_all.model == dm) & (ch_all.h == hu)].drop(columns=["model", "h"])
dec.to_csv(PROCESSED / "decision_h2.csv", index=False)
print("decision forecast:", dm, "| warm-up ranking:", ", ".join(f"{r.model} {r.MALE:.3f}" for r in rank.itertuples()))

pd.set_option("display.width", 200)
show = sk[sk.model.isin(["M1", "M4", "M9", "M12", "M13", "champion", "mix_invsq", "median_all", "oracle"])].pivot(index="model", columns="h", values=["MALE", "cov", "cov_aci", "beats"])
print(show.round(3).to_string())
print(ch.pivot(index="chosen", columns="h", values="share").round(2).to_string())
provenance("code/02_run_forecasts.py", ["data/processed/forecasts_all.csv.gz", "data/processed/skill.csv", "data/processed/skill_LA.csv",
                                         "data/processed/champion_counts.csv", "data/processed/champion_h2.csv", "data/processed/issued_all_h.csv.gz", "data/processed/decision_h2.csv", "data/processed/skill_warmup.csv", "data/processed/decision_selection.json"])
