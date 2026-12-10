"""Archived public forecasts. Publication and delivery times have distinct contracts."""

from __future__ import annotations

from datetime import timedelta

from app.collectors import event, fetch_json, store_observations, validate_point
from app.config import settings
from app.db import iso, utc
from app.repository import observation_id

DEFINITIONS = {
    "official_demand": "Elexon NDF, national boundary N; benchmark for national demand, not TSDF.",
    "wind_forecast": "Elexon WINDFOR transmission-metered wind; hourly delivery points, no interpolation.",
    "solar_forecast": "Elexon DGWS day-ahead solar; separate scope from transmission-metered WINDFOR.",
    "offshore_forecast": "Elexon DGWS day-ahead offshore wind.",
    "onshore_forecast": "Elexon DGWS day-ahead onshore wind.",
}


def parse_forecasts(payload, dataset, start, end, fetched, archive):
    raw = payload.get("data") if isinstance(payload, dict) else payload
    if not isinstance(raw, list):
        raise ValueError("Forecast provider schema changed: expected data array")
    rows, rejected = {}, []
    for record in raw:
        try:
            published, target = utc(record["publishTime"]), utc(record["startTime"])
            if dataset in ("NDF", "WINDFOR"):
                if not start <= published < end:
                    continue  # API range endpoints can include the upper boundary.
            elif not start <= target < end:
                continue
            if dataset == "NDF":
                if record.get("boundary") != "N":
                    continue
                metric, value = "official_demand", record["demand"]
            elif dataset == "WINDFOR":
                metric, value = "wind_forecast", record["generation"]
            else:
                if record.get("processType", "").lower() != "day ahead":
                    continue
                metric = {
                    "Solar": "solar_forecast",
                    "Wind Offshore": "offshore_forecast",
                    "Wind Onshore": "onshore_forecast",
                }.get(record.get("psrType"))
                if metric is None:
                    continue
                value = record["quantity"]
            value, target, published = validate_point(
                metric, value, target, published, start - timedelta(days=3), end + timedelta(days=3), fetched
            )
            if not 0 <= value < 150_000 or (metric == "official_demand" and value == 0):
                raise ValueError("forecast outside physical envelope")
            identifier = observation_id(metric, "Elexon", target, published, value)
            rows[identifier] = dict(
                id=identifier,
                metric=metric,
                source="Elexon",
                market="GB",
                time=target,
                published_at=published,
                fetched_at=fetched,
                value=value,
                unit="MW",
                archive=archive,
                quality="published",
            )
        except (KeyError, TypeError, ValueError) as exc:
            rejected.append(str(exc))
    return list(rows.values()), rejected


def ingest_forecasts(job_id, start, end, progress=lambda *args: None):
    tasks = []
    for dataset in ("NDF", "WINDFOR", "DGWS"):
        cursor = start.replace(hour=0, minute=0, second=0, microsecond=0)
        while cursor < end:
            stop = min(cursor + timedelta(days=1 if dataset == "NDF" else 3), end)
            tasks.append((dataset, cursor, stop))
            cursor = stop
    result = {"inserted": 0, "rejected": 0, "failures": [], "gaps": [], "requests": len(tasks)}
    for i, (dataset, begin, stop) in enumerate(tasks):
        progress(int(i * 95 / len(tasks)), f"Archiving {dataset}: {begin:%Y-%m-%d}")
        if dataset == "DGWS":
            path = "/forecast/generation/wind-and-solar/day-ahead"
            params = {"from": iso(begin), "to": iso(stop), "processType": "day ahead", "format": "json"}
        else:
            path = "/datasets/" + dataset
            params = {"publishDateTimeFrom": iso(begin), "publishDateTimeTo": iso(stop), "format": "json"}
        try:
            payload, archive, fetched = fetch_json(settings.elexon_url + path, params)
            rows, errors = parse_forecasts(payload, dataset, begin, stop, fetched, archive)
            if not rows:
                if dataset != "NDF":
                    detail = f"{dataset} {begin:%Y-%m-%d}: no dated renewable forecasts in requested window; values remain unavailable"
                    result["gaps"].append(detail)
                    event(job_id, "Elexon", dataset, "empty", detail=detail, archive=archive)
                    continue
                raise ValueError("No eligible dated forecast records in requested window")
            count = store_observations(rows)
            result["inserted"] += count
            result["rejected"] += len(errors)
            event(
                job_id,
                "Elexon",
                dataset,
                "partial" if errors else "complete",
                count,
                len(errors),
                "; ".join(errors[:3]),
                archive,
            )
        except Exception as exc:
            detail = f"{dataset} {begin:%Y-%m-%d}: {exc}"
            result["failures"].append(detail)
            event(job_id, "Elexon", dataset, "failed", detail=detail)
    return result
