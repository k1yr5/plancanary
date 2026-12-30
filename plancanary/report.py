"""Self-contained HTML reports for PlanCanary."""

from html import escape

__all__ = ["render_html"]


_STYLE = """
:root {
  color-scheme: dark;
  --bg: #0b1110; --panel: #111a18; --well: #0c1412;
  --line: #2b3b35; --text: #edf5f0; --muted: #a4b7ad;
  --lime: #ddfa7c; --pass: #85e6b0; --warn: #ffd17e; --fail: #ffaba8;
  --mono: ui-monospace, SFMono-Regular, Consolas, 'Liberation Mono', monospace;
}
*, *::before, *::after { box-sizing: border-box; }
[hidden] { display: none !important; }
body {
  margin: 0; color: var(--text); background: var(--bg);
  font: 1rem/1.5 system-ui, -apple-system, 'Segoe UI', sans-serif;
}
.shell { width: min(76rem, calc(100% - 4rem)); margin-inline: auto; }
.topbar { border-bottom: 1px solid var(--line); }
.topbar .shell, footer { display: flex; align-items: center; justify-content: space-between; gap: 1rem; }
.topbar .shell { min-height: 4.25rem; flex-wrap: wrap; padding-block: .75rem; }
.brand { display: flex; align-items: center; gap: .65rem; font-size: 1.06rem; font-weight: 750; letter-spacing: -.03em; color: var(--text); text-decoration: none; }
.mark { display: grid; place-items: center; width: 2rem; height: 2rem; border-radius: .55rem; background: var(--lime); color: #182009; }
.meta, .eyebrow, .metric dt, .snapshot h3, .findings h3 {
  font: 600 .72rem/1.45 var(--mono); text-transform: uppercase; letter-spacing: .1em;
}
.meta { color: var(--muted); overflow-wrap: anywhere; }
.hero {
  position: relative; isolation: isolate; overflow: hidden;
  margin-block: 2rem 1rem; padding: clamp(1.5rem, 5vw, 4rem);
  border: 1px solid #3b5036; border-radius: 1.25rem;
  background: radial-gradient(ellipse at 100% 15%, #26351d, transparent 70%), #141d17;
}
.hero-copy { position: relative; z-index: 1; max-width: 42rem; }
.eyebrow { color: var(--lime); margin: 0 0 .85rem; }
.hero h1 { font-size: clamp(2.35rem, 5.5vw, 4.7rem); line-height: .99; letter-spacing: -.065em; margin: 0; }
.hero h1 span { color: var(--lime); }
.hero p:last-child { color: #bfcfc3; max-width: 35rem; margin: 1.2rem 0 0; }
.hero-art { position: absolute; right: -1rem; top: 0; height: 100%; width: 43%; opacity: .68; pointer-events: none; }
.metrics { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: .8rem; margin: 0 0 3rem; }
.metric { margin: 0; min-width: 0; background: var(--panel); border: 1px solid var(--line); border-radius: .9rem; padding: 1rem 1.15rem; }
.metric dt { color: var(--muted); }
.metric dd { color: var(--tone, var(--text)); margin: .25rem 0 0; font: 600 clamp(1.65rem, 4vw, 2.5rem)/1.15 var(--mono); overflow-wrap: anywhere; }
.pass { --tone: var(--pass); } .warn { --tone: var(--warn); } .fail { --tone: var(--fail); }
.section-top { display: flex; justify-content: space-between; align-items: end; gap: 1rem; flex-wrap: wrap; margin-bottom: .7rem; }
.section-top .eyebrow { margin-bottom: .35rem; }
h2 { margin: 0; font-size: clamp(1.55rem, 3vw, 2rem); line-height: 1.15; letter-spacing: -.035em; }
.filters { display: flex; gap: .3rem; flex-wrap: wrap; padding: .3rem; background: var(--well); border: 1px solid var(--line); border-radius: .72rem; }
.filters button { cursor: pointer; font: 650 .83rem/1.25 system-ui, sans-serif; padding: .52rem .8rem; color: var(--muted); background: transparent; border: 1px solid transparent; border-radius: .43rem; }
.filters button:hover { color: var(--text); background: var(--panel); }
.filters button[aria-pressed='true'] { color: #152007; background: var(--lime); }
:focus-visible { outline: 2px solid var(--lime); outline-offset: 3px; }
.filter-count { color: var(--muted); font-size: .83rem; margin: .75rem 0; }
.query-list { display: grid; gap: .7rem; }
.query { min-width: 0; background: var(--panel); border: 1px solid var(--line); border-radius: .9rem; }
.query-name { min-width: 0; font-size: 1rem; font-weight: 700; overflow-wrap: anywhere; }
.query summary {
  display: grid; grid-template-columns: 2.6rem minmax(0, 1fr) auto 1rem;
  align-items: center; gap: .85rem; cursor: pointer; padding: .95rem 1rem;
  border-radius: .9rem; list-style: none;
}
.query summary::-webkit-details-marker { display: none; }
.query summary:hover { background: #19251f; }
.query[open] summary { border-bottom: 1px solid var(--line); border-radius: .9rem .9rem 0 0; }
.index { color: var(--muted); font: .76rem/1.35 var(--mono); }
.badge { display: inline-flex; align-items: center; gap: .42rem; color: var(--tone); border: 1px solid var(--line); border-radius: 2rem; padding: .22rem .6rem; font: 650 .73rem/1.35 var(--mono); white-space: nowrap; }
.badge::before { content: ''; width: .38rem; height: .38rem; border-radius: 50%; background: currentColor; }
.chevron { width: .55rem; height: .55rem; border: solid var(--muted); border-width: 0 2px 2px 0; transform: rotate(45deg); justify-self: center; margin-top: -.2rem; }
.query[open] .chevron { transform: rotate(225deg); margin-top: .25rem; }
.query-content { display: grid; gap: .85rem; padding: .9rem; }
.comparison { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .85rem; }
.snapshot, .findings, .empty { min-width: 0; border: 1px solid var(--line); border-radius: .65rem; background: var(--well); }
.snapshot { padding: .9rem; }
.snapshot header { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: .45rem; margin-bottom: .7rem; }
.snapshot h3, .findings h3 { margin: 0; color: var(--muted); }
.snapshot.after h3 { color: var(--lime); }
.row-count { font: .73rem/1.4 var(--mono); color: var(--muted); overflow-wrap: anywhere; }
.plan { list-style: none; padding: 0; margin: 0; }
.plan .plan { padding-inline-start: .72rem; }
.plan li { min-width: 0; position: relative; border-inline-start: 1px solid var(--line); padding-inline-start: .72rem; }
.plan li::before { content: ''; width: .55rem; border-top: 1px solid var(--line); position: absolute; top: .8rem; inset-inline-start: 0; }
.plan code { display: block; color: #cfdfd6; font: .8rem/1.5 var(--mono); padding: .2rem 0; overflow-wrap: anywhere; white-space: pre-wrap; }
.findings { padding: .9rem; }
.findings ul { margin: .65rem 0 0; padding: 0; list-style: none; display: grid; gap: .6rem; }
.findings li { display: flex; align-items: baseline; flex-wrap: wrap; column-gap: .65rem; row-gap: .2rem; }
.finding-code { font: .75rem/1.4 var(--mono); color: var(--muted); overflow-wrap: anywhere; }
.finding-message { flex: 1 1 18rem; min-width: 0; font-size: .86rem; overflow-wrap: anywhere; }
.note, .snapshot-error { font-size: .86rem; margin: .35rem 0 0; overflow-wrap: anywhere; }
.note { color: var(--muted); }
.snapshot-error { color: var(--fail); white-space: pre-wrap; }
.empty { padding: 1.5rem; margin: .75rem 0 0; color: var(--muted); }
footer { font-size: .8rem; color: var(--muted); border-top: 1px solid var(--line); margin-block: 2.5rem 0; padding-block: 1rem 1.5rem; flex-wrap: wrap; }
@media (max-width: 58rem) { .hero-art { opacity: .36; } }
@media (max-width: 42rem) {
  .shell { width: calc(100% - 1.5rem); }
  .hero { margin-top: 1rem; }
  .metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); margin-bottom: 2rem; }
  .comparison { grid-template-columns: minmax(0, 1fr); }
  .query summary { grid-template-columns: 1.75rem minmax(0, 1fr) auto .65rem; gap: .5rem; padding-inline: .65rem; }
}
@media print {
  :root { color-scheme: light; --bg: #fff; --panel: #fff; --well: #fff; --line: #aaa; --muted: #444; --text: #111; --lime: #345000; --pass: #155c36; --warn: #764600; --fail: #901a16; }
  .hero { background: #fff; } .hero-art, .filters, .chevron { display: none; }
  .hero p:last-child, .plan code { color: #333; }
  .query summary { break-after: avoid; }
}
"""

