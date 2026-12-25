'use strict';
const $ = id => document.getElementById(id);
const esc = value => String(value).replaceAll('&', '&amp;').replaceAll('<', '&lt;')
  .replaceAll('>', '&gt;').replaceAll('"', '&quot;').replaceAll("'", '&#39;');
const percent = n => Math.round(n * 100) + '%';
let rows = [];
const saved = new Set();
let selected = visibleRows()[0];

const badge = row => `<span class="pill ${esc(row.status)}">${esc(row.status)}</span>`;

const index = new WeakMap();

function searchable(row) {
  if (!index.has(row)) {
    const data = row.intelligence;
    const fields = [row.domain, ...row.source_urls];
    if (data) {
      const claims = [data.company_overview, data.target_audience,
        ...data.contact_points, ...data.leadership];
      for (const item of claims.filter(Boolean)) {
        fields.push(item.value, item.name, item.title, item.evidence.quote);
      }
    }
    index.set(row, fields.join(' ').toLowerCase());
  }
  return index.get(row);
}

function visibleRows() {
  const term = $('query').value.trim().toLowerCase();
  const filter = $('filter').value;
  const matches = row => !filter || (filter === 'saved' && saved.has(row)) || filter === row.status ||
    (filter === 'email' && row.intelligence?.contact_points.length) ||
    (filter === 'gap' && !row.intelligence?.target_audience);
  const result = rows.filter(row => matches(row) && (!term || searchable(row).includes(term)));
  if ($('sort').value === 'name') result.sort((a, b) => a.domain.localeCompare(b.domain));
  if ($('sort').value === 'coverage') {
    result.sort((a, b) => b.data_confidence_score - a.data_confidence_score);
  }
  return result;
}

$('sort').onchange = render;
$('filter').onchange = render;
$('query').oninput = render;

function render() {
  const visible = visibleRows();
  $("print").disabled = $("csv").disabled = $("json").disabled = !visible.length;
  if (!visible.includes(selected)) selected = visible[0];
  $('count').textContent = visible.length + ' shown · ' + saved.size + ' shortlisted';
  $('companies').innerHTML = visible.map((row, i) => `
    <button data-index="${i}" aria-pressed="${selected === row}">
      <span class="line"><b>${saved.has(row) ? '★ ' : ''}${esc(row.domain)}</b>${badge(row)}</span>
      <small>${percent(row.data_confidence_score)} coverage · ${row.source_urls.length} sources</small>
    </button>`).join('');
  $('detail').innerHTML = selected ? profile(selected) : 'No matching leads. Clear search or choose All leads.';

}

$('companies').onclick = event => {
  const button = event.target.closest('button');
  if (button) {
    selectRow(Number(button.dataset.index));
  }
};

function metrics() {
  const sum = fn => rows.reduce((total, row) => total + fn(row), 0);
  const stats = [
    ['Companies', rows.length],
    ['Mean coverage', percent(sum(r => r.data_confidence_score) / (rows.length || 1))],
    ['With email', rows.filter(r => r.intelligence?.contact_points.length).length],
    ['Pages collected', sum(r => r.source_urls.length)]
  ];
  $('metrics').innerHTML = stats.map(([label, value]) =>
    `<div><small>${label}</small><strong>${value}</strong></div>`).join('');
}

function link(url, label = url) {
  try {
    const target = new URL(url);
    if (target.protocol === 'https:' && !target.username && !target.password) {
      return `<a href="${esc(target.href)}" target="_blank" rel="noreferrer">${esc(label)} ↗</a>`;
    }
  } catch {}
  return esc(label);
}

function evidence(claim) {
  const {quote, url} = claim.evidence;
  return `<details><summary>View evidence</summary>
    <blockquote>${esc(quote)}</blockquote>${link(url)}</details>`;
}

function profile(row) {
  const data = row.intelligence;
  const claim = (title, item) => `<h3>${title}</h3>${item
    ? esc(item.value) + evidence(item) : '<small>No supported finding</small>'}`;
  return `<div class="line"><h2>${esc(row.domain)}</h2>${badge(row)}
    <button id="save" aria-pressed="${saved.has(row)}">${saved.has(row) ? '★ Shortlisted' : '☆ Shortlist'}</button></div>
    ${coverage(row)}
    ${audit(row)}
    ${usage(row.usage)}
    ${claim('Company overview', data?.company_overview)}
    ${claim('Target audience', data?.target_audience)}${contacts(data?.contact_points)}${people(data?.leadership)}`;
}

function contacts(items = []) {
  return '<h3>Public email</h3>' + (items.map(item =>
    `<div class="entry"><b>${esc(item.value)}</b>${evidence(item)}</div>`
  ).join('') || '<small>No published address found</small>');
}

function people(items = []) {
  return '<h3>Leadership</h3>' + (items.map(item => `
    <div class="entry"><div class="line"><b>${esc(item.name)}</b>
      ${esc(item.title)} ${item.linkedin_url ? link(item.linkedin_url, 'LinkedIn') : ''}
    </div>${evidence(item)}</div>`).join('') || '<small>No supported leader found</small>');
}

function coverage(row) {
  const d = row.intelligence;
  const fields = [
    ['Overview', 35, d?.company_overview], ['Audience', 25, d?.target_audience],
    ['Email', 15, d?.contact_points.length], ['Leadership', 20, d?.leadership.length],
    ['LinkedIn', 5, d?.leadership.some(p => p.linkedin_url)]
  ];
  return `<details class="coverage"><summary>${percent(row.data_confidence_score)} evidence coverage</summary>
    <small>Points for available fields. Coverage does not predict accuracy or buying intent.</small>
    ${fields.map(([label, points, found]) =>
      `<div>${found ? '✓' : '–'} ${label} · ${found ? points : 0}/${points}</div>`).join('')}
    </details>`;
}

