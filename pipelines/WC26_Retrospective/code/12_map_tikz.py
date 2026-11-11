"""
12_map_tikz.py -- the right panel of the main figure: a TikZ Equal Earth map with a ribbon from
every origin airport in the model to Los Angeles, ribbon width proportional to the expected
number of infectious measles arrivals.

Projection
    Equal Earth (Savric, Patterson & Jenny 2019), centred on the longitude of LAX:
        theta = asin( sqrt(3)/2 * sin(phi) )
        x = 2 sqrt(3) lambda cos(theta) / ( 3 (A1 + 3 A2 theta^2 + theta^6 (7 A3 + 9 A4 theta^2)) )
        y = theta (A1 + A2 theta^2 + theta^6 (A3 + A4 theta^2))
    with A1 = 1.340264, A2 = -0.081106, A3 = 0.000893, A4 = 0.003796.
    Land polygons (Natural Earth 1:110m) are clipped to the +/-180 degree window around the
    central meridian with a Sutherland-Hodgman half-plane clip, so that Eurasia, which the
    cut meridian (61.6 E) crosses, is drawn correctly on both edges of the map.

Ribbons
    Each origin's route is the great circle to LAX, sampled at 48 points, projected and
    split where it crosses the cut meridian.  The route is drawn as a two-sided ribbon:
    the blue side (offset to the left of the direction of travel) has width proportional
    to the expected infectious arrivals under the World Cup 2026 forecast, the gold side
    (right) under the LA28 scenario, both per 30 days so that the two windows compare:
        width_pt = w0 + k * sqrt(E)     (config map.width_floor_pt, map.width_scale_pt)
    Origins drawn: every airport whose attributed passengers in either scenario reach
    network.plot_min_passengers.

Inputs   data/raw/natural_earth_110m_land.geojson, data/processed/importation_landscape.csv,
         data/interim/airports.csv, config (map block)
Outputs  tex/map_equal_earth.tex     the TikZ picture, \\input by the paper
         tex/map_legend.tex          colour and width key
         tex/map_top_origins.tex     the ten largest origins (table in the appendix)
         figures/map_equal_earth.pdf / .png   standalone compilation of the same picture
"""
from __future__ import annotations

import json
import math
import shutil
import subprocess

import numpy as np
import pandas as pd

from common import ROOT, load_config, log

CFG = load_config()
RAW, INTERIM, PROC, FIG = (CFG["paths"][k] for k in ("raw", "interim", "processed", "figures"))
MAP = CFG["map"]
TEX = ROOT / "tex"
A1, A2, A3, A4 = 1.340264, -0.081106, 0.000893, 0.003796
LAX = (33.942501, -118.407997)
LAM0 = math.radians(MAP["central_longitude"])


# --------------------------------------------------------------------------- #
# projection
# --------------------------------------------------------------------------- #
def wrap(lon_rad: float) -> float:
    """Longitude relative to the central meridian, in (-pi, pi]."""
    d = lon_rad - LAM0
    while d <= -math.pi:
        d += 2 * math.pi
    while d > math.pi:
        d -= 2 * math.pi
    return d


def equal_earth(lat_deg: float, lon_deg: float) -> tuple[float, float]:
    """Project a (lat, lon) in degrees; longitude is wrapped around the central meridian."""
    return project_rel(lat_deg, math.degrees(wrap(math.radians(lon_deg))))


def project_rel(lat_deg: float, rel_lon_deg: float) -> tuple[float, float]:
    """Project with the longitude already relative to the central meridian (no wrapping,
    so that a point on the cut meridian stays on the side it was clipped to)."""
    phi, lam = math.radians(lat_deg), math.radians(rel_lon_deg)
    th = math.asin(math.sqrt(3) / 2 * math.sin(phi))
    th2 = th * th; th6 = th2 ** 3
    x = 2 * math.sqrt(3) * lam * math.cos(th) / (3 * (A1 + 3 * A2 * th2 + th6 * (7 * A3 + 9 * A4 * th2)))
    y = th * (A1 + A2 * th2 + th6 * (A3 + A4 * th2))
    return x * MAP["scale_cm"], y * MAP["scale_cm"]


