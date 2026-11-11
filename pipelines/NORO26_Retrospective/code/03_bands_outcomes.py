"""03_bands_outcomes.py -- as-issued activity bands, outcomes, windows -> summary.json, tex/numbers.tex.

Inputs   data/processed/weekly.csv, decision_h2.csv, issued_all_h.csv.gz, forecasts_all.csv.gz, skill*.csv, plants.csv, decision_selection.json
Outputs  data/processed/plant_weeks.csv    one row per (plant, target week) of the analysis period: forecast, interval, thresholds
                                           as issued, bands (forecast, escalation, observed), outcome, fixed-threshold bands
         data/processed/windows.csv        the record by window and plant
         data/processed/persistence_weeks.csv  the same rows for the persistence forecast (M1), read by the same rule
         data/processed/episodes_all.csv   the episodes at every plant and who flagged their first week
         data/processed/summary.json, tex/numbers.tex
Rules    at issue week t the VERIFY threshold is the q_verify-th and the ACT threshold the q_act-th percentile of the plant's
         weekly medians over the `lookback_weeks` weeks before t (t excluded; at least `min_history_weeks`); the band of the
         point forecast for t+h and the band of the realised median at t+h are both read against these thresholds; a hit is
         both at VERIFY or above, a false alarm the forecast only, a miss the outcome only, quiet neither. The escalation rule
         lets the upper 80 % bound raise the band one step. Filled weeks are not scored. The persistence forecast (the
         median of the issue week) is read by the same rules against the same thresholds and outcomes; its record is
         the reference for the value of the forecast's flag over persistence.
"""
from __future__ import annotations
import json
import numpy as np
import pandas as pd
from level_engine import MODELS, MODEL_NAMES, CLASSICAL
from common import load_config, PROCESSED, TEX, provenance, outcome, BAND_RANK, fmt_day, fmt_day_year

cfg = load_config(); B = cfg["decision_bands"]; P = cfg["period"]; S = cfg["source"]; hu = cfg["forecast"]["horizon_used"]
A0, A1 = P["analysis"]
weekly = pd.read_csv(PROCESSED / "weekly.csv"); plants = pd.read_csv(PROCESSED / "plants.csv")
dec = pd.read_csv(PROCESSED / "decision_h2.csv"); sel = json.load(open(PROCESSED / "decision_selection.json")); dm = sel["decision_forecast"]
cal = sorted(weekly.week.unique()); widx = {w: i for i, w in enumerate(cal)}
obs = {(r.plant, r.week): r.conc for r in weekly.itertuples()}; filled = {(r.plant, r.week) for r in weekly.itertuples() if r.filled == 1}

def thresholds(plant, issue, lookback=None, min_hist=None):
    lookback = lookback or B["lookback_weeks"]; min_hist = min_hist or B["min_history_weeks"]
    i = widx[issue]; hist = [obs[(plant, cal[j])] for j in range(max(0, i - lookback), i) if (plant, cal[j]) not in filled]
    if len(hist) < min_hist: return np.nan, np.nan
    return float(np.percentile(hist, B["q_verify"])), float(np.percentile(hist, B["q_act"]))

def band(v, tv, ta):
    if np.isnan(tv) or np.isnan(v): return "ROUTINE"
    return "ACT" if v >= ta else "VERIFY" if v >= tv else "ROUTINE"

# fixed thresholds (sensitivity): the plant's percentiles over the two years before the analysis period
fixed = {}
for k in S["plants"]:
    h = [obs[(k, w)] for w in cal if w < A0 and (k, w) not in filled]
    fixed[k] = (float(np.percentile(h, B["q_verify"])), float(np.percentile(h, B["q_act"])))

