# GB demand forecasting: rolling research findings

Recorded 2026-12-09T01:16:26.561742Z. 28 evaluated days; 1344 half-hours.

## Method

Daily 24-hour forecasts. Each weekly test uses the model family selected on the preceding seven validation days. Training and calibration precede each prediction origin. Publication times gate inputs. Historical revision availability remains incomplete.

## Results

| Test week  | Selected model           | Model RMSE MW | Weekly baseline RMSE MW | Published NDF RMSE MW | Matched NDF n |
| ---------- | ------------------------ | ------------- | ----------------------- | --------------------- | ------------- |
| 2026-11-11 | Weather ridge regression | 1,786.07      | 2,056.81                | 812.25                | 336           |
| 2026-11-18 | Weather ridge regression | 1,521.67      | 2,174.49                | 759.83                | 336           |
| 2026-11-25 | Ridge regression         | 2,719.36      | 2,860.09                | 601.54                | 336           |
| 2026-12-02 | Ridge regression         | 2,078.28      | 2,524.86                | 633.54                | 336           |

Aggregate model RMSE: 2,074.83 MW; weekly baseline: 2,424.56 MW.
Matched NDF benchmark: 1344/1344 periods. Model RMSE: 2,074.83 MW; NDF RMSE: 707.16 MW. Model skill: -193.40% (negative means worse).

## Weather ablation

- 2026-11-11 Weather ridge regression: 9.57% RMSE improvement versus the same model without weather.
- 2026-11-11 Weather gradient boosting: 10.06% RMSE improvement versus the same model without weather.
- 2026-11-18 Weather ridge regression: 4.55% RMSE improvement versus the same model without weather.
- 2026-11-18 Weather gradient boosting: 7.38% RMSE improvement versus the same model without weather.

## Error slices

| Slice          | RMSE MW  | Bias MW  | 90% interval coverage | n   |
| -------------- | -------- | -------- | --------------------- | --- |
| weekday        | 1,962.38 | 383.82   | 91.77%                | 960 |
| horizon 0–6h   | 1,988.60 | 677.84   | 92.56%                | 336 |
| horizon 6–12h  | 2,426.66 | 107.67   | 81.25%                | 336 |
| horizon 12–18h | 2,064.95 | 919.92   | 92.26%                | 336 |
| horizon 18–24h | 1,764.21 | 537.84   | 93.45%                | 336 |
| weekend        | 2,332.34 | 1,003.32 | 85.16%                | 384 |

## Interpretation and limits

Beating a weekly seasonal baseline does not establish an advantage over an operational system forecast. Positive weather ablations must persist across other periods. Imbalance-price relationships are descriptive, not evidence of executable profit.

- Model family selected on each preceding seven-day validation window; earlier test days may enter later training after publication.
- Retrospective provider-published replay; unavailable historical revisions cannot be reconstructed. This is not strict locally recorded replay.
- Archived weather availability assumes initialization +8h.
- Multiple weeks from one season do not establish annual performance. Holidays and extreme regimes require sufficient observed examples.
- Official NDF national boundary N benchmark uses matched target times and latest eligible publication at each daily origin; missing points are excluded from both paired scores.
- Imbalance prices are settlement outcomes, not executable trading quotes; no profit claim is made.

Study id: 4557c855-0307-4e3f-9c45-dbc08b4612e3. Input fingerprint: 34e2fa294756a496439f436ea47ab3d3220b336029873bd6adc9650e610891c3.
