# Engineering log

## 9 December 2026 — Hiring-readiness fixes

| Problem                                               | Fix                                                       | Verification                                 |
| ----------------------------------------------------- | --------------------------------------------------------- | -------------------------------------------- |
| High-severity transitive frontend dependency findings | Compatible lockfile updates without forced major upgrades | TypeScript, lint, build and production audit |

## 9 December 2026 — expanded energy research

| Problem                                                                              | Fix                                                                                                                          | Verification                                                                                                     |
| ------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------- |
| Only one dated seven-day test supported headline performance                         | Rolling weekly model selection/test windows, horizon/weekday slices, paired daily-block skill interval and weather ablations | Four real test weeks; 1,344 periods; model 2,074.83 MW RMSE; weekly baseline 2,424.56 MW; interval includes zero |
| A weak baseline could imply a misleading forecasting advantage                       | Publication-filtered national NDF benchmark on identical target/origin pairs                                                 | 1,344 matched periods; NDF 707.16 MW RMSE; clearly reported as stronger                                          |
| Generic date parameters silently returned current data; NDF rejected larger requests | Historical dataset contracts, one-day NDF publication requests and independent timestamp filtering                           | Real payloads checked; parser/range/revision regression tests                                                    |
| Renewable forecasts had no persisted research path                                   | WINDFOR and DGWS ingestion, separate scope, revision/outcome table with exact-time matching                                  | Real archive collection; source gaps retained and missing solar revisions remain null                            |
| Backtest scores did not expose ongoing operational behaviour                         | Stored-prediction scoring with target deduplication, stale/pending indicators and recent/prior error comparison              | Isolated PostgreSQL scenarios and live endpoint verification                                                     |
| A missing recent error window caused an API failure                                  | Guard unavailable RMSE before division                                                                                       | Dedicated regression with previous-week data and no recent scores                                                |
| Users could not inspect the information available at a selected origin               | Period inspector with publication/retrieval eligibility and raw JSON links                                                   | Real desktop/mobile browser workflow                                                                             |
| Research was difficult for a hiring reviewer to reproduce                            | One-command research runner, JSON/CSV/Markdown exports, walkthrough and measured findings                                    | Production frontend build, backend checks and real browser exports                                               |

Current evidence does not establish annual performance, holiday robustness, live trading profitability or superiority to the official demand forecast. Current-day unissued wind forecasts and an empty DGWS source window were recorded during collection; no replacement observations were fabricated.