rows = []
for r in dec.itertuples():
    if not (A0 <= r.target <= A1): continue
    tv, ta = thresholds(r.loc_id, r.issue)
    y = obs.get((r.loc_id, r.target), np.nan); is_filled = (r.loc_id, r.target) in filled
    bf, bo = band(r.yhat, tv, ta), band(y, tv, ta); be = band(r.hi, tv, ta) if not np.isnan(r.hi) else bf
    be = be if BAND_RANK[be] > BAND_RANK[bf] else bf
    if BAND_RANK[be] > BAND_RANK[bf] + 1: be = "VERIFY" if bf == "ROUTINE" else be   # one step at most
    fv, fa = fixed[r.loc_id]
    sv_, sa_ = thresholds(r.loc_id, r.issue, B["short_lookback_weeks"], min(B["min_history_weeks"], B["short_lookback_weeks"]))
    rows.append(dict(plant=r.loc_id, issue=r.issue, target=r.target, yhat=r.yhat, lo=r.lo, hi=r.hi, y_obs=y, thr_verify=tv, thr_act=ta,
                     band_fc=bf, band_esc=be, band_obs=bo, outcome=outcome(bf, bo) if not is_filled else "", outcome_esc=outcome(be, bo) if not is_filled else "",
                     band_fc_fixed=band(r.yhat, fv, fa), band_obs_fixed=band(y, fv, fa), outcome_fixed=outcome(band(r.yhat, fv, fa), band(y, fv, fa)) if not is_filled else "",
                     thr_verify_short=sv_, thr_act_short=sa_, band_fc_short=band(r.yhat, sv_, sa_), band_obs_short=band(y, sv_, sa_),
                     outcome_short=outcome(band(r.yhat, sv_, sa_), band(y, sv_, sa_)) if not is_filled else "",
                     filled=int(is_filled)))
pw = pd.DataFrame(rows).sort_values(["plant", "target"]); pw.to_csv(PROCESSED / "plant_weeks.csv", index=False)
sc = pw[pw.filled == 0]

def record(x):
    oc = x.outcome.value_counts()
    return dict(n=len(x), obs_high=int((x.band_obs != "ROUTINE").sum()), obs_act=int((x.band_obs == "ACT").sum()), flags=int((x.band_fc != "ROUTINE").sum()),
                flags_act=int((x.band_fc == "ACT").sum()), hit=int(oc.get("hit", 0)), false=int(oc.get("false", 0)), miss=int(oc.get("miss", 0)), quiet=int(oc.get("quiet", 0)),
                hit_esc=int((x.outcome_esc == "hit").sum()), false_esc=int((x.outcome_esc == "false").sum()), miss_esc=int((x.outcome_esc == "miss").sum()),
                hit_fixed=int((x.outcome_fixed == "hit").sum()), false_fixed=int((x.outcome_fixed == "false").sum()), miss_fixed=int((x.outcome_fixed == "miss").sum()),
                obs_high_fixed=int((x.band_obs_fixed != "ROUTINE").sum()),
                hit_short=int((x.outcome_short == "hit").sum()), false_short=int((x.outcome_short == "false").sum()), miss_short=int((x.outcome_short == "miss").sum()),
                obs_high_short=int((x.band_obs_short != "ROUTINE").sum()), flags_short=int((x.band_fc_short != "ROUTINE").sum()),
                max_obs=float(x.y_obs.max()), max_obs_week=str(x.loc[x.y_obs.idxmax(), "target"]) if len(x) else "")

# windows by plant
wins = {"world_cup": P["world_cup"], "olympic": P["olympic_2026"], "paralympic": P["paralympic_2026"], "analysis": [A0, A1]}
wrows = []
for wname, (w0, w1) in wins.items():
    for k in S["plants"]:
        x = sc[(sc.plant == k) & (sc.target >= w0) & (sc.target <= w1)]
        d = record(x); d.update(window=wname, plant=k, highest_band_fc=max(x.band_fc, key=lambda b: BAND_RANK[b]) if len(x) else "ROUTINE",
                               highest_band_obs=max(x.band_obs, key=lambda b: BAND_RANK[b]) if len(x) else "ROUTINE"); wrows.append(d)
    x = sc[(sc.target >= w0) & (sc.target <= w1)]; d = record(x); d.update(window=wname, plant="all"); wrows.append(d)
windows = pd.DataFrame(wrows); windows.to_csv(PROCESSED / "windows.csv", index=False)

# skill over the analysis period at the decision horizon
sk = pd.read_csv(PROCESSED / "skill.csv"); skp = pd.read_csv(PROCESSED / "skill_pmmov.csv"); sks = pd.read_csv(PROCESSED / "skill_selection.csv")

