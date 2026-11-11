"""03_events_bands.py -- decision bands, outcomes, events, LA28 venue-days, episodes and advisories -> numbers.

Inputs   data/processed/decision_h2.csv (the configured decision forecast at the decision horizon), issued_all_h.csv.gz, locations.csv, sites.csv, venues.csv, series_long.csv
         data/external/events_summer_2026.csv, advisories_2026.csv
Outputs  data/processed/location_days.csv   every LA-region location x target day at the decision horizon: forecast, bands, outcome
         data/processed/event_forecasts.csv  one row per event-day
         data/processed/games_venue_days.csv LA28 outdoor and covered venues x Games-window days (2026 calendar)
         data/processed/episode_summary.csv  the advisory episodes
         data/processed/summary.json
         tex/numbers.tex
Decision rule (primary): the band of the point forecast of the configured decision forecast (config: forecast.decision_forecast).
Sensitivity ('escalation rule'): if the upper 80 % bound reaches the next band, the band is raised one step.
Outcome: hit (forecast and outcome both >= VERIFY), false alarm (forecast only), miss (outcome only), quiet.
The same scoring is written for every issued combination and for persistence (M1) at every horizon (horizon_outcomes.csv);
the persistence record at the decision horizon is the reference for the value of the forecast's flag over persistence.
"""
from __future__ import annotations
import datetime as dt
import json
import numpy as np
import pandas as pd
from common import load_config, path, PROCESSED, TEX, band_of, BAND_RANK, category_of, fmt_day, fmt_day_short, provenance

cfg = load_config()
B = cfg["decision_bands"]
hu = cfg["forecast"]["horizon_used"]
locs = pd.read_csv(PROCESSED / "locations.csv")
sites = pd.read_csv(PROCESSED / "sites.csv")
ven = pd.read_csv(PROCESSED / "venues.csv")
ven["paralympic"] = ven["paralympic"].fillna("")
series = pd.read_csv(PROCESSED / "series_long.csv")
c2 = pd.read_csv(PROCESSED / "decision_h2.csv")
SEL = json.load(open(PROCESSED / "decision_selection.json"))
DM = SEL["decision_forecast"]; DMNAME = cfg["forecast"]["decision_names"][DM]
la_locs = locs[locs.region == "LA"].copy()
LA = set(la_locs.loc_id)


def fc_band(row):
    b = band_of(row.yhat, cfg)
    if B["upper_bound_may_raise"] and np.isfinite(row.hi):
        bu = band_of(row.hi, cfg)
        if BAND_RANK[bu] > BAND_RANK[b]:
            b = list(BAND_RANK)[BAND_RANK[b] + 1]
    return b


def outcome(fb, ob):
    f, o = BAND_RANK[fb] >= 1, BAND_RANK[ob] >= 1
    return "hit" if (f and o) else "false alarm" if f else "miss" if o else "quiet"


A0, A1 = cfg["period"]["analysis"]
WINDOWS = cfg["period"]["analysis_windows"]
def in_window(d):
    d = pd.Series(d) if not isinstance(d, pd.Series) else d
    m = pd.Series(False, index=d.index)
    for w0, w1 in WINDOWS:
        m |= (d >= w0) & (d <= w1)
    return m

# ---- location-days at the decision horizon, inside the analysis window ------------------------------------
c2 = c2[in_window(c2.target)]
ld = c2.merge(locs[["loc_id", "label", "region", "any_outdoor", "any_venue"]], on="loc_id")
ld["band_fc"] = ld.yhat.map(lambda v: band_of(v, cfg))      # primary: the point forecast's band
ld["band_esc"] = ld.apply(fc_band, axis=1)                   # sensitivity: the upper bound may raise it one step
ld["band_obs"] = ld.y_obs.map(lambda v: band_of(v, cfg))
ld["outcome"] = [outcome(f, o) for f, o in zip(ld.band_fc, ld.band_obs)]
ld["outcome_esc"] = [outcome(f, o) for f, o in zip(ld.band_esc, ld.band_obs)]
ld.to_csv(PROCESSED / "location_days.csv", index=False)
ldLA = ld[ld.region == "LA"].copy()

