"""Build the interactive analytics dashboard as one offline HTML file.

Celine Leo · 2602077622 · Enterprise Analytics (ISYS6933003) · LA 18

Run the notebook first (it writes data/processed/*.csv), then:

    python dashboard/build_dashboard.py

Output: dashboard/analytics_dashboard.html — open it in any browser, no server
or internet connection needed (Plotly.js is embedded in the file).
"""

import base64
import json
from pathlib import Path

import pandas as pd
import plotly

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"
OUT = ROOT / "dashboard" / "analytics_dashboard.html"
TARGET = "Rented Bike Count"
SEASONS = ["Winter", "Spring", "Summer", "Autumn"]

# Split-importance shares printed by the notebook (Step 4B, advance forest, seed 42).
ADVANCE_IMPORTANCE = {"7-day mean": 0.4229, "4-week median": 0.4098, "Yesterday": 0.0766,
                      "Last week": 0.0502, "Hour": 0.0193, "Weekday": 0.0159,
                      "Holiday": 0.0038, "Weekend": 0.0016}


def build_payload():
    hourly = pd.read_csv(PROCESSED / "hourly.csv", parse_dates=["Date"])
    preds = pd.read_csv(PROCESSED / "predictions.csv", parse_dates=["Date"])
    evenings = pd.read_csv(PROCESSED / "evenings.csv", parse_dates=["Date"])
    metrics = pd.read_csv(PROCESSED / "metrics.csv")
    quality = pd.read_csv(PROCESSED / "quality.csv")

    hourly["Open"] = hourly["Functioning Day"].eq("Yes").astype(int)
    hourly["Period"] = hourly.Date.dt.strftime("%Y-%m")
    # Sum / count cube: period x weekend x open x hour. The browser filters and re-aggregates it.
    cube = (hourly.groupby(["Period", "IsWeekend", "Open", "Hour"])[TARGET]
            .agg(["sum", "size"]).reset_index())
    periods = sorted(hourly.Period.unique())
    season_of = hourly.groupby("Period").Seasons.first().to_dict()

    opened = hourly[hourly.Open.eq(1)]
    rain = opened.groupby(opened["Rainfall(mm)"].gt(0))[TARGET].agg(["mean", "size"])

    season = hourly.groupby("Seasons")[TARGET].mean().reindex(SEASONS)
    season_open = opened.groupby("Seasons")[TARGET].mean().reindex(SEASONS)

    p = preds.copy()
    p["Date"] = p.Date.dt.strftime("%Y-%m-%d")
    pred_cols = ["Hour mean", "Last week", "Weather reference", "Weather + schedule", "Advance"]
    pred_rows = [[r.Date, int(r.Hour), int(r.Actual), int(r.Open), float(r["Rainfall(mm)"]),
                  *[round(float(r[c]), 1) for c in pred_cols]] for _, r in p.iterrows()]

    ev = [[d.strftime("%Y-%m-%d"), int(o), int(a), round(float(f), 1), float(r)]
          for d, o, a, f, r in evenings[["Date", "Open", "Actual", "Forecast", "RainMM"]].itertuples(index=False)]

    return {
        "kpi": {"total": int(hourly[TARGET].sum()), "hours": len(hourly),
                "closed": int((hourly.Open == 0).sum()), "days": int(hourly.Date.nunique())},
        "periods": periods,
        "seasonOf": season_of,
        "cube": cube[["Period", "IsWeekend", "Open", "Hour", "sum", "size"]].values.tolist(),
        "season": {"labels": SEASONS, "all": season.round(1).tolist(), "open": season_open.round(1).tolist()},
        "rain": {"labels": ["No rain", "Rain"], "mean": rain["mean"].round(1).tolist(),
                 "hours": rain["size"].astype(int).tolist()},
        "metrics": metrics.round(3).to_dict(orient="records"),
        "predCols": pred_cols,
        "preds": pred_rows,
        "evenings": ev,
        "importance": ADVANCE_IMPORTANCE,
        "quality": quality.astype(str).values.tolist(),
        "qualityCols": quality.columns.tolist(),
    }


def main():
    payload = build_payload()
    plotly_js = (Path(plotly.__file__).parent / "package_data" / "plotly.min.js").read_text(encoding="utf-8")
    pipeline = base64.b64encode((ROOT / "pipeline" / "data_pipeline.png").read_bytes()).decode()
    template = (Path(__file__).parent / "analytics_template.html").read_text(encoding="utf-8")
    for token in ["/*__PLOTLY_JS__*/", "__PIPELINE_PNG__", "__DATA__"]:
        assert template.count(token) == 1, token
    # Plotly.js goes in last so its source is never scanned for the other placeholders.
    page = (template
            .replace("__PIPELINE_PNG__", pipeline)
            .replace("__DATA__", json.dumps(payload, separators=(",", ":"), allow_nan=False))
            .replace("/*__PLOTLY_JS__*/", plotly_js))
    OUT.write_text(page, encoding="utf-8")
    print(f"Wrote {OUT.relative_to(ROOT)} · {OUT.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
