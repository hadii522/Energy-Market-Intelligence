'use client';

import { useState, type ReactNode } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Line, LineChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis, Legend } from 'recharts';
import { api, dateTime, number, write } from '@/lib/api';
import type { Study, Performance, Investigation, MarketContext, Score, ResearchPoint } from '@/lib/evidence';

function Card({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="panel evidence-card">
      <h2>{title}</h2>
      {children}
    </section>
  );
}
function Scores({ score }: { score: Score }) {
  return (
    <span>
      {number(score.rmse, 1)} MW RMSE · {number(score.mae, 1)} MW MAE · {score.n} periods
    </span>
  );
}
function Curve({ points }: { points: ResearchPoint[] }) {
  return (
    <div
      style={{ height: 290 }}
      role="img"
      aria-label="Actual and predicted demand for the selected evaluation week"
    >
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={points}>
          <CartesianGrid stroke="var(--chart-grid)" />
          <XAxis
            dataKey="time"
            tickFormatter={(v: string) =>
              new Date(v).toLocaleDateString('en-GB', { timeZone: 'UTC', day: '2-digit', month: 'short' })
            }
            minTickGap={50}
          />
          <YAxis width={65} tick={{ fontSize: 11 }} />
          <Tooltip
            contentStyle={{ background: 'var(--elevated)', border: '1px solid var(--border)' }}
            labelFormatter={(v) => dateTime(String(v))}
          />
          <Legend />
          <Line dataKey="actual" name="Actual MW" stroke="#69cfd9" dot={false} />
          <Line dataKey="predicted" name="Forecast MW" stroke="#c4ee69" dot={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
export default function ResearchWorkbench() {
  const cache = useQueryClient();
  const [days, setDays] = useState(28);
  const [week, setWeek] = useState('');
  const [target, setTarget] = useState('');
  const [origin, setOrigin] = useState('');
  const [selection, setSelection] = useState<{ target: string; origin: string } | null>(null);
  const [message, setMessage] = useState('');
  const study = useQuery({
    queryKey: ['study'],
    queryFn: () => api<Study>('/studies/latest'),
    refetchInterval: 30000,
  });
  const live = useQuery({
    queryKey: ['performance'],
    queryFn: () => api<Performance>('/performance'),
    refetchInterval: 30000,
  });
  const market = useQuery({
    queryKey: ['market-context'],
    queryFn: () => api<MarketContext>('/market-context?days=28'),
    refetchInterval: 60000,
  });
  const investigation = useQuery({
    queryKey: ['investigate', selection],
    queryFn: () =>
      api<Investigation>(
        `/investigate?target=${encodeURIComponent(selection!.target)}&origin=${encodeURIComponent(selection!.origin)}`,
      ),
    enabled: !!selection,
  });
  const run = useMutation({
    mutationFn: ({ kind, days }: { kind: string; days: number }) =>
      write<{ deduplicated: boolean }>('/jobs', { kind, days }),
    onSuccess: (r) => {
      setMessage(
        r.deduplicated
          ? 'Operation is already queued or running.'
          : 'Queued. Follow progress in Data & operations; results refresh here automatically.',
      );
      void cache.invalidateQueries({ queryKey: ['jobs'] });
    },
    onError: (e) => setMessage(e.message),
  });
  const data = study.data?.available ? study.data : undefined;
  const selectedWeek = data?.windows.some((w) => w.start === week) ? week : data?.windows[0]?.start;
  const weekStart = selectedWeek ? Date.parse(selectedWeek) : 0;
  const points =
    data?.points.filter(
      (p) => Date.parse(p.time) >= weekStart && Date.parse(p.time) < weekStart + 7 * 86400000,
    ) || [];
  function inspect(time: string, cutoff: string) {
    setTarget(time.slice(0, 16));
    setOrigin(cutoff.slice(0, 16));
    setSelection({ target: time, origin: cutoff });
  }
  return (
    <div className="evidence-workbench">
      <Card title="Research evidence">
        <p>
          Does the model improve on a weekly baseline and the published national demand forecast? Inspect
          separate weekly tests, matched benchmarks and the periods where it fails.
        </p>
        <div className="evidence-actions">
          <label>
            Evaluation length{' '}
            <select
              aria-label="Evaluation length"
              value={days}
              onChange={(e) => setDays(Number(e.target.value))}
            >
              {[14, 28, 56].map((d) => (
                <option key={d} value={d}>
                  {d} days
                </option>
              ))}
            </select>
          </label>
          <button
            className="button primary"
            disabled={run.isPending}
            onClick={() => run.mutate({ kind: 'study', days })}
          >
            Run rolling study
          </button>
          <button
            className="button secondary"
            disabled={run.isPending}
            onClick={() => run.mutate({ kind: 'market_forecasts', days: days + 8 })}
          >
            Archive public forecasts
          </button>
          <a className="button secondary" href="/api/v1/studies/export?format=json" download>
            Export study JSON
          </a>
          <a className="button secondary" href="/api/v1/studies/export?format=csv" download>
            Export predictions CSV
          </a>
          <a className="button secondary" href="/api/v1/studies/brief" download>
            Download research brief
          </a>
        </div>
        {message && <p role="status">{message}</p>}
        {study.isLoading && <p>Loading recorded research…</p>}
        {study.error && <p role="alert">{study.error.message}</p>}
        {!study.isLoading && !data && !study.error && <p>{study.data?.reason}</p>}
        {data && (
          <>
            <p className="evidence-notice">
              {dateTime(data.start)} – {dateTime(data.end)} · {data.evaluated_days}/{data.requested_days}{' '}
              evaluated days · created {dateTime(data.created_at)}
              {data.stale ? ' · Stored data was stale at evaluation; this is a historical study.' : ''}
            </p>
            <div className="evidence-stats">
              <div>
                <small>Selected model, rolling test</small>
                <strong>{number(data.aggregate.rmse, 1)} MW</strong>
                <span>{data.aggregate.n} periods · RMSE</span>
              </div>
              <div>
                <small>Same-period-last-week baseline</small>
                <strong>{number(data.baseline.rmse, 1)} MW</strong>
                <span>Same test windows · RMSE</span>
              </div>
              <div>
                <small>Published NDF benchmark</small>
                <strong>{number(data.official.official.rmse, 1)} MW</strong>
                <span>
                  {data.official.matched}/{data.official.eligible} matched periods
                </span>
              </div>
              <div>
                <small>Model skill versus NDF</small>
                <strong>{number(data.official.skill_percent, 1)}%</strong>
                <span>Matched samples; negative means worse</span>
              </div>
            </div>
            {data.daily_skill_interval && (
              <p>
                Weekly-baseline RMSE skill: exploratory 95% daily-block interval{' '}
                {number(data.daily_skill_interval.lower, 1)}% to {number(data.daily_skill_interval.upper, 1)}%
                ({data.daily_skill_interval.days} days).
              </p>
            )}
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Test week (UTC)</th>
                    <th>Selected using earlier validation</th>
                    <th>Model RMSE</th>
                    <th>Weekly baseline</th>
                    <th>NDF RMSE</th>
                    <th>Matched periods</th>
                  </tr>
                </thead>
                <tbody>
                  {data.windows.map((w) => (
                    <tr key={w.start}>
                      <td>
                        <button className="evidence-link" onClick={() => setWeek(w.start)}>
                          {dateTime(w.start)}
                        </button>
                      </td>
                      <td>{w.winner}</td>
                      <td>{number(w.scores[w.winner].rmse, 1)}</td>
                      <td>{number(w.scores['Seasonal naive'].rmse, 1)}</td>
                      <td>{number(w.official.official.rmse, 1)}</td>
                      <td>{w.official.matched}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <label>
              Chart test week{' '}
              <select
                aria-label="Chart test week"
                value={selectedWeek || ''}
                onChange={(e) => setWeek(e.target.value)}
              >
                {data.windows.map((w) => (
                  <option key={w.start} value={w.start}>
                    {w.start.slice(0, 10)} · {w.winner}
                  </option>
                ))}
              </select>
            </label>
            <p>{points.length} evaluated periods in the selected week.</p>
            <Curve points={points} />
            <details>
              <summary>Error by horizon and weekday</summary>
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Group</th>
                      <th>RMSE (MW)</th>
                      <th>Bias (MW)</th>
                      <th>90% interval coverage</th>
                      <th>n</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(data.groups).map(([name, s]) => (
                      <tr key={name}>
                        <td>{name}</td>
                        <td>{number(s.rmse, 1)}</td>
                        <td>{number(s.bias, 1)}</td>
                        <td>{number(s.coverage, 1)}%</td>
                        <td>{s.n}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </details>
            <details>
              <summary>Does weather help the same model?</summary>
              <p>
                Paired weather/non-weather models use the same eligible periods. Positive improvement means
                lower weather-model RMSE. Missing weather excludes that candidate for the window.
              </p>
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Week</th>
                      <th>Model</th>
                      <th>Without weather RMSE</th>
                      <th>With weather RMSE</th>
                      <th>Improvement</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.weather_ablation.map((r) => (
                      <tr key={r.start + r.model}>
                        <td>{r.start.slice(0, 10)}</td>
                        <td>{r.model}</td>
                        <td>{number(r.plain_rmse, 1)}</td>
                        <td>{number(r.weather_rmse, 1)}</td>
                        <td>{number(r.improvement_percent, 1)}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {!data.weather_ablation.length && (
                <p>No complete archived-weather comparisons in these windows.</p>
              )}
            </details>
            <details>
              <summary>Research protocol and missing windows</summary>
              <ul>
                {data.limitations.map((t) => (
                  <li key={t}>{t}</li>
                ))}
              </ul>
              {data.skipped.map((s) => (
                <p key={s.start}>
                  {s.start}: {s.reason}
                </p>
              ))}
            </details>
          </>
        )}
      </Card>
      <Card title="Operational forecast performance">
        {live.isLoading && <p>Loading issued predictions…</p>}
        {live.error && <p role="alert">{live.error.message}</p>}
        {live.data && (
          <>
            <p>{live.data.policy}</p>
            <p className="evidence-notice">
              Latest origin: {dateTime(live.data.latest_origin)} ·{' '}
              {live.data.stale ? 'Forecast issuance is stale' : 'Recent forecast issuance'} ·{' '}
              {live.data.scored_targets} scored / {live.data.issued_targets} issued targets ·{' '}
              {live.data.pending_targets} pending
            </p>
            <Scores score={live.data.metrics} />
            <p>
              Observed 90% interval coverage: {number(live.data.metrics.coverage, 1)}%. Recent 7-day RMSE:{' '}
              {number(live.data.recent.rmse, 1)} MW; preceding 7 days: {number(live.data.previous.rmse, 1)}{' '}
              MW.
            </p>
            {live.data.warning && <p role="alert">{live.data.warning}</p>}
            {!live.data.scored_targets && (
              <p>
                There are no scored prospective targets in this range. Issue forecasts, keep collecting
                actuals and return after publication; historical backtests are shown separately above.
              </p>
            )}
          </>
        )}
      </Card>
      <Card title="Forecast revisions and settlement outcomes">
        {market.error && <p role="alert">{market.error.message}</p>}
        {market.data && (
          <>
            <p>{market.data.note}</p>
            <div className="evidence-actions">
              {Object.entries(market.data.correlations).map(([name, c]) => (
                <span className="tag" key={name}>
                  {name.replaceAll('_', ' ')}: r {number(c.pearson, 3)} · n={c.n}
                </span>
              ))}
            </div>
            <p>Choose a period to inspect its publication and retrieval timeline.</p>
            <div className="table-scroll evidence-periods">
              <table>
                <thead>
                  <tr>
                    <th>Settlement (UTC)</th>
                    <th>NDF error MW</th>
                    <th>Wind revision MW</th>
                    <th>Solar revision MW</th>
                    <th>Imbalance £/MWh</th>
                  </tr>
                </thead>
                <tbody>
                  {market.data.points
                    .slice()
                    .reverse()
                    .map((p) => (
                      <tr key={p.time}>
                        <td>
                          <button className="evidence-link" onClick={() => inspect(p.time, p.origin)}>
                            {dateTime(p.time)}
                          </button>
                        </td>
                        <td>{number(p.demand_error, 1)}</td>
                        <td>{number(p.wind_forecast_revision, 1)}</td>
                        <td>{number(p.solar_forecast_revision, 1)}</td>
                        <td>{number(p.imbalance_price, 2)}</td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </Card>
      <Card title="Settlement-period investigation">
        <form
          className="evidence-actions"
          onSubmit={(e) => {
            e.preventDefault();
            setSelection({ target: target + 'Z', origin: origin + 'Z' });
          }}
        >
          <label>
            Target (UTC)
            <input
              aria-label="Investigation target UTC"
              type="datetime-local"
              required
              value={target}
              onChange={(e) => setTarget(e.target.value)}
            />
          </label>
          <label>
            Forecast origin (UTC)
            <input
              aria-label="Investigation origin UTC"
              type="datetime-local"
              required
              value={origin}
              onChange={(e) => setOrigin(e.target.value)}
            />
          </label>
          <button className="button primary">Inspect period</button>
        </form>
        {investigation.isFetching && <p>Loading source vintages…</p>}
        {investigation.error && <p role="alert">{investigation.error.message}</p>}
        {investigation.data && (
          <>
            <p>{investigation.data.note}</p>
            <p>
              {investigation.data.stored_predictions.length} locally stored predictions were issued by this
              origin. {investigation.data.vintages.length} source vintages found.
            </p>
            <div className="table-scroll evidence-periods">
              <table>
                <thead>
                  <tr>
                    <th>Metric</th>
                    <th>Value</th>
                    <th>Published UTC</th>
                    <th>Retrieved UTC</th>
                    <th>Published by origin</th>
                    <th>Recorded by origin</th>
                    <th>Source</th>
                  </tr>
                </thead>
                <tbody>
                  {investigation.data.vintages.map((v) => (
                    <tr key={v.id}>
                      <td>{v.metric.replaceAll('_', ' ')}</td>
                      <td>
                        {number(v.value, 2)} {v.unit}
                      </td>
                      <td>{dateTime(v.published_at)}</td>
                      <td>{dateTime(v.fetched_at)}</td>
                      <td>{v.eligible ? 'Yes' : 'No'}</td>
                      <td>{v.recorded_eligible ? 'Yes' : 'No'}</td>
                      <td>
                        <a
                          href={`/api/v1/archive?path=${encodeURIComponent(v.archive)}`}
                          target="_blank"
                          rel="noreferrer"
                        >
                          Raw JSON ↗
                        </a>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {!investigation.data.vintages.length && (
              <p>
                No archived records for this exact timestamp. Hourly wind forecasts are not interpolated to
                missing half-hours.
              </p>
            )}
          </>
        )}
      </Card>
    </div>
  );
}
