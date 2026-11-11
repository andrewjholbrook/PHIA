"""03_events_bands.py -- heat bands and outcomes, the NWS products as the agency comparator, the joint heat-and-smoke flag.

Inputs   data/processed/decision_h2.csv, issued_all_h.csv.gz, series_long.csv, daily.csv, stations.csv, sites.csv
         data/raw/vtec/*.json (NWS watch/warning/advisory archive, IEM); read in place from the smoke chain (config.yaml, sites):
         ../AQI26_Retrospective/data/processed/location_days.csv and data/external/events_summer_2026.csv
Outputs  data/processed/location_days.csv   station x target day in the analysis windows: decision forecast, bands, outcome, NWS product
         data/processed/product_days.csv     station x day: the NWS heat product in effect (if any) and its band
         data/processed/episodes.csv         runs of observed VERIFY-or-above days per station with the lead of the forecast and of the product
         data/processed/site_days.csv        site x day: heat band (station), smoke band (AQI cell), joint band, compound flag
         data/processed/event_days.csv       one row per event-day with heat, smoke and joint bands
         data/processed/games_window.csv     Olympic- and Paralympic-window venue-day counts by hazard
         data/processed/persistence_days.csv station x target day: the persistence forecast (M1) read by the same rule
         data/processed/summary.json, tex/numbers.tex
Rules    primary decision rule: the band of the point forecast of the configured decision forecast two days ahead; the
         escalation rule (upper 80 % bound may raise the band) is a sensitivity. A product is 'in effect' on a local day when
         its [issue, expire] interval overlaps the day. Outcome: hit / false alarm / miss / quiet on the VERIFY line.
         The persistence forecast (the value observed on the issue day) is read by the same two rules against the same
         outcomes; its record is the reference for the value of the forecast's flag over persistence.
"""
from __future__ import annotations
import json
import numpy as np
import pandas as pd
from level_engine import MODELS
from common import load_config, path, smoke, PROCESSED, TEX, band_of, BAND_RANK, RANK_BAND, fmt_day, provenance

cfg = load_config()
B = cfg["decision_bands"]; hu = cfg["forecast"]["horizon_used"]; off = cfg["period"]["timezone_offset_hours"]
WINDOWS = cfg["period"]["analysis_windows"]
def in_win(d): return any(a <= d <= b for a, b in WINDOWS)
st = pd.read_csv(PROCESSED / "stations.csv"); sites = pd.read_csv(PROCESSED / "sites.csv")
daily = pd.read_csv(PROCESSED / "daily.csv")
dec = pd.read_csv(PROCESSED / "decision_h2.csv")
sel = json.load(open(PROCESSED / "decision_selection.json"))
names = cfg["forecast"]["decision_names"]

# ---------------- location-days (station x day) ------------------------------------------------------------
ld = dec[dec.target.apply(in_win)].copy()
ld["band_fc"] = ld.yhat.apply(lambda v: band_of(v, cfg))
def esc(r):
    b = BAND_RANK[r.band_fc]
    if B["upper_bound_may_raise"] and r.hi is not None and not np.isnan(r.hi):
        hb = BAND_RANK[band_of(r.hi, cfg)]
        if hb > b: b += 1
    return RANK_BAND[b]
ld["band_esc"] = ld.apply(esc, axis=1)
ld["band_obs"] = ld.y_obs.apply(lambda v: band_of(v, cfg))
def outcome(f, o):
    f1, o1 = BAND_RANK[f] >= 1, BAND_RANK[o] >= 1
    return "hit" if f1 and o1 else "false" if f1 else "miss" if o1 else "quiet"
ld["outcome"] = [outcome(f, o) for f, o in zip(ld.band_fc, ld.band_obs)]
ld["outcome_esc"] = [outcome(f, o) for f, o in zip(ld.band_esc, ld.band_obs)]
ld = ld.merge(st[["station", "name"]], left_on="loc_id", right_on="station", how="left").drop(columns=["station"])

# ---------------- NWS products in effect, by station and local day -------------------------------------------
P = cfg["nws_products"]; pband = P["band_of_product"]
events = []
for f in P["files"]:
    j = json.load(open(path(f"{P['dir']}/{f}")))
    for e in j["events"]:
        code = f"{e['phenomena']}.{e['significance']}"
        if code not in pband: continue
        iss, exp = pd.Timestamp(e["issue"]).tz_convert(None), pd.Timestamp(e["expire"]).tz_convert(None)
        if exp <= iss: continue   # a watch upgraded before it took effect
        events.append(dict(wfo=e["wfo"], code=code, eventid=e["eventid"], issue=iss, expire=exp, product_issue=pd.Timestamp(e["product_issue"]).tz_convert(None),
                           zones=[z.replace(" [CA]", "") for z in e["locations"].split(", ")], band=pband[code]))