def ranking_phrase(ranking, names, nd=3):
    """'the X (0.402), ahead of the Y (0.403), the Z (0.403) and persistence (0.418)' from a selection ranking."""
    def nm(r):
        n = names.get(r["model"], r["model"]); return n if n == "persistence" else "the " + n
    items = [f"{nm(r)} ({r['MALE']:.{nd}f})" for r in ranking]
    head = f"{ranking[0]['MALE']:.{nd}f}"   # the winner's score; its name precedes the phrase in the text
    if len(items) == 1:
        return head
    rest = items[1:]
    return head + ", ahead of " + (", ".join(rest[:-1]) + " and " + rest[-1] if len(rest) > 1 else rest[0])

def champion_family_shares(cc, h, prefix, M, num):
    """Macros: the share of champions at horizon h by family, and the most frequent champion."""
    from level_engine import FAMILY, MODEL_NAMES
    c = cc[cc.h == h].copy(); c["share"] = c.n / c.n.sum()
    out = []
    for fam in ["learner", "classical", "extrapolator", "baseline"]:
        out.append(M(f"{prefix}champShare{fam.capitalize()}", num(100 * c[c.chosen.map(FAMILY) == fam].share.sum())))
    top = c.sort_values("share", ascending=False).iloc[0]
    out.append(M(f"{prefix}champTop", f"{top.chosen} ({MODEL_NAMES[top.chosen]})")); out.append(M(f"{prefix}champTopShare", num(100 * top.share)))
    return out

def sv(frame, model, h, col):
    r = frame[(frame.model == model) & (frame.h == h)]; return float(r[col].iloc[0]) if len(r) else float("nan")
focus = S["focus_plant"]; fx = sc[sc.plant == focus]; fr = record(fx)
la = sc[sc.plant.isin(S["la_plants"])]; lr = record(la); allr = record(sc)
meta = json.load(open(PROCESSED / "series_meta.json"))
# the episodes of the focus plant: runs of weeks at or above VERIFY (observed), with the first flagged week
eps = []; run = []
for r in fx.sort_values("target").itertuples():
    if r.band_obs != "ROUTINE": run.append(r)
    elif run: eps.append(run); run = []
if run: eps.append(run)
ep_rows = [dict(start=e[0].target, end=e[-1].target, weeks=len(e), peak=max(x.y_obs for x in e), flagged_first=int(e[0].band_fc != "ROUTINE"),
                flagged_any=int(any(x.band_fc != "ROUTINE" for x in e))) for e in eps]
episodes = pd.DataFrame(ep_rows); episodes.to_csv(PROCESSED / "episodes_focus.csv", index=False)
ep_long = [e for e in ep_rows if e["weeks"] >= 2]; ep_short = [e for e in ep_rows if e["weeks"] == 1]

# ---- the flag of the persistence forecast (M1) at the decision horizon ------------------------------------------------
# Persistence forecasts week t+h by the median of the issue week t. flag_rows applies the rule of the loop above (thresholds
# as issued, band of the point forecast, escalation by the upper 80 % bound, one step at most) to any issued forecast; it is
# checked on the decision forecast, whose record it must reproduce, and then read on persistence.
def flag_rows(frame):
    out = []
    for r in frame.itertuples():
        if not (A0 <= r.target <= A1): continue
        tv, ta = thresholds(r.loc_id, r.issue)
        y = obs.get((r.loc_id, r.target), np.nan); is_filled = (r.loc_id, r.target) in filled
        bf, bo = band(r.yhat, tv, ta), band(y, tv, ta); be = band(r.hi, tv, ta) if not np.isnan(r.hi) else bf
        be = be if BAND_RANK[be] > BAND_RANK[bf] else bf
        if BAND_RANK[be] > BAND_RANK[bf] + 1: be = "VERIFY" if bf == "ROUTINE" else be   # one step at most
        out.append(dict(plant=r.loc_id, issue=r.issue, target=r.target, yhat=r.yhat, lo=r.lo, hi=r.hi, y_obs=y, thr_verify=tv, thr_act=ta, band_fc=bf, band_esc=be, band_obs=bo,
                        outcome=outcome(bf, bo) if not is_filled else "", outcome_esc=outcome(be, bo) if not is_filled else "", filled=int(is_filled)))
    return pd.DataFrame(out).sort_values(["plant", "target"])
