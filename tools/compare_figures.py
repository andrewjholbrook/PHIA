#!/usr/bin/env python3
"""Compare two sets of figure files by content: text, fonts, and rendered pixels (PDF creation dates are ignored).

usage: python3 tools/compare_figures.py DIR_A DIR_B [--dpi 150]
Prints one line per PDF or PNG present in both directories; exits 1 if any differs.
"""
import pathlib, sys
import numpy as np
import pymupdf

def render(p, dpi):
    pm = pymupdf.open(p)[0].get_pixmap(dpi=dpi)
    return np.frombuffer(pm.samples, dtype=np.uint8).reshape(pm.height, pm.width, pm.n).astype(int)

def main():
    a, b = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
    dpi = int(sys.argv[sys.argv.index("--dpi") + 1]) if "--dpi" in sys.argv else 150
    bad = 0
    for f in sorted(a.iterdir()):
        g = b / f.name
        if f.suffix not in (".pdf", ".png") or not g.exists():
            continue
        if f.read_bytes() == g.read_bytes():
            print(f"identical bytes   {f.name}"); continue
        if f.suffix == ".pdf":
            da, db = pymupdf.open(f), pymupdf.open(g)
            same_text = [p.get_text() for p in da] == [p.get_text() for p in db]
            fa = sorted({x[3].split("+")[-1] for p in da for x in p.get_fonts()}); fb = sorted({x[3].split("+")[-1] for p in db for x in p.get_fonts()})
            ra, rb = render(f, dpi), render(g, dpi)
        else:
            from PIL import Image
            same_text, fa, fb = True, [], []
            ra, rb = np.asarray(Image.open(f).convert("RGB")).astype(int), np.asarray(Image.open(g).convert("RGB")).astype(int)
        same_px = ra.shape == rb.shape and bool((ra == rb).all())
        npx = int((np.abs(ra - rb).sum(axis=2) > 0).sum()) if ra.shape == rb.shape else -1
        if same_px and same_text and fa == fb:
            print(f"same content      {f.name}   (bytes differ: metadata only)")
        else:
            bad += 1
            print(f"DIFFERENT         {f.name}   text {'same' if same_text else 'differs'}; fonts {fa} vs {fb}; pixels differing {npx}")
    sys.exit(1 if bad else 0)

if __name__ == "__main__":
    main()