_SCRIPT = """
(() => {
  const controls = document.querySelector('.filters');
  const buttons = [...controls.querySelectorAll('button')];
  const queries = [...document.querySelectorAll('.query')];
  const counter = document.querySelector('.filter-count');
  const empty = document.querySelector('#no-matches');
  if (!queries.length) return;
  for (const button of buttons) {
    button.addEventListener('click', () => {
      const filter = button.dataset.filter;
      let visible = 0;
      for (const query of queries) {
        query.hidden = filter !== 'all' && query.dataset.status !== filter;
        if (!query.hidden) visible++;
      }
      for (const option of buttons) option.setAttribute('aria-pressed', String(option === button));
      counter.textContent = `Showing ${visible} of ${queries.length} ${queries.length === 1 ? 'query' : 'queries'}`;
      empty.hidden = visible !== 0;
    });
  }
  controls.hidden = false;
})();
"""

_HERO_ART = """
<svg class="hero-art" viewBox="0 0 410 270" preserveAspectRatio="xMaxYMid slice" aria-hidden="true" focusable="false">
  <defs>
    <pattern id="hero-grid" width="24" height="24" patternUnits="userSpaceOnUse"><path d="M24 0H0V24" fill="none" stroke="#53654b" stroke-opacity=".45"/></pattern>
  </defs>
  <rect x="40" width="370" height="270" fill="url(#hero-grid)"/>
  <g fill="none" stroke="#687d52"><path d="M124 135h64m0-56v112m0-112h57m-57 112h57m35-112h29m0-29v58m0-58h42m-42 58h42m-71 83h71" stroke-width="2"/><circle cx="124" cy="135" r="27" stroke-dasharray="3 7"/></g>
  <g fill="#26371f" stroke="#95b269"><rect x="244" y="66" width="37" height="26" rx="6"/><rect x="244" y="178" width="37" height="26" rx="6"/><rect x="350" y="38" width="46" height="24" rx="6"/><rect x="350" y="96" width="46" height="24" rx="6"/><rect x="350" y="179" width="46" height="24" rx="6"/></g>
  <g fill="#ddfa7c"><circle cx="124" cy="135" r="9"/><circle cx="262" cy="79" r="3"/><circle cx="262" cy="191" r="3"/><circle cx="373" cy="50" r="3"/><circle cx="373" cy="108" r="3"/><circle cx="373" cy="191" r="3"/></g>
</svg>
"""

