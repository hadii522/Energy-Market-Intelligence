export type Score = {
  n: number;
  rmse: number | null;
  mae: number | null;
  bias: number | null;
  coverage: number | null;
};
export type ResearchPoint = {
  time: string;
  origin: string;
  actual: number;
  predicted: number;
  lower: number;
  upper: number;
  model?: string;
};
export type Benchmark = {
  matched: number;
  eligible: number;
  model: Score;
  official: Score;
  skill_percent: number | null;
};
export type Study = {
  available: boolean;
  reason?: string;
  id: string;
  created_at: string;
  requested_days: number;
  evaluated_days: number;
  start: string;
  end: string;
  stale: boolean;
  aggregate: Score;
  baseline: Score;
  official: Benchmark;
  windows: {
    start: string;
    end: string;
    winner: string;
    scores: Record<string, Score>;
    official: Benchmark;
  }[];
  groups: Record<string, Score>;
  weather_ablation: {
    start: string;
    model: string;
    plain_rmse: number;
    weather_rmse: number;
    improvement_percent: number;
  }[];
  daily_skill_interval: { lower: number; upper: number; days: number; method: string } | null;
  skipped: { start: string; reason: string }[];
  limitations: string[];
  points: ResearchPoint[];
};
export type Performance = {
  policy: string;
  issued_targets: number;
  scored_targets: number;
  pending_targets: number;
  latest_origin: string | null;
  stale: boolean;
  metrics: Score;
  baseline: Score;
  recent: Score;
  previous: Score;
  error_ratio: number | null;
  warning: string | null;
  groups: Record<string, Score>;
  points: ResearchPoint[];
};
export type Vintage = {
  id: string;
  metric: string;
  value: number;
  unit: string;
  published_at: string;
  fetched_at: string;
  eligible: boolean;
  recorded_eligible: boolean;
  archive: string;
};
export type Investigation = {
  target: string;
  origin: string;
  selected: Record<string, Vintage>;
  vintages: Vintage[];
  stored_predictions: {
    run_id: string;
    origin: string;
    value: number;
    actual: number | null;
    lower: number;
    upper: number;
  }[];
  note: string;
};
export type ContextPoint = {
  time: string;
  origin: string;
  actual: number;
  official: number | null;
  demand_error: number | null;
  imbalance_price: number | null;
  wind_forecast: number | null;
  solar_forecast: number | null;
  wind_forecast_revision: number | null;
  solar_forecast_revision: number | null;
};
export type MarketContext = {
  points: ContextPoint[];
  correlations: Record<string, { n: number; pearson: number | null }>;
  start: string;
  end: string;
  note: string;
};