def clip_half_plane(ring: list, keep_left: bool, cut: float) -> list:
    """Sutherland-Hodgman clip of a ring (in relative longitude) against lon = cut."""
    inside = (lambda p: p[0] <= cut) if keep_left else (lambda p: p[0] >= cut)
    out = []
    n = len(ring)
    for i in range(n):
        cur, prev = ring[i], ring[i - 1]
        if inside(cur):
            if not inside(prev):
                out.append(_intersect(prev, cur, cut))
            out.append(cur)
        elif inside(prev):
            out.append(_intersect(prev, cur, cut))
    return out


def _intersect(p, q, cut):
    t = (cut - p[0]) / (q[0] - p[0])
    return (cut, p[1] + t * (q[1] - p[1]))


def land_paths() -> list[list[tuple[float, float]]]:
    """Projected land rings, each a list of (x, y) in cm, clipped at the cut meridian."""
    g = json.load(open(RAW / "natural_earth_110m_land.geojson"))
    rings = []
    for f in g["features"]:
        geom = f["geometry"]
        polys = [geom["coordinates"]] if geom["type"] == "Polygon" else list(geom["coordinates"])
        for poly in polys:
            for ring in poly:                       # outer ring and holes alike (holes are rare at 110m)
                # relative longitude in degrees, unwrapped so that consecutive points do not jump
                rel = []
                for lon, lat in ring:
                    d = math.degrees(wrap(math.radians(lon)))
                    if rel and d - rel[-1][0] > 180:
                        d -= 360
                    elif rel and d - rel[-1][0] < -180:
                        d += 360
                    rel.append((d, lat))
                lo = min(p[0] for p in rel); hi = max(p[0] for p in rel)
                pieces = []
                for shift in (0, 360, -360):        # the ring may live partly outside (-180, 180]
                    r = [(p[0] + shift, p[1]) for p in rel]
                    if max(q[0] for q in r) < -180 or min(q[0] for q in r) > 180:
                        continue
                    r = clip_half_plane(r, True, 180.0)
                    r = clip_half_plane(r, False, -180.0) if r else r
                    if len(r) >= 3:
                        pieces.append(r)
                for r in pieces:
                    rings.append([project_rel(lat, d) for d, lat in densify_cut_edges(r)])
    return rings


def densify_cut_edges(ring: list, step: float = 2.0) -> list:
    """Insert points along edges that run along the cut meridian so that they follow the
    curved outline of the projection instead of cutting straight across it."""
    out = []
    n = len(ring)
    for i in range(n):
        p, q = ring[i], ring[(i + 1) % n]
        out.append(p)
        if abs(abs(p[0]) - 180) < 1e-9 and abs(abs(q[0]) - 180) < 1e-9 and p[0] == q[0] and abs(q[1] - p[1]) > step:
            k = int(abs(q[1] - p[1]) / step)
            for j in range(1, k + 1):
                out.append((p[0], p[1] + (q[1] - p[1]) * j / (k + 1)))
    return out


def great_circle(lat1, lon1, lat2, lon2, n=48):
    p1, l1, p2, l2 = map(math.radians, (lat1, lon1, lat2, lon2))
    d = 2 * math.asin(math.sqrt(math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin((l2 - l1) / 2) ** 2))
    if d < 1e-9:
        return [(lat1, lon1), (lat2, lon2)]
    pts = []
    for i in range(n + 1):
        f = i / n
        a = math.sin((1 - f) * d) / math.sin(d); b = math.sin(f * d) / math.sin(d)
        x = a * math.cos(p1) * math.cos(l1) + b * math.cos(p2) * math.cos(l2)
        y = a * math.cos(p1) * math.sin(l1) + b * math.cos(p2) * math.sin(l2)
        z = a * math.sin(p1) + b * math.sin(p2)
        pts.append((math.degrees(math.atan2(z, math.hypot(x, y))), math.degrees(math.atan2(y, x))))
    return pts