_STATUS = {"pass": "Pass", "warn": "Warning", "fail": "Fail"}


def _text(value):
    return escape(str(value), quote=True)


def _plan(nodes):
    if not nodes:
        return '<p class="note">No query plan available.</p>'

    parts = ['<ul class="plan">']
    level = 0
    for index, node in enumerate(nodes):
        # Each deeper level attaches to the preceding step; a root starts at 0.
        depth = min(max(0, int(node["depth"])), level + 1, 12) if index else 0
        if index:
            if depth > level:
                parts.append('<ul class="plan">')
            else:
                parts.append('</li></ul>' * (level - depth) + '</li>')
        parts.append(f'<li><code>{_text(node["detail"])}</code>')
        level = depth
    parts.append('</li></ul>' * (level + 1))
    return ''.join(parts)


def _snapshot(label, snapshot):
    rows = snapshot["rows"]
    row_count = "Rows unavailable" if rows is None else f'{_text(rows)} {"row" if rows == 1 else "rows"}'
    error = snapshot["error"]
    error_markup = f'<p class="snapshot-error"><strong>Error:</strong> {_text(error)}</p>' if error is not None else ''
    return (
        f'<section class="snapshot {label.lower()}">'
        f'<header><h3>{label} migration</h3><span class="row-count">{row_count}</span></header>'
        f'{_plan(snapshot["plan"])}{error_markup}</section>'
    )


