'use strict';
const $ = id => document.getElementById(id);
const esc = value => String(value).replaceAll('&', '&amp;').replaceAll('<', '&lt;')
  .replaceAll('>', '&gt;').replaceAll('"', '&quot;').replaceAll("'", '&#39;');
const percent = n => Math.round(n * 100) + '%';
let rows = JSON.parse($('report').textContent);
let selected = rows[0];

const badge = row => `<span class="pill ${esc(row.status)}">${esc(row.status)}</span>`;

function render() {
  $('companies').innerHTML = rows.map((row, i) => `
    <button data-index="${i}" aria-pressed="${selected === row}">
      <span class="line"><b>${esc(row.domain)}</b>${badge(row)}</span>
      <small>${percent(row.data_confidence_score)} coverage · ${row.source_urls.length} sources</small>
    </button>`).join('');
  $('detail').innerHTML = selected ? `<div class="line"><h2>${esc(selected.domain)}</h2>${badge(selected)}</div><hr>
    ${esc(selected.intelligence?.company_overview?.value ?? 'Overview unavailable')}` : 'No leads';
}

$('companies').onclick = event => {
  const button = event.target.closest('button');
  if (button) {
    selected = rows[button.dataset.index];
    render();
  }
};
render();