def split_at_cut(points_xy: list, max_jump: float) -> list[list]:
    pieces, cur = [], [points_xy[0]]
    for p, q in zip(points_xy[:-1], points_xy[1:]):
        if abs(q[0] - p[0]) > max_jump:
            pieces.append(cur); cur = [q]
        else:
            cur.append(q)
    pieces.append(cur)
    return [c for c in pieces if len(c) >= 2]


def offset_polyline(pts: list, delta_cm: float) -> list:
    """Shift a polyline sideways by delta (positive = left of the direction of travel)."""
    P = np.array(pts)
    d = np.gradient(P, axis=0)
    nrm = np.column_stack([-d[:, 1], d[:, 0]])
    ln = np.linalg.norm(nrm, axis=1); ln[ln == 0] = 1
    nrm = nrm / ln[:, None]
    return (P + delta_cm * nrm).tolist()


def width_pt(e30: float) -> float:
    return MAP["width_floor_pt"] + MAP["width_scale_pt"] * math.sqrt(max(e30, 0.0))


def fmt(path, nd=3):
    return " -- ".join(f"({x:.{nd}f},{y:.{nd}f})" for x, y in path)


# --------------------------------------------------------------------------- #
# build
# --------------------------------------------------------------------------- #
def main() -> None:
    airports = pd.read_csv(INTERIM / "airports.csv").set_index("iata")
    L = pd.read_csv(PROC / "importation_landscape.csv")
    W = L[L.scenario == "wc26"].set_index("origin"); A = L[L.scenario == "la28"].set_index("origin")
    thr = CFG["network"]["plot_min_passengers"]
    origins = sorted(set(W[W.pax_window >= thr].index) | set(A[A.pax_window >= thr].index))
    rows = []
    for o in origins:
        if o not in airports.index or not np.isfinite(airports.lat[o]):
            continue
        e26 = float(W.exp_inf_arrivals_per_day.get(o, 0.0) * 30) if o in W.index else 0.0
        e28 = float(A.exp_inf_arrivals_per_day.get(o, 0.0) * 30) if o in A.index else 0.0
        if not (np.isfinite(e26) or np.isfinite(e28)):
            continue
        rows.append(dict(origin=o, lat=airports.lat[o], lon=airports.lon[o], e26=np.nan_to_num(e26), e28=np.nan_to_num(e28),
                         city=airports.city[o], country=airports.country[o]))
    R = pd.DataFrame(rows).sort_values("e26")        # draw the largest last (on top)
    log(f"{len(R)} origin airports on the map")
    xmax = equal_earth(0, math.degrees(LAM0) + 180)[0]
    cm_per_pt = 2.54 / 72.27
    out = []
    out.append(f"% generated by code/12_map_tikz.py -- do not edit ({len(R)} origins)")
    out.append("\\begin{tikzpicture}[line cap=round, line join=round]")
    # graticule and outline
    out.append("\\begin{scope}")
    outline = [equal_earth(lat, math.degrees(LAM0) + 180 - 1e-6) for lat in range(-90, 91, 2)] + \
              [equal_earth(lat, math.degrees(LAM0) - 180 + 1e-6) for lat in range(90, -91, -2)]
    out.append(f"\\clip {fmt(outline)} -- cycle;")
    out.append(f"\\fill[mapOcean] {fmt(outline)} -- cycle;")
    for lat in range(-60, 61, 30):
        pts = [equal_earth(lat, math.degrees(LAM0) + d) for d in np.linspace(-180, 180, 181)]
        out.append(f"\\draw[mapGrid] {fmt(pts, 2)};")
    for d in range(-150, 180, 30):
        pts = [equal_earth(lat, math.degrees(LAM0) + d) for lat in np.linspace(-90, 90, 91)]
        out.append(f"\\draw[mapGrid] {fmt(pts, 2)};")
    for ring in land_paths():
        out.append(f"\\filldraw[fill=mapLand, draw=mapCoast, line width=0.15pt] {fmt(ring, 2)} -- cycle;")
    # ribbons
    lax = equal_earth(*LAX)
    for r in R.itertuples():
        gc = great_circle(r.lat, r.lon, *LAX)
        xy = [equal_earth(la, lo) for la, lo in gc]
        for piece in split_at_cut(xy, xmax):
            for e, col, side in [(r.e26, "uclaBlue", +1), (r.e28, "uclaDeepGold", -1)]:
                w = width_pt(e)
                shifted = offset_polyline(piece, side * 0.5 * w * cm_per_pt)
                op = 0.9 if e >= 0.01 else 0.55
                out.append(f"\\draw[{col}, line width={w:.2f}pt, opacity={op}] {fmt(shifted)};")
    for r in R.itertuples():
        x, y = equal_earth(r.lat, r.lon)
        out.append(f"\\fill[cGrey] ({x:.3f},{y:.3f}) circle (0.35pt);")
    # labels for the largest origins, pushed away from Los Angeles and from each other
    n_lab = int(CFG["timeseries"].get("map_labels", 8))
    top = R.assign(m=R[["e26", "e28"]].max(axis=1)).sort_values("m", ascending=False).head(n_lab)
    placed = []
    for r in top.itertuples():
        x, y = equal_earth(r.lat, r.lon)
        vx, vy = x - lax[0], y - lax[1]; nv = math.hypot(vx, vy) or 1.0
        base = math.atan2(vy, vx)
        pos = None
        for k in range(8):                                   # try the away-from-LA direction first, then rotate
            ang = base + (k // 2) * (math.pi / 4) * (1 if k % 2 == 0 else -1)
            px, py = x + 0.22 * math.cos(ang), y + 0.22 * math.sin(ang)
            if all(math.hypot(px - qx, py - qy) > 0.42 for qx, qy in placed):
                pos = (px, py); break
        if pos is None:
            continue
        placed.append(pos)
        anchor = "west" if pos[0] >= x else "east"
        out.append(f"\\node[anchor={anchor}, font=\\sffamily\\bfseries\\tiny, text=uclaDarkestBlue, fill=white, fill opacity=0.75, "
                   f"text opacity=1, inner sep=0.8pt, rounded corners=1pt] at ({pos[0]:.3f},{pos[1]:.3f}) {{{r.origin}}};")
    out.append(f"\\fill[uclaDeepGold, draw=white, line width=0.5pt] ({lax[0]:.3f},{lax[1]:.3f}) circle (2.4pt);")
    out.append(f"\\node[anchor=east, font=\\sffamily\\bfseries\\tiny, text=uclaDarkestBlue, fill=white, fill opacity=0.75, text opacity=1, inner sep=1pt, rounded corners=1pt] at ({lax[0]-0.12:.3f},{lax[1]:.3f}) {{Los Angeles}};")
    out.append("\\end{scope}")
    out.append(f"\\draw[mapOutline] {fmt(outline)} -- cycle;")
    out.append("\\end{tikzpicture}")
    (TEX / "map_equal_earth.tex").write_text("\n".join(out) + "\n")
    log("wrote tex/map_equal_earth.tex")
    # ---- legend: width key, colour key, ten largest origins ---------------------
    top = R.assign(m=R[["e26", "e28"]].max(axis=1)).sort_values("m", ascending=False).head(10)
    leg = ["% generated by code/12_map_tikz.py -- do not edit",
           "\\begin{tikzpicture}[line cap=round]"]
    leg.append("\\node[anchor=west, font=\\sffamily\\scriptsize, inner sep=0pt] at (0,0) {ribbon width: expected infectious arrivals in the next 30 days};")
    x = 0.0
    for v in [0.05, 0.5, 2, 5]:
        w = width_pt(v)
        leg.append(f"\\draw[uclaBlue, line width={w:.2f}pt] ({x:.2f},-0.45) -- ({x+0.7:.2f},-0.45);")
        leg.append(f"\\node[anchor=west, font=\\sffamily\\scriptsize, inner sep=1pt] at ({x+0.72:.2f},-0.45) {{{v:g}}};")
        x += 1.45
    leg.append("\\draw[uclaBlue, line width=2.2pt] (0,-0.95) -- (0.7,-0.95); \\node[anchor=west, font=\\sffamily\\scriptsize, inner sep=1pt] at (0.72,-0.95) {World Cup 2026 (left side of each ribbon)};")
    leg.append("\\draw[uclaDeepGold, line width=2.2pt] (0,-1.35) -- (0.7,-1.35); \\node[anchor=west, font=\\sffamily\\scriptsize, inner sep=1pt] at (0.72,-1.35) {LA28 scenario (right side)};")
    leg.append("\\end{tikzpicture}")
    (TEX / "map_legend.tex").write_text("\n".join(leg) + "\n")
    tbl = ["% generated by code/12_map_tikz.py -- do not edit",
           "\\begin{tabular}{@{}l l r r@{}}", "\\toprule",
           "Origin & & 2026 & LA28 \\\\", "\\midrule"]
    for r in top.itertuples():
        city = str(r.city).replace("&", "\\&")
        tbl.append(f"{r.origin} & {city} & {r.e26:.2f} & {r.e28:.2f} \\\\")
    tbl += ["\\bottomrule", "\\end{tabular}"]
    (TEX / "map_top_origins.tex").write_text("\n".join(tbl) + "\n")
    log("wrote tex/map_legend.tex, tex/map_top_origins.tex")
    # ---- standalone compilation --------------------------------------------------
    sa = TEX / "map_standalone.tex"
    sa.write_text("""\\documentclass[tikz,border=2pt]{standalone}
\\usepackage[T1]{fontenc}
\\usepackage{xcolor}
\\input{map_colors.tex}
\\begin{document}
\\input{map_equal_earth.tex}
\\end{document}
""")
    (TEX / "map_colors.tex").write_text("""% colours used by the two maps
\\definecolor{uclaBlue}{HTML}{2774AE}
\\definecolor{uclaDeepGold}{HTML}{B38600}
\\definecolor{uclaDarkestBlue}{HTML}{003B5C}
\\definecolor{cGrey}{HTML}{55606B}
\\colorlet{mapLand}{uclaBlue!14!white}
\\colorlet{mapCoast}{uclaBlue!40!white}
\\colorlet{mapOcean}{white}
\\tikzset{mapGrid/.style={line width=0.25pt, draw=uclaBlue!22!white},
         mapOutline/.style={line width=0.5pt, draw=uclaBlue!45!white}}
""")
    r = subprocess.run(["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "map_standalone.tex"],
                       cwd=TEX, capture_output=True, text=True)
    if r.returncode != 0:
        log(r.stdout[-2000:]); raise SystemExit("map compilation failed")
    shutil.move(TEX / "map_standalone.pdf", FIG / "map_equal_earth.pdf")
    for ext in ("aux", "log"):
        (TEX / f"map_standalone.{ext}").unlink(missing_ok=True)
    subprocess.run(["pdftoppm", "-png", "-r", "250", "-singlefile", str(FIG / "map_equal_earth.pdf"), str(FIG / "map_equal_earth")], check=True)
    log("wrote figures/map_equal_earth.pdf/.png")
    # ---- composite PNG of the main figure for the README -------------------------
    try:
        from PIL import Image
        left = Image.open(FIG / "trends_decision.png"); right = Image.open(FIG / "map_equal_earth.png")
        scale = left.height * 0.62 / right.height
        right = right.resize((int(right.width * scale), int(right.height * scale)))
        W = left.width + right.width + 60; H = left.height
        canvas = Image.new("RGB", (W, H), "white")
        canvas.paste(left, (0, 0)); canvas.paste(right, (left.width + 60, int((H - right.height) * 0.25)))
        canvas.save(FIG / "main_figure.png")
        log("wrote figures/main_figure.png")
    except ImportError:
        log("PIL not available: figures/main_figure.png not written")


if __name__ == "__main__":
    main()