# ---- the observed series summary (analysis window, LA) ---------------------------------------------------------
series_all = series.copy()
series = series[in_window(series.date)]
obsLA = series[series.loc_id.isin(LA)].merge(locs[["loc_id", "label"]], on="loc_id")
obsLA["band_obs"] = obsLA.aqi.map(lambda v: band_of(v, cfg))
obsLA["category"] = obsLA.aqi.map(category_of)
n_locdays = len(obsLA)
n_usg_obs = int((obsLA.aqi >= B["verify"]).sum())
n_act_obs = int((obsLA.aqi >= B["act"]).sum())
cat_share = obsLA.category.value_counts(normalize=True).to_dict()
imax = obsLA.aqi.idxmax()
max_row = obsLA.loc[imax]
usg_days = sorted(obsLA.loc[obsLA.aqi >= B["verify"], "date"].unique())
usg_locs = obsLA.loc[obsLA.aqi >= B["verify"]].groupby("label").size().sort_values(ascending=False)
wc0, wc1 = cfg["period"]["world_cup"]
g0, g1 = cfg["period"]["games_window_2026"]
p0, p1 = cfg["period"]["paralympic_window_2026"]
tw0, tw1 = cfg["period"]["la28_travel_window_2026"]
in_wc = (obsLA.date >= wc0) & (obsLA.date <= wc1)
in_g = (obsLA.date >= g0) & (obsLA.date <= g1)
in_p = (obsLA.date >= p0) & (obsLA.date <= p1)
in_tw = (obsLA.date >= tw0) & (obsLA.date <= tw1)
n_usg_wc = int((obsLA.aqi[in_wc] >= B["verify"]).sum())
n_usg_g = int((obsLA.aqi[in_g] >= B["verify"]).sum()); n_usg_p = int((obsLA.aqi[in_p] >= B["verify"]).sum())
max_g = obsLA[in_g].aqi.max(); max_g_row = obsLA[in_g].loc[obsLA[in_g].aqi.idxmax()]
max_p = obsLA[in_p].aqi.max(); max_p_row = obsLA[in_p].loc[obsLA[in_p].aqi.idxmax()]
max_tw = obsLA[in_tw].aqi.max()
n_locdays_p = int(in_p.sum()); n_locdays_g = int(in_g.sum())
# venue-days (45 LA venues x 123 days) for the text
venLA = ven[ven.region == "LA"]
vd = series.merge(venLA[["venue_id", "loc_id", "name"]], on="loc_id")
n_venue_days = len(vd); n_venue_days_usg = int((vd.aqi >= B["verify"]).sum()); n_venue_days_act = int((vd.aqi >= B["act"]).sum())
n_venues_usg = int(vd.loc[vd.aqi >= B["verify"], "venue_id"].nunique())

# ---- standing-alert cost over all LA location-days at the decision horizon ----------------------------
flag = ldLA.band_fc.isin(["VERIFY", "ACT"])
oc = ldLA.outcome.value_counts().to_dict()
oce = ldLA.outcome_esc.value_counts().to_dict()
flag_days = sorted(ldLA.loc[flag, "target"].unique())
flag_by_day = ldLA[flag].groupby("target").size()

# ---- events -----------------------------------------------------------------------------------------------
ev = pd.read_csv(path(cfg["sites"]["events_csv"]))
ev_all_n = len(ev)
ev = ev[in_window(ev.date)].copy()
ev = ev.merge(sites[["site_id", "loc_id", "lat", "lon"]], on="site_id", how="left")
assert ev.loc_id.notna().all()
ev = ev.merge(ldLA[["loc_id", "target", "issue", "yhat", "lo", "hi", "y_obs", "band_fc", "band_esc", "band_obs", "outcome", "outcome_esc", "label"]],
              left_on=["loc_id", "date"], right_on=["loc_id", "target"], how="left")
obs_all = series.rename(columns={"aqi": "aqi_obs_all"})
ev = ev.merge(obs_all, on=["loc_id", "date"], how="left")
ev["scored"] = ev.yhat.notna()
ev.to_csv(PROCESSED / "event_forecasts.csv", index=False)
evs = ev[ev.scored]
ev_oc = evs.outcome.value_counts().to_dict()
ev_usg = ev[ev.aqi_obs_all >= B["verify"]]
ev_flagged = evs[evs.band_fc.isin(["VERIFY", "ACT"])]
ev_flagged_esc = evs[evs.band_esc.isin(["VERIFY", "ACT"])]
ev_max = ev.loc[ev.aqi_obs_all.idxmax()]

# ---- LA28 venues over the Games window (2026 calendar) ----------------------------------------------------
def venue_days(frame, w0, w1, label):
    g = frame[(frame.target >= w0) & (frame.target <= w1)]
    out = g.groupby(["venue_id", "name", "setting", "paralympic"]).agg(days=("target", "size"), verify=("band_fc", lambda s: int((s == "VERIFY").sum())),
                                                                  act=("band_fc", lambda s: int((s == "ACT").sum())), esc=("band_esc", lambda s: int((s != "ROUTINE").sum())),
                                                                  obs_usg=("band_obs", lambda s: int((s != "ROUTINE").sum())), max_fc=("yhat", "max"), max_obs=("y_obs", "max")).reset_index()
    out["window"] = label
    return out
