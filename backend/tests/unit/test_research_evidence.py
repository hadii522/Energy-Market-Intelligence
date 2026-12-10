from datetime import UTC, datetime, timedelta

import numpy as np
import pandas as pd
import pytest
from app.market_forecasts import ingest_forecasts, parse_forecasts
from app.studies import daily_skill_interval, eligible_values, paired_benchmark, summarize_groups


def test_official_forecasts_filter_boundary_and_preserve_publication():
    start = datetime(2026, 11, 1, tzinfo=UTC)
    base = {
        "publishTime": start.isoformat(),
        "startTime": (start + timedelta(days=1)).isoformat(),
        "boundary": "N",
        "demand": 30000,
    }
    rows, errors = parse_forecasts(
        {"data": [base, {**base, "boundary": "T"}, {**base, "demand": True}]},
        "NDF",
        start,
        start + timedelta(days=1),
        start + timedelta(days=2),
        "raw/test.json",
    )
    assert len(rows) == 1 and len(errors) == 1
    assert rows[0]["published_at"] == start and rows[0]["time"] == start + timedelta(days=1)
    assert rows[0]["metric"] == "official_demand"


def test_solar_zero_is_valid_but_out_of_window_and_intraday_are_excluded():
    start = datetime(2026, 11, 1, tzinfo=UTC)
    base = {
        "publishTime": (start - timedelta(hours=7)).isoformat(),
        "startTime": start.isoformat(),
        "processType": "Day ahead",
        "psrType": "Solar",
        "quantity": 0,
    }
    rows, errors = parse_forecasts(
        {
            "data": [
                base,
                {**base, "processType": "Intraday"},
                {**base, "startTime": (start + timedelta(days=2)).isoformat()},
            ]
        },
        "DGWS",
        start,
        start + timedelta(days=1),
        start + timedelta(days=3),
        "raw/test.json",
    )
    assert not errors and len(rows) == 1 and rows[0]["value"] == 0


def test_archive_respects_one_day_ndf_limit_and_reports_failed_chunks(monkeypatch):
    from app import market_forecasts as module

    calls = []

    def fetch(url, params):
        calls.append((url, params))
        raise ValueError("offline provider")

    monkeypatch.setattr(module, "fetch_json", fetch)
    monkeypatch.setattr(module, "event", lambda *a, **kw: None)
    start = datetime(2026, 11, 1, tzinfo=UTC)
    result = ingest_forecasts("test", start, start + timedelta(days=4))
    ndf = [p for url, p in calls if url.endswith("/NDF")]
    assert len(ndf) == 4 and result["inserted"] == 0
    assert len(result["failures"]) == result["requests"] == 8
    for p in ndf:
        assert pd.Timestamp(p["publishDateTimeTo"]) - pd.Timestamp(p["publishDateTimeFrom"]) <= pd.Timedelta(
            days=1
        )


def vintages():
    origin = pd.Timestamp("2026-11-02", tz="UTC")
    return pd.DataFrame(
        {
            "time": [origin, origin],
            "value": [100.0, 999.0],
            "published_at": [origin - pd.Timedelta(hours=1), origin + pd.Timedelta(hours=1)],
            "fetched_at": [origin + pd.Timedelta(days=1)] * 2,
            "id": ["a", "b"],
        }
    )


def test_empty_optional_renewable_windows_remain_gaps_without_blocking_demand_benchmark(monkeypatch):
    from app import market_forecasts as module

    start = datetime(2026, 11, 1, tzinfo=UTC)

    def fetch(url, params):
        rows = (
            [
                dict(
                    boundary="N",
                    publishTime=start.isoformat(),
                    startTime=(start + timedelta(days=1)).isoformat(),
                    demand=30000,
                )
            ]
            if url.endswith("/NDF")
            else []
        )
        return {"data": rows}, "raw/test.json", start + timedelta(days=3)

    monkeypatch.setattr(module, "fetch_json", fetch)
    monkeypatch.setattr(module, "store_observations", lambda rows: len(rows))
    monkeypatch.setattr(module, "event", lambda *a, **kw: None)
    result = ingest_forecasts("test", start, start + timedelta(days=1))
    assert result["inserted"] == 1 and len(result["gaps"]) == 2 and not result["failures"]


