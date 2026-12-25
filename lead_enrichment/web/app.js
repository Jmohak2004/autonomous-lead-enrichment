'use strict';
const $ = id => document.getElementById(id);
const esc = value => String(value).replaceAll('&', '&amp;').replaceAll('<', '&lt;')
  .replaceAll('>', '&gt;').replaceAll('"', '&quot;').replaceAll("'", '&#39;');
const percent = n => Math.round(n * 100) + '%';
let rows = JSON.parse($('report').textContent);
let selected = rows[0];

function render() {
  $('companies').innerHTML = rows.map((row, i) => `
    <button data-index="${i}" aria-pressed="${selected === row}">
      <b>${esc(row.domain)}</b> ${percent(row.data_confidence_score)}
    </button>`).join('');
  $('detail').innerHTML = selected ? `<h2>${esc(selected.domain)}</h2>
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