gv_all = venLA[venLA.setting.isin(["outdoor", "covered"])].merge(ldLA[["loc_id", "target", "yhat", "y_obs", "band_fc", "band_esc", "band_obs"]], on="loc_id")
games = venue_days(gv_all, g0, g1, "Olympic").sort_values("max_obs", ascending=False)
para_ven = venLA[venLA.setting.isin(["outdoor", "covered"]) & (venLA.paralympic != "")]
paragames = venue_days(gv_all[gv_all.venue_id.isin(para_ven.venue_id)], p0, p1, "Paralympic").sort_values("max_obs", ascending=False)
games.to_csv(PROCESSED / "games_venue_days.csv", index=False)
paragames.to_csv(PROCESSED / "paralympic_venue_days.csv", index=False)
pd.concat([games, paragames]).to_csv(PROCESSED / "venue_days_both_windows.csv", index=False)

# ---- episodes and advisories ---------------------------------------------------------------------------------
adv = pd.read_csv(path(cfg["sites"]["advisories_csv"]))
ep_rows = []
for _, a in adv.iterrows():
    w = ldLA[(ldLA.target >= a.start) & (ldLA.target <= a.end)]
    o = obsLA[(obsLA.date >= a.start) & (obsLA.date <= a.end)]
    usg_obs_ld = int((o.aqi >= B["verify"]).sum())
    first_usg = o.loc[o.aqi >= B["verify"], "date"].min() if usg_obs_ld else None
    wf = w[w.band_fc.isin(["VERIFY", "ACT"])]
    wfe = w[w.band_esc.isin(["VERIFY", "ACT"])]
    first_flag_target = wf.target.min() if len(wf) else None
    first_flag_issue = wf.loc[wf.target == first_flag_target, "issue"].min() if len(wf) else None
    e_in = ev[(ev.date >= a.start) & (ev.date <= a.end)]
    ep_rows.append(dict(episode_id=a.episode_id, episode=a.episode, start=a.start, end=a.end, advisory_issued=a.advisory_issued,
                        advisory_title=a.advisory_title, max_obs=float(o.aqi.max()), max_obs_loc=o.loc[o.aqi.idxmax(), "label"], max_obs_day=o.loc[o.aqi.idxmax(), "date"],
                        locdays_usg_obs=usg_obs_ld, locdays_usg_fc=int(len(wf)), locdays_usg_esc=int(len(wfe)), first_usg_day=first_usg, first_flag_target=first_flag_target, first_flag_issue=first_flag_issue,
                        hits=int((w.outcome == "hit").sum()), false_alarms=int((w.outcome == "false alarm").sum()), misses=int((w.outcome == "miss").sum()),
                        events=int(len(e_in)), events_flagged=int(e_in.band_fc.isin(["VERIFY", "ACT"]).sum()), events_usg=int((e_in.aqi_obs_all >= B["verify"]).sum()),
                        lead_advisory_vs_first_usg_days=(dt.date.fromisoformat(first_usg) - dt.date.fromisoformat(a.advisory_issued)).days if first_usg else None,
                        lead_fc_vs_first_usg_days=(dt.date.fromisoformat(first_usg) - dt.date.fromisoformat(first_flag_issue)).days if (first_usg and first_flag_issue) else None))
eps = pd.DataFrame(ep_rows)
eps.to_csv(PROCESSED / "episode_summary.csv", index=False)

# ---- the same scoring at the other horizons (champion and persistence), for the SI --------------------------
hz = pd.read_csv(PROCESSED / "issued_all_h.csv.gz")
hz = hz[hz.loc_id.isin(LA) & in_window(hz.target)].merge(locs[["loc_id", "label"]], on="loc_id")
hz["band_fc"] = hz.yhat.map(lambda v: band_of(v, cfg))
hz["band_esc"] = hz.apply(fc_band, axis=1)
hz["band_obs"] = hz.y_obs.map(lambda v: band_of(v, cfg))
hz["outcome"] = [outcome(f, o) for f, o in zip(hz.band_fc, hz.band_obs)]
hz["outcome_esc"] = [outcome(f, o) for f, o in zip(hz.band_esc, hz.band_obs)]
hz.to_csv(PROCESSED / "location_days_all_h.csv", index=False)
horizon_rows = []
for (m, h), g in hz.groupby(["model", "h"]):
    o = g.outcome.value_counts().to_dict(); oe = g.outcome_esc.value_counts().to_dict()
    hits = g[g.outcome == "hit"]
    horizon_rows.append(dict(model=m, h=int(h), flagged=o.get("hit", 0) + o.get("false alarm", 0), hits=o.get("hit", 0), false_alarms=o.get("false alarm", 0), misses=o.get("miss", 0),
                             flagged_esc=oe.get("hit", 0) + oe.get("false alarm", 0), hits_esc=oe.get("hit", 0), false_esc=oe.get("false alarm", 0), misses_esc=oe.get("miss", 0),
                             hit_days=", ".join(sorted(set(fmt_day(t) + " (" + l + ")" for t, l in zip(hits.target, hits.label))))))