ev = pd.DataFrame(events)
ev.assign(zones=ev.zones.apply("; ".join)).to_csv(PROCESSED / "nws_heat_events.csv", index=False)
days = sorted(daily.date.unique())
rows = []
for s in st.itertuples():
    zones = set(cfg["stations"]["zones"][s.station])
    for d in days:
        day0 = pd.Timestamp(d) - pd.Timedelta(hours=off)   # local midnight in UTC
        day1 = day0 + pd.Timedelta(days=1)
        hits = ev[ev.zones.apply(lambda zs: bool(zones & set(zs))) & (ev.issue < day1) & (ev.expire > day0)]
        if len(hits):
            best = hits.loc[hits.band.map(BAND_RANK).idxmax()]
            rows.append(dict(station=s.station, date=d, product=best.code, product_band=best.band, product_issue=best.product_issue, n_products=len(hits),
                             first_product_issue=hits.product_issue.min()))
        else:
            rows.append(dict(station=s.station, date=d, product="", product_band="ROUTINE", product_issue=pd.NaT, n_products=0, first_product_issue=pd.NaT))
pdays = pd.DataFrame(rows)
pdays.to_csv(PROCESSED / "product_days.csv", index=False)
ld = ld.merge(pdays[["station", "date", "product", "product_band", "product_issue"]], left_on=["loc_id", "target"], right_on=["station", "date"], how="left").drop(columns=["station", "date"])
ld["outcome_product"] = [outcome(f, o) for f, o in zip(ld.product_band, ld.band_obs)]
ld.to_csv(PROCESSED / "location_days.csv", index=False)

# ---------------- episodes: runs of observed VERIFY-or-above days per station (analysis windows) ---------------
dd = daily.merge(pdays, on=["station", "date"], how="left")
dd["band_obs"] = dd.hi_max.apply(lambda v: band_of(v, cfg))
dec_all = dec.copy(); dec_all["band_fc"] = dec_all.yhat.apply(lambda v: band_of(v, cfg))
fc_flag = {(r.loc_id, r.target): r.band_fc for r in dec_all.itertuples()}
eps = []
for s in st.itertuples():
    x = dd[(dd.station == s.station)].sort_values("date").reset_index(drop=True)
    run = []
    for r in x.itertuples():
        if BAND_RANK[r.band_obs] >= 1 and in_win(r.date): run.append(r)
        elif run:
            eps.append((s.station, run)); run = []
    if run: eps.append((s.station, run))
erows = []
for sid, run in eps:
    first = run[0]; d_first = first.date
    # lead of the forecast: the earliest target day of the run flagged at the decision horizon, minus first day; negative = late
    flagged = [r.date for r in run if BAND_RANK.get(fc_flag.get((sid, r.date), "ROUTINE"), 0) >= 1]
    # lead of the product: product in effect on the first day, issued when?
    lead_p = (pd.Timestamp(d_first) - (first.first_product_issue + pd.Timedelta(hours=off)).normalize()).days if pd.notna(first.first_product_issue) else None
    erows.append(dict(station=sid, start=d_first, end=run[-1].date, days=len(run), max_hi=max(r.hi_max for r in run), peak_band=RANK_BAND[max(BAND_RANK[r.band_obs] for r in run)],
                      forecast_flag_first_day=int(d_first in flagged), days_flagged=len(flagged), product_first_day=first.product or "", product_lead_days=lead_p))
episodes = pd.DataFrame(erows)
episodes.to_csv(PROCESSED / "episodes.csv", index=False)

# ---------------- joint heat-and-smoke flag by site and day ----------------------------------------------------
aqi_ld = pd.read_csv(smoke(cfg, "aqi_location_days_csv"))[["loc_id", "target", "yhat", "y_obs", "band_fc", "band_obs"]].rename(
    columns={"loc_id": "aqi_loc_id", "yhat": "aqi_fc", "y_obs": "aqi_obs", "band_fc": "smoke_fc", "band_obs": "smoke_obs"})
