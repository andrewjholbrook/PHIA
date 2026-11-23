"""wbgt.py -- outdoor wet-bulb globe temperature (WBGT) from standard weather observations.

The heat-balance model of Liljegren et al. (2008), for arrays, in NumPy. The model predicts the two instrument
temperatures that a WBGT reading combines and weights them as the reading does:

    WBGT = 0.7 Tnwb + 0.2 Tg + 0.1 Ta

  Tnwb  natural wet-bulb temperature: a wetted wick (7 mm by 25.4 mm cylinder) exposed to sun and wind, from the
        balance of convection, evaporation, and radiation
  Tg    globe temperature: a 50.8 mm black globe, from the balance of convection and radiation
  Ta    air (dry-bulb) temperature, shaded

Inputs are air temperature, relative humidity, wind speed at 2 m, solar irradiance on the horizontal, its direct
fraction, the cosine of the solar zenith angle, and pressure. The module also gives the sun's position (the
low-precision formulas of the Astronomical Almanac, as the reference program uses), the direct fraction from the
irradiance (the reference program's relation), and the irradiance of a cloudless sky (Haurwitz model), which the
reference program takes as a measurement.

    Liljegren JC, Carhart RA, Lawday P, Tschopp S, Sharp R. Modeling the wet bulb globe temperature using standard
    meteorological measurements. J Occup Environ Hyg 2008;5(10):645-655. doi:10.1080/15459620802310770
    Reno MJ, Hansen CW, Stein JS. Global horizontal irradiance clear sky models: implementation and analysis.
    Sandia National Laboratories, SAND2012-2389, 2012 (eq. 18, the Haurwitz model). doi:10.2172/1039404

This file is a derivative work of the program WBGT, version 1.1, by James C. Liljegren (Argonne National
Laboratory), whose equations, constants, and limits it follows. The notice of that program is kept below, as its
license asks. Modifications, made for the PHIA repository (A. J. Holbrook, University of California, Los Angeles),
22 November 2026: rewritten in Python with NumPy, for arrays and in double precision; the two iterations run to a
tolerance of 1e-6 K where the program stops at 0.02 K; the time is given in UTC; the wind speed is taken at 2 m, and
the program's routines for stability class and wind profile are left out; the Haurwitz clear-sky irradiance is added.
code/07_wbgt_sensitivity.py checks this file against values computed with the program itself
(data/external/wbgt_reference.csv).

    Copyright (c) 2008, UChicago Argonne, LLC
    All Rights Reserved

    WBGT, Version 1.1

    James C. Liljegren
    Decision & Information Sciences Division

    OPEN SOURCE LICENSE

    Redistribution and use in source and binary forms, with or without modification,
    are permitted provided that the following conditions are met:

    1. Redistributions of source code must retain the above copyright notice,
       this list of conditions and the following disclaimer.  Software changes,
       modifications, or derivative works, should be noted with comments and
       the author and organization's name.

    2. Redistributions in binary form must reproduce the above copyright notice,
       this list of conditions and the following disclaimer in the documentation
       and/or other materials provided with the distribution.

    3. Neither the names of UChicago Argonne, LLC or the Department of Energy
       nor the names of its contributors may be used to endorse or promote products
       derived from this software without specific prior written permission.

    4. The software and the end-user documentation included with the
       redistribution, if any, must include the following acknowledgment:

       "This product includes software produced by UChicago Argonne, LLC
       under Contract No. DE-AC02-06CH11357 with the Department of Energy."

    DISCLAIMER

    THE SOFTWARE IS SUPPLIED "AS IS" WITHOUT WARRANTY OF ANY KIND.

    NEITHER THE UNITED STATES GOVERNMENT, NOR THE UNITED STATES DEPARTMENT OF ENERGY,
    NOR UCHICAGO ARGONNE, LLC, NOR ANY OF THEIR EMPLOYEES, MAKES ANY WARRANTY, EXPRESS
    OR IMPLIED, OR ASSUMES ANY LEGAL LIABILITY OR RESPONSIBILITY FOR THE ACCURACY,
    COMPLETENESS, OR USEFULNESS OF ANY INFORMATION, DATA, APPARATUS, PRODUCT, OR
    PROCESS DISCLOSED, OR REPRESENTS THAT ITS USE WOULD NOT INFRINGE PRIVATELY OWNED RIGHTS.
"""
from __future__ import annotations
import numpy as np

