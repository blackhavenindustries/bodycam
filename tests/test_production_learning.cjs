const assert = require('node:assert/strict');
const {test} = require('node:test');
const {timingOptions, recurringDefects, publicCitations} =
  require('../scripts/hub-ui/production-learning.js');

test('timing suggestions use repeated local hourly slots in a matched cohort', () => {
  const report = {
    publications: ['2026-10-01', '2026-10-08', '2026-10-02', '2026-10-09'].map((date, id) =>
      ({id, published_at: date + 'T23:00:00Z'})),
    comparisons: [{
      platform: 'YouTube', format: 'short-form', checkpoint: '7d', metric: 'views',
      unit: 'count', cohort: 'channel Shorts',
      values: [300, 100, 40, 60].map((value, publication_id) => ({value, publication_id})),
    }],
  };
  assert.deepEqual(timingOptions(report, 'YouTube', 'short-form', 'America/Chicago'), [
    {slot: 'Thursday at 18:00', median: 200, sample: 2, cohort: 'channel Shorts'},
  ]);
  assert.deepEqual(timingOptions(report, 'Instagram', 'short-form', 'America/Chicago'), []);
  assert.deepEqual(timingOptions(report, 'YouTube', 'long-form', 'America/Chicago'), []);
  report.comparisons[0].values.pop();
  assert.deepEqual(timingOptions(report, 'YouTube', 'short-form', 'America/Chicago'), []);
});

test('duplicate revisions do not inflate recurring defect counts', () => {
  const cuts = [{id: 'a', project: 'first'}, {id: 'b', project: 'second'}];
  const finding = {action: 'fix', issue: '3', topic: 'Audio gaps'};
  const findings = recurringDefects(cuts, [
    {...finding, cut: 'a'}, {...finding, cut: 'a'}, {...finding, cut: 'b'},
  ]);
  assert.equal(findings.length, 1);
  assert.equal(findings[0].cuts.size, 2);
  assert.equal(findings[0].cases.size, 2);
});

test('citations require reviewed evidence matching the exact cut', () => {
  const cut = {revision: 'v2', sha256: 'hash'};
  const evidence = {status: 'verified', reviewer: 'Reviewer', publicUrl: 'https://example.org/news'};
  const record = {...cut, records: {evidence: {data: [
    evidence, evidence, {...evidence, publicUrl: 'file:///private'},
    {...evidence, status: 'pending', publicUrl: 'https://example.org/other'},
  ]}}};
  assert.deepEqual(publicCitations(record, cut), ['https://example.org/news']);
  assert.deepEqual(publicCitations(record, {...cut, sha256: 'different'}), []);
});