heat_ld = ld[["loc_id", "target", "yhat", "y_obs", "band_fc", "band_obs", "product_band"]].rename(
    columns={"loc_id": "station", "yhat": "hi_fc", "y_obs": "hi_obs", "band_fc": "heat_fc", "band_obs": "heat_obs"})
sd = sites[["site_id", "site_name", "kind", "setting", "paralympic", "station", "aqi_loc_id", "lat", "lon"]].merge(heat_ld, on="station")
sd = sd.merge(aqi_ld, on=["aqi_loc_id", "target"], how="left")
for c in ["smoke_fc", "smoke_obs"]: sd[c] = sd[c].fillna("ROUTINE")
mx = lambda a, b: RANK_BAND[max(BAND_RANK[a], BAND_RANK[b])]
sd["joint_fc"] = [mx(a, b) for a, b in zip(sd.heat_fc, sd.smoke_fc)]
sd["joint_obs"] = [mx(a, b) for a, b in zip(sd.heat_obs, sd.smoke_obs)]
sd["compound"] = ((sd.heat_obs != "ROUTINE") & (sd.smoke_obs != "ROUTINE")).astype(int)
sd["outcome_joint"] = [outcome(f, o) for f, o in zip(sd.joint_fc, sd.joint_obs)]
sd["exposed"] = ((sd.kind == "World Cup fan zone") | sd.setting.isin(["outdoor", "covered"])).astype(int)
sd["paralympic"] = sd.paralympic.fillna("")
sd.to_csv(PROCESSED / "site_days.csv", index=False)

# ---------------- event days ----------------------------------------------------------------------------------
evs = pd.read_csv(smoke(cfg, "events_csv"))
evs = evs[evs.date.apply(in_win)].copy()
evd = evs.merge(sd.drop(columns=["site_name", "kind"]), left_on=["site_id", "date"], right_on=["site_id", "target"], how="left")
eve = daily[["station", "date", "hi_eve"]]
evd = evd.merge(eve, on=["station", "date"], how="left")
evd.to_csv(PROCESSED / "event_days.csv", index=False)

# ---------------- Olympic and Paralympic windows (venue-days) -------------------------------------------------
g0, g1 = cfg["period"]["games_window_2026"]; p0, p1 = cfg["period"]["paralympic_window_2026"]
ven_sd = sd[(sd.kind == "LA28 venue") & (sd.exposed == 1)]
def win_counts(frame, w0, w1):
    f = frame[(frame.target >= w0) & (frame.target <= w1)]
    return dict(venue_days=len(f), venues=f.site_id.nunique(), heat_obs=int((f.heat_obs != "ROUTINE").sum()), heat_act=int((f.heat_obs == "ACT").sum()),
                heat_fc=int((f.heat_fc != "ROUTINE").sum()), heat_product=int((f.product_band != "ROUTINE").sum()),
                smoke_obs=int((f.smoke_obs != "ROUTINE").sum()), joint_obs=int((f.joint_obs != "ROUTINE").sum()), joint_fc=int((f.joint_fc != "ROUTINE").sum()),
                compound=int(f.compound.sum()), max_hi=float(f.hi_obs.max()), venues_with_heat=int(f[f.heat_obs != "ROUTINE"].site_id.nunique()),
                days_with_heat=int(f[f.heat_obs != "ROUTINE"].target.nunique()),
                max_hi_venue=str(f.loc[f.hi_obs.idxmax(), "site_name"]), max_hi_day=fmt_day(f.loc[f.hi_obs.idxmax(), "target"]))
gw = {"olympic": win_counts(ven_sd, g0, g1), "paralympic": win_counts(ven_sd[ven_sd.paralympic != ""], p0, p1)}
pd.DataFrame(gw).T.to_csv(PROCESSED / "games_window.csv")

# ---------------- summary numbers and macros -------------------------------------------------------------------
LD = ld
n_ld = len(LD); n_obs = int((LD.band_obs != "ROUTINE").sum()); n_act = int((LD.band_obs == "ACT").sum())
oc = LD.outcome.value_counts(); oce = LD.outcome_esc.value_counts(); ocp = LD.outcome_product.value_counts()
sk = pd.read_csv(PROCESSED / "skill.csv"); skw = pd.read_csv(PROCESSED / "skill_warmup.csv")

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

def sval(model, h, col, frame=sk):
    r = frame[(frame.model == model) & (frame.h == h)]
    return float(r[col].iloc[0]) if len(r) else float("nan")