def flag_record(x):
    return dict(hit=int((x.outcome == "hit").sum()), false=int((x.outcome == "false").sum()), miss=int((x.outcome == "miss").sum()), quiet=int((x.outcome == "quiet").sum()),
                hit_esc=int((x.outcome_esc == "hit").sum()), false_esc=int((x.outcome_esc == "false").sum()), miss_esc=int((x.outcome_esc == "miss").sum()))
issued = pd.read_csv(PROCESSED / "issued_all_h.csv.gz"); issued = issued[issued.h == hu]
_chk = flag_rows(issued[issued.model == dm]); _chk = flag_record(_chk[_chk.filled == 0]); _all = record(sc)
assert all(_chk[k] == _all[k] for k in _chk), ("flag_rows does not reproduce the decision record", _chk, _all)
pp = flag_rows(issued[issued.model == "M1"]); pp.to_csv(PROCESSED / "persistence_weeks.csv", index=False)
ps = pp[pp.filled == 0]
assert len(ps) == len(sc) and int((ps.band_obs != "ROUTINE").sum()) == int((sc.band_obs != "ROUTINE").sum())
pers_rec = {"all": flag_record(ps), "la": flag_record(ps[ps.plant.isin(S["la_plants"])]), "focus": flag_record(ps[ps.plant == focus])}
_pflag = {(r.plant, r.target): r.band_fc for r in ps.itertuples()}
pers_first = {e["start"]: int(_pflag.get((focus, e["start"]), "ROUTINE") != "ROUTINE") for e in ep_rows}   # by first week of the episode
# episodes at every plant (runs of scored weeks at or above VERIFY) and who flagged their first week: the forecast, persistence
# (the level of the issue week was already at or above the threshold of that issue), or the forecast alone. The last is the
# number of onsets the forecast anticipated beyond persistence.
ep_all = []
for k in S["plants"]:
    run = []
    for r in sc[sc.plant == k].sort_values("target").itertuples():
        if r.band_obs != "ROUTINE": run.append(r)
        elif run: ep_all.append((k, run)); run = []
    if run: ep_all.append((k, run))
ep_all = pd.DataFrame([dict(plant=k, start=e[0].target, end=e[-1].target, weeks=len(e), flagged_first=int(e[0].band_fc != "ROUTINE"),
                            pers_flagged_first=int(_pflag.get((k, e[0].target), "ROUTINE") != "ROUTINE"), at_period_start=int(e[0].target == sc[sc.plant == k].target.min()))
                       for k, e in ep_all])
ep_all.to_csv(PROCESSED / "episodes_all.csv", index=False)
assert (ep_all[ep_all.plant == focus].flagged_first.to_numpy() == episodes.flagged_first.to_numpy()).all()
_fo = ep_all[(ep_all.flagged_first == 1) & (ep_all.pers_flagged_first == 0)]
ep_counts = dict(n=len(ep_all), flagged_first=int(ep_all.flagged_first.sum()), pers_flagged_first=int(ep_all.pers_flagged_first.sum()), flagged_first_not_pers=len(_fo),
                 at_period_start=int(ep_all.at_period_start.sum()), flagged_first_at_period_start=int((ep_all.flagged_first & ep_all.at_period_start).sum()),
                 long=int((ep_all.weeks >= 2).sum()), long_flagged_first=int(ep_all[ep_all.weeks >= 2].flagged_first.sum()),
                 long_pers_flagged_first=int(ep_all[ep_all.weeks >= 2].pers_flagged_first.sum()))
longest = max(ep_rows, key=lambda e: e["weeks"]) if ep_rows else None

