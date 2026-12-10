# Reviewing this project in two minutes

## Problem and contribution

GB electricity demand and renewable forecast revisions change as new information arrives. This local research application ingests real public observations and forecast vintages, preserves provenance, evaluates direct demand forecasts chronologically and makes the evidence inspectable.

## Walkthrough

1. Start with the README result table and `docs/RESEARCH_FINDINGS.md` before installing anything. The static evidence is exported from real local research, not a populated mock application.
2. After local startup, open `/evidence`. Compare four separate test weeks against the weekly baseline and the publication-filtered NDF forecast. Change the chart week and inspect horizon, weekday and weather ablation tables.
3. Select a settlement period in the revisions table. Inspect which source vintages were published by the prediction origin and which were actually retrieved locally by then. Open the raw JSON from the provenance link.
4. Inspect operational performance separately from historical tests. A missing recent window is shown as unavailable; it is not replaced by backtest results.
5. Download the findings brief, JSON study or per-period CSV. Open Data & operations to inspect source gaps, jobs and the problem/fix register.

## What the result says

Four weeks / 1,344 test periods: selected-model RMSE 2,074.83 MW versus weekly baseline 2,424.56 MW (14.42% improvement). Published NDF RMSE 707.16 MW on all matched periods. The model does not beat that stronger benchmark. The daily-block uncertainty interval includes zero; one season and two completely covered weather comparisons cannot establish robust annual improvement.

This finding motivates a subsequent research question: can a rigorously evaluated correction to the published forecast improve it? That is future work, not a feature or result claimed by this release.

## Suggested application wording

“Built a local GB electricity research platform using Python, SQL/PostgreSQL and TypeScript. Implemented public-data ingestion with timestamped forecast vintages, chronological model evaluation, official forecast benchmarking, uncertainty analysis and an interactive investigation workflow. Evaluated 1,344 half-hours across four test weeks and documented where the models improve on a seasonal baseline and fail against the stronger operational forecast.”

## Boundaries

No exchange execution, market-price prediction or profitability is claimed. WINDFOR and DGWS have different scopes. Missing solar revisions remain unavailable. Historical provider timestamps cannot reconstruct revisions that a provider no longer exposes. Local persistence is PostgreSQL plus raw archives and model/study files; Docker and paid cloud hosting are unnecessary.
