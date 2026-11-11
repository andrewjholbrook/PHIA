# data/

- `raw/cdph_nov_gii_socal.csv` — the committed pull of 27 October 2026 from the California Department of Public Health's
  open wastewater surveillance dataset (Cal-SuWers network, NWSS format; CC BY), one row per norovirus GII sample at the
  six Southern California plants of `code/config.yaml`: `plant_key, site_id, wwtp_name, facility, county,
  population_served, lat, lon, sample_id, sample_collect_date, pcr_target, units, pcr_target_avg_conc (copies per g dry
  sludge), hum_frac_mic_conc (PMMoV, same units), pcr_target_below_lod, lod_sewage, quality_flag, qc_ignore,
  dashboard_ignore, analysis_ignore`. 3,525 rows, 12 December 2022 to 21 October 2026. `python3 code/00_fetch_data.py
  --force` re-pulls it by SQL from the portal's CKAN datastore (`datastore_search_sql`, resource
  `2742b824-3736-4292-90a9-7fad98e94c06`, `pcr_target = 'nov gii'`, by `site_id`). The pull is the same source as the
  CSV extracted from the portal for the two Los Angeles County plants (C. Sinai, 27 October 2026), kept under
  `external/` and checked against it.
- `external/LA_County_Norovirus_GII_WastewaterSCAN_2025_2026.csv` — C. Sinai's extraction from the same portal (27 October
  2026): the norovirus GII rows of Hyperion and the A. K. Warren facility, 1 January 2025 to 16 September 2026, with
  `noro_pmmov` (= `pcr_target_avg_conc / hum_frac_mic_conc` × 1e6) and `noro_pmmov_trimmed_avg` (the mean of the middle
  three of the five samples centred on each sample). `code/06_crosscheck_extraction.py` matches it to the pull: the same
  525 (plant, date) rows, concentrations equal to floating point, the ratio and the trimmed average reproduced
  (`processed/crosscheck_extraction.json`). Not an input to the pipeline.
- `external/counties.json` — county boundaries for the map, copied unchanged from `AQI26_Retrospective` v2.
- `processed/` — everything derived, written by the numbered scripts; `PROVENANCE.md` lists each file with the script
  that wrote it, the time and a hash.
