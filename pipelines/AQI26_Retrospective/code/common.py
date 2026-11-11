"""Shared helpers: paths, configuration, provenance log, AQI conversions."""
from __future__ import annotations
import datetime as dt
import hashlib
import os
import pathlib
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


def load_config() -> dict:
    with open(CODE / "config.yaml") as f:
        return yaml.safe_load(f)


def path(rel: str) -> pathlib.Path:
    return ROOT / rel


def provenance(script: str, outputs: list[str], note: str = "") -> None:
    """Append one line per output file to data/PROVENANCE.md."""
    pf = DATA / "PROVENANCE.md"
    new = not pf.exists()
    with open(pf, "a") as f:
        if new:
            f.write("# Provenance\n\nOne line per derived file: file, script, time, SHA-256 (first 12), note.\n\n")
        for out in outputs:
            p = ROOT / out
            h = hashlib.sha256(p.read_bytes()).hexdigest()[:12] if p.exists() else "missing"
            f.write(f"- `{out}` <- `{script}` at {dt.datetime.now().isoformat(timespec='seconds')} sha256:{h} {note}\n")


def aqi_to_conc(aqi: float, cfg: dict) -> float:
    """Invert the piecewise-linear PM2.5 AQI (2024 breakpoints) to a 24-h mean in ug/m3."""
    for ilo, ihi, clo, chi in cfg["aqi"]["breakpoints"]:
        if ilo <= aqi <= ihi:
            return clo + (aqi - ilo) * (chi - clo) / (ihi - ilo)
    if aqi > 500:
        return 325.4
    return 0.0


def band_of(aqi: float, cfg: dict) -> str:
    b = cfg["decision_bands"]
    if aqi >= b["act"]:
        return "ACT"
    if aqi >= b["verify"]:
        return "VERIFY"
    return "ROUTINE"


BAND_RANK = {"ROUTINE": 0, "VERIFY": 1, "ACT": 2}


def category_of(aqi: float) -> str:
    for lo, name in [(301, "Hazardous"), (201, "Very Unhealthy"), (151, "Unhealthy"),
                     (101, "Unhealthy for Sensitive Groups"), (51, "Moderate")]:
        if aqi >= lo:
            return name
    return "Good"


def fmt_day(d) -> str:
    """'20 June' style."""
    d = dt.date.fromisoformat(str(d)[:10])
    return f"{d.day} {d.strftime('%B')}"


def fmt_day_short(d) -> str:
    d = dt.date.fromisoformat(str(d)[:10])
    return f"{d.day} {d.strftime('%b')}"
