"""06_crosscheck_extraction.py -- check the committed pull against an independent extraction from the same portal.

Input    data/external/LA_County_Norovirus_GII_WastewaterSCAN_2025_2026.csv   C. Sinai's extraction (27 October 2026) of the
         norovirus GII rows for Hyperion and the A. K. Warren facility (JWPCP), 1 January 2025 - 16 September 2026, with
         noro_pmmov = pcr_target_avg_conc / hum_frac_mic_conc x 1e6 and a centred five-sample trimmed average of it
         data/raw/cdph_nov_gii_socal.csv                                      this repository's pull (00_fetch_data.py)
Output   data/processed/crosscheck_extraction.json
Checks   the two files hold the same (plant, date) rows over the extraction's span; the concentrations agree to floating
         point; noro_pmmov is the stated ratio; the trimmed average is the mean of the middle three of the five samples
         centred on each sample (the window truncated at the ends of the series). The pipeline does not use the file.
"""
from __future__ import annotations
import json
import numpy as np
import pandas as pd
from common import PROCESSED, path, provenance

EXT = "data/external/LA_County_Norovirus_GII_WastewaterSCAN_2025_2026.csv"
c = pd.read_csv(path(EXT)); c["date"] = pd.to_datetime(c.sample_collect_date)
m = pd.read_csv(path("data/raw/cdph_nov_gii_socal.csv")); m["date"] = pd.to_datetime(m.sample_collect_date)
mm = m[m.site_id.isin(c.site_id.unique()) & (m.date >= c.date.min()) & (m.date <= c.date.max())]
j = c.merge(mm[["site_id", "date", "pcr_target_avg_conc", "hum_frac_mic_conc"]], on=["site_id", "date"], how="outer",
            suffixes=("_ext", "_pull"), indicator=True)
both = j[j._merge == "both"]
c = c.sort_values(["site_id", "date"]).reset_index(drop=True)
ta = np.full(len(c), np.nan)
for sid, g in c.groupby("site_id"):
    v = g.noro_pmmov.to_numpy(); idx = g.index.to_numpy(); n = len(v)
    for k in range(n):
        w = np.sort(v[max(0, k - 2):min(n, k + 3)]); ta[idx[k]] = w[1:-1].mean() if len(w) >= 3 else w.mean()
out = dict(
    extraction=EXT, rows_extraction=int(len(c)), rows_pull_same_span=int(len(mm)), span=[str(c.date.min().date()), str(c.date.max().date())],
    plants=sorted(c.site_id.unique().tolist()), rows_in_both=int(len(both)), rows_only_in_extraction=int((j._merge == "left_only").sum()),
    rows_only_in_pull=int((j._merge == "right_only").sum()),
    max_rel_diff_conc=float((np.abs(both.pcr_target_avg_conc_ext - both.pcr_target_avg_conc_pull) / both.pcr_target_avg_conc_pull).max()),
    max_rel_diff_pmmov=float((np.abs(both.hum_frac_mic_conc_ext - both.hum_frac_mic_conc_pull) / both.hum_frac_mic_conc_pull).max()),
    max_abs_diff_noro_pmmov_ratio=float(np.abs(c.noro_pmmov - c.pcr_target_avg_conc / c.hum_frac_mic_conc * 1e6).max()),
    max_rel_diff_trimmed_avg=float((np.abs(ta - c.noro_pmmov_trimmed_avg) / c.noro_pmmov_trimmed_avg).max()),
)
out["identical"] = bool(out["rows_only_in_extraction"] == 0 and out["rows_only_in_pull"] == 0 and out["max_rel_diff_conc"] < 1e-9
                        and out["max_rel_diff_pmmov"] < 1e-9 and out["max_rel_diff_trimmed_avg"] < 1e-9)
json.dump(out, open(PROCESSED / "crosscheck_extraction.json", "w"), indent=1)
print(json.dumps(out, indent=1))
provenance("code/06_crosscheck_extraction.py", ["data/processed/crosscheck_extraction.json"])
