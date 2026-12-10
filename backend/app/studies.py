"""Rolling research, paired benchmarks, live scoring and point-in-time investigation."""

from __future__ import annotations

import hashlib
import json
import platform
import uuid

import numpy as np
import pandas as pd
import sklearn
from sqlalchemy import select

from app.config import DATA
from app.db import AppSetting, ForecastPoint, ModelRun, Observation, iso, now, session_scope, utc
from app.forecasting import (
    CANDIDATES,
    WEATHER_FEATURES,
    InsufficientData,
    evaluate_period,
    load_demand,
    load_weather,
    metrics,
    training_samples,
)


def forecast_frame(metric):
    with session_scope() as session:
        rows = session.execute(
            select(
                Observation.time,
                Observation.value,
                Observation.published_at,
                Observation.fetched_at,
                Observation.id,
            ).where(Observation.metric == metric)
        ).all()
    frame = pd.DataFrame(rows, columns=["time", "value", "published_at", "fetched_at", "id"])
    for col in ("time", "published_at", "fetched_at"):
        frame[col] = pd.to_datetime(frame[col], utc=True)
    return frame.sort_values(["published_at", "fetched_at", "id"])


def eligible_values(frame, origin, targets, recorded=False):
    eligible = frame[frame.published_at <= origin]
    if recorded:
        eligible = eligible[eligible.fetched_at <= origin]
    return eligible.drop_duplicates("time", keep="last").set_index("time").value.reindex(targets)


def score_points(points):
    return metrics(
        [p["actual"] for p in points],
        [p["predicted"] for p in points],
        [p["lower"] for p in points],
        [p["upper"] for p in points],
    )


def paired_benchmark(points, official):
    paired = []
    for origin, group in pd.DataFrame(points).groupby("origin"):
        targets = pd.DatetimeIndex(pd.to_datetime(group.time, utc=True))
        values = eligible_values(official, pd.Timestamp(origin), targets)
        for point, value in zip(group.to_dict("records"), values, strict=True):
            if pd.notna(value):
                paired.append({**point, "official": float(value)})
    model = metrics([p["actual"] for p in paired], [p["predicted"] for p in paired])
    benchmark = metrics([p["actual"] for p in paired], [p["official"] for p in paired])
    return {
        "matched": len(paired),
        "eligible": len(points),
        "model": model,
        "official": benchmark,
        "skill_percent": (1 - model["rmse"] / benchmark["rmse"]) * 100 if benchmark["rmse"] else None,
    }


def summarize_groups(points):
    groups = {}
    for p in points:
        local = pd.Timestamp(p["time"]).tz_convert("Europe/London")
        horizon = (pd.Timestamp(p["time"]) - pd.Timestamp(p["origin"])).total_seconds() / 3600
        labels = [
            "weekend" if local.dayofweek >= 5 else "weekday",
            f"horizon {int(horizon // 6) * 6}–{int(horizon // 6) * 6 + 6}h",
        ]
        for label in labels:
            groups.setdefault(label, []).append(p)
    return {name: score_points(rows) for name, rows in groups.items()}


def daily_skill_interval(points, baseline_points):
    """Paired daily blocks preserve intraday dependence; exploratory 95% interval."""
    a = pd.DataFrame(points).set_index("time")
    b = pd.DataFrame(baseline_points).set_index("time")
    common = a.index.intersection(b.index)
    a, b = a.loc[common], b.loc[common]
    daily = (
        pd.DataFrame(
            {
                "day": a.origin,
                "model": (a.actual - a.predicted) ** 2,
                "baseline": (b.actual - b.predicted) ** 2,
            }
        )
        .groupby("day")[["model", "baseline"]]
        .mean()
    )
    if len(daily) < 7:
        return None
    rng = np.random.default_rng(42)
    draws = daily.to_numpy()[rng.integers(0, len(daily), size=(1000, len(daily)))].mean(axis=1)
    valid = draws[:, 1] > 0
    values = 100 * (1 - np.sqrt(draws[valid, 0] / draws[valid, 1]))
    return {
        "days": len(daily),
        "lower": float(np.quantile(values, 0.025)),
        "upper": float(np.quantile(values, 0.975)),
        "method": "Paired daily block bootstrap, 1000 draws, seed 42; exploratory, not independent of model development.",
    }


