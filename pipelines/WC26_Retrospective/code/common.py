"""
common.py -- shared helpers for the WC26_Retrospective pipeline.

Every numbered script imports this module.  It provides

* ``ROOT``          the repository root (the parent of ``code/``), so scripts can be
                    launched from any working directory;
* ``load_config()`` the parsed ``code/config.yaml`` with paths resolved to absolute
                    ``pathlib.Path`` objects;
* ``month_index``   helpers that turn (year, month) into an integer month index and
                    back, which is the time axis used by the monthly forecast engine;
* ``palette()``     the UCLA colour palette used by every figure in the PHIA project;
* ``log()``         a timestamped print so that pipeline logs are self-describing;
* ``write_csv()``   a wrapper that also records a one-line provenance note in
                    ``data/PROVENANCE.md`` (which file, which script, when, how many rows).

Nothing here does any analysis.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import os
import pathlib
import sys

import pandas as pd
import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "code" / "config.yaml"


# --------------------------------------------------------------------------- #
# configuration
# --------------------------------------------------------------------------- #
def load_config() -> dict:
    """Read ``config.yaml`` and resolve every entry of ``paths`` to an absolute path."""
    with open(CONFIG_PATH) as fh:
        cfg = yaml.safe_load(fh)
    for key, rel in cfg["paths"].items():
        cfg["paths"][key] = ROOT / rel
        cfg["paths"][key].mkdir(parents=True, exist_ok=True)
    return cfg


# --------------------------------------------------------------------------- #
# time axis
# --------------------------------------------------------------------------- #
def month_index(year: int, month: int) -> int:
    """Integer month index: January 2000 -> 0, February 2000 -> 1, ...

    The forecast engine works on this integer axis so that 'h months ahead' is
    literally ``t + h`` and calendar arithmetic never enters the model code.
    """
    return (int(year) - 2000) * 12 + (int(month) - 1)


def index_to_period(idx: int) -> str:
    """Inverse of :func:`month_index`, returned as 'YYYY-MM'."""
    year, m = divmod(int(idx), 12)
    return f"{2000 + year:04d}-{m + 1:02d}"


def period_to_index(period: str) -> int:
    """'YYYY-MM' -> integer month index."""
    y, m = period.split("-")
    return month_index(int(y), int(m))


# --------------------------------------------------------------------------- #
# UCLA palette (identical to viz_style.py in the HSOC replay)
# --------------------------------------------------------------------------- #
def palette(cfg: dict | None = None) -> dict:
    cfg = cfg or load_config()
    return dict(cfg["palette"])


# --------------------------------------------------------------------------- #
# logging / provenance
# --------------------------------------------------------------------------- #
def log(msg: str) -> None:
    stamp = _dt.datetime.now().strftime("%H:%M:%S")
    print(f"[{stamp}] {msg}", flush=True)


def sha256(path: os.PathLike, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            b = fh.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def write_csv(df: pd.DataFrame, path: os.PathLike, note: str = "") -> None:
    """Write ``df`` to ``path`` and append a provenance line to data/PROVENANCE.md.

    The provenance file is the machine-written companion to data/README.md: it says
    which script produced which file, when, and with how many rows/columns.
    """
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)
    script = pathlib.Path(sys.argv[0]).name if sys.argv and sys.argv[0] else "interactive"
    prov = ROOT / "data" / "PROVENANCE.md"
    new = not prov.exists()
    with open(prov, "a") as fh:
        if new:
            fh.write("# Provenance log\n\nOne line per file written by the pipeline "
                     "(script, timestamp, shape, note). Regenerated in full by `run_all.sh`.\n\n"
                     "| file | script | written | rows x cols | note |\n|---|---|---|---|---|\n")
        rel = path.relative_to(ROOT) if ROOT in path.parents else path
        fh.write(f"| `{rel}` | `{script}` | {_dt.datetime.now():%Y-%m-%d %H:%M} | "
                 f"{len(df)} x {df.shape[1]} | {note} |\n")
    log(f"wrote {path.relative_to(ROOT) if ROOT in path.parents else path} "
        f"({len(df)} rows, {df.shape[1]} cols)")


def keep_file(path: os.PathLike, note: str = "") -> None:
    """Record in data/PROVENANCE.md that ``path`` was not written in this run: the file of the last full run is kept."""
    path = pathlib.Path(path)
    script = pathlib.Path(sys.argv[0]).name if sys.argv and sys.argv[0] else "interactive"
    prov = ROOT / "data" / "PROVENANCE.md"
    new = not prov.exists()
    with open(prov, "a") as fh:
        if new:
            fh.write("# Provenance log\n\nOne line per file written by the pipeline "
                     "(script, timestamp, shape, note). Regenerated in full by `run_all.sh`.\n\n"
                     "| file | script | written | rows x cols | note |\n|---|---|---|---|---|\n")
        rel = path.relative_to(ROOT) if ROOT in path.parents else path
        fh.write(f"| `{rel}` | `{script}` | kept, not written | | {note} |\n")
    log(f"kept {path.relative_to(ROOT) if ROOT in path.parents else path}")


def reset_provenance() -> None:
    """Delete data/PROVENANCE.md so that a full re-run starts a clean log."""
    prov = ROOT / "data" / "PROVENANCE.md"
    if prov.exists():
        prov.unlink()