# physical constants (as in the reference program)
SOLAR_CONST = 1367.0        # W/m2
STEFANB = 5.6696e-8         # W/(m2 K4)
CP = 1003.5                 # J/(kg K), dry air
M_AIR, M_H2O = 28.97, 18.015
RATIO = CP * M_AIR / M_H2O
R_GAS = 8314.34
R_AIR = R_GAS / M_AIR
PR = CP / (CP + 1.25 * R_AIR)                       # Prandtl number
# the wick, the globe, the surface
EMIS_WICK, ALB_WICK, D_WICK, L_WICK = 0.95, 0.4, 0.007, 0.0254
EMIS_GLOBE, ALB_GLOBE, D_GLOBE = 0.95, 0.05, 0.0508
EMIS_SFC, ALB_SFC = 0.999, 0.45
# limits
CZA_MIN = 0.00873           # the sun counts as up above half a degree
NORMSOLAR_MAX = 0.85        # largest ratio of surface to top-of-atmosphere irradiance
MIN_SPEED = 0.13            # m/s
TOLERANCE = 1e-6            # K (the reference program: 0.02)
MAX_ITER = 2000


# ---------------- the sun ---------------------------------------------------------------------------------------------
def solar_position(utc, lat, lon):
    """Cosine of the solar zenith angle (with refraction) and the sun's distance (astronomical units).

    utc: numpy datetime64 array (UTC); lat, lon: degrees, north and east positive.
    Low-precision formulas of the Astronomical Almanac (0.01 degree between 1950 and 2050)."""
    t = np.asarray(utc, dtype="datetime64[s]")
    lat = np.radians(np.asarray(lat, dtype=float)); lon = np.asarray(lon, dtype=float)
    day0 = t.astype("datetime64[D]")
    days0 = (day0 - np.datetime64("2000-01-01")) / np.timedelta64(1, "D") - 0.5      # days since J2000.0 at 0 h UT
    frac = (t - day0) / np.timedelta64(1, "D")
    days = days0 + frac; cent = days0 / 36525.0; ut = 24.0 * frac
    anomaly = np.radians(np.mod(357.528 + 0.9856003 * days, 360.0))
    longitude = np.radians(np.mod(280.460 + 0.9856474 * days, 360.0))
    obliquity = np.radians(23.439 - 4.0e-7 * days)
    ecliptic = np.radians(1.915 * np.sin(anomaly) + 0.020 * np.sin(2.0 * anomaly)) + longitude
    distance = 1.00014 - 0.01671 * np.cos(anomaly) - 0.00014 * np.cos(2.0 * anomaly)
    ra = np.mod(np.arctan2(np.cos(obliquity) * np.sin(ecliptic), np.cos(ecliptic)), 2.0 * np.pi) * 24.0 / (2.0 * np.pi)   # hours
    dec = np.arcsin(np.sin(obliquity) * np.sin(ecliptic))
    gmst0 = np.mod((24110.54841 + cent * (8640184.812866 + cent * (0.093104 - cent * 6.2e-6))) / 3600.0, 24.0)       # hours
    lmst = np.mod(gmst0 + ut * 1.00273790934 + lon / 15.0, 24.0)
    ha = lmst - ra
    ha = np.where(ha < -12.0, ha + 24.0, np.where(ha > 12.0, ha - 24.0, ha)) * 2.0 * np.pi / 24.0
    alt = np.degrees(np.arcsin(np.sin(dec) * np.sin(lat) + np.cos(dec) * np.cos(ha) * np.cos(lat)))
    # refraction for the standard atmosphere, added to the altitude as the reference program does
    with np.errstate(divide="ignore", invalid="ignore"):
        low = (0.1594 + alt * (0.0196 + 0.00002 * alt)) * 1013.25 / ((1.0 + alt * (0.505 + 0.0845 * alt)) * 288.0)
        high = 0.00452 * (1013.25 / 288.0) / np.tan(np.radians(alt))
    refraction = np.where(alt < -1.0, 0.0, np.where(alt < 19.225, low, high))
    return np.sin(np.radians(alt + refraction)), distance


def clear_sky_ghi(cza, a=1098.0, b=0.057):
    """Global horizontal irradiance of a cloudless sky, W/m2: the Haurwitz model as given by Reno et al. (2012), eq. 18."""
    c = np.asarray(cza, dtype=float)
    with np.errstate(divide="ignore", over="ignore", invalid="ignore"):
        g = a * c * np.exp(-b / c)
    return np.where(c >= CZA_MIN, g, 0.0)