summ = dict(n_plants=meta["n_plants"], n_samples=meta["n_samples"], n_weeks=meta["n_weeks"], first_sample=meta["first_sample"], last_sample=meta["last_sample"],
            calendar=[meta["calendar_start"], meta["calendar_end"]], analysis=[A0, A1], filled_weeks=meta["filled_weeks"], below_lod=meta["below_lod"],
            decision_forecast=dm, decision_name=cfg["forecast"]["decision_names"][dm], selection=sel,
            dec_male=sv(sk, dm, hu, "MALE"), pers_male=sv(sk, "M1", hu, "MALE"), champ_male=sv(sk, "champion", hu, "MALE"), oracle_male=sv(sk, "oracle", hu, "MALE"),
            dec_cov=sv(sk, dm, hu, "cov") * 100, dec_cov_aci=sv(sk, dm, hu, "cov_aci") * 100, dec_beats=sv(sk, dm, hu, "beats") * 100,
            dec_male_h1=sv(sk, dm, 1, "MALE"), pers_male_h1=sv(sk, "M1", 1, "MALE"), dec_male_h3=sv(sk, dm, 3, "MALE"), pers_male_h3=sv(sk, "M1", 3, "MALE"),
            dec_male_pmmov=sv(skp, dm, hu, "MALE"), pers_male_pmmov=sv(skp, "M1", hu, "MALE"),
            n_forecasts=int(sv(sk, "M1", hu, "n")), gain_pct=100 * (1 - sv(sk, dm, hu, "MALE") / sv(sk, "M1", hu, "MALE")),
            all=allr, la=lr, focus=fr, focus_plant=focus, focus_name=S["plants"][focus]["name"], focus_episodes=len(ep_rows),
            focus_episodes_flagged_first=int(sum(e["flagged_first"] for e in ep_rows)), focus_episodes_flagged_any=int(sum(e["flagged_any"] for e in ep_rows)),
            windows={w: windows[(windows.window == w) & (windows.plant == "all")].iloc[0].to_dict() for w in wins},
            windows_la={w: windows[(windows.window == w) & (windows.plant.isin(S["la_plants"]))].agg({"obs_high": "sum", "flags": "sum", "hit": "sum", "false": "sum", "miss": "sum", "n": "sum"}).to_dict() for w in wins},
            fixed_thresholds={k: dict(verify=v[0], act=v[1]) for k, v in fixed.items()}, persistence=pers_rec,
            focus_episodes_pers_flagged_first=int(sum(pers_first.values())), episodes_all=ep_counts)
json.dump(summ, open(PROCESSED / "summary.json", "w"), indent=1, default=str)

def m(name, val): return f"\\newcommand{{\\{name}}}{{{val}}}\n"
def num(x, nd=0):
    if isinstance(x, float) and np.isnan(x): return "--"
    return f"{x:,.{nd}f}" if nd else f"{int(round(x)):,}"
WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"]
def word(x): x = int(round(x)); return WORDS[x] if 0 <= x < len(WORDS) else f"{x:,}"
L = ["% generated by code/03_bands_outcomes.py -- do not edit\n"]
L.append(m("noronPlants", summ["n_plants"])); L.append(m("noronPlantsWord", word(summ["n_plants"]))); L.append(m("noronSamples", num(summ["n_samples"])))
L.append(m("noronWeeks", summ["n_weeks"])); L.append(m("norofirstSample", fmt_day_year(summ["first_sample"]))); L.append(m("norolastSample", fmt_day_year(summ["last_sample"])))
L.append(m("norofirstWeek", fmt_day_year(A0))); L.append(m("norolastWeek", fmt_day_year(A1))); L.append(m("norocalStart", fmt_day_year(meta["calendar_start"])))
L.append(m("norofilledWeeks", summ["filled_weeks"])); L.append(m("norobelowLOD", summ["below_lod"]))
L.append(m("norohorizonUsed", hu)); L.append(m("norodecKey", dm)); L.append(m("norodecName", summ["decision_name"]))
L.append(m("norodecMALE", num(summ["dec_male"], 2))); L.append(m("noropersMALE", num(summ["pers_male"], 2))); L.append(m("norochampMALE", num(summ["champ_male"], 2)))
L.append(m("norooracleMALE", num(summ["oracle_male"], 2))); L.append(m("norodecCov", num(summ["dec_cov"]))); L.append(m("norodecCovACI", num(summ["dec_cov_aci"])))
L.append(m("norodecBeats", num(summ["dec_beats"]))); L.append(m("norodecGainPct", num(summ["gain_pct"])))
L.append(m("norodecMALEhOne", num(summ["dec_male_h1"], 2))); L.append(m("noropersMALEhOne", num(summ["pers_male_h1"], 2)))
L.append(m("norodecMALEhThree", num(summ["dec_male_h3"], 2))); L.append(m("noropersMALEhThree", num(summ["pers_male_h3"], 2)))
L.append(m("norodecMALEpmmov", num(summ["dec_male_pmmov"], 2))); L.append(m("noropersMALEpmmov", num(summ["pers_male_pmmov"], 2)))
L.append(m("noronModels", len(MODELS))); L.append(m("noronModelsWord", "twenty-four"))
L.append(m("noroselectionRanking", ranking_phrase(sel["selection_ranking"], cfg["forecast"]["decision_names"])))
L.append(m("noroselectionN", num(sel["n_selection_forecasts"])))
L += champion_family_shares(pd.read_csv(PROCESSED / "champion_counts.csv"), hu, "noro", m, num)
L.append(m("norodecRelWIS", num(sv(sk, dm, hu, "relWIS"), 2))); L.append(m("norodecCovFifty", num(sv(sk, dm, hu, "cov50") * 100)))
L.append(m("norochampRelWIS", num(sv(sk, "champion", hu, "relWIS"), 2))); L.append(m("noromedianMALE", num(sv(sk, "median_all", hu, "MALE"), 2))); L.append(m("noromeanMALE", num(sv(sk, "mean_all", hu, "MALE"), 2)))
L.append(m("norocombMALE", num(sv(sk, "comb", hu, "MALE"), 2))); L.append(m("noroseasonalNaiveMALE", num(sv(sk, "M15", hu, "MALE"), 2)))
_single = sk[(sk.h == hu) & sk.model.isin(MODELS)].sort_values("MALE").iloc[0]
L.append(m("norobestSingle", f"{_single.model} ({MODEL_NAMES[_single.model]})")); L.append(m("norobestSingleMALE", num(_single.MALE, 2)))
_cl = sk[(sk.h == hu) & sk.model.isin(CLASSICAL)].sort_values("MALE").iloc[0]
L.append(m("norobestClassical", f"{_cl.model} ({MODEL_NAMES[_cl.model]})")); L.append(m("norobestClassicalMALE", num(_cl.MALE, 2)))
L.append(m("noronForecasts", num(summ["n_forecasts"])))
for pre, rec in [("noroall", allr), ("norola", lr), ("norofocus", fr)]:
    L.append(m(pre + "Weeks", num(rec["n"]))); L.append(m(pre + "ObsHigh", num(rec["obs_high"]))); L.append(m(pre + "ObsAct", num(rec["obs_act"])))
    L.append(m(pre + "FlagWeeks", num(rec["flags"]))); L.append(m(pre + "ActWeeks", num(rec["flags_act"])))
    L.append(m(pre + "Hits", num(rec["hit"]))); L.append(m(pre + "False", num(rec["false"]))); L.append(m(pre + "Misses", num(rec["miss"]))); L.append(m(pre + "Quiet", num(rec["quiet"])))
    L.append(m(pre + "HitsEsc", num(rec["hit_esc"]))); L.append(m(pre + "FalseEsc", num(rec["false_esc"]))); L.append(m(pre + "MissesEsc", num(rec["miss_esc"])))
    L.append(m(pre + "HitsFixed", num(rec["hit_fixed"]))); L.append(m(pre + "FalseFixed", num(rec["false_fixed"]))); L.append(m(pre + "MissesFixed", num(rec["miss_fixed"])))
    L.append(m(pre + "ObsHighFixed", num(rec["obs_high_fixed"])))
    L.append(m(pre + "HitsShort", num(rec["hit_short"]))); L.append(m(pre + "FalseShort", num(rec["false_short"]))); L.append(m(pre + "MissesShort", num(rec["miss_short"])))
    L.append(m(pre + "ObsHighShort", num(rec["obs_high_short"]))); L.append(m(pre + "FlagsShort", num(rec["flags_short"])))
    for k in ["obs_high", "flags", "hit", "false", "miss"]:
        L.append(m(pre + "".join(w.capitalize() for w in k.split("_")) + "Word", word(rec[k])))