# skill over the analysis windows only
fa = pd.read_csv(PROCESSED / "issued_all_h.csv.gz")
fa = fa[fa.target.apply(in_win) & fa.y_obs.notna()]
def mae_win(model, h):
    r = fa[(fa.model == model) & (fa.h == h)]
    return float(np.mean(np.abs(r.yhat - r.y_obs))) if len(r) else float("nan")
def male_win(model, h):
    r = fa[(fa.model == model) & (fa.h == h)]
    return float(np.mean(np.abs(np.log1p(r.yhat) - np.log1p(r.y_obs)))) if len(r) else float("nan")
def cov_win(model, h):
    r = fa[(fa.model == model) & (fa.h == h)]
    return float(np.mean((r.y_obs >= r.lo) & (r.y_obs <= r.hi))) * 100 if len(r) else float("nan")
def cov50_win(model, h):
    r = fa[(fa.model == model) & (fa.h == h)]
    return float(np.mean((r.y_obs >= r.lo50) & (r.y_obs <= r.hi50))) * 100 if len(r) else float("nan")
def relwis_win(model, h):
    r = fa[(fa.model == model) & (fa.h == h)]; rp = fa[(fa.model == "M1") & (fa.h == h)]
    return float(r.wis_log.mean() / rp.wis_log.mean()) if len(r) and rp.wis_log.notna().any() else float("nan")
dm = sel["decision_forecast"]
usg_days = sorted(LD[LD.band_obs != "ROUTINE"].target.unique())
stations_with_act = sorted(LD[LD.band_obs == "ACT"].loc_id.unique())
S = dict(
    n_stations=len(st), n_sites=len(sites), n_exposed_sites=int(sd.drop_duplicates("site_id").exposed.sum()), median_dist_km=float(sites.dist_km.median()), max_dist_km=float(sites.dist_km.max()),
    n_location_days=n_ld, n_obs_verify=n_obs, n_obs_act=n_act, share_routine=100 * (n_ld - n_obs) / n_ld, n_days_with_heat=len(usg_days),
    first_heat_day=usg_days[0] if usg_days else "", last_heat_day=usg_days[-1] if usg_days else "", stations_with_act=stations_with_act,
    max_hi=float(LD.y_obs.max()), max_hi_station=LD.loc[LD.y_obs.idxmax(), "name"], max_hi_day=LD.loc[LD.y_obs.idxmax(), "target"],
    hits=int(oc.get("hit", 0)), false=int(oc.get("false", 0)), miss=int(oc.get("miss", 0)), quiet=int(oc.get("quiet", 0)),
    hits_esc=int(oce.get("hit", 0)), false_esc=int(oce.get("false", 0)), miss_esc=int(oce.get("miss", 0)),
    product_hits=int(ocp.get("hit", 0)), product_false=int(ocp.get("false", 0)), product_miss=int(ocp.get("miss", 0)), product_days=int((LD.product_band != "ROUTINE").sum()),
    product_act_days=int((LD.product_band == "ACT").sum()),
    decision_forecast=dm, decision_name=names[dm], dec_mae=mae_win(dm, hu), pers_mae=mae_win("M1", hu), champ_mae=mae_win("champion", hu),
    dec_male=male_win(dm, hu), pers_male=male_win("M1", hu), dec_cov=cov_win(dm, hu), dec_mae_h1=mae_win(dm, 1), pers_mae_h1=mae_win("M1", 1), dec_mae_h3=mae_win(dm, 3), pers_mae_h3=mae_win("M1", 3),
    dec_relwis=relwis_win(dm, hu), dec_cov50=cov50_win(dm, hu), champ_relwis=relwis_win("champion", hu), n_models=len(MODELS),
    n_forecasts_per_model=int(len(fa[(fa.model == "M1") & (fa.h == hu)])),
    n_episodes=len(episodes), episodes_flagged_first_day=int(episodes.forecast_flag_first_day.sum()), episodes_with_product=int((episodes.product_first_day != "").sum()),
    product_lead_median=float(episodes.product_lead_days.dropna().median()) if episodes.product_lead_days.notna().any() else float("nan"),
    product_lead_min=float(episodes.product_lead_days.dropna().min()) if episodes.product_lead_days.notna().any() else float("nan"),
    product_lead_max=float(episodes.product_lead_days.dropna().max()) if episodes.product_lead_days.notna().any() else float("nan"),
    n_site_days=len(sd), n_exposed_site_days=int(sd.exposed.sum()),
    site_days_heat=int((sd.heat_obs != "ROUTINE").sum()), site_days_smoke=int((sd.smoke_obs != "ROUTINE").sum()), site_days_joint=int((sd.joint_obs != "ROUTINE").sum()),
    site_days_compound=int(sd.compound.sum()), site_days_joint_fc=int((sd.joint_fc != "ROUTINE").sum()),
    joint_hits=int((sd.outcome_joint == "hit").sum()), joint_false=int((sd.outcome_joint == "false").sum()), joint_miss=int((sd.outcome_joint == "miss").sum()),
    exposed_site_days_joint=int(((sd.exposed == 1) & (sd.joint_obs != "ROUTINE")).sum()), exposed_site_days_heat=int(((sd.exposed == 1) & (sd.heat_obs != "ROUTINE")).sum()),
    exposed_site_days_smoke=int(((sd.exposed == 1) & (sd.smoke_obs != "ROUTINE")).sum()),
    n_events=len(evd), events_heat=int((evd.heat_obs != "ROUTINE").sum()), events_heat_act=int((evd.heat_obs == "ACT").sum()), events_smoke=int((evd.smoke_obs != "ROUTINE").sum()),
    events_joint=int((evd.joint_obs != "ROUTINE").sum()), events_joint_fc=int((evd.joint_fc != "ROUTINE").sum()), events_heat_fc=int((evd.heat_fc != "ROUTINE").sum()),
    events_product=int((evd.product_band != "ROUTINE").sum()), events_hit=int((evd.outcome_joint == "hit").sum()), events_false=int((evd.outcome_joint == "false").sum()),
    events_miss=int((evd.outcome_joint == "miss").sum()),
    event_max_hi=float(evd.hi_obs.max()), event_max_site=str(evd.loc[evd.hi_obs.idxmax(), "site_name"]), event_max_day=str(evd.loc[evd.hi_obs.idxmax(), "date"]),
    event_max_kind=str(evd.loc[evd.hi_obs.idxmax(), "kind"]),
    events_by_kind={k: dict(n=int(len(g)), heat=int((g.heat_obs != "ROUTINE").sum()), joint_fc=int((g.joint_fc != "ROUTINE").sum())) for k, g in evd.groupby("kind")},
    games=gw, qc=json.load(open(PROCESSED / "series_meta.json")), warmup_ranking=sel["warmup_ranking"],
)
# agreement between the forecast and the NWS products at station level; exposed-site scores; evening heat index at events
_obs = LD.band_obs != "ROUTINE"; _fc = LD.band_fc != "ROUTINE"; _pr = LD.product_band != "ROUTINE"
S.update(product_hits_common=int((_obs & _fc & _pr).sum()), product_miss_common=int((_obs & ~_fc & ~_pr).sum()),
         n_analysis_days=int(LD.target.nunique()))
