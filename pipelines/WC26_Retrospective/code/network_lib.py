"""
network_lib.py -- the air-mobility network: weights, transition probabilities, effective
distance, one-stop attribution of segment passengers to upstream origins, and routing
of scenario uplifts.  Used by scripts 06 and 07.

Definitions (see the methods appendix, section "Effective distance")
    W[i, j]   passengers per period on the non-stop segment i -> j
    P[i, j]   = W[i, j] / sum_k W[i, k]      share of i's departures that go to j
    D[i, j]   = 1 - ln P[i, j]               Brockmann & Helbing (2013) edge length
    d_eff(i)  = length of the shortest D-path from i to the Southern California
                super-node S, which stands for the seven destination airports.

Data sources for W
    * Segments with a US endpoint: BTS T-100 passengers (complete for US airports).
    * Segments between two foreign airports: OpenFlights routes (2014 topology).  The
      number of carriers on a route is converted to passengers with the airport's own
      passengers-per-carrier ratio observed on its T-100 (US-bound) routes, or the
      global median ratio when the airport has no US service.  Only *shares* of a
      foreign airport's departures matter for P, so the absolute scale is immaterial
      except where T-100 and OpenFlights segments share an origin.

One-stop attribution (T-100 counts a passenger on each segment flown, so a
Dhaka-Doha-Los Angeles passenger appears as a Doha origin).  For each gateway g
with passengers F[g -> S]:
    a share c_g (config network.connection_share_*) is treated as connecting
    passengers and redistributed to the airports upstream of g in proportion to
    their traffic into g; the rest stays with g.  Upstream traffic into a US
    gateway comes from T-100 (domestic and international segments); into a foreign
    gateway from OpenFlights carrier counts, excluding US origins.  Totals are
    conserved exactly.
"""
from __future__ import annotations

import networkx as nx
import numpy as np
import pandas as pd

SUPER = "SOCAL"
US_REPORTING = ["US", "PR", "VI", "GU", "AS", "MP"]   # airports whose segments T-100 covers completely


def us_airports(airports: pd.DataFrame) -> set:
    return set(airports.loc[airports.iso2.isin(US_REPORTING), "iata"])


# --------------------------------------------------------------------------- #
# edge weights
# --------------------------------------------------------------------------- #
def load_openflights_routes(path) -> pd.DataFrame:
    cols = ["airline", "airline_id", "src", "src_id", "dst", "dst_id", "codeshare", "stops", "equipment"]
    r = pd.read_csv(path, header=None, names=cols, na_values=["\\N"], dtype=str)
    r = r.dropna(subset=["src", "dst"])
    r = r[r.src != r.dst]
    return r.groupby(["src", "dst"]).airline.nunique().rename("carriers").reset_index()


def build_weights(t100: pd.DataFrame, routes: pd.DataFrame, airports: pd.DataFrame,
                  months: list[int]) -> pd.DataFrame:
    """Edge table (u, v, w, source) for the chosen T-100 months.

    t100:     segment table from script 02 (origin, dest, month, pax)
    routes:   OpenFlights carrier counts (src, dst, carriers)
    airports: reference table (iata, iso2)
    """
    us = us_airports(airports)
    T = (t100[t100.month.isin(months)].groupby(["origin", "dest"]).pax.sum()
         .reset_index().rename(columns={"origin": "u", "dest": "v", "pax": "w"}))
    T["source"] = "t100"
    t_pairs = set(zip(T.u, T.v))
    # passengers per carrier-route at each foreign airport, from its T-100 routes
    fr = T[~T.u.isin(us)].merge(routes.rename(columns={"src": "u", "dst": "v"}), on=["u", "v"], how="inner")
    ratio = (fr.groupby("u").w.sum() / fr.groupby("u").carriers.sum())
    global_ratio = float(ratio.median()) if len(ratio) else 1.0
    # OpenFlights edges not covered by T-100, from foreign origins only
    O = routes.rename(columns={"src": "u", "dst": "v"})
    O = O[~O.u.isin(us)]
    O = O[[(u, v) not in t_pairs for u, v in zip(O.u, O.v)]].copy()
    O["w"] = O.carriers * O.u.map(ratio).fillna(global_ratio)
    O["source"] = "openflights"
    E = pd.concat([T[["u", "v", "w", "source"]], O[["u", "v", "w", "source"]]], ignore_index=True)
    E = E[E.w > 0]
    E.attrs["passengers_per_carrier_route"] = global_ratio
    return E


