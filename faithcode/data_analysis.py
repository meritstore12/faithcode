"""Local data analysis (Claude-Data-style) + science helpers, stdlib only.

Reads CSV/JSON, computes summary stats, group-by aggregates, and Pearson
correlations, and renders an inline SVG bar chart artifact. Unit conversion
and basic statistics live here too for the science skill.
"""
import csv
import io
import json
import math
import statistics
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape


def load_table(path):
    """Return list of dict rows from a .csv or .json file."""
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    if str(path).endswith(".json"):
        data = json.loads(text)
        if isinstance(data, dict):
            data = data.get("rows") or [data]
        return [dict(r) for r in data]
    return list(csv.DictReader(io.StringIO(text)))


def _numeric(rows, column):
    values = []
    for row in rows:
        try:
            values.append(float(row.get(column)))
        except (TypeError, ValueError):
            continue
    return values


def analyze(path, group_by=None):
    rows = load_table(path)
    if not rows:
        return {"rows": 0, "columns": {}, "text": "No rows found."}
    columns = {}
    for col in rows[0].keys():
        nums = _numeric(rows, col)
        if len(nums) >= max(2, len(rows) // 2):
            columns[col] = {
                "type": "numeric", "count": len(nums),
                "mean": round(statistics.fmean(nums), 4),
                "median": round(statistics.median(nums), 4),
                "stdev": round(statistics.pstdev(nums), 4) if len(nums) > 1 else 0,
                "min": min(nums), "max": max(nums), "sum": round(sum(nums), 4)}
        else:
            distinct = {}
            for row in rows:
                key = str(row.get(col, ""))
                distinct[key] = distinct.get(key, 0) + 1
            columns[col] = {"type": "categorical",
                            "distinct": len(distinct),
                            "top": sorted(distinct.items(),
                                          key=lambda kv: -kv[1])[:5]}
    correlations = {}
    numeric_cols = [c for c, s in columns.items() if s["type"] == "numeric"]
    for i, a in enumerate(numeric_cols):
        for b in numeric_cols[i + 1:]:
            pairs = []
            for row in rows:
                try:
                    pairs.append((float(row[a]), float(row[b])))
                except (TypeError, ValueError):
                    continue
            if len(pairs) >= 3:
                xs = [p[0] for p in pairs]
                ys = [p[1] for p in pairs]
                try:
                    correlations[f"{a} vs {b}"] = round(
                        statistics.correlation(xs, ys), 4)
                except statistics.StatisticsError:
                    pass
    groups = {}
    if group_by and group_by in rows[0]:
        for row in rows:
            key = str(row.get(group_by, ""))
            groups[key] = groups.get(key, 0) + 1
    lines = [f"Analyzed {len(rows)} rows, {len(columns)} columns from {path}"]
    for col, s in columns.items():
        if s["type"] == "numeric":
            lines.append(f"- {col} (numeric): mean={s['mean']} median={s['median']} "
                         f"stdev={s['stdev']} min={s['min']} max={s['max']} sum={s['sum']}")
        else:
            top = ", ".join(f"{k}={v}" for k, v in s["top"])
            lines.append(f"- {col} (categorical): {s['distinct']} distinct; top: {top}")
    for pair, r in correlations.items():
        lines.append(f"- correlation {pair}: r={r}")
    if groups:
        lines.append(f"- group-by {group_by}: "
                     + ", ".join(f"{k}={v}" for k, v in sorted(groups.items())))
    return {"rows": len(rows), "columns": columns,
            "correlations": correlations, "groups": groups,
            "text": "\n".join(lines)}


def svg_bar_chart(title, labels, values, width=720, height=420):
    values = [float(v) for v in values] or [0]
    peak = max(values) or 1
    bar_w = (width - 80) / max(len(values), 1)
    bars = []
    for i, (label, value) in enumerate(zip(labels, values)):
        h = (height - 110) * (value / peak)
        x = 50 + i * bar_w
        y = height - 60 - h
        bars.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w * 0.7:.1f}" '
            f'height="{h:.1f}" fill="#4a7dd4"/>'
            f'<text x="{x + bar_w * 0.35:.1f}" y="{y - 6:.1f}" '
            f'text-anchor="middle" font-size="13">{value:g}</text>'
            f'<text x="{x + bar_w * 0.35:.1f}" y="{height - 38}" '
            f'text-anchor="middle" font-size="12">'
            f'{xml_escape(str(label)[:18])}</text>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
            f'height="{height}" viewBox="0 0 {width} {height}">'
            f'<rect width="{width}" height="{height}" fill="#ffffff"/>'
            f'<text x="{width/2}" y="32" text-anchor="middle" font-size="18" '
            f'font-weight="bold" font-family="sans-serif">'
            f'{xml_escape(title[:70])}</text>' + "".join(bars) + "</svg>")


# ------------------------------------------------------------- science bits
_UNITS = {  # to base unit
    "length": {"m": 1, "km": 1000, "cm": 0.01, "mm": 0.001,
               "mi": 1609.344, "yd": 0.9144, "ft": 0.3048, "in": 0.0254},
    "mass": {"kg": 1, "g": 0.001, "mg": 1e-6, "lb": 0.45359237, "oz": 0.0283495},
    "volume": {"l": 1, "ml": 0.001, "gal": 3.785411784},
    "time": {"s": 1, "min": 60, "h": 3600, "day": 86400},
    "speed": {"m/s": 1, "km/h": 1000 / 3600, "mph": 0.44704},
}


def convert_units(value, from_unit, to_unit):
    from_unit, to_unit = from_unit.lower(), to_unit.lower()
    if from_unit in ("c", "f", "k") and to_unit in ("c", "f", "k"):
        celsius = {"c": value, "f": (value - 32) * 5 / 9,
                   "k": value - 273.15}[from_unit]
        return {"c": celsius, "f": celsius * 9 / 5 + 32,
                "k": celsius + 273.15}[to_unit]
    for table in _UNITS.values():
        if from_unit in table and to_unit in table:
            return value * table[from_unit] / table[to_unit]
    raise ValueError(f"Unknown or incompatible units: {from_unit} -> {to_unit}. "
                     "Supported: " + ", ".join(
                         u for t in _UNITS.values() for u in t) + ", c/f/k")


def basic_stats(values):
    nums = [float(v) for v in values]
    if not nums:
        raise ValueError("No numeric values.")
    return {"count": len(nums), "mean": statistics.fmean(nums),
            "median": statistics.median(nums),
            "stdev": statistics.pstdev(nums) if len(nums) > 1 else 0.0,
            "min": min(nums), "max": max(nums),
            "sqrt_sum": math.sqrt(sum(abs(n) for n in nums))}
