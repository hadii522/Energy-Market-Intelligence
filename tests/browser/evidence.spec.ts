import { test, expect } from '@playwright/test';

test('real rolling study, exports, week selection and publication investigation', async ({
  page,
  request,
}) => {
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(e.message));
  page.on('response', (r) => {
    if (r.url().includes('/api/v1/') && r.status() >= 500) errors.push(`API ${r.status()}: ${r.url()}`);
  });
  const recorded = await (await request.get('/api/v1/studies/latest')).json();
  expect(recorded.available).toBe(true);
  const matchedText = `${recorded.official.matched}/${recorded.official.eligible} matched periods`;
  await page.goto('/evidence');
  await expect(page.getByRole('heading', { name: 'Research evidence', exact: true }).first()).toBeVisible();
  await expect(page.getByText(matchedText)).toBeVisible();
  const select = page.getByLabel('Chart test week');
  await expect(select.locator('option')).toHaveCount(recorded.windows.length);
  await select.selectOption({ index: 1 });
  await expect(
    page.getByText(
      `${recorded.windows[1].scores[recorded.windows[1].winner].n} evaluated periods in the selected week.`,
    ),
  ).toBeVisible();
  await expect(page.getByText('Latest origin:', { exact: false })).toBeVisible();
  await expect(
    page.getByRole('img', { name: 'Actual and predicted demand for the selected evaluation week' }),
  ).toBeVisible();
  const study = await request.get('/api/v1/studies/export?format=json');
  expect(study.status()).toBe(200);
  const json = await study.json();
  expect(json.aggregate.n).toBe(recorded.aggregate.n);
  expect(json.official.matched).toBe(recorded.official.matched);
  const csv = await request.get('/api/v1/studies/export?format=csv');
  expect((await csv.text()).trim().split('\n')).toHaveLength(recorded.aggregate.n + 1);
  const brief = await request.get('/api/v1/studies/brief');
  expect(await brief.text()).toContain(
    `Matched NDF benchmark: ${recorded.official.matched}/${recorded.official.eligible}`,
  );
  const period = page.locator('.evidence-periods').first().getByRole('button').first();
  await period.click();
  await expect(
    page.getByText('Published replay and locally recorded eligibility are shown separately.', {
      exact: false,
    }),
  ).toBeVisible();
  await expect(page.locator('.evidence-periods').last().locator('tbody tr').first()).toBeVisible();
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({ path: 'docs/screenshots/research-evidence.png', fullPage: true });
  expect(errors).toEqual([]);
});

test('research workspace is usable on mobile and rejects future origins', async ({ page, request }) => {
  const recorded = await (await request.get('/api/v1/studies/latest')).json();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/evidence');
  await expect(
    page.getByText(`${recorded.official.matched}/${recorded.official.eligible} matched periods`),
  ).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBe(true);
  await page.getByLabel('Investigation target UTC').fill('2026-11-25T00:00');
  await page.getByLabel('Investigation origin UTC').fill('2026-11-26T00:00');
  await page.getByRole('button', { name: 'Inspect period', exact: true }).click();
  await expect(page.locator('p[role="alert"]')).toContainText(
    'Forecast origin must be on or before the target',
  );
  await page.getByLabel('Investigation origin UTC').fill('2026-11-25T00:00');
  await page.getByRole('button', { name: 'Inspect period', exact: true }).click();
  await expect(page.locator('p[role="alert"]')).toHaveCount(0);
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({ path: 'docs/screenshots/research-evidence-mobile.png', fullPage: true });
});