_ex = sd[sd.exposed == 1]; _eo = _ex.joint_obs != "ROUTINE"; _ef = _ex.joint_fc != "ROUTINE"; _ep = _ex.product_band != "ROUTINE"
S.update(exposed_joint_fc=int(_ef.sum()), exposed_joint_hits=int((_eo & _ef).sum()), exposed_joint_false=int((~_eo & _ef).sum()), exposed_joint_miss=int((_eo & ~_ef).sum()),
         exposed_product_days=int(_ep.sum()), exposed_product_hits=int((_eo & _ep).sum()), exposed_product_false=int((~_eo & _ep).sum()), exposed_product_miss=int((_eo & ~_ep).sum()))
_he = evd[evd.heat_obs != "ROUTINE"]
S.update(events_heat_eve=int((_he.hi_eve >= B["verify"]).sum()), events_heat_eve_below=int((_he.hi_eve < B["verify"]).sum()),
         events_fan_zone_heat=int(((evd.kind == "fan zone") & (evd.heat_obs != "ROUTINE")).sum()),
         events_game_heat=int(((evd.kind == "Dodgers home game") & (evd.heat_obs != "ROUTINE")).sum()),
         olympic_heat_share=100 * gw["olympic"]["heat_obs"] / gw["olympic"]["venue_days"], paralympic_heat_share=100 * gw["paralympic"]["heat_obs"] / gw["paralympic"]["venue_days"],
         olympic_days=int(LD[(LD.target >= cfg["period"]["games_window_2026"][0]) & (LD.target <= cfg["period"]["games_window_2026"][1])].target.nunique()),
         paralympic_days=int(LD[(LD.target >= cfg["period"]["paralympic_window_2026"][0]) & (LD.target <= cfg["period"]["paralympic_window_2026"][1])].target.nunique()))
