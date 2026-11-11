"""
13_map_usa_tikz.py -- right panel of the main figure: a TikZ map of the United States with a
ribbon from every US origin airport in the model to Los Angeles (width proportional to the
expected infectious measles arrivals) and states shaded by the wastewater detection rate.

Projection: Albers equal-area conic on the sphere (lower 48: standard parallels 29.5 N and
45.5 N, origin 23 N, central meridian 96 W); Alaska (scaled 0.35) and Hawaii as insets below
the lower 48, as in the usual 'Albers USA' composite.  Ribbons from inset airports run
straight from the inset to Los Angeles.  Territories (Puerto Rico, Guam, ...) are not drawn.

Ribbons: the great circle to LAX, projected, drawn two-sided: blue side (left of the direction
of travel) proportional to the 2026 expectation, gold side (right) to the LA28 expectation,
both per 30 days, width_pt = w0 + k sqrt(E) (config map_usa).  Origins drawn: every US airport
whose attributed passengers in either scenario reach network.plot_min_passengers.

State shading: shrunk wastewater detection rate at config map_usa.shade_issue (script 03b),
square-root scale from white to UCLA blue; unmonitored states are hatched.

Inputs   data/raw/natural_earth_110m_us_states.geojson, importation_landscape.csv,
         wastewater_state_monthly.csv, airports.csv, config (map_usa)
Outputs  tex/map_usa.tex, tex/map_usa_legend.tex, tex/map_usa_top_origins.tex,
         figures/map_usa.pdf/.png, figures/main_figure.png (README composite)
"""
from __future__ import annotations

import importlib
import json
import math
import shutil
import subprocess

import numpy as np
import pandas as pd

from common import ROOT, load_config, log

CFG = load_config()
RAW, INTERIM, PROC, FIG = (CFG["paths"][k] for k in ("raw", "interim", "processed", "figures"))
M = CFG["map_usa"]
TEX = ROOT / "tex"
LAX = (33.942501, -118.407997)
m12 = importlib.import_module("12_map_tikz")
great_circle, offset_polyline, fmt = m12.great_circle, m12.offset_polyline, m12.fmt
CM_PER_PT = 2.54 / 72.27


class Albers:
    """Albers equal-area conic projection on the sphere; output in cm after scale and offset."""

    def __init__(self, spec: dict, scale_cm: float):
        p1, p2 = map(math.radians, spec["parallels"])
        self.n = (math.sin(p1) + math.sin(p2)) / 2
        self.C = math.cos(p1) ** 2 + 2 * self.n * math.sin(p1)
        self.rho0 = math.sqrt(self.C - 2 * self.n * math.sin(math.radians(spec["origin_lat"]))) / self.n
        self.lam0 = math.radians(spec["central_longitude"])
        self.k = scale_cm * spec.get("scale", 1.0)
        self.dx = self.dy = 0.0

    def __call__(self, lat: float, lon: float) -> tuple[float, float]:
        rho = math.sqrt(max(self.C - 2 * self.n * math.sin(math.radians(lat)), 0.0)) / self.n
        th = self.n * (math.radians(lon) - self.lam0)
        return rho * math.sin(th) * self.k + self.dx, (self.rho0 - rho * math.cos(th)) * self.k + self.dy


def state_rings() -> dict:
    g = json.load(open(RAW / "natural_earth_110m_us_states.geojson"))
    out = {}
    for f in g["features"]:
        geom = f["geometry"]
        polys = [geom["coordinates"]] if geom["type"] == "Polygon" else list(geom["coordinates"])
        out[f["properties"]["postal"]] = [poly[0] for poly in polys]
    return out


def bbox(pts):
    return min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)


def width_pt(e30: float) -> float:
    return M["width_floor_pt"] + M["width_scale_pt"] * math.sqrt(max(e30, 0.0))