L.append(m("norofocusPlant", summ["focus_name"])); L.append(m("norofocusPeak", num(fr["max_obs"]))); L.append(m("norofocusPeakWeek", fmt_day_year(fr["max_obs_week"])))
L.append(m("norofocusPeakM", num(fr["max_obs"] / 1e6, 0)))
L.append(m("norofocusEpisodes", summ["focus_episodes"])); L.append(m("norofocusEpisodesWord", word(summ["focus_episodes"])))
L.append(m("norofocusEpisodesFlaggedFirst", summ["focus_episodes_flagged_first"])); L.append(m("norofocusEpisodesFlaggedFirstWord", word(summ["focus_episodes_flagged_first"])))
L.append(m("norofocusEpisodesFlaggedAny", summ["focus_episodes_flagged_any"])); L.append(m("norofocusEpisodesFlaggedAnyWord", word(summ["focus_episodes_flagged_any"])))
L.append(m("norofocusEpisodesLong", len(ep_long))); L.append(m("norofocusEpisodesLongWord", word(len(ep_long))))
L.append(m("norofocusEpisodesLongFlaggedFirst", sum(e["flagged_first"] for e in ep_long))); L.append(m("norofocusEpisodesLongFlaggedFirstWord", word(sum(e["flagged_first"] for e in ep_long))))
L.append(m("norofocusEpisodesShort", len(ep_short))); L.append(m("norofocusEpisodesShortWord", word(len(ep_short))))
L.append(m("norofocusEpisodesShortFlaggedFirst", sum(e["flagged_first"] for e in ep_short))); L.append(m("norofocusEpisodesShortFlaggedFirstWord", word(sum(e["flagged_first"] for e in ep_short))))
if longest:
    L.append(m("norofocusLongestWeeks", longest["weeks"])); L.append(m("norofocusLongestWeeksWord", word(longest["weeks"]))); L.append(m("norofocusLongestStart", fmt_day_year(longest["start"])))
for e in ep_long: L.append("% long episode: " + json.dumps(e, default=str) + "\n")
# the three Games windows together
_in_games = sc.target.apply(lambda t: any(w0 <= t <= w1 for w0, w1 in [P["world_cup"], P["olympic_2026"], P["paralympic_2026"]]))
_gr = record(sc[_in_games])   # the union of the three windows' weeks (the World Cup and Olympic weeks overlap on one week)
gw = {k: _gr[k] for k in ["n", "obs_high", "flags", "hit", "false", "miss", "obs_high_short", "flags_short", "hit_short", "false_short", "miss_short"]}
summ["games_union"] = gw; json.dump(summ, open(PROCESSED / "summary.json", "w"), indent=1, default=str)
def word0(x): return "none" if int(round(x)) == 0 else word(x)
for k, v in gw.items():
    K = "".join(x.capitalize() for x in k.split("_")); L.append(m("noroGames" + K, num(v))); L.append(m("noroGames" + K + "Word", word0(v)))