def solar_parameters(solar, cza, distance):
    """The irradiance held within the model's limit, and the fraction of it in the direct beam."""
    solar = np.asarray(solar, dtype=float); cza = np.asarray(cza, dtype=float)
    toa = np.where(cza >= CZA_MIN, SOLAR_CONST * np.maximum(cza, 0.0) / np.asarray(distance, dtype=float) ** 2, 0.0)
    up = toa > 0
    with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
        norm = np.where(up, np.minimum(solar / np.where(up, toa, 1.0), NORMSOLAR_MAX), 0.0)
        fdir = np.where(norm > 0, np.clip(np.exp(3.0 - 1.34 * norm - 1.65 / np.where(norm > 0, norm, 1.0)), 0.0, 0.9), 0.0)
    return np.where(up, norm * toa, solar), fdir


# ---------------- properties of moist air -----------------------------------------------------------------------------
def esat(tk):
    """Saturation vapor pressure over water, mb (Buck 1981, with the moist-air correction for pressures above 800 mb)."""
    return 1.004 * 6.1121 * np.exp(17.502 * (tk - 273.15) / (tk - 32.18))


def dew_point(e):
    """Dew point, K, from the vapor pressure, mb."""
    z = np.log(e / (6.1121 * 1.004))
    return 273.15 + 240.97 * z / (17.502 - z)


def viscosity(tk):
    """Viscosity of air, kg/(m s)."""
    omega = (tk / 97.0 - 2.9) / 0.4 * (-0.034) + 1.048
    return 2.6693e-6 * np.sqrt(M_AIR * tk) / (3.617 ** 2 * omega)


def thermal_cond(tk):
    """Thermal conductivity of air, W/(m K)."""
    return (CP + 1.25 * R_AIR) * viscosity(tk)


def diffusivity(tk, pres):
    """Diffusivity of water vapor in air, m2/s."""
    pcrit13 = (36.4 * 218.0) ** (1.0 / 3.0); tcrit512 = (132.0 * 647.3) ** (5.0 / 12.0); tcrit12 = np.sqrt(132.0 * 647.3)
    mmix = np.sqrt(1.0 / M_AIR + 1.0 / M_H2O)
    return 3.640e-4 * (tk / tcrit12) ** 2.334 * pcrit13 * tcrit512 * mmix / (pres / 1013.25) * 1e-4


def evap(tk):
    """Heat of evaporation, J/kg (283-313 K)."""
    return (313.15 - tk) / 30.0 * (-71100.0) + 2.4073e6


def emis_atm(tk, rh):
    """Emissivity of the atmosphere from the vapor pressure near the ground."""
    return 0.575 * (rh * esat(tk)) ** 0.143


def h_cylinder_in_air(diameter, tk, pres, speed):
    """Convective heat transfer coefficient of a long cylinder in cross flow, W/(m2 K) (Bedingfield and Drew)."""
    density = pres * 100.0 / (R_AIR * tk)
    re = np.maximum(speed, MIN_SPEED) * density * diameter / viscosity(tk)
    return 0.281 * re ** (1.0 - 0.4) * PR ** (1.0 - 0.56) * thermal_cond(tk) / diameter


def h_sphere_in_air(diameter, tk, pres, speed):
    """Convective heat transfer coefficient of a sphere, W/(m2 K) (Bird, Stewart, and Lightfoot)."""
    density = pres * 100.0 / (R_AIR * tk)
    re = np.maximum(speed, MIN_SPEED) * density * diameter / viscosity(tk)
    return (2.0 + 0.6 * np.sqrt(re) * PR ** 0.3333) * thermal_cond(tk) / diameter


# ---------------- the two instruments ---------------------------------------------------------------------------------
def _solve(update, first):
    """Damped fixed-point iteration, x <- 0.9 x + 0.1 f(x), run until f(x) and x agree within TOLERANCE."""
    x = np.array(first, dtype=float)
    for _ in range(MAX_ITER):
        new = update(x)
        d = np.abs(new - x)
        if not np.isfinite(d).any() or np.nanmax(d) < TOLERANCE:
            return new
        x = 0.9 * x + 0.1 * new
    raise RuntimeError("the WBGT iteration did not converge; check the inputs")


