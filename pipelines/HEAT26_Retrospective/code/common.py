"""Shared helpers: paths, configuration, provenance log, heat index, bands."""
from __future__ import annotations
import datetime as dt
import hashlib
import pathlib
import numpy as np
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
CODE = ROOT / "code"
DATA = ROOT / "data"
RAW = DATA / "raw"
EXTERNAL = DATA / "external"
PROCESSED = DATA / "processed"
FIGURES = ROOT / "figures"
TEX = ROOT / "tex"
for p in (PROCESSED, FIGURES, TEX):
    p.mkdir(parents=True, exist_ok=True)

BAND_RANK = {"ROUTINE": 0, "VERIFY": 1, "ACT": 2}
RANK_BAND = {v: k for k, v in BAND_RANK.items()}


def load_config() -> dict:
    with open(CODE / "config.yaml") as f:
        return yaml.safe_load(f)


def path(rel: str) -> pathlib.Path:
    return ROOT / rel


def smoke(cfg: dict, key: str) -> pathlib.Path:
    """A file of the smoke chain (AQI26_Retrospective), read in place; config.yaml `sites` holds the paths."""
    p = (ROOT / cfg["sites"][key]).resolve()
    if not p.exists():
        raise SystemExit(f"missing {p}\nThe heat chain reads the smoke chain's files in place and keeps no copy: "
                         "run AQI26_Retrospective (the directory beside this one) first.")
    return p


def provenance(script: str, outputs: list[str], note: str = "") -> None:
    pf = DATA / "PROVENANCE.md"
    new = not pf.exists()
    with open(pf, "a") as f:
        if new:
            f.write("# Provenance\n\nOne line per derived file: file, script, time, SHA-256 (first 12), note.\n\n")
        for out in outputs:
            p = ROOT / out
            h = hashlib.sha256(p.read_bytes()).hexdigest()[:12] if p.exists() else "missing"
            f.write(f"- `{out}` <- `{script}` at {dt.datetime.now().isoformat(timespec='seconds')} sha256:{h} {note}\n")


def heat_index_f(t_f, rh):
    """NWS heat index in degrees F from air temperature (F) and relative humidity (%).
    Rothfusz (1990) regression with the NWS adjustments; the simple formula below 80 F (weather.gov/ama/heatindex)."""
    t = np.asarray(t_f, dtype=float); r = np.asarray(rh, dtype=float)
    simple = 0.5 * (t + 61.0 + (t - 68.0) * 1.2 + r * 0.094)
    hi = simple.copy()
    full = (-42.379 + 2.04901523 * t + 10.14333127 * r - 0.22475541 * t * r - 0.00683783 * t * t - 0.05481717 * r * r
            + 0.00122874 * t * t * r + 0.00085282 * t * r * r - 0.00000199 * t * t * r * r)
    adj_lo = ((13.0 - r) / 4.0) * np.sqrt(np.clip((17.0 - np.abs(t - 95.0)) / 17.0, 0, None))
    adj_hi = ((r - 85.0) / 10.0) * ((87.0 - t) / 5.0)
    full = np.where((r < 13) & (t >= 80) & (t <= 112), full - adj_lo, full)
    full = np.where((r > 85) & (t >= 80) & (t <= 87), full + adj_hi, full)
    use_full = (simple + t) / 2.0 >= 80.0
    hi = np.where(use_full, full, simple)
    return hi


def rh_from_t_td(t_f, td_f):
    """Relative humidity (%) from air and dew-point temperature (F), Magnus formula."""
    t = (np.asarray(t_f, dtype=float) - 32.0) * 5.0 / 9.0
    td = (np.asarray(td_f, dtype=float) - 32.0) * 5.0 / 9.0
    a, b = 17.625, 243.04
    rh = 100.0 * np.exp(a * td / (b + td)) / np.exp(a * t / (b + t))
    return np.clip(rh, 1.0, 100.0)


def band_of(hi: float, cfg: dict) -> str:
    b = cfg["decision_bands"]
    if hi >= b["act"]:
        return "ACT"
    if hi >= b["verify"]:
        return "VERIFY"
    return "ROUTINE"


def fmt_day(d) -> str:
    d = dt.date.fromisoformat(str(d)[:10])
    return f"{d.day} {d.strftime('%B')}"


def fmt_day_short(d) -> str:
    d = dt.date.fromisoformat(str(d)[:10])
    return f"{d.day} {d.strftime('%b')}"


def haversine_km(lat1, lon1, lat2, lon2):
    R = 6371.0
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dphi = p2 - p1; dl = np.radians(lon2 - lon1)
    a = np.sin(dphi / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 2 * R * np.arcsin(np.sqrt(a))