def main() -> None:
    airports = pd.read_csv(INTERIM / "airports.csv").set_index("iata")
    L = pd.read_csv(PROC / "importation_landscape.csv")
    W = L[L.scenario == "wc26"].set_index("origin"); A = L[L.scenario == "la28"].set_index("origin")
    thr = CFG["network"]["plot_min_passengers"]
    states = state_rings()
    # ---- layout: lower 48 scaled to width_cm; insets anchored below its lower-left ------
    unit = Albers(M["lower48"], 1.0)
    pts = [unit(lat, lon) for st, rings in states.items() if st not in ("AK", "HI") for ring in rings for lon, lat in ring]
    bx0, by0, bx1, by1 = bbox(pts)
    scale_cm = M["width_cm"] / (bx1 - bx0)
    P48 = Albers(M["lower48"], scale_cm); P48.dx, P48.dy = -bx0 * scale_cm, -by0 * scale_cm
    proj = {"lower48": P48}
    for key in ("alaska", "hawaii"):
        P = Albers(M[key], scale_cm)
        rings = [[(lon, lat) for lon, lat in ring] for ring in states["AK" if key == "alaska" else "HI"]]
        q = [P(lat, lon) for ring in rings for lon, lat in ring]
        if key == "hawaii":                                   # main islands only
            q = [p for p, (lon, lat) in zip(q, [pt for ring in rings for pt in ring]) if lon > -161]
        qx0, qy0, qx1, qy1 = bbox(q)
        ax, ay = M[key]["anchor"]
        P.dx, P.dy = ax * M["width_cm"] - qx0, ay * M["width_cm"] - qy1 - 0.05 - (0.0 if key == "hawaii" else 0.0)
        proj[key] = P
    frame = {"lower48": [], "alaska": [], "hawaii": []}
    for st, rings in states.items():
        key = "alaska" if st == "AK" else "hawaii" if st == "HI" else "lower48"
        for ring in rings:
            if key == "hawaii" and max(lon for lon, lat in ring) < -161:
                continue
            frame[key].append((st, [proj[key](lat, lon) for lon, lat in ring]))

    def place(lat, lon, region):
        return proj[region](lat, lon)

    def region_of(st):
        return "alaska" if st == "AK" else "hawaii" if st == "HI" else "lower48"

    # ---- origins --------------------------------------------------------------------
    rows = []
    for o in sorted(set(W[W.pax_window >= thr].index) | set(A[A.pax_window >= thr].index)):
        if o not in airports.index or airports.iso3[o] != "USA" or not np.isfinite(airports.lat[o]):
            continue
        reg = str(airports.region_iso[o])
        st = reg.split("-")[1] if reg.startswith("US-") and len(reg) == 5 else None
        if st is None or st not in states:
            continue                                            # territories are not drawn
        e26 = float(W.exp_inf_arrivals_per_day.get(o, 0.0) * 30) if o in W.index else 0.0
        e28 = float(A.exp_inf_arrivals_per_day.get(o, 0.0) * 30) if o in A.index else 0.0
        rows.append(dict(origin=o, lat=airports.lat[o], lon=airports.lon[o], state=st, region=region_of(st),
                         e26=np.nan_to_num(e26), e28=np.nan_to_num(e28), city=airports.city[o]))
    R = pd.DataFrame(rows).sort_values("e26")
    skipped = [o for o in set(W[W.pax_window >= thr].index) if o in airports.index and airports.iso3[o] == "USA" and o not in set(R.origin)]
    log(f"{len(R)} US origin airports on the map; not drawn (territories): {sorted(skipped)}")
    # ---- state shading from the wastewater allocation ---------------------------------
    Mw = pd.read_csv(PROC / "wastewater_state_monthly.csv")
    S = Mw[Mw.issue == M["shade_issue"]].set_index("state_iso")
    rmax = S.rate_shrunk.max()
    shade = {st[3:]: (math.sqrt(r.rate_shrunk / rmax), r.n_samples > 0) for st, r in S.iterrows()}
    # ---- picture ----------------------------------------------------------------------
    out = [f"% generated by code/13_map_usa_tikz.py -- do not edit ({len(R)} origins)",
           "\\begin{tikzpicture}[line cap=round, line join=round]"]
    for key in ("lower48", "alaska", "hawaii"):
        for st, ring in frame[key]:
            s, mon = shade.get(st, (0.0, False))
            pct = int(round(5 + 45 * s))
            pat = "" if mon else ", pattern=north east lines, pattern color=uclaBlue!30"
            out.append(f"\\filldraw[fill=uclaBlue!{pct}!white, draw=white, line width=0.3pt{pat}] {fmt(ring, 2)} -- cycle;")
    # inset frames
    for key in ("alaska", "hawaii"):
        q = [p for _, ring in frame[key] for p in ring]
        qx0, qy0, qx1, qy1 = bbox(q)
        out.append(f"\\draw[mapOutline] ({qx0-0.08:.2f},{qy0-0.08:.2f}) rectangle ({qx1+0.08:.2f},{qy1+0.08:.2f});")
    lax = place(*LAX, "lower48")
    for r in R.itertuples():
        if r.region == "lower48":
            xy = [place(la, lo, "lower48") for la, lo in great_circle(r.lat, r.lon, *LAX)]
        else:
            p0 = place(r.lat, r.lon, r.region)
            xy = [(p0[0] + (lax[0] - p0[0]) * t, p0[1] + (lax[1] - p0[1]) * t) for t in np.linspace(0, 1, 12)]
        for e, col, side in [(r.e26, "uclaBlue", +1), (r.e28, "uclaDeepGold", -1)]:
            w = width_pt(e)
            shifted = offset_polyline(xy, side * 0.5 * w * CM_PER_PT)
            op = 0.9 if e >= 0.003 else 0.5
            out.append(f"\\draw[{col}, line width={w:.2f}pt, opacity={op}] {fmt(shifted)};")
    for r in R.itertuples():
        x, y = place(r.lat, r.lon, r.region)
        out.append(f"\\fill[cGrey] ({x:.3f},{y:.3f}) circle (0.4pt);")
    # labels: largest expectations, pushed away from Los Angeles and from one another
    top = R.assign(m=R[["e26", "e28"]].max(axis=1)).sort_values("m", ascending=False).head(int(M["labels"]))
    placed = []
    for r in top.itertuples():
        x, y = place(r.lat, r.lon, r.region)
        base = math.atan2(y - lax[1], x - lax[0])
        pos = None
        for k in range(8):
            ang = base + (k // 2) * (math.pi / 4) * (1 if k % 2 == 0 else -1)
            px, py = x + 0.25 * math.cos(ang), y + 0.25 * math.sin(ang)
            if all(math.hypot(px - qx, py - qy) > 0.5 for qx, qy in placed):
                pos = (px, py); break
        if pos is None:
            continue
        placed.append(pos)
        anchor = "west" if pos[0] >= x else "east"
        out.append(f"\\node[anchor={anchor}, font=\\sffamily\\bfseries\\tiny, text=uclaDarkestBlue, fill=white, fill opacity=0.75, "
                   f"text opacity=1, inner sep=0.8pt, rounded corners=1pt] at ({pos[0]:.3f},{pos[1]:.3f}) {{{r.origin}}};")
    out.append(f"\\fill[uclaDeepGold, draw=white, line width=0.5pt] ({lax[0]:.3f},{lax[1]:.3f}) circle (2.4pt);")
    out.append(f"\\node[anchor=east, font=\\sffamily\\bfseries\\tiny, text=uclaDarkestBlue, fill=white, fill opacity=0.75, text opacity=1, "
               f"inner sep=1pt, rounded corners=1pt] at ({lax[0]-0.12:.3f},{lax[1]-0.05:.3f}) {{Los Angeles}};")
    out.append("\\end{tikzpicture}")
    (TEX / "map_usa.tex").write_text("\n".join(out) + "\n")
    log("wrote tex/map_usa.tex")
    # ---- legend ------------------------------------------------------------------------
    leg = ["% generated by code/13_map_usa_tikz.py -- do not edit", "\\begin{tikzpicture}[line cap=round]",
           "\\node[anchor=west, font=\\sffamily\\tiny, inner sep=0pt] at (0,0) {ribbon width: expected infectious arrivals in the next 30 days};"]
    x = 0.0
    for v in [0.01, 0.05, 0.2, 0.5]:
        leg.append(f"\\draw[uclaBlue, line width={width_pt(v):.2f}pt] ({x:.2f},-0.42) -- ({x+0.7:.2f},-0.42);")
        leg.append(f"\\node[anchor=west, font=\\sffamily\\tiny, inner sep=1pt] at ({x+0.72:.2f},-0.42) {{{v:g}}};")
        x += 1.45
    leg.append("\\draw[uclaBlue, line width=2.2pt] (0,-0.82) -- (0.7,-0.82); \\node[anchor=west, font=\\sffamily\\tiny, inner sep=1pt] at (0.72,-0.82) {2026 forecast (left side of each ribbon)};")
    leg.append("\\draw[uclaDeepGold, line width=2.2pt] (0,-1.17) -- (0.7,-1.17); \\node[anchor=west, font=\\sffamily\\tiny, inner sep=1pt] at (0.72,-1.17) {LA28 scenario (right side)};")
    leg.append("\\node[anchor=west, font=\\sffamily\\tiny, inner sep=1pt] at (0,-1.55) {state shading: share of wastewater samples with measles, "
               f"{pd.Timestamp(M['shade_issue'] + '-01').strftime('%B')} 2026 issue}};")
    x = 0.0
    for pct, lab in [(5, "0"), (20, ""), (35, ""), (50, f"{100*rmax:.0f}\\%")]:
        leg.append(f"\\fill[uclaBlue!{pct}!white] ({x:.2f},-1.97) rectangle ({x+0.45:.2f},-1.77);")
        if lab:
            leg.append(f"\\node[anchor=west, font=\\sffamily\\tiny, inner sep=1pt] at ({x+0.47:.2f},-1.87) {{{lab}}};")
        x += 0.47 if not lab else 0.95
    leg.append(f"\\fill[pattern=north east lines, pattern color=uclaBlue!30] ({x+0.4:.2f},-1.97) rectangle ({x+0.85:.2f},-1.77);")
    leg.append(f"\\node[anchor=west, font=\\sffamily\\tiny, inner sep=1pt] at ({x+0.87:.2f},-1.87) {{no monitored plant}};")
    leg.append("\\end{tikzpicture}")
    (TEX / "map_usa_legend.tex").write_text("\n".join(leg) + "\n")
    tbl = ["% generated by code/13_map_usa_tikz.py -- do not edit", "\\begin{tabular}{@{}l l r r@{}}", "\\toprule",
           "Origin & & 2026 & LA28 \\\\", "\\midrule"]
    for r in top.head(10).itertuples():
        city = str(r.city).replace("&", "\\&")
        tbl.append(f"{r.origin} & {city}, {r.state} & {r.e26:.3f} & {r.e28:.3f} \\\\")
    tbl += ["\\bottomrule", "\\end{tabular}"]
    (TEX / "map_usa_top_origins.tex").write_text("\n".join(tbl) + "\n")
    log("wrote tex/map_usa_legend.tex, tex/map_usa_top_origins.tex")
    # ---- standalone compilation ---------------------------------------------------------
    sa = TEX / "map_usa_standalone.tex"
    sa.write_text("\\documentclass[tikz,border=2pt]{standalone}\n\\usepackage[T1]{fontenc}\n\\usepackage{xcolor}\n"
                  "\\usetikzlibrary{patterns}\n\\input{map_colors.tex}\n\\begin{document}\n\\input{map_usa.tex}\n\\end{document}\n")
    r = subprocess.run(["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "map_usa_standalone.tex"],
                       cwd=TEX, capture_output=True, text=True)
    if r.returncode != 0:
        log(r.stdout[-2000:]); raise SystemExit("US map compilation failed")
    shutil.move(TEX / "map_usa_standalone.pdf", FIG / "map_usa.pdf")
    for ext in ("aux", "log"):
        (TEX / f"map_usa_standalone.{ext}").unlink(missing_ok=True)
    subprocess.run(["pdftoppm", "-png", "-r", "250", "-singlefile", str(FIG / "map_usa.pdf"), str(FIG / "map_usa")], check=True)
    log("wrote figures/map_usa.pdf/.png")
    try:
        from PIL import Image
        left = Image.open(FIG / "trends_decision.png"); right = Image.open(FIG / "map_usa.png")
        sc = left.height * 0.62 / right.height
        right = right.resize((int(right.width * sc), int(right.height * sc)))
        canvas = Image.new("RGB", (left.width + right.width + 60, left.height), "white")
        canvas.paste(left, (0, 0)); canvas.paste(right, (left.width + 60, int((left.height - right.height) * 0.25)))
        canvas.save(FIG / "main_figure.png")
        log("wrote figures/main_figure.png")
    except ImportError:
        log("PIL not available: figures/main_figure.png not written")


if __name__ == "__main__":
    main()
