"""Statistical Process Control: control limits, run rules, capability (SPC.md)."""

from __future__ import annotations

import math
import statistics
from dataclasses import dataclass, field
from typing import Optional

# Control chart constants (AIAG SPC manual) for subgroup size n.
A2 = {2: 1.880, 3: 1.023, 4: 0.729, 5: 0.577, 6: 0.483, 7: 0.419, 8: 0.373, 9: 0.337, 10: 0.308}
D3 = {2: 0, 3: 0, 4: 0, 5: 0, 6: 0, 7: 0.076, 8: 0.136, 9: 0.184, 10: 0.223}
D4 = {2: 3.267, 3: 2.574, 4: 2.282, 5: 2.114, 6: 2.004, 7: 1.924, 8: 1.864, 9: 1.816, 10: 1.777}
D2 = {2: 1.128, 3: 1.693, 4: 2.059, 5: 2.326, 6: 2.534, 7: 2.704, 8: 2.847, 9: 2.970, 10: 3.078}

MIN_SUBGROUPS = 5  # minimum points before limits are calculated


def parse_measurements(text: str) -> list:
    values = []
    for part in str(text).replace(";", ",").replace(" ", ",").split(","):
        part = part.strip()
        if part:
            values.append(float(part))
    return values


@dataclass
class SPCResult:
    chart_type: str
    n: int
    points: list = field(default_factory=list)  # plotted on main chart (Xbar or X)
    ranges: list = field(default_factory=list)  # R or MR (MR[0] is None for I-MR)
    center: Optional[float] = None
    ucl: Optional[float] = None
    lcl: Optional[float] = None
    r_bar: Optional[float] = None
    r_ucl: Optional[float] = None
    r_lcl: Optional[float] = None
    sigma_within: Optional[float] = None
    sigma_overall: Optional[float] = None
    cp: Optional[float] = None
    cpk: Optional[float] = None
    pp: Optional[float] = None
    ppk: Optional[float] = None
    violations: list = field(default_factory=list)  # (index, rule description)
    out_of_spec: int = 0
    total_values: int = 0

    @property
    def in_control(self) -> bool:
        return not self.violations


def _capability(lsl, usl, mean, sigma):
    if sigma is None or sigma <= 0 or lsl is None or usl is None:
        return None, None
    cp = (usl - lsl) / (6 * sigma)
    cpk = min(usl - mean, mean - lsl) / (3 * sigma)
    return round(cp, 3), round(cpk, 3)


def run_rules(points: list, center: float, sigma: float) -> list:
    """Western Electric / Nelson rules 1, 2, 3 and 5."""
    out = []
    if not sigma or sigma <= 0:
        return out
    z = [(p - center) / sigma for p in points]
    for i, zi in enumerate(z):
        if abs(zi) > 3:
            out.append((i, "Rule 1: point beyond 3-sigma control limit"))
        if i >= 8 and (all(v > 0 for v in z[i - 8:i + 1]) or all(v < 0 for v in z[i - 8:i + 1])):
            out.append((i, "Rule 2: 9 consecutive points on one side of center"))
        if i >= 5:
            w = points[i - 5:i + 1]
            if all(a < b for a, b in zip(w, w[1:])) or all(a > b for a, b in zip(w, w[1:])):
                out.append((i, "Rule 3: 6 consecutive points trending"))
        if i >= 2:
            w = z[i - 2:i + 1]
            if sum(v > 2 for v in w) >= 2 or sum(v < -2 for v in w) >= 2:
                out.append((i, "Rule 5: 2 of 3 points beyond 2-sigma"))
    return out


def analyze(subgroups: list, chart_type: str = "xbar_r", lsl: Optional[float] = None,
            usl: Optional[float] = None) -> SPCResult:
    """Analyse subgroups (list of lists of floats, chronological order)."""
    subgroups = [sg for sg in subgroups if sg]
    all_values = [v for sg in subgroups for v in sg]
    res = SPCResult(chart_type=chart_type, n=len(subgroups[0]) if subgroups else 0)
    res.total_values = len(all_values)
    if lsl is not None and usl is not None:
        res.out_of_spec = sum(1 for v in all_values if v < lsl or v > usl)
    if chart_type == "i_mr":
        res.n = 1
        res.points = list(all_values)
        res.ranges = [None] + [abs(b - a) for a, b in zip(all_values, all_values[1:])]
        mrs = [r for r in res.ranges if r is not None]
        if len(all_values) < MIN_SUBGROUPS or not mrs:
            return res
        res.center = statistics.fmean(all_values)
        res.r_bar = statistics.fmean(mrs)
        res.sigma_within = res.r_bar / D2[2]
        res.ucl = res.center + 2.66 * res.r_bar
        res.lcl = res.center - 2.66 * res.r_bar
        res.r_ucl, res.r_lcl = D4[2] * res.r_bar, 0.0
    else:
        n = res.n
        if n not in A2:
            raise ValueError("Xbar-R charts require subgroup size between 2 and 10")
        res.points = [statistics.fmean(sg) for sg in subgroups]
        res.ranges = [max(sg) - min(sg) for sg in subgroups]
        if len(subgroups) < MIN_SUBGROUPS:
            return res
        res.center = statistics.fmean(res.points)
        res.r_bar = statistics.fmean(res.ranges)
        res.sigma_within = res.r_bar / D2[n]
        res.ucl = res.center + A2[n] * res.r_bar
        res.lcl = res.center - A2[n] * res.r_bar
        res.r_ucl, res.r_lcl = D4[n] * res.r_bar, D3[n] * res.r_bar
    res.sigma_overall = statistics.stdev(all_values) if len(all_values) > 1 else None
    mean_all = statistics.fmean(all_values)
    res.cp, res.cpk = _capability(lsl, usl, mean_all, res.sigma_within)
    res.pp, res.ppk = _capability(lsl, usl, mean_all, res.sigma_overall)
    plot_sigma = (res.ucl - res.center) / 3 if res.ucl is not None else None
    res.violations = run_rules(res.points, res.center, plot_sigma)
    for i, r in enumerate(res.ranges):
        if r is not None and res.r_ucl is not None and r > res.r_ucl:
            res.violations.append((i, "Range chart: point above UCL"))
    for name in ("center", "ucl", "lcl", "r_bar", "r_ucl", "r_lcl", "sigma_within", "sigma_overall"):
        v = getattr(res, name)
        if v is not None and not math.isnan(v):
            setattr(res, name, round(v, 6))
    return res