# ---------------- the flag of the persistence forecast (M1) at the decision horizon -------------------------------------
# Persistence forecasts day t+h by the value observed on the issue day t. Read by the same rules (band of the point
# forecast; escalation by the upper 80 % bound) against the same outcomes, its record of hits, false alarms and misses is
# what the decision forecast's flag has to beat to be worth more than "tomorrow as today".
pers = pd.read_csv(PROCESSED / "issued_all_h.csv.gz")
pers = pers[(pers.model == "M1") & (pers.h == hu) & pers.target.apply(in_win)].copy()
pers["band_fc"] = pers.yhat.apply(lambda v: band_of(v, cfg))
pers["band_esc"] = pers.apply(esc, axis=1)
pers["band_obs"] = pers.y_obs.apply(lambda v: band_of(v, cfg))
pers["outcome"] = [outcome(f, o) for f, o in zip(pers.band_fc, pers.band_obs)]
pers["outcome_esc"] = [outcome(f, o) for f, o in zip(pers.band_esc, pers.band_obs)]
assert len(pers) == len(LD) and set(zip(pers.loc_id, pers.target)) == set(zip(LD.loc_id, LD.target)), "persistence and the decision forecast must cover the same station-days"
assert int((pers.band_obs != "ROUTINE").sum()) == n_obs
pers[["loc_id", "issue", "target", "yhat", "lo", "hi", "y_obs", "band_fc", "band_esc", "band_obs", "outcome", "outcome_esc"]].to_csv(PROCESSED / "persistence_days.csv", index=False)
ocq = pers.outcome.value_counts(); ocqe = pers.outcome_esc.value_counts()
pers_flag = {(r.loc_id, r.target): r.band_fc for r in pers.itertuples()}
S.update(pers_hits=int(ocq.get("hit", 0)), pers_false=int(ocq.get("false", 0)), pers_miss=int(ocq.get("miss", 0)), pers_quiet=int(ocq.get("quiet", 0)),
         pers_hits_esc=int(ocqe.get("hit", 0)), pers_false_esc=int(ocqe.get("false", 0)), pers_miss_esc=int(ocqe.get("miss", 0)),
         episodes_pers_flagged_first_day=int(sum(BAND_RANK[pers_flag.get((e.station, e.start), "ROUTINE")] >= 1 for e in episodes.itertuples())))
# onsets: an episode is 'fresh' when the station was below VERIFY on each of the `hu` days before its first day, so that
# nothing issued at the decision horizon could have flagged that day from the level alone; the other episodes resume a hot
# spell after a break shorter than the horizon (or run on from before the window)
_hot = {(r.station, r.date): BAND_RANK[r.band_obs] >= 1 for r in dd.itertuples()}
def _hot_before(e, k): return _hot.get((e.station, (pd.Timestamp(e.start) - pd.Timedelta(days=k)).strftime("%Y-%m-%d")), False)
_fresh = np.array([not any(_hot_before(e, k) for k in range(1, hu + 1)) for e in episodes.itertuples()])
_pf = np.array([BAND_RANK[pers_flag.get((e.station, e.start), "ROUTINE")] >= 1 for e in episodes.itertuples()])
_ff = episodes.forecast_flag_first_day.to_numpy() == 1; _pr = (episodes.product_first_day != "").to_numpy()
_break = np.array([_hot_before(e, hu) and not any(_hot_before(e, k) for k in range(1, hu)) for e in episodes.itertuples()])   # hot `hu` days before, below since
S.update(episodes_fresh=int(_fresh.sum()), episodes_fresh_flagged=int((_fresh & _ff).sum()), episodes_fresh_pers_flagged=int((_fresh & _pf).sum()),
         episodes_fresh_product=int((_fresh & _pr).sum()), episodes_after_break=int(_break.sum()), episodes_after_break_flagged=int((_break & _ff).sum()),
         episodes_after_break_pers_flagged=int((_break & _pf).sum()), episodes_flagged_first_day_not_pers=int((_ff & ~_pf).sum()))