def test_benchmark_cannot_use_future_revision_or_unmatched_targets():
    origin = pd.Timestamp("2026-11-02", tz="UTC")
    points = [
        {"time": origin.isoformat(), "origin": origin.isoformat(), "actual": 110.0, "predicted": 105.0},
        {
            "time": (origin + pd.Timedelta(minutes=30)).isoformat(),
            "origin": origin.isoformat(),
            "actual": 300.0,
            "predicted": 900.0,
        },
    ]
    result = paired_benchmark(points, vintages())
    assert result["matched"] == 1 and result["eligible"] == 2
    assert result["model"]["rmse"] == 5 and result["official"]["rmse"] == 10
    assert result["skill_percent"] == 50
    assert eligible_values(vintages(), origin, pd.DatetimeIndex([origin]), recorded=True).isna().all()


def test_empty_benchmark_is_explicit():
    frame = vintages().iloc[:0]
    result = paired_benchmark(
        [{"time": "2026-11-02T00:00:00Z", "origin": "2026-11-02T00:00:00Z", "actual": 1.0, "predicted": 2.0}],
        frame,
    )
    assert result["matched"] == 0 and result["official"]["rmse"] is None and result["skill_percent"] is None


def test_daily_block_interval_is_deterministic_and_requires_seven_days():
    points = []
    for day in pd.date_range("2026-11-01", periods=8, tz="UTC"):
        points.append(dict(time=day.isoformat(), origin=day.isoformat(), actual=100.0, predicted=102.0))
    baseline = [{**p, "predicted": 104.0} for p in points]
    assert daily_skill_interval(points[:6], baseline[:6]) is None
    a = daily_skill_interval(points, baseline)
    assert a == daily_skill_interval(points, baseline)
    assert a["lower"] == pytest.approx(50.0) and a["upper"] == pytest.approx(50.0)


def test_dst_slices_keep_both_repeated_local_hours():
    points = [
        dict(
            time=t.isoformat(),
            origin="2026-10-25T00:00:00Z",
            actual=10.0,
            predicted=11.0,
            lower=8.0,
            upper=12.0,
        )
        for t in pd.date_range("2026-10-25T00:00:00Z", periods=4, freq="30min")
    ]
    groups = summarize_groups(points)
    assert groups["weekend"]["n"] == 4 and groups["horizon 0–6h"]["coverage"] == 100


def test_rolling_selection_is_frozen_before_test_and_windows_do_not_overlap(monkeypatch, tmp_path):
    from contextlib import contextmanager

    from app import studies

    times = pd.date_range("2026-07-01", periods=100 * 48, freq="30min", tz="UTC")
    demand = pd.DataFrame({"time": times, "id": [str(i) for i in range(len(times))]})
    samples = pd.DataFrame({"target": times, **{c: np.nan for c in studies.WEATHER_FEATURES}})
    calls = []

    def evaluate(samples, origins, candidates):
        phase = len(calls) % 2
        calls.append(origins)
        # Validation chooses Ridge; test ranking favours the baseline. Never reselect on test.
        scores = {
            name: {"rmse": float(1 if (name == "Ridge regression") != bool(phase) else 10)}
            for name in candidates
        }
        points = {
            name: [
                dict(
                    time=t.isoformat(),
                    origin=t.isoformat(),
                    actual=10.0,
                    predicted=11.0 if name == "Ridge regression" else 12.0,
                    lower=7.0,
                    upper=14.0,
                )
                for t in origins
            ]
            for name in candidates
        }
        return scores, points, []

    class Session:
        def get(self, *a):
            return None

        def add(self, *a):
            pass

    @contextmanager
    def scope():
        yield Session()

    monkeypatch.setattr(studies, "load_demand", lambda: demand)
    monkeypatch.setattr(studies, "load_weather", lambda: pd.DataFrame({"id": []}))
    monkeypatch.setattr(studies, "training_samples", lambda *a: samples)
    monkeypatch.setattr(studies, "forecast_frame", lambda *a: vintages().iloc[:0])
    monkeypatch.setattr(studies, "evaluate_period", evaluate)
    monkeypatch.setattr(studies, "session_scope", scope)
    monkeypatch.setattr(studies, "DATA", tmp_path)
    (tmp_path / "models").mkdir()
    result = studies.run_study(14)
    assert all(w["winner"] == "Ridge regression" for w in result["windows"])
    assert calls[0].max() < calls[1].min() and calls[1].max() < calls[3].min()
    assert result["evaluated_days"] == 14 and result["official"]["matched"] == 0
