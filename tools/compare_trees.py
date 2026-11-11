#!/usr/bin/env python3
"""Compare the outputs of two copies of a pipeline (or of the whole pipelines/ folder), file by file.

    python3 tools/compare_trees.py A B

For every file under data/interim, data/processed, tex, and figures present in either tree: identical bytes; same
content (a gzip file whose decompressed bytes agree, a PDF or PNG whose text, fonts, and pixels agree); equal to
rounding (a CSV or JSON file whose text agrees and whose numbers agree to a relative 1e-9: the last digits of a sum can
depend on the processor); or different. Used to check a rebuild from raw inputs against the outputs it is meant to
reproduce. Exit 1 if anything differs or is missing on one side (provenance logs, which carry clock times, are skipped;
--allow-missing-in-a tolerates files the first tree lacks).
"""
import gzip, hashlib, pathlib, sys
import numpy as np

SUBS = ("data/interim", "data/processed", "tex", "figures")
SKIP = {"PROVENANCE.md"}


def content_same(a, b):
    if a.suffix == ".gz":
        return gzip.decompress(a.read_bytes()) == gzip.decompress(b.read_bytes()), "gzip header only"
    if a.suffix == ".npz":
        x, y = np.load(a, allow_pickle=True), np.load(b, allow_pickle=True)
        return sorted(x.files) == sorted(y.files) and all(np.array_equal(x[k], y[k]) for k in x.files), "zip container only"
    if a.suffix in (".pdf", ".png"):
        import pymupdf
        if a.suffix == ".pdf":
            da, db = pymupdf.open(a), pymupdf.open(b)
            if len(da) != len(db) or [p.get_text() for p in da] != [p.get_text() for p in db]:
                return False, ""
            if sorted({x[3].split("+")[-1] for p in da for x in p.get_fonts()}) != sorted({x[3].split("+")[-1] for p in db for x in p.get_fonts()}):
                return False, ""
            for pa, pb in zip(da, db):
                ma, mb = pa.get_pixmap(dpi=150), pb.get_pixmap(dpi=150)
                if ma.samples != mb.samples:
                    return False, ""
            return True, "creation date only"
        from PIL import Image
        x, y = np.asarray(Image.open(a).convert("RGB")), np.asarray(Image.open(b).convert("RGB"))
        return x.shape == y.shape and bool((x == y).all()), "encoding only"
    if a.suffix == ".csv":
        import pandas as pd
        try:
            x, y = pd.read_csv(a, low_memory=False), pd.read_csv(b, low_memory=False)
        except Exception:
            return False, ""
        if x.shape != y.shape or list(x.columns) != list(y.columns):
            return False, ""
        worst = 0.0
        for c in x.columns:
            if x[c].dtype.kind in "fiu" and y[c].dtype.kind in "fiu":
                u, v = x[c].to_numpy(float), y[c].to_numpy(float)
                if not np.array_equal(np.isnan(u), np.isnan(v)) or not np.allclose(u, v, rtol=1e-9, atol=1e-12, equal_nan=True):
                    return False, ""
                with np.errstate(invalid="ignore", divide="ignore"):
                    r = np.abs(u - v) / np.maximum(np.abs(v), 1e-300)
                worst = max(worst, float(np.nanmax(r)) if np.isfinite(r).any() else 0.0)
            elif not (x[c].fillna("").astype(str) == y[c].fillna("").astype(str)).all():
                return False, ""
        return True, f"numbers equal to a relative {worst:.0e}"
    if a.suffix == ".json":
        import json, math
        def eq(u, v):
            if isinstance(u, dict) and isinstance(v, dict):
                return set(u) == set(v) and all(eq(u[k], v[k]) for k in u)
            if isinstance(u, list) and isinstance(v, list):
                return len(u) == len(v) and all(eq(p, q) for p, q in zip(u, v))
            if isinstance(u, (int, float)) and isinstance(v, (int, float)) and not isinstance(u, bool):
                return (math.isnan(u) and math.isnan(v)) or math.isclose(u, v, rel_tol=1e-9, abs_tol=1e-12)
            return u == v
        try:
            return eq(json.load(open(a)), json.load(open(b))), "numbers equal to a relative 1e-9"
        except Exception:
            return False, ""
    return False, ""


def main():
    A, B = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
    roots = [p for p in sorted(A.iterdir()) if (p / "code").is_dir()] if not (A / "code").is_dir() else [A]
    counts = dict(identical=0, same=0, rounding=0, different=0, only_a=0, only_b=0); notes = []
    for ra in roots:
        rb = B / ra.name if ra != A else B
        names = set()
        for sub in SUBS:
            for r in (ra, rb):
                names |= {str(p.relative_to(r)) for p in (r / sub).rglob("*") if p.is_file() and p.name not in SKIP and "__pycache__" not in p.parts}
        for n in sorted(names):
            a, b = ra / n, rb / n
            label = f"{ra.name}/{n}"
            if not a.exists():
                if "--allow-missing-in-a" not in sys.argv: counts["only_b"] += 1; notes.append(f"only in B   {label}")
                continue
            if not b.exists(): counts["only_a"] += 1; notes.append(f"only in A   {label}"); continue
            if hashlib.sha256(a.read_bytes()).digest() == hashlib.sha256(b.read_bytes()).digest():
                counts["identical"] += 1; continue
            ok, why = content_same(a, b)
            if ok and why.startswith("numbers"): counts["rounding"] += 1; notes.append(f"equal to rounding ({why})   {label}")
            elif ok: counts["same"] += 1; notes.append(f"same content ({why})   {label}")
            else: counts["different"] += 1; notes.append(f"DIFFERENT   {label}")
    for n in notes:
        if "--quiet" not in sys.argv or not n.startswith("same content"):
            print(n)
    print(f"\n{counts['identical']} identical, {counts['same']} same content, {counts['rounding']} equal to rounding, {counts['different']} different, "
          f"{counts['only_a']} only in A, {counts['only_b']} only in B")
    sys.exit(1 if counts["different"] or counts["only_a"] or counts["only_b"] else 0)


if __name__ == "__main__":
    main()