def run_study(days=28, progress=lambda *args: None):
    if days not in (14, 28, 56):
        raise ValueError("Study length must be 14, 28 or 56 days")
    demand, weather = load_demand(), load_weather()
    samples = training_samples(demand, weather)
    # Deliberately anchor to complete stored days, even on a stale/offline workstation.
    end = min(pd.Timestamp(now()).normalize(), (demand.time.max() + pd.Timedelta(minutes=30)).normalize())
    start = end - pd.Timedelta(days=days)
    official = forecast_frame("official_demand")
    all_points, baseline_points, windows, skipped, ablation = [], [], [], [], []
    for i, test_start in enumerate(pd.date_range(start, end - pd.Timedelta(days=7), freq="7D")):
        validation_start = test_start - pd.Timedelta(days=7)
        test_end = test_start + pd.Timedelta(days=7)
        progress(int(5 + i * 85 / (days // 7)), f"Rolling window {i + 1}/{days // 7}: {test_start:%Y-%m-%d}")
        candidates = list(CANDIDATES)
        required = samples[
            (samples.target >= validation_start - pd.Timedelta(days=36)) & (samples.target < test_end)
        ]
        if len(required) and required[WEATHER_FEATURES].notna().all().all():
            candidates += ["Weather ridge regression", "Weather gradient boosting"]
        try:
            validation, _, _ = evaluate_period(
                samples,
                pd.date_range(validation_start, test_start - pd.Timedelta(days=1), freq="D"),
                candidates,
            )
            winner = min(candidates, key=lambda n: validation[n]["rmse"])
            scores, points, folds = evaluate_period(
                samples, pd.date_range(test_start, test_end - pd.Timedelta(days=1), freq="D"), candidates
            )
        except InsufficientData as exc:
            skipped.append({"start": test_start.isoformat(), "reason": str(exc)})
            continue
        selected = [{**p, "model": winner} for p in points[winner]]
        all_points.extend(selected)
        baseline_points.extend(points["Seasonal naive"])
        windows.append(
            {
                "start": test_start.isoformat(),
                "end": test_end.isoformat(),
                "winner": winner,
                "validation": validation,
                "scores": scores,
                "official": paired_benchmark(selected, official),
                "folds": folds,
            }
        )
        for weather_name, plain in [
            ("Weather ridge regression", "Ridge regression"),
            ("Weather gradient boosting", "Gradient boosting"),
        ]:
            if weather_name in scores:
                ablation.append(
                    {
                        "start": test_start.isoformat(),
                        "model": weather_name,
                        "plain_rmse": scores[plain]["rmse"],
                        "weather_rmse": scores[weather_name]["rmse"],
                        "improvement_percent": 100
                        * (1 - scores[weather_name]["rmse"] / scores[plain]["rmse"]),
                    }
                )
    if not all_points:
        raise InsufficientData("No complete rolling windows; backfill more demand history. " + str(skipped))
    report = {
        "id": str(uuid.uuid4()),
        "versions": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "sklearn": sklearn.__version__,
        },
        "random_seed": 42,
        "created_at": iso(now()),
        "requested_days": days,
        "evaluated_days": len(windows) * 7,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "data_latest": demand.time.max().isoformat(),
        "stale": (pd.Timestamp(now()) - demand.time.max()) > pd.Timedelta(hours=3),
        "windows": windows,
        "skipped": skipped,
        "aggregate": score_points(all_points),
        "baseline": score_points(baseline_points),
        "official": paired_benchmark(all_points, official),
        "groups": summarize_groups(all_points),
        "weather_ablation": ablation,
        "daily_skill_interval": daily_skill_interval(all_points, baseline_points),
        "points": all_points,
        "fingerprint": hashlib.sha256(
            "|".join(
                sorted(demand.id.tolist()) + sorted(weather.id.tolist()) + sorted(official.id.tolist())
            ).encode()
        ).hexdigest(),
        "limitations": [
            "Model family selected on each preceding seven-day validation window; earlier test days may enter later training after publication.",
            "Retrospective provider-published replay; unavailable historical revisions cannot be reconstructed. This is not strict locally recorded replay.",
            "Archived weather availability assumes initialization +8h.",
            "Multiple weeks from one season do not establish annual performance. Holidays and extreme regimes require sufficient observed examples.",
            "Official NDF national boundary N benchmark uses matched target times and latest eligible publication at each daily origin; missing points are excluded from both paired scores.",
            "Imbalance prices are settlement outcomes, not executable trading quotes; no profit claim is made.",
        ],
    }
    snapshot = DATA / "models" / f"study-{report['id']}.samples.csv.gz"
    samples.to_csv(snapshot, index=False, compression="gzip")
    report["sample_snapshot"] = str(snapshot.relative_to(DATA)).replace("\\", "/")
    path = DATA / "models" / f"study-{report['id']}.json"
    path.write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    with session_scope() as session:
        row = session.get(AppSetting, "latest_study")
        value = {"path": str(path.relative_to(DATA))}
        if row:
            row.value = value
        else:
            session.add(AppSetting(key="latest_study", value=value))
    progress(100, "Rolling study and paired benchmarks saved")
    return {k: v for k, v in report.items() if k != "points"}


def latest_study(include_points=True):
    with session_scope() as session:
        row = session.get(AppSetting, "latest_study")
        if not row:
            return {
                "available": False,
                "reason": "Run a rolling study after backfilling demand and public forecasts.",
            }
        path = (DATA / row.value["path"]).resolve()
    if not path.is_relative_to((DATA / "models").resolve()):
        raise ValueError("Invalid study path")
    report = json.loads(path.read_text(encoding="utf-8"))
    return {"available": True, **{k: v for k, v in report.items() if include_points or k != "points"}}


def research_brief(report):
    def value(x):
        return f"{x:,.2f}" if x is not None else "Unavailable"

    lines = [
        "# GB demand forecasting: rolling research findings",
        "",
        f"Recorded {report['created_at']}. {report['evaluated_days']} evaluated days; {report['aggregate']['n']} half-hours.",
        "",
        "## Method",
        "",
        "Daily 24-hour forecasts. Each weekly test uses the model family selected on the preceding seven validation days. Training and calibration precede each prediction origin. Publication times gate inputs. Historical revision availability remains incomplete.",
        "",
        "## Results",
        "",
        "| Test week | Selected model | Model RMSE MW | Weekly baseline RMSE MW | Published NDF RMSE MW | Matched NDF n |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for w in report["windows"]:
        lines.append(
            f"| {w['start'][:10]} | {w['winner']} | {value(w['scores'][w['winner']]['rmse'])} | {value(w['scores']['Seasonal naive']['rmse'])} | {value(w['official']['official']['rmse'])} | {w['official']['matched']} |"
        )
    lines += [
        "",
        f"Aggregate model RMSE: {value(report['aggregate']['rmse'])} MW; weekly baseline: {value(report['baseline']['rmse'])} MW.",
        f"Matched NDF benchmark: {report['official']['matched']}/{report['official']['eligible']} periods. Model RMSE: {value(report['official']['model']['rmse'])} MW; NDF RMSE: {value(report['official']['official']['rmse'])} MW. Model skill: {value(report['official']['skill_percent'])}% (negative means worse).",
        "",
        "## Weather ablation",
        "",
    ]
    for r in report["weather_ablation"]:
        lines.append(
            f"- {r['start'][:10]} {r['model']}: {value(r['improvement_percent'])}% RMSE improvement versus the same model without weather."
        )
    if not report["weather_ablation"]:
        lines.append("No complete archived-weather windows; weather comparisons were excluded.")
    lines += [
        "",
        "## Error slices",
        "",
        "| Slice | RMSE MW | Bias MW | 90% interval coverage | n |",
        "| --- | --- | --- | --- | --- |",
    ]
    for name, s in report["groups"].items():
        lines.append(
            f"| {name} | {value(s['rmse'])} | {value(s['bias'])} | {value(s['coverage'])}% | {s['n']} |"
        )
    lines += [
        "",
        "## Interpretation and limits",
        "",
        "Beating a weekly seasonal baseline does not establish an advantage over an operational system forecast. Positive weather ablations must persist across other periods. Imbalance-price relationships are descriptive, not evidence of executable profit.",
        "",
        *["- " + x for x in report["limitations"]],
        "",
        f"Study id: {report['id']}. Input fingerprint: {report['fingerprint']}.",
        "",
    ]
    return "\n".join(lines)


def live_performance(days=30):
    cutoff = now() - pd.Timedelta(days=days)
    with session_scope() as session:
        rows = session.execute(
            select(ForecastPoint, ModelRun)
            .join(ModelRun, ForecastPoint.run_id == ModelRun.id)
            .where(ForecastPoint.time >= cutoff)
            .order_by(ForecastPoint.time, ModelRun.cutoff)
        ).all()
    # One forecast per target, chosen before seeing actuals: earliest nonnegative lead.
    chosen = {}
    for p, run in rows:
        if utc(p.time) < utc(run.cutoff):
            continue
        chosen.setdefault(iso(p.time), (p, run))
    scored = []
    for p, run in chosen.values():
        if p.actual is not None:
            scored.append(
                dict(
                    time=iso(p.time),
                    origin=iso(run.cutoff),
                    actual=p.actual,
                    predicted=p.value,
                    lower=p.lower,
                    upper=p.upper,
                    baseline=p.baseline,
                )
            )
    recent = [p for p in scored if utc(p["time"]) >= now() - pd.Timedelta(days=7)]
    previous = [
        p for p in scored if now() - pd.Timedelta(days=14) <= utc(p["time"]) < now() - pd.Timedelta(days=7)
    ]
    a, b = score_points(recent), score_points(previous)
    last = max((utc(run.cutoff) for _, run in rows), default=None)
    ratio = a["rmse"] / b["rmse"] if a["rmse"] is not None and b["rmse"] else None
    paired = [p for p in scored if p["baseline"] is not None]
    return {
        "policy": "Earliest stored origin for each target, nonnegative lead; targets counted once. Actuals are first scored published values.",
        "issued_targets": len(chosen),
        "scored_targets": len(scored),
        "pending_targets": len(chosen) - len(scored),
        "latest_origin": iso(last),
        "stale": last is None or now() - last > pd.Timedelta(hours=12),
        "metrics": score_points(scored),
        "baseline": metrics([p["actual"] for p in paired], [p["baseline"] for p in paired]),
        "recent": a,
        "previous": b,
        "error_ratio": ratio,
        "warning": "Recent RMSE exceeds previous week by 25%; inspect inputs and errors."
        if ratio and ratio > 1.25 and min(a["n"], b["n"]) >= 48
        else None,
        "groups": summarize_groups(scored),
        "points": scored,
    }


def investigate(target, origin):
    target, origin = utc(target), utc(origin)
    if origin > target:
        raise ValueError("Forecast origin must be on or before the target")
    with session_scope() as session:
        rows = session.scalars(
            select(Observation)
            .where(Observation.time == target)
            .order_by(Observation.metric, Observation.published_at, Observation.fetched_at)
        ).all()
        points = session.execute(
            select(ForecastPoint, ModelRun)
            .join(ModelRun, ForecastPoint.run_id == ModelRun.id)
            .where(ForecastPoint.time == target, ModelRun.cutoff <= origin)
        ).all()
    vintages = []
    for r in rows:
        vintages.append(
            {
                "id": r.id,
                "metric": r.metric,
                "value": r.value,
                "unit": r.unit,
                "published_at": iso(r.published_at),
                "fetched_at": iso(r.fetched_at),
                "eligible": utc(r.published_at) <= origin,
                "recorded_eligible": utc(r.published_at) <= origin and utc(r.fetched_at) <= origin,
                "archive": r.archive,
            }
        )
    selected = {}
    for r in vintages:
        if r["eligible"]:
            selected[r["metric"]] = r
    # WINDFOR is hourly: show missing half-hour targets rather than manufacturing values.
    return {
        "target": iso(target),
        "origin": iso(origin),
        "selected": selected,
        "vintages": vintages,
        "stored_predictions": [
            {
                "run_id": r.id,
                "origin": iso(r.cutoff),
                "value": p.value,
                "actual": p.actual,
                "lower": p.lower,
                "upper": p.upper,
            }
            for p, r in points
        ],
        "note": "Published replay and locally recorded eligibility are shown separately. Outcome rows published later are visible for investigation, never eligible as forecast inputs.",
    }


def market_context(days=28):
    demand = load_demand().drop_duplicates("time", keep="last")
    end = demand.time.max() + pd.Timedelta(minutes=30)
    selected = demand[demand.time >= end - pd.Timedelta(days=days)]
    frames = {
        key: forecast_frame(key)
        for key in ["official_demand", "wind_forecast", "solar_forecast", "imbalance_price", "net_imbalance"]
    }
    prices = {
        key: frame.drop_duplicates("time", keep="last").set_index("time").value
        for key, frame in frames.items()
        if key in ("imbalance_price", "net_imbalance")
    }
    points = []
    # Group origins for vectorized, exact-timestamp comparison. No hourly resampling.
    for day, group in selected.groupby(selected.time.dt.normalize()):
        targets = pd.DatetimeIndex(group.time)
        current = {
            key: eligible_values(frames[key], day, targets)
            for key in ["official_demand", "wind_forecast", "solar_forecast"]
        }
        prior = {
            key: eligible_values(frames[key], day - pd.Timedelta(hours=12), targets)
            for key in ["wind_forecast", "solar_forecast"]
        }
        for i, r in enumerate(group.itertuples()):

            def number(value):
                return float(value) if pd.notna(value) else None

            official = current["official_demand"].iloc[i]
            point = {
                "time": r.time.isoformat(),
                "origin": day.isoformat(),
                "actual": float(r.value),
                "official": number(official),
                "demand_error": number(r.value - official),
                "imbalance_price": number(prices["imbalance_price"].get(r.time)),
                "net_imbalance": number(prices["net_imbalance"].get(r.time)),
            }
            for key in ["wind_forecast", "solar_forecast"]:
                point[key] = number(current[key].iloc[i])
                point[key + "_revision"] = number(current[key].iloc[i] - prior[key].iloc[i])
            points.append(point)
    correlations = {}
    table = pd.DataFrame(points)
    for key in ["demand_error", "wind_forecast_revision", "solar_forecast_revision"]:
        paired = table[[key, "imbalance_price"]].dropna()
        corr = (
            paired.corr().iloc[0, 1]
            if len(paired) >= 3 and paired[key].std() > 0 and paired.imbalance_price.std() > 0
            else None
        )
        correlations[key] = {
            "n": len(paired),
            "pearson": float(corr) if corr is not None and np.isfinite(corr) else None,
        }
    return {
        "points": points,
        "correlations": correlations,
        "start": (end - pd.Timedelta(days=days)).isoformat(),
        "end": end.isoformat(),
        "note": "Descriptive relationships only. Demand error = actual minus latest NDF published by daily 00:00 UTC origin. Renewable revision = forecast known at origin minus forecast known 12h earlier. Prices are subsequent settlement outcomes; no causality, execution price or profitability is inferred. WINDFOR hourly transmission scope and DGWS solar scope remain separate.",
    }