def globe_temperature(tk, rh, pres, speed, solar, fdir, cza):
    """Globe temperature, K. tk air temperature (K), rh as a fraction, pres in mb, speed in m/s at 2 m, solar in W/m2."""
    tk, rh, pres, speed, solar, fdir, cza = np.broadcast_arrays(*(np.asarray(v, dtype=float) for v in (tk, rh, pres, speed, solar, fdir, cza)))
    longwave = 0.5 * (emis_atm(tk, rh) * tk ** 4 + EMIS_SFC * tk ** 4)          # sky and surface, the surface at air temperature
    beam = np.where(fdir > 0, fdir * (1.0 / (2.0 * np.where(fdir > 0, cza, 1.0)) - 1.0), 0.0)
    shortwave = solar / (2.0 * STEFANB * EMIS_GLOBE) * (1.0 - ALB_GLOBE) * (beam + 1.0 + ALB_SFC)

    def update(tg):
        h = h_sphere_in_air(D_GLOBE, 0.5 * (tg + tk), pres, speed)
        return (longwave - h / (STEFANB * EMIS_GLOBE) * (tg - tk) + shortwave) ** 0.25
    return _solve(update, tk)


def wet_bulb_temperature(tk, rh, pres, speed, solar, fdir, cza, radiation=True):
    """Natural wet-bulb temperature, K; with radiation=False the psychrometric wet-bulb temperature (no radiant exchange)."""
    tk, rh, pres, speed, solar, fdir, cza = np.broadcast_arrays(*(np.asarray(v, dtype=float) for v in (tk, rh, pres, speed, solar, fdir, cza)))
    eair = rh * esat(tk)
    sza = np.arccos(np.clip(cza, -1.0, 1.0))
    beam = np.where(fdir > 0, fdir * (np.tan(np.where(fdir > 0, sza, 0.0)) / np.pi + 0.25 * D_WICK / L_WICK), 0.0)
    shortwave = (1.0 - ALB_WICK) * solar * ((1.0 - fdir) * (1.0 + 0.25 * D_WICK / L_WICK) + beam + ALB_SFC)
    longwave_in = 0.5 * (emis_atm(tk, rh) * tk ** 4 + EMIS_SFC * tk ** 4)

    def update(tw):
        tref = 0.5 * (tw + tk)
        h = h_cylinder_in_air(D_WICK, tref, pres, speed)
        fatm = STEFANB * EMIS_WICK * (longwave_in - tw ** 4) + shortwave
        ewick = esat(tw)
        density = pres * 100.0 / (R_AIR * tref)
        sc = viscosity(tref) / (density * diffusivity(tref, pres))
        return tk - evap(tref) / RATIO * (ewick - eair) / (pres - ewick) * (PR / sc) ** 0.56 + (fatm / h if radiation else 0.0)
    return _solve(update, dew_point(eair))


def wbgt(ta_c, rh_pct, speed, solar, fdir, cza, pres=1013.25):
    """Outdoor WBGT and its parts, degrees C: (wbgt, tg, tnwb, tpsy).

    ta_c air temperature (C); rh_pct relative humidity (%); speed wind at 2 m (m/s); solar global horizontal irradiance
    (W/m2) and fdir its direct fraction, as solar_parameters returns them; cza cosine of the zenith angle; pres in mb."""
    tk = np.asarray(ta_c, dtype=float) + 273.15
    rh = 0.01 * np.asarray(rh_pct, dtype=float)
    tg = globe_temperature(tk, rh, pres, speed, solar, fdir, cza) - 273.15
    tnwb = wet_bulb_temperature(tk, rh, pres, speed, solar, fdir, cza, radiation=True) - 273.15
    tpsy = wet_bulb_temperature(tk, rh, pres, speed, solar, fdir, cza, radiation=False) - 273.15
    return 0.1 * (tk - 273.15) + 0.2 * tg + 0.7 * tnwb, tg, tnwb, tpsy


def wbgt_shade(ta_c, rh_pct, pres=1013.25):
    """WBGT in full shade, degrees C: 0.7 Tw + 0.3 Ta, with the psychrometric wet-bulb temperature for the wick and a
    globe at air temperature (no solar load, surroundings at air temperature). It depends on neither sun nor wind and
    is the lower bound of the estimate."""
    tk = np.asarray(ta_c, dtype=float) + 273.15
    z = np.zeros_like(tk)
    tpsy = wet_bulb_temperature(tk, 0.01 * np.asarray(rh_pct, dtype=float), pres, 1.0, z, z, z, radiation=False) - 273.15
    return 0.7 * tpsy + 0.3 * (tk - 273.15), tpsy