horizons = pd.DataFrame(horizon_rows)
horizons.to_csv(PROCESSED / "horizon_outcomes.csv", index=False)

# ---- the advisory as the forecast: VERIFY at every LA location on every day an advisory was in force ---------------
adv_days = set()
for _, a in adv.iterrows():
    d0, d1 = dt.date.fromisoformat(a.start), dt.date.fromisoformat(a.end)
    adv_days |= {(d0 + dt.timedelta(i)).isoformat() for i in range((d1 - d0).days + 1)}
obsLA["advisory"] = obsLA.date.isin(adv_days)
obsLA["usg"] = obsLA.aqi >= B["verify"]
adv_hits = int((obsLA.advisory & obsLA.usg).sum()); adv_false = int((obsLA.advisory & ~obsLA.usg).sum()); adv_miss = int((~obsLA.advisory & obsLA.usg).sum())
ev["advisory"] = ev.date.isin(adv_days)
n_events_adv = int(ev.advisory.sum())

# ---- skill inside the analysis window (the engine ran from the start of the data period) -------------------------------
from level_engine import skill_table, MODELS
fa = pd.read_csv(PROCESSED / "forecasts_all.csv.gz")
fa = fa[fa.target.notna() & in_window(fa.target.fillna(""))]
sk = skill_table(fa); sk.to_csv(PROCESSED / "skill_window.csv", index=False)
skLA = skill_table(fa[fa.loc_id.isin(LA)]); skLA.to_csv(PROCESSED / "skill_window_LA.csv", index=False)
cc = fa[(fa.model == "champion")].groupby(["h", "chosen"]).size().reset_index(name="n"); cc["share"] = cc.n / cc.groupby("h").n.transform("sum")
cc.to_csv(PROCESSED / "champion_counts_window.csv", index=False)
sk_full = pd.read_csv(PROCESSED / "skill.csv")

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

def g(df, m, h, col): return float(df[(df.model == m) & (df.h == h)][col].iloc[0])
n_fc_per_model = int(sk[(sk.model == "M1") & (sk.h == hu)].n.iloc[0])
best_combo = sk[(sk.h == hu) & sk.model.isin(["mix_invsq", "mix_softmax", "mix_top3", "median_all", "mean_all"])].sort_values("MALE").iloc[0]

summary = dict(
    n_locations=int(len(locs)), n_locations_LA=int(len(la_locs)), n_venues=int(len(ven)), n_venues_LA=int(len(venLA)),
    n_venues_LA_outdoor=int((venLA.setting == "outdoor").sum()), n_venues_LA_covered=int((venLA.setting == "covered").sum()),
    n_sites_fanzone=int((sites.kind == "World Cup fan zone").sum()), n_days=int(obsLA.date.nunique()),
    n_locdays_LA=n_locdays, n_locdays_usg_obs=n_usg_obs, n_locdays_act_obs=n_act_obs, share_good=cat_share.get("Good", 0), share_moderate=cat_share.get("Moderate", 0),
    max_obs=float(max_row.aqi), max_obs_loc=max_row.label, max_obs_day=max_row.date, usg_days=usg_days, usg_locs=usg_locs.to_dict(),
    n_usg_in_world_cup=n_usg_wc, games_window_max=float(max_g), games_window_max_loc=max_g_row.label, games_window_max_day=max_g_row.date, travel_window_max=float(max_tw),
    paralympic_window_max=float(max_p), paralympic_window_max_loc=max_p_row.label, paralympic_window_max_day=max_p_row.date, n_usg_olympic=n_usg_g, n_usg_paralympic=n_usg_p,
    n_locdays_olympic=n_locdays_g, n_locdays_paralympic=n_locdays_p, n_paralympic_venues_LA=int((venLA.paralympic != "").sum()), n_paralympic_venues_LA_outdoor_covered=int(len(para_ven)),
    n_venue_days=n_venue_days, n_venue_days_usg=n_venue_days_usg, n_venue_days_act=n_venue_days_act, n_venues_usg=n_venues_usg,
    locday_outcomes=oc, locday_outcomes_esc=oce, n_locdays_scored=int(len(ldLA)), flag_days=flag_days, flag_by_day=flag_by_day.to_dict(),
    n_events=int(len(ev)), n_events_scored=int(len(evs)), event_outcomes=ev_oc, n_events_usg=int(len(ev_usg)), n_events_flagged=int(len(ev_flagged)), n_events_flagged_esc=int(len(ev_flagged_esc)),
    event_max=dict(aqi=float(ev_max.aqi_obs_all), event=ev_max.event, site=ev_max.site_name, date=ev_max.date),
    events_usg=ev_usg[["date", "site_name", "event", "aqi_obs_all", "band_fc", "outcome"]].to_dict("records"),
    events_flagged=ev_flagged[["date", "site_name", "event", "yhat", "hi", "y_obs", "band_fc", "outcome"]].to_dict("records"),
    skill=dict(h=hu, n_per_model=n_fc_per_model, champ_MALE=g(sk, "champion", hu, "MALE"), pers_MALE=g(sk, "M1", hu, "MALE"), champ_MAE=g(sk, "champion", hu, "MAE"),
               pers_MAE=g(sk, "M1", hu, "MAE"), champ_cov=g(sk, "champion", hu, "cov"), champ_cov_aci=g(sk, "champion", hu, "cov_aci"), champ_beats=g(sk, "champion", hu, "beats"),
               best_combo=best_combo.model, best_combo_MALE=float(best_combo.MALE), oracle_MALE=g(sk, "oracle", hu, "MALE"), median14_MALE=g(sk, "median_all", hu, "MALE"),
               champ_MALE_h1=g(sk, "champion", 1, "MALE"), pers_MALE_h1=g(sk, "M1", 1, "MALE"), champ_MALE_h3=g(sk, "champion", 3, "MALE"), pers_MALE_h3=g(sk, "M1", 3, "MALE"),
               LA_champ_MALE=g(skLA, "champion", hu, "MALE"), LA_pers_MALE=g(skLA, "M1", hu, "MALE")),
    advisory_rule=dict(days=sorted(adv_days), locdays_flagged=adv_hits + adv_false, hits=adv_hits, false_alarms=adv_false, misses=adv_miss, events_under_advisory=n_events_adv),
    episodes=eps.to_dict("records"))