function audit(row) {
  return `<details ${row.status === 'failed' ? 'open' : ''}>
    <summary>${row.source_urls.length} sources · ${row.issues.length} issues</summary>
    ${row.issues.map(issue => `<p><b>${esc(issue.code)}</b> · ${esc(issue.detail)}
      ${issue.url ? link(issue.url) : ''}</p>`).join('')}
    ${row.source_urls.map(url => `<div>${link(url)}</div>`).join('')}</details>`;
}

function usage(stats) {
  if (!stats) return '';
  const cost = stats.estimated_cost_usd;
  return `<details><summary>Model usage · ${esc(stats.model)}</summary>
    ${Number(stats.input_tokens)} input (${Number(stats.cached_input_tokens)} cached) ·
    ${Number(stats.output_tokens)} output ·
    ${cost == null ? 'Cost unavailable' : 'Estimated $' + Number(cost).toFixed(6)}</details>`;
}

$('detail').onclick = event => {
  if (event.target.id !== 'save') return;
  if (saved.has(selected)) saved.delete(selected);
  else saved.add(selected);
  render();
  $('save')?.focus({preventScroll:true});
};

function download(extension, mime, text) {
  const anchor = document.createElement('a');
  anchor.href = URL.createObjectURL(new Blob([text], {type:mime}));
  anchor.download = 'trace-leads.' + extension;
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(anchor.href), 30000);
}
$('json').onclick = () => download('json', 'application/json', JSON.stringify(visibleRows(), null, 2));

function csvCell(value) {
  let text = String(value ?? '');
  if (/^\s*[=+@-]|^[\t\r\n]/.test(text)) text = "'" + text;
  return '"' + text.replaceAll('"', '""') + '"';
}

$('csv').onclick = () => {
  const table = [['domain', 'status', 'coverage', 'overview', 'audience', 'emails', 'leaders', 'sources']];
  for (const row of visibleRows()) {
    const d = row.intelligence;
    table.push([row.domain, row.status, percent(row.data_confidence_score),
      d?.company_overview?.value, d?.target_audience?.value,
      d?.contact_points.map(c => c.value).join(' | '),
      d?.leadership.map(p => p.name + ' · ' + p.title).join(' | '), row.source_urls.join(' | ')]);
  }
  download('csv', 'text/csv;charset=utf-8', '\uFEFF' +
    table.map(line => line.map(csvCell).join(',')).join('\r\n'));
};

function validRow(row) {
  const string = value => typeof value === 'string';
  const list = (values, check) => Array.isArray(values) && values.every(check);
  const evidence = item => string(item?.evidence?.quote) && string(item.evidence.url);
  const claim = item => evidence(item) && string(item.value);
  const d = row?.intelligence;
  const score = row?.data_confidence_score;
  return string(row?.domain) && ['ok', 'partial', 'failed'].includes(row.status) &&
    Number.isFinite(score) && score >= 0 && score <= 1 &&
    list(row.source_urls, string) &&
    list(row.issues, i => string(i?.code) && string(i.detail) && (i.url === null || string(i.url))) &&
    (row.usage == null || (string(row.usage.model) &&
      ['input_tokens', 'cached_input_tokens', 'output_tokens'].every(k => Number.isFinite(row.usage[k])) &&
      (row.usage.estimated_cost_usd == null || Number.isFinite(row.usage.estimated_cost_usd)))) &&
    (d === null ? row.status === 'failed' : d &&
      [d.company_overview, d.target_audience].every(c => c === null || claim(c)) &&
      list(d.contact_points, claim) && list(d.leadership, p =>
        evidence(p) && string(p.name) && string(p.title) &&
        (p.linkedin_url === null || string(p.linkedin_url))));
}

function loadReport(text, label) {
  try {
    const data = JSON.parse(text);
    if (!Array.isArray(data) || !data.length || !data.every(validRow)) throw Error();
    rows = data;
    selected = rows[0];
    saved.clear();
    metrics();
    $('query').value = $('sort').value = $('filter').value = '';
    $('error').textContent = '';
    $('label').textContent = label;
    render();
  } catch {
    $('error').textContent = 'Choose a nonempty JSON report from the enrichment CLI.';
  }
}

$('load').onclick = () => $('file').click();
$('file').onchange = async event => {
  const file = event.target.files[0];
  if (!file) return;
  event.target.value = '';
  try {
    loadReport(await file.text(), file.name);
  } catch {
    $('error').textContent = 'Could not read the selected file.';
  }
};
loadReport($('report').textContent, $('label').textContent);

function selectRow(index) {
  const row = visibleRows()[index];
  if (!row) return;
  selected = row;
  render();
  $('companies').children[index].focus({preventScroll:true});
  $('companies').children[index].scrollIntoView({block:'nearest'});
}

$('companies').onkeydown = event => {
  const index = Number(event.target.dataset.index);
  const target = {ArrowDown:index + 1, ArrowUp:index - 1, Home:0, End:visibleRows().length - 1};
  if (Object.hasOwn(target, event.key)) {
    event.preventDefault();
    selectRow(target[event.key]);
  }
};

let collapsed = [];
window.onbeforeprint = () => {
  collapsed = [...document.querySelectorAll('details:not([open])')];
  for (const item of collapsed) item.open = true;
};
window.onafterprint = () => {
  for (const item of collapsed) item.open = false;
};
$('print').onclick = () => window.print();
