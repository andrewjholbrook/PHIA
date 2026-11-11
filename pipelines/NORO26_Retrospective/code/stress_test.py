"""stress_test.py -- severe-scenario replay for a level chain (shared by HEAT26, AQI26 and NORO26).

A synthetic episode is injected into the real series (the scenario value on each day of the episode is the larger
of the real value and the episode path), the scheme is rerun as issued with the chain's own configuration and the
decision forecast the chain already reads, with no retuning, and the decision forecast's bands are read against the
scenario's own bands. Reported per location: the onset (the first target at or above VERIFY inside the episode), the
first issue at which the forecast's band reached VERIFY and the first at which it reached ACT, the lead of each over
the onset in steps of the series (positive: issued before the onset; zero: issued on the day of onset; negative:
issued after it), the hits and misses inside the episode, and the standing alerts after it (flags on targets after
the last day of the episode at or above VERIFY). The engine is the chain's own level_engine.py.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from level_engine import run_engine

RANK = {"ROUTINE": 0, "VERIFY": 1, "ACT": 2}


def episode_path(dates: list, start: str, ramp_up: int, plateau: int, ramp_down: int, base: float, peak: float,
                 geometric: bool = False) -> dict:
    """The episode as {date: value}: a ramp from base to peak over ramp_up steps, peak held for plateau steps, a ramp
    back to base over ramp_down steps. Linear in the series' scale, or geometric (linear in the log) when asked."""
    i0 = dates.index(start)
    n = ramp_up + plateau + ramp_down
    vals = []
    for k in range(n):
        if k < ramp_up:
            f = (k + 1) / ramp_up
        elif k < ramp_up + plateau:
            f = 1.0
        else:
            f = 1.0 - (k - ramp_up - plateau + 1) / ramp_down
        if geometric:
            v = float(np.exp(np.log(base) + f * (np.log(peak) - np.log(base))))
        else:
            v = base + f * (peak - base)
        vals.append(v)
    out = {}
    for k, v in enumerate(vals):
        if i0 + k < len(dates):
            out[dates[i0 + k]] = v
    return out


def inject(series: pd.DataFrame, paths: dict) -> pd.DataFrame:
    """paths: {loc_id: {date: value}}; the scenario value is the larger of the real value and the path."""
    s = series.copy()
    s["real"] = s.aqi
    for loc, path in paths.items():
        m = s.loc_id.eq(loc) & s.date.isin(path.keys())
        s.loc[m, "aqi"] = np.maximum(s.loc[m, "aqi"].to_numpy(float), s.loc[m, "date"].map(path).to_numpy(float))
    return s


def replay(series: pd.DataFrame, p: dict, decision_model: str, horizon: int, verbose: bool = False) -> pd.DataFrame:
    """The decision forecast at the decision horizon, as issued, on the scenario series."""
    df = run_engine(series[["loc_id", "date", "aqi"]], p, verbose=verbose)
    d = df[(df.model == decision_model) & (df.h == horizon) & df.target.notna()].copy()
    return d[["loc_id", "issue", "target", "yhat", "lo", "hi", "y_obs"]].sort_values(["loc_id", "issue"]).reset_index(drop=True)


def score(dec: pd.DataFrame, band_fc, band_obs, episode: dict, step_days: int) -> pd.DataFrame:
    """dec: the decision forecast rows; band_fc(row) and band_obs(row) return a band name for the forecast and for
    the observation of a row; episode: {loc_id: (first_date, last_date)} of the injected path. One row per location."""
    out = []
    for loc, g in dec.groupby("loc_id"):
        g = g.sort_values("target").copy()
        g["fc"] = [band_fc(r) for r in g.itertuples()]
        g["ob"] = [band_obs(r) for r in g.itertuples()]
        e0, e1 = episode[loc]
        inside = g[(g.target >= e0) & (g.target <= e1)]
        high = inside[inside.ob.map(RANK) >= 1]
        if len(high) == 0:
            out.append(dict(loc_id=loc, onset=None)); continue
        onset = high.target.iloc[0]
        last_high = high.target.iloc[-1]
        act_days = high[high.ob == "ACT"]
        onset_act = act_days.target.iloc[0] if len(act_days) else None
        # the first flag: issues from one horizon before the episode starts, so that a flag can precede the onset
        cand = g[(g.target >= e0)]
        fv = cand[cand.fc.map(RANK) >= 1]
        fa = cand[cand.fc == "ACT"]
        first_v = fv.issue.iloc[0] if len(fv) else None
        first_a = fa.issue.iloc[0] if len(fa) else None
        days = lambda a, b: int(round((pd.Timestamp(a) - pd.Timestamp(b)).days / step_days))
        lead_v = days(onset, first_v) if first_v else None
        lead_a = days(onset_act, first_a) if (first_a and onset_act) else None
        hits = int((high.fc.map(RANK) >= 1).sum()); misses = len(high) - hits
        act_hits = int((act_days.fc == "ACT").sum()); act_misses = len(act_days) - act_hits
        after = g[(g.target > last_high) & (g.ob == "ROUTINE")]
        standing = int((after.fc.map(RANK) >= 1).sum())
        peak_obs = float(inside.y_obs.max())
        out.append(dict(loc_id=loc, onset=onset, last_high=last_high, onset_act=onset_act, peak_obs=peak_obs,
                        n_high=len(high), n_act=len(act_days), first_flag_verify=first_v, first_flag_act=first_a,
                        lead_verify=lead_v, lead_act=lead_a, hits=hits, misses=misses, act_hits=act_hits, act_misses=act_misses,
                        standing_after=standing))
    return pd.DataFrame(out)


def summarize(S: pd.DataFrame) -> dict:
    s = S[S.onset.notna()]
    lv = s.lead_verify.dropna().astype(int); la = s.lead_act.dropna().astype(int)
    return dict(n_locations=int(len(S)), n_with_episode=int(len(s)),
                onset_first=str(s.onset.min()) if len(s) else None, onset_last=str(s.onset.max()) if len(s) else None,
                n_high=int(s.n_high.sum()), n_act=int(s.n_act.sum()), hits=int(s.hits.sum()), misses=int(s.misses.sum()),
                act_hits=int(s.act_hits.sum()), act_misses=int(s.act_misses.sum()),
                standing_after=int(s.standing_after.sum()),
                flagged_verify=int(s.first_flag_verify.notna().sum()), flagged_act=int(s.first_flag_act.notna().sum()),
                lead_verify_median=float(lv.median()) if len(lv) else None, lead_verify_min=int(lv.min()) if len(lv) else None,
                lead_verify_max=int(lv.max()) if len(lv) else None, lead_verify_before=int((lv > 0).sum()), lead_verify_on=int((lv == 0).sum()),
                lead_verify_after=int((lv < 0).sum()),
                lead_act_median=float(la.median()) if len(la) else None, lead_act_min=int(la.min()) if len(la) else None,
                lead_act_max=int(la.max()) if len(la) else None, lead_act_before=int((la > 0).sum()), lead_act_after=int((la < 0).sum()),
                n_with_act=int(s.onset_act.notna().sum()))


def macro(name: str, value) -> str:
    return "\\newcommand{\\%s}{%s}" % (name, value)


def fmt_lead(v) -> str:
    """A signed lead: '+2', '0', '-1', '+1.5'; '--' when there was no flag."""
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "--"
    v = float(v)
    if abs(v) < 1e-9:
        return "0"
    return f"{v:+.0f}" if abs(v - round(v)) < 1e-9 else f"{v:+.1f}"
