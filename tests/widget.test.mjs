// Перевірка інтерфейсу перед розгортанням: сторінка відкривається в імітованому браузері,
// перемикаються режими й вкладки; будь-яка помилка JavaScript або відсутній розділ зупиняє розгортання.
import { JSDOM, VirtualConsole } from 'jsdom';
import fs from 'fs';
import path from 'path';
const W = path.resolve(process.argv[2] || 'widget') + '/';
const errors = [];
const vc = new VirtualConsole();
vc.on('jsdomError', (e) => errors.push(String(e && (e.stack || e.message || e))));
vc.on('error', (e) => errors.push(String(e)));
const dom = new JSDOM('<!doctype html><div id="pm-media-budgets" data-data="data/media.json" data-geo="data/ua-regions.geo.json"></div>', { runScripts: 'outside-only', pretendToBeVisual: true, virtualConsole: vc });
const w = dom.window;
w.d3 = await import('d3'); w.topojson = await import('topojson-client');
w.ResizeObserver = class { observe() {} }; w.Element.prototype.scrollIntoView = () => {};
w.addEventListener('error', (e) => errors.push('window error: ' + e.message));
w.fetch = async (u) => {
  if (/api\.spending\.gov\.ua/.test(u)) { const id = 1; return { ok: true, json: async () => [{ id, trans_date: '2026-01-05', amount: 100, payer_name: 'Тест', payer_edrpou: '00000000', recipt_name: 'Отримувач', payment_details: 'тест' }] }; }
  const p = W + String(u).split('?')[0];
  if (!fs.existsSync(p)) return { ok: false, json: async () => null };
  return { ok: true, json: async () => JSON.parse(fs.readFileSync(p, 'utf8')) };
};
for (const f of ['media-widget.js', 'media-extra.js']) w.eval(fs.readFileSync(W + f, 'utf8'));
w.document.dispatchEvent(new w.Event('DOMContentLoaded'));
const sl = (t = 300) => new Promise((r) => setTimeout(r, t));
await sl(1500);
const root = w.document.getElementById('pm-media-budgets');
const fail = [];
const need = (sel, mode, wantVisible = true) => { const n = root.querySelector(sel); if (!n) fail.push(`${mode}: немає ${sel}`); else if (wantVisible && n.hidden) fail.push(`${mode}: прихований ${sel}`); };
const has = (f) => fs.existsSync(W + 'data/' + f);
const btn = (t) => [...root.querySelectorAll('button')].find((b) => b.textContent.trim() === t);
// місцеві бюджети
need('#pmw-recipients', 'місцеві'); need('#pmw-qa', 'місцеві');
if (has('signals.json')) need('#pmw-signals', 'місцеві');
if (has('hromady.topo.json')) { btn('Громади').click(); await sl(800); if (root.querySelectorAll('.pmw-map svg path').length < 1000) fail.push('карта громад не намалювалась'); btn('Області').click(); await sl(); }
// державний бюджет
btn('Державний бюджет').click(); await sl(600);
if (has('agencies.json')) {
  need('#pmw-agencies', 'держбюджет');
  for (const t of ['Програми', 'Економічний розріз', 'Функціональний', 'Розпорядники', 'Отримувачі', 'Усі платежі']) {
    const b = [...root.querySelectorAll('#pmw-agencies button')].find((x) => x.textContent === t);
    if (!b) { fail.push('немає вкладки ' + t); continue; }
    b.click(); await sl(t === 'Усі платежі' ? 1200 : 200);
  }
  const a = root.querySelector('#pmw-agencies a.pmw-src');
  if (!a) fail.push('у платежах відомства немає посилання «джерело»');
  else { a.dispatchEvent(new w.MouseEvent('click', { bubbles: true, cancelable: true })); await sl(800); if (!root.querySelector('#pmw-agencies .pmw-srcbox')) fail.push('картка платежу не відкрилась'); }
}
if (has('coverage-state.json')) { btn('Оплата медіа з інших статей').click(); await sl(400); need('#pmw-state-coverage', 'держбюджет'); btn('Видатки на медіа').click(); await sl(300); }
btn('Місцеві бюджети').click(); await sl(400);
// Вкладки «Видатки на медіа» / «Оплата медіа з інших статей» / «Договори в Prozorro» — кожен шар окремо
{
  const vis = (sel) => { const n = root.querySelector(sel); return n && !n.hidden; };
  if (vis('#pmw-coverage') || vis('#pmw-prozorro')) fail.push('вкладка «Видатки на медіа»: видно інші шари');
  if (!vis('#pmw-recipients')) fail.push('вкладка «Видатки на медіа»: немає отримувачів');
  btn('Оплата медіа з інших статей').click(); await sl(300);
  if (vis('#pmw-recipients') || vis('#pmw-signals') || vis('#pmw-prozorro')) fail.push('вкладка «Оплата з інших статей»: видно інші шари');
  if (has('coverage.json') && !vis('#pmw-coverage')) fail.push('вкладка «Оплата з інших статей»: порожня');
  btn('Договори в Prozorro').click(); await sl(300);
  if (vis('#pmw-coverage') || vis('#pmw-recipients')) fail.push('вкладка Prozorro: видно інші шари');
  if (has('prozorro.json') && !vis('#pmw-prozorro')) fail.push('вкладка Prozorro: порожня');
  btn('Видатки на медіа').click(); await sl(300);
}
if (errors.length) fail.push(...errors.map((e) => 'помилка JS: ' + e.slice(0, 300)));
// Порожні значення, що потрапили в текст сторінки («null», «undefined», «NaN»)
{
  const walker = w.document.createTreeWalker(w.document.getElementById('pm-media-budgets'), 4);
  let node; const junk = [];
  while ((node = walker.nextNode())) { const t = node.nodeValue.trim(); if (/^(null|undefined|NaN|\[object Object\])$/.test(t) || /\bundefined\b|\bNaN\b/.test(t)) junk.push(t.slice(0, 40)); }
  if (junk.length) fail.push('на сторінці видно службові значення: ' + junk.slice(0, 5).join(' | '));
}
if (fail.length) { console.error('НЕ ПРОЙДЕНО:\n- ' + fail.join('\n- ')); process.exit(1); }
console.log('Інтерфейс: усі розділи на місці, помилок JavaScript немає.');
process.exit(0);