def _findings(findings):
    if not findings:
        body = '<p class="note">No findings for this query.</p>'
    else:
        items = []
        for finding in findings:
            tone, severity = ("fail", "Error") if finding["severity"] == "error" else ("warn", "Warning")
            items.append(
                f'<li><span class="badge {tone}">{severity}</span>'
                f'<code class="finding-code">{_text(finding["code"])}</code>'
                f'<span class="finding-message">{_text(finding["message"])}</span></li>'
            )
        body = '<ul>' + ''.join(items) + '</ul>'
    return f'<section class="findings"><h3>Findings</h3>{body}</section>'


def _query(query, index):
    label = _STATUS[query["status"]]
    status = _text(query["status"])
    expanded = ' open' if index == 1 else ''
    return (
        f'<details class="query {status}" data-status="{status}"{expanded}>'
        f'<summary><span class="index" aria-hidden="true">{index:02d}</span>'
        f'<span class="query-name">{_text(query["name"])}</span><span class="badge">{label}</span>'
        '<span class="chevron" aria-hidden="true"></span></summary>'
        '<div class="query-content"><div class="comparison">'
        f'{_snapshot("Before", query["before"])}{_snapshot("After", query["after"])}'
        f'</div>{_findings(query["findings"])}</div></details>'
    )


def render_html(report: dict) -> str:
    """Render a PlanCanary report as a standalone, offline HTML document."""
    counts = report["counts"]
    queries = report["queries"]
    metrics = (
        ("Queries", counts["queries"], ""),
        ("Passed", sum(query["status"] == "pass" for query in queries), "pass"),
        ("Warnings", counts["warnings"], "warn"),
        ("Failed", counts["failed"], "fail"),
    )
    cards = ''.join(
        f'<div class="metric {tone}"><dt>{label}</dt><dd>{_text(value)}</dd></div>'
        for label, value, tone in metrics
    )
    query_markup = ''.join(_query(query, index) for index, query in enumerate(queries, 1))
    if not queries:
        query_markup = '<p class="empty">No queries were included in this report.</p>'
    total = len(queries)
    noun = 'query' if total == 1 else 'queries'
    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>PlanCanary · SQLite migration report</title>
<style>{_STYLE}</style>
</head>
<body>
<header class="topbar"><div class="shell">
  <a class="brand" href="https://github.com/k1yr5/plancanary"><span class="mark" aria-hidden="true"><svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 13h4l3-7 4 12 3-5h4"/></svg></span>PlanCanary</a>
  <span class="meta">SQLite {_text(report['sqlite_version'])}</span>
</div></header>
<main class="shell">
  <section class="hero">
    {_HERO_ART}
    <div class="hero-copy">
      <p class="eyebrow">Before / after analysis</p>
      <h1>SQLite migration<br><span>report.</span></h1>
      <p>Compare query plans and result checks before and after a migration. Review warnings and failures side by side. Result rows and bound parameters are not included.</p>
    </div>
  </section>
  <dl class="metrics" aria-label="Report summary">{cards}</dl>
  <section aria-labelledby="query-heading">
    <div class="section-top">
      <div><p class="eyebrow">Query by query</p><h2 id="query-heading">Query comparisons</h2></div>
      <div class="filters" role="group" aria-label="Filter queries by status" hidden>
        <button type="button" data-filter="all" aria-pressed="true" aria-controls="query-list">All</button>
        <button type="button" data-filter="pass" aria-pressed="false" aria-controls="query-list">Passed</button>
        <button type="button" data-filter="warn" aria-pressed="false" aria-controls="query-list">Warnings</button>
        <button type="button" data-filter="fail" aria-pressed="false" aria-controls="query-list">Failed</button>
      </div>
    </div>
    <p class="filter-count" role="status">Showing {total} of {total} {noun}</p>
    <div class="query-list" id="query-list">{query_markup}</div>
    <p class="empty" id="no-matches" hidden>No queries match this filter.</p>
  </section>
</main>
<footer class="shell"><span>Generated by PlanCanary</span><span>Report schema v{_text(report['schema_version'])}</span></footer>
<script>{_SCRIPT}</script>
</body>
</html>
'''