json.dump(S, open(PROCESSED / "summary.json", "w"), indent=1, default=str)

def m(name, val): return f"\\newcommand{{\\{name}}}{{{val}}}\n"
def num(x, nd=0):
    if isinstance(x, float) and np.isnan(x): return "--"
    return f"{x:,.{nd}f}" if nd else f"{int(round(x)):,}"
L = []
L.append(m("heatnStations", S["n_stations"])); L.append(m("heatnSites", S["n_sites"])); L.append(m("heatnExposedSites", S["n_exposed_sites"]))
L.append(m("heatmedianDistKm", num(S["median_dist_km"], 1))); L.append(m("heatmaxDistKm", num(S["max_dist_km"], 1)))
L.append(m("heatnLocDays", num(n_ld))); L.append(m("heatnLocDaysVerify", num(n_obs))); L.append(m("heatnLocDaysACT", num(n_act)))
L.append(m("heatshareRoutine", num(S["share_routine"], 1))); L.append(m("heatshareVerify", num(100 * n_obs / n_ld, 1)))
L.append(m("heatnDaysWithHeat", S["n_days_with_heat"])); L.append(m("heatfirstHeatDay", fmt_day(S["first_heat_day"]) if S["first_heat_day"] else "--"))
L.append(m("heatlastHeatDay", fmt_day(S["last_heat_day"]) if S["last_heat_day"] else "--"))
L.append(m("heatmaxHI", num(S["max_hi"]))); L.append(m("heatmaxHIstation", S["max_hi_station"])); L.append(m("heatmaxHIday", fmt_day(S["max_hi_day"])))
L.append(m("heatnStationsACT", len(stations_with_act)))
for k in ["hits", "false", "miss", "quiet", "hits_esc", "false_esc", "miss_esc", "product_hits", "product_false", "product_miss", "product_days", "product_act_days"]:
    L.append(m("heat" + k.replace("_", "").capitalize() if False else "heat" + "".join(w.capitalize() for w in k.split("_")), num(S[k])))
L.append(m("heatdecName", S["decision_name"])); L.append(m("heatdecKey", dm))
L.append(m("heatdecMAE", num(S["dec_mae"], 1))); L.append(m("heatpersMAE", num(S["pers_mae"], 1))); L.append(m("heatchampMAE", num(S["champ_mae"], 1)))
L.append(m("heatdecMALE", num(S["dec_male"], 3))); L.append(m("heatpersMALE", num(S["pers_male"], 3))); L.append(m("heatdecCov", num(S["dec_cov"])))
L.append(m("heatdecMAEhOne", num(S["dec_mae_h1"], 1))); L.append(m("heatpersMAEhOne", num(S["pers_mae_h1"], 1)))
L.append(m("heatdecMAEhThree", num(S["dec_mae_h3"], 1))); L.append(m("heatpersMAEhThree", num(S["pers_mae_h3"], 1)))
L.append(m("heatselectionRanking", ranking_phrase(sel["warmup_ranking"], names))); L.append(m("heatselectionN", num(sel["n_warmup_forecasts"])))
L += champion_family_shares(pd.read_csv(PROCESSED / "champion_counts.csv"), hu, "heat", m, num)
L.append(m("heatnModels", S["n_models"])); L.append(m("heatnModelsWord", "twenty-four")); L.append(m("heatdecRelWIS", num(S["dec_relwis"], 2))); L.append(m("heatdecCovFifty", num(S["dec_cov50"]))); L.append(m("heatchampRelWIS", num(S["champ_relwis"], 2)))
L.append(m("heatnForecasts", num(S["n_forecasts_per_model"])))
L.append(m("heatnEpisodes", S["n_episodes"])); L.append(m("heatepisodesFlaggedFirstDay", S["episodes_flagged_first_day"])); L.append(m("heatepisodesWithProduct", S["episodes_with_product"]))
L.append(m("heatproductLeadMedian", num(S["product_lead_median"]))); L.append(m("heatproductLeadMin", num(S["product_lead_min"]))); L.append(m("heatproductLeadMax", num(S["product_lead_max"])))
L.append(m("heatnSiteDays", num(S["n_site_days"]))); L.append(m("heatnExposedSiteDays", num(S["n_exposed_site_days"])))
for k in ["site_days_heat", "site_days_smoke", "site_days_joint", "site_days_compound", "site_days_joint_fc", "joint_hits", "joint_false", "joint_miss",
          "exposed_site_days_joint", "exposed_site_days_heat", "exposed_site_days_smoke", "n_events", "events_heat", "events_heat_act", "events_smoke", "events_joint",
          "events_joint_fc", "events_heat_fc", "events_product", "events_hit", "events_false", "events_miss"]:
    L.append(m("heat" + "".join(w.capitalize() for w in k.split("_")), num(S[k])))
