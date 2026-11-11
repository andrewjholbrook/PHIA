"""Shared helpers: paths, configuration, provenance log, bands, date formatting."""
from __future__ import annotations
import datetime as dt
import hashlib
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

BAND_RANK = {"ROUTINE": 0, "VERIFY": 1, "ACT": 2}
RANK_BAND = {v: k for k, v in BAND_RANK.items()}


def load_config() -> dict:
    with open(CODE / "config.yaml") as f:
        return yaml.safe_load(f)


def path(rel: str) -> pathlib.Path:
    return ROOT / rel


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


def outcome(band_fc: str, band_obs: str) -> str:
    f, o = BAND_RANK[band_fc] >= 1, BAND_RANK[band_obs] >= 1
    return "hit" if f and o else "false" if f else "miss" if o else "quiet"


def fmt_day(d) -> str:
    d = dt.date.fromisoformat(str(d)[:10])
    return f"{d.day} {d.strftime('%B')}"


def fmt_day_short(d) -> str:
    d = dt.date.fromisoformat(str(d)[:10])
    return f"{d.day} {d.strftime('%b')}"


def fmt_day_year(d) -> str:
    d = dt.date.fromisoformat(str(d)[:10])
    return f"{d.day} {d.strftime('%B %Y')}"