# --------------------------------------------------------------------------- #
# transition matrix, effective distance
# --------------------------------------------------------------------------- #
def collapse_destinations(E: pd.DataFrame, dests: list[str]) -> pd.DataFrame:
    """Merge the destination airports into the super-node S; drop S's own departures."""
    E = E.copy()
    E.loc[E.v.isin(dests), "v"] = SUPER
    E = E[~E.u.isin(dests)]
    return E.groupby(["u", "v"], as_index=False).agg(w=("w", "sum"), source=("source", "first"))


def transition_probabilities(E: pd.DataFrame) -> pd.DataFrame:
    E = E[E.w > 0]
    tot = E.groupby("u").w.transform("sum")
    E = E.assign(p=E.w / tot)
    return E


def effective_distance(E: pd.DataFrame) -> tuple[pd.Series, dict]:
    """Shortest 1 - ln P path length from every node to S, and the path itself."""
    E = transition_probabilities(E)
    G = nx.DiGraph()
    for u, v, p in zip(E.u, E.v, E.p):
        G.add_edge(v, u, weight=1.0 - np.log(p))        # reversed: single-source from S
    dist, paths = nx.single_source_dijkstra(G, SUPER, weight="weight")
    d = pd.Series(dist).drop(SUPER).rename("d_eff")
    paths = {k: list(reversed(v)) for k, v in paths.items() if k != SUPER}
    return d, paths


# --------------------------------------------------------------------------- #
# one-stop attribution
# --------------------------------------------------------------------------- #
def one_stop_attribution(E: pd.DataFrame, dests: list[str], airports: pd.DataFrame,
                         share_default: float, share_by_airport: dict) -> pd.DataFrame:
    """Attribute passengers into the destination set to upstream origins.

    Returns origin, direct, via_connection, total, connection_share.
    """
    us = us_airports(airports)
    Ec = collapse_destinations(E, dests)
    direct = Ec[Ec.v == SUPER].set_index("u").w
    inbound = E[~E.v.isin(dests)]                       # edges into potential gateways
    rows = {o: dict(direct=float(v), via_connection=0.0) for o, v in direct.items()}
    for g, F in direct.items():
        c = float(share_by_airport.get(g, share_default))
        up = inbound[inbound.v == g]
        up = up[~up.u.isin(dests)]
        if g not in us:
            up = up[~up.u.isin(us)]                     # US-origin passengers do not connect abroad to come back
        if up.empty or c <= 0:
            continue
        w = up.set_index("u").w
        alloc = c * F * w / w.sum()
        rows[g]["direct"] -= float(c * F)
        for o, a in alloc.items():
            rows.setdefault(o, dict(direct=0.0, via_connection=0.0))["via_connection"] += float(a)
    A = pd.DataFrame.from_dict(rows, orient="index").rename_axis("origin").reset_index()
    A["total"] = A.direct + A.via_connection
    A["connection_share"] = [share_by_airport.get(o, share_default) if o in direct.index else np.nan
                             for o in A.origin]
    assert abs(A.total.sum() - direct.sum()) < 1e-6 * direct.sum(), "attribution must conserve totals"
    return A.sort_values("total", ascending=False).reset_index(drop=True)


# --------------------------------------------------------------------------- #
# routing an uplift along most-probable paths
# --------------------------------------------------------------------------- #
def route_uplift(E: pd.DataFrame, dests: list[str], uplift: pd.Series) -> pd.DataFrame:
    """Add `uplift[origin]` passengers to every edge of origin's shortest D-path to S.

    Edges into any destination airport are treated as edges into S; the added
    passengers on the final hop are assigned to the destination airport that
    already carries the largest share of that gateway's SoCal traffic.
    """
    Ec = collapse_destinations(E, dests)
    _, paths = effective_distance(Ec)
    E = E.copy()
    key = {(u, v): i for i, (u, v) in enumerate(zip(E.u, E.v))}
    last_hop = (E[E.v.isin(dests)].sort_values("w", ascending=False).drop_duplicates("u").set_index("u").v)
    add = {}
    unrouted = 0.0
    for o, x in uplift.items():
        if not np.isfinite(x) or x <= 0:
            continue
        if o not in paths:
            unrouted += x
            continue
        p = paths[o]
        for a, b in zip(p[:-1], p[1:]):
            if b == SUPER:
                b = last_hop[a]
            add[(a, b)] = add.get((a, b), 0.0) + x
    for (a, b), x in add.items():
        if (a, b) in key:
            E.loc[key[(a, b)], "w"] += x
        else:
            E = pd.concat([E, pd.DataFrame([dict(u=a, v=b, w=x, source="uplift")])], ignore_index=True)
    E.attrs["unrouted_uplift"] = unrouted
    return E