L.append(m("heateventMaxHI", num(S["event_max_hi"]))); L.append(m("heateventMaxSite", S["event_max_site"])); L.append(m("heateventMaxDay", fmt_day(S["event_max_day"]))); L.append(m("heateventMaxKind", S["event_max_kind"]))
for w, g in gw.items():
    W = w.capitalize()
    for k, v in g.items():
        L.append(m(f"heat{W}{''.join(x.capitalize() for x in k.split('_'))}", v if isinstance(v, str) else num(v, 0)))
L.append(m("heatthrVerify", B["verify"])); L.append(m("heatthrAct", B["act"]))
L.append(m("heatqcFilledDays", S["qc"]["filled_days"])); L.append(m("heathourlyRows", num(S["qc"]["hourly_rows"])))
L.append(m("heatwindowsText", "11 June--30 July and 15--27 August"))
for k in ["product_hits_common", "product_miss_common", "n_analysis_days", "exposed_joint_fc", "exposed_joint_hits", "exposed_joint_false", "exposed_joint_miss",
          "exposed_product_days", "exposed_product_hits", "exposed_product_false", "exposed_product_miss", "events_heat_eve", "events_heat_eve_below",
          "events_fan_zone_heat", "events_game_heat", "olympic_heat_share", "paralympic_heat_share", "olympic_days", "paralympic_days"]:
    L.append(m("heat" + "".join(w.capitalize() for w in k.split("_")), num(S[k])))
WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"]
def word(x):
    x = int(round(x)); return WORDS[x] if 0 <= x < len(WORDS) else f"{x:,}"
# word forms of the small counts the main text writes out
for name, val in [("heatnStationsACT", len(stations_with_act)), ("heatEventsHeat", S["events_heat"]), ("heatEventsHeatEveBelow", S["events_heat_eve_below"]),
                  ("heatEventsHeatEve", S["events_heat_eve"]), ("heatEventsJointFc", S["events_joint_fc"]), ("heatEventsHit", S["events_hit"]), ("heatEventsFalse", S["events_false"]),
                  ("heatEventsMiss", S["events_miss"]), ("heatproductLeadMedian", S["product_lead_median"]), ("heatEventsFanZoneHeat", S["events_fan_zone_heat"]),
                  ("heatEventsGameHeat", S["events_game_heat"]), ("heatParalympicHeatAct", gw["paralympic"]["heat_act"]), ("heatOlympicHeatAct", gw["olympic"]["heat_act"])]:
    L.append(m(name + "Word", word(val)))
# the record of the persistence flag (appended, so that the lines above are those of the earlier releases)
for k in ["pers_hits", "pers_false", "pers_miss", "pers_quiet", "pers_hits_esc", "pers_false_esc", "pers_miss_esc"]:
    L.append(m("heat" + "".join(w.capitalize() for w in k.split("_")), num(S[k])))
L.append(m("heatepisodesPersFlaggedFirstDay", S["episodes_pers_flagged_first_day"]))
for k in ["episodes_fresh", "episodes_fresh_flagged", "episodes_fresh_pers_flagged", "episodes_fresh_product", "episodes_after_break", "episodes_after_break_flagged",
          "episodes_after_break_pers_flagged", "episodes_flagged_first_day_not_pers"]:
    L.append(m("heat" + k.split("_")[0] + "".join(w.capitalize() for w in k.split("_")[1:]), S[k]))
open(TEX / "numbers.tex", "w").write("".join(L))
print(json.dumps({k: v for k, v in S.items() if k not in ("warmup_ranking", "qc", "events_by_kind")}, indent=1, default=str))
print(episodes.to_string())
provenance("code/03_events_bands.py", ["data/processed/location_days.csv", "data/processed/product_days.csv", "data/processed/episodes.csv", "data/processed/site_days.csv",
                                       "data/processed/event_days.csv", "data/processed/games_window.csv", "data/processed/summary.json", "tex/numbers.tex", "data/processed/nws_heat_events.csv",
                                       "data/processed/persistence_days.csv"])