json.dump(summary, open(PROCESSED / "summary.json", "w"), indent=1, default=str)

# ---- numbers.tex ----------------------------------------------------------------------------------------------------
def pct(x): return f"{100*x:.0f}"
def num(x): return f"{int(round(x)):,}"
m = []
def M(name, val): m.append(f"\\newcommand{{\\{name}}}{{{val}}}")
M("aqinLocations", summary["n_locations"]); M("aqinLocationsLA", summary["n_locations_LA"]); M("aqinVenues", summary["n_venues"]); M("aqinVenuesLA", summary["n_venues_LA"])
M("aqinVenuesLAoutdoor", summary["n_venues_LA_outdoor"]); M("aqinVenuesLAcovered", summary["n_venues_LA_covered"]); M("aqinFanZones", summary["n_sites_fanzone"])
M("aqinDays", summary["n_days"]); M("aqifirstDay", fmt_day(A0)); M("aqilastDay", fmt_day(A1))
M("aqiwindowsText", " and ".join((fmt_day(w0) + "--" + fmt_day(w1)) if w0[5:7] != w1[5:7] else (str(int(w0[8:10])) + "--" + fmt_day(w1)) for w0, w1 in WINDOWS))
M("aqinWindowDaysOlympic", n_locdays_g // len(LA)); M("aqinWindowDaysParalympic", n_locdays_p // len(LA))
M("aqidataFirstDay", fmt_day(cfg["period"]["start"])); M("aqidataLastDay", fmt_day(cfg["period"]["end"])); M("aqinDataDays", series_all.date.nunique()); M("aqinEventsAllSummer", ev_all_n)
M("aqifullMALEdec", f"{float(sk_full[(sk_full.model == DM) & (sk_full.h == hu)].MALE.iloc[0]):.2f}"); M("aqifullMALEpers", f"{float(sk_full[(sk_full.model == 'M1') & (sk_full.h == hu)].MALE.iloc[0]):.2f}")
M("aqigridRes", f"{cfg_res:.4f}" if (cfg_res := json.load(open(PROCESSED / 'series_meta.json'))['grid_resolution_deg'][0]) else "")
M("aqinLocDaysLA", num(n_locdays)); M("aqinLocDaysUSG", n_usg_obs); M("aqinLocDaysACT", n_act_obs); M("aqishareGood", pct(summary["share_good"])); M("aqishareModerate", pct(summary["share_moderate"]))
M("aqishareBelowUSG", f"{100*(1-n_usg_obs/n_locdays):.1f}")
M("aqinVenueDays", num(n_venue_days)); M("aqinVenueDaysUSG", n_venue_days_usg); M("aqinVenueDaysACT", n_venue_days_act); M("aqinVenuesUSG", n_venues_usg)
M("aqimaxObs", int(max_row.aqi)); M("aqimaxObsLoc", max_row.label); M("aqimaxObsDay", fmt_day(max_row.date)); M("aqimaxObsCategory", category_of(max_row.aqi))
M("aqiusgDays", ", ".join(fmt_day(d) for d in usg_days)); M("aqinUSGdays", len(usg_days)); M("aqinUSGinWorldCup", n_usg_wc)
M("aqigamesWindowStart", fmt_day(g0)); M("aqigamesWindowEnd", fmt_day(g1)); M("aqigamesWindowMax", int(max_g)); M("aqigamesWindowMaxLoc", max_g_row.label); M("aqigamesWindowMaxDay", fmt_day(max_g_row.date))
M("aqitravelWindowMax", int(max_tw))
M("aqiparaWindowStart", fmt_day(p0)); M("aqiparaWindowEnd", fmt_day(p1)); M("aqiparaWindowMax", int(max_p)); M("aqiparaWindowMaxLoc", max_p_row.label); M("aqiparaWindowMaxDay", fmt_day(max_p_row.date))
M("aqinUSGolympic", n_usg_g); M("aqinUSGparalympic", n_usg_p); M("aqinParaVenuesLA", summary["n_paralympic_venues_LA"]); M("aqinParaVenuesLAoutdoorCovered", summary["n_paralympic_venues_LA_outdoor_covered"])
M("aqinLocDaysScored", num(len(ldLA))); M("aqinFlagLocDays", oc.get("hit", 0) + oc.get("false alarm", 0)); M("aqinHitLocDays", oc.get("hit", 0)); M("aqinFalseLocDays", oc.get("false alarm", 0))
M("aqinMissLocDays", oc.get("miss", 0)); M("aqinQuietLocDays", num(oc.get("quiet", 0)))
M("aqinFlagLocDaysEsc", oce.get("hit", 0) + oce.get("false alarm", 0)); M("aqinHitLocDaysEsc", oce.get("hit", 0)); M("aqinFalseLocDaysEsc", oce.get("false alarm", 0)); M("aqinMissLocDaysEsc", oce.get("miss", 0))
M("aqinEventsFlaggedEsc", len(ev_flagged_esc))
M("aqinFlagDays", len(flag_days)); M("aqiflagDays", ", ".join(fmt_day(d) for d in flag_days))
M("aqinEvents", summary["n_events"]); M("aqinEventsScored", summary["n_events_scored"]); M("aqinEventsUSG", summary["n_events_usg"]); M("aqinEventsFlagged", summary["n_events_flagged"])
M("aqinHit", ev_oc.get("hit", 0)); M("aqinFalse", ev_oc.get("false alarm", 0)); M("aqinMiss", ev_oc.get("miss", 0)); M("aqinQuiet", ev_oc.get("quiet", 0))
M("aqinMatches", int((ev.kind == "World Cup match").sum())); M("aqinFanFestDays", int((ev.kind == "Fan Festival").sum())); M("aqinFanZoneDays", int((ev.kind == "fan zone").sum())); M("aqinDodgerDays", int((ev.kind == "Dodgers home game").sum()))
M("aqieventMax", int(ev_max.aqi_obs_all)); M("aqieventMaxName", ev_max.event); M("aqieventMaxSite", ev_max.site_name); M("aqieventMaxDay", fmt_day(ev_max.date))
sofi = ev[ev.site_id == "V1"]; M("aqisofiMax", int(sofi.aqi_obs_all.max())); M("aqisofiMaxDay", fmt_day(sofi.loc[sofi.aqi_obs_all.idxmax(), "date"]))
S = summary["skill"]
M("aqinForecasts", num(S["n_per_model"])); M("aqichampMALE", f"{S['champ_MALE']:.3f}"); M("aqipersMALE", f"{S['pers_MALE']:.3f}"); M("aqichampMAE", f"{S['champ_MAE']:.1f}"); M("aqipersMAE", f"{S['pers_MAE']:.1f}")
M("aqichampCov", pct(S["champ_cov"])); M("aqichampCovACI", pct(S["champ_cov_aci"])); M("aqichampBeats", pct(S["champ_beats"])); M("aqibestComboMALE", f"{S['best_combo_MALE']:.2f}")
M("aqibestComboName", {"mix_invsq": "inverse-squared-error mixture", "mix_softmax": "softmax mixture", "mix_top3": "top-three mixture", "median_all": "median of the twenty-four", "mean_all": "mean of the twenty-four"}[S["best_combo"]])
M("aqioracleMALE", f"{S['oracle_MALE']:.2f}"); M("aqimedianMALE", f"{S['median14_MALE']:.2f}")
M("aqichampMALEhOne", f"{S['champ_MALE_h1']:.2f}"); M("aqipersMALEhOne", f"{S['pers_MALE_h1']:.2f}"); M("aqichampMALEhThree", f"{S['champ_MALE_h3']:.2f}"); M("aqipersMALEhThree", f"{S['pers_MALE_h3']:.2f}")
wr = {r["model"]: r for r in SEL["warmup_ranking"]}
M("aqidecWarmupMALE", f"{wr[DM]['MALE']:.2f}"); M("aqipersWarmupMALE", f"{wr['M1']['MALE']:.2f}"); M("aqichampWarmupMALE", f"{wr['champion']['MALE']:.2f}"); M("aqinWarmupForecasts", num(SEL["n_warmup_forecasts"])); M("aqiwarmupEnd", fmt_day(SEL["warmup_end"]))

def champion_family_shares(cc, h, prefix):
    """Macros: the share of champions at horizon h by family, and the most frequent champion."""
    from level_engine import FAMILY, MODEL_NAMES
    c = cc[cc.h == h].copy(); c["share"] = c.n / c.n.sum()
    for fam in ["learner", "classical", "extrapolator", "baseline"]:
        M(f"{prefix}champShare{fam.capitalize()}", f"{100 * c[c.chosen.map(FAMILY) == fam].share.sum():.0f}")
    top = c.sort_values("share", ascending=False).iloc[0]
    M(f"{prefix}champTop", f"{top.chosen} ({MODEL_NAMES[top.chosen]})"); M(f"{prefix}champTopShare", f"{100 * top.share:.0f}")
champion_family_shares(pd.read_csv(PROCESSED / "champion_counts_window.csv"), hu, "aqi")
M("aqiselectionRanking", ranking_phrase(SEL["warmup_ranking"], cfg["forecast"]["decision_names"])); M("aqinModels", len(MODELS)); M("aqinModelsWord", "twenty-four"); M("aqidecRelWIS", f"{g(sk, DM, hu, 'relWIS'):.2f}"); M("aqidecCovFifty", pct(g(sk, DM, hu, 'cov50'))); M("aqichampRelWIS", f"{g(sk, 'champion', hu, 'relWIS'):.2f}")
M("aqidecName", DMNAME); M("aqidecMALE", f"{g(sk, DM, hu, 'MALE'):.3f}"); M("aqidecMAE", f"{g(sk, DM, hu, 'MAE'):.1f}"); M("aqidecCov", pct(g(sk, DM, hu, 'cov'))); M("aqidecCovACI", pct(g(sk, DM, hu, 'cov_aci')))
M("aqidecMALEhOne", f"{g(sk, DM, 1, 'MALE'):.3f}"); M("aqipersMALEhOneThree", f"{g(sk, 'M1', 1, 'MALE'):.3f}"); M("aqidecMAEhOne", f"{g(sk, DM, 1, 'MAE'):.1f}"); M("aqidecGainPct", f"{100*(1 - g(sk, DM, hu, 'MALE')/g(sk, 'M1', hu, 'MALE')):.0f}")
M("aqithrVerify", B["verify"]); M("aqithrAct", B["act"]); M("aqithrVerifyConc", "35.5"); M("aqithrActConc", "55.5"); M("aqihorizonUsed", hu)
for _, e in eps.iterrows():
    k = e.episode_id
    M(f"aqiep{k}Name", e.episode); M(f"aqiep{k}Start", fmt_day(e.start)); M(f"aqiep{k}End", fmt_day(e.end)); M(f"aqiep{k}Advisory", fmt_day(e.advisory_issued))
    M(f"aqiep{k}MaxObs", int(e.max_obs)); M(f"aqiep{k}MaxObsLoc", e.max_obs_loc); M(f"aqiep{k}MaxObsDay", fmt_day(e.max_obs_day))
    M(f"aqiep{k}USGobs", e.locdays_usg_obs); M(f"aqiep{k}USGfc", e.locdays_usg_fc); M(f"aqiep{k}USGesc", e.locdays_usg_esc); M(f"aqiep{k}Hits", e.hits); M(f"aqiep{k}False", e.false_alarms); M(f"aqiep{k}Misses", e.misses)
    M(f"aqiep{k}Events", e.events); M(f"aqiep{k}EventsFlagged", e.events_flagged); M(f"aqiep{k}EventsUSG", e.events_usg)
    ok = lambda v: isinstance(v, str) and len(v) >= 10
    M(f"aqiep{k}FirstUSG", fmt_day(e.first_usg_day) if ok(e.first_usg_day) else "--"); M(f"aqiep{k}FirstFlagTarget", fmt_day(e.first_flag_target) if ok(e.first_flag_target) else "none")
    M(f"aqiep{k}FirstFlagIssue", fmt_day(e.first_flag_issue) if ok(e.first_flag_issue) else "none")
    M(f"aqiep{k}LeadAdvisory", int(e.lead_advisory_vs_first_usg_days) if pd.notna(e.lead_advisory_vs_first_usg_days) else "--")
    M(f"aqiep{k}LeadFc", int(e.lead_fc_vs_first_usg_days) if pd.notna(e.lead_fc_vs_first_usg_days) else "--")
M("aqinEpisodes", len(eps))
h1 = horizons[(horizons.model == DM) & (horizons.h == 1)].iloc[0]
M("aqinFlagLocDaysHOne", int(h1.flagged)); M("aqinHitLocDaysHOne", int(h1.hits)); M("aqinFalseLocDaysHOne", int(h1.false_alarms)); M("aqinMissLocDaysHOne", int(h1.misses))
M("aqinFlagLocDaysEscHOne", int(h1.flagged_esc)); M("aqinHitLocDaysEscHOne", int(h1.hits_esc)); M("aqinFalseLocDaysEscHOne", int(h1.false_esc)); M("aqihitDaysHOne", h1.hit_days if h1.hit_days else "none")
p1 = horizons[(horizons.model == "M1") & (horizons.h == 1)].iloc[0]
M("aqinHitLocDaysPersHOne", int(p1.hits)); M("aqinFalseLocDaysPersHOne", int(p1.false_alarms)); M("aqinMissLocDaysPersHOne", int(p1.misses))
M("aqichampMAEhOne", f"{g(sk, 'champion', 1, 'MAE'):.1f}"); M("aqipersMAEhOne", f"{g(sk, 'M1', 1, 'MAE'):.1f}"); M("aqichampCovhOne", pct(g(sk, 'champion', 1, 'cov')))
M("aqiadvDays", len(adv_days)); M("aqiadvLocDays", adv_hits + adv_false); M("aqiadvHits", adv_hits); M("aqiadvFalse", adv_false); M("aqiadvMisses", adv_miss); M("aqiadvEvents", n_events_adv)
M("aqigamesVenueFlagTotal", int(games.verify.sum() + games.act.sum())); M("aqigamesVenueFlagEscTotal", int(games.esc.sum())); M("aqigamesVenueObsTotal", int(games.obs_usg.sum())); M("aqigamesVenueFlagDaysMax", int((games.verify + games.act).max()))
M("aqigamesVenueFlagTop", games.sort_values(["act", "verify"], ascending=False).iloc[0]["name"]); M("aqinGamesVenues", len(games)); M("aqigamesVenueMaxObs", int(games.max_obs.max()))
M("aqiparaVenueFlagTotal", int(paragames.verify.sum() + paragames.act.sum())); M("aqiparaVenueFlagEscTotal", int(paragames.esc.sum())); M("aqiparaVenueObsTotal", int(paragames.obs_usg.sum())); M("aqinParaGamesVenues", len(paragames)); M("aqiparaVenueMaxObs", int(paragames.max_obs.max()))
M("aqidataStatus", "REAL"); M("aqisyntheticNote", "")
# the record of the persistence flag at the decision horizon (appended, so that the lines above are those of the earlier
# releases): persistence forecasts day t+h by the value observed on the issue day t, and is read by the same two rules
pq = horizons[(horizons.model == "M1") & (horizons.h == hu)].iloc[0]
dq = horizons[(horizons.model == DM) & (horizons.h == hu)].iloc[0]
assert (int(dq.hits), int(dq.false_alarms), int(dq.misses)) == (oc.get("hit", 0), oc.get("false alarm", 0), oc.get("miss", 0)), "horizon table and location-days disagree on the decision record"
M("aqinFlagLocDaysPers", int(pq.flagged)); M("aqinHitLocDaysPers", int(pq.hits)); M("aqinFalseLocDaysPers", int(pq.false_alarms)); M("aqinMissLocDaysPers", int(pq.misses))
M("aqinFlagLocDaysPersEsc", int(pq.flagged_esc)); M("aqinHitLocDaysPersEsc", int(pq.hits_esc)); M("aqinFalseLocDaysPersEsc", int(pq.false_esc)); M("aqinMissLocDaysPersEsc", int(pq.misses_esc))
M("aqinMissLocDaysEscHOne", int(h1.misses_esc)); M("aqinFlagLocDaysPersHOne", int(p1.flagged))
(TEX / "numbers.tex").write_text("% generated by code/03_events_bands.py -- do not edit\n" + "\n".join(m) + "\n")
print("\n".join(m))
provenance("code/03_events_bands.py", ["data/processed/location_days.csv", "data/processed/event_forecasts.csv", "data/processed/games_venue_days.csv", "data/processed/paralympic_venue_days.csv", "data/processed/venue_days_both_windows.csv",
                                        "data/processed/episode_summary.csv", "data/processed/summary.json", "data/processed/horizon_outcomes.csv", "data/processed/skill_window.csv", "data/processed/champion_counts_window.csv", "tex/numbers.tex"])