# the Games weeks under the preceding-quarter rule, as phrases (a count of zero reads "no" before a noun)
def wordno(x): return "no" if int(round(x)) == 0 else word(x)
L.append(m("noroGamesObsHighShortNoun", wordno(gw["obs_high_short"]))); L.append(m("noroGamesFlagsShortNoun", wordno(gw["flags_short"]))); L.append(m("noroGamesFalseShortNoun", wordno(gw["false_short"])))
_names = {k: v["short"] for k, v in S["plants"].items()}
_g = sc[_in_games]
_rise = _g[_g.band_obs_short != "ROUTINE"].sort_values("target")
_rise_txt = "; ".join(f"at {_names[r.plant]} in the week of {fmt_day_year(r.target)}, {r.y_obs/1e6:.1f} million against a threshold of {r.thr_verify_short/1e6:.1f} million, which the forecast, at {r.yhat/1e6:.1f} million, " + ("flagged" if r.outcome_short == "hit" else "missed") for r in _rise.itertuples())
_false = _g[_g.outcome_short == "false"].sort_values("target")
_false_txt = "; ".join(f"at {_names[r.plant]} in the week of {fmt_day_year(r.target)}, {r.yhat/1e6:.1f} million forecast against a threshold of {r.thr_verify_short/1e6:.1f} million with {r.y_obs/1e6:.1f} million observed" for r in _false.itertuples())
L.append(m("noroGamesShortRiseText", _rise_txt if _rise_txt else "none")); L.append(m("noroGamesShortFalseText", _false_txt if _false_txt else "none"))
for w in ["world_cup", "olympic", "paralympic"]:
    W = "".join(x.capitalize() for x in w.split("_")); d = summ["windows"][w]
    for k in ["obs_high", "flags", "obs_high_short", "flags_short", "hit_short", "false_short", "miss_short"]:
        L.append(m("noro" + W + "".join(x.capitalize() for x in k.split("_")) + "Word", word0(d[k])))
for w in ["world_cup", "olympic", "paralympic"]:
    W = "".join(x.capitalize() for x in w.split("_")); d = summ["windows"][w]; dl = summ["windows_la"][w]
    for k in ["n", "obs_high", "obs_act", "flags", "hit", "false", "miss", "obs_high_short", "flags_short", "hit_short", "false_short", "miss_short"]:
        L.append(m("noro" + W + "".join(x.capitalize() for x in k.split("_")), num(d[k])))
    for k in ["n", "obs_high", "flags", "hit", "false", "miss"]:
        L.append(m("noro" + W + "LA" + "".join(x.capitalize() for x in k.split("_")), num(dl[k])))
    L.append(m("noro" + W + "MaxObsM", num(d["max_obs"] / 1e6, 1)))
L.append(m("noroqVerify", B["q_verify"])); L.append(m("noroqAct", B["q_act"])); L.append(m("norolookbackWeeks", B["lookback_weeks"])); L.append(m("noroshortLookbackWeeks", B["short_lookback_weeks"]))
L.append(m("norodataStatus", "REAL")); L.append(m("norosyntheticNote", ""))
# the record of the persistence flag (appended, so that the lines above are those of the earlier releases)
for pre, rec in [("noroall", pers_rec["all"]), ("norola", pers_rec["la"]), ("norofocus", pers_rec["focus"])]:
    L.append(m(pre + "PersHits", num(rec["hit"]))); L.append(m(pre + "PersFalse", num(rec["false"]))); L.append(m(pre + "PersMisses", num(rec["miss"]))); L.append(m(pre + "PersQuiet", num(rec["quiet"])))
    L.append(m(pre + "PersHitsEsc", num(rec["hit_esc"]))); L.append(m(pre + "PersFalseEsc", num(rec["false_esc"]))); L.append(m(pre + "PersMissesEsc", num(rec["miss_esc"])))
for nm, es in [("norofocusEpisodes", ep_rows), ("norofocusEpisodesLong", ep_long), ("norofocusEpisodesShort", ep_short)]:
    _n = sum(pers_first[e["start"]] for e in es); L.append(m(nm + "PersFlaggedFirst", _n)); L.append(m(nm + "PersFlaggedFirstWord", word0(_n)))
for k, v in ep_counts.items():
    K = "noroallEpisodes" + ("" if k == "n" else "".join(x.capitalize() for x in k.split("_")))
    L.append(m(K, v)); L.append(m(K + "Word", word0(v)))
open(TEX / "numbers.tex", "w").write("".join(L))
print(json.dumps({k: v for k, v in summ.items() if k not in ("selection", "windows", "windows_la", "fixed_thresholds")}, indent=1, default=str))
print(windows[windows.plant == "all"].to_string()); print(episodes.to_string())
provenance("code/03_bands_outcomes.py", ["data/processed/plant_weeks.csv", "data/processed/windows.csv", "data/processed/summary.json", "tex/numbers.tex", "data/processed/episodes_focus.csv", "data/processed/persistence_weeks.csv",
                                         "data/processed/episodes_all.csv"])
