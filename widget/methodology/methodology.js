/* Підставляє в методологію числа й переліки з data/methodology.json, data/qa.json і data/corrections.json.
   Нічого не вписано вручну: змінився поріг у коді — змінився текст. */
(function () {
  'use strict';
  const nf = (v, d = 1) => Number(v).toLocaleString('uk-UA', { maximumFractionDigits: d });
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const MONTH = ['січня', 'лютого', 'березня', 'квітня', 'травня', 'червня', 'липня', 'серпня', 'вересня', 'жовтня', 'листопада', 'грудня'];
  const AGN = { mincult: 'Мінкульт', derzhkom: 'Держкомтелерадіо', natsrada: 'Нацрада', rada: 'Апарат ВР' };
  const get = (o, path) => path.split('.').reduce((x, k) => (x == null ? x : x[k]), o);
  const F = {
    int: (v) => nf(v, 0),
    pct: (v) => nf(v * 100, 2) + '%',
    pct0: (v) => nf(v * 100, 0) + '%',
    pctint: (v) => nf(v, 0) + '%',
    money: (v) => (v >= 1e6 ? nf(v / 1e6, 1) + ' млн грн' : nf(v, 0) + ' грн'),
    list: (v) => esc(v.join(', ')),
    datetime: (v) => new Date(v).toLocaleString('uk-UA', { dateStyle: 'long', timeStyle: 'short' }),
    lastmonths: (v) => Object.keys(v).sort().map((y) => (v[y] >= 12 ? y + ' — повний рік' : y + ' — по ' + MONTH[v[y] - 1])).join('; '),
    peryear: (v) => Object.keys(v).length ? Object.keys(v).sort().map((y) => y + ' — ' + v[y]).join(', ') : 'дані ще збираються',
    coverage: (v) => Object.keys(v).length ? 'Зараз: ' + Object.keys(v).sort().map((y) => y + ' — ' + nf(v[y] * 100, 1) + '%').join(', ') + '.' : '',
    agcov: (v) => v && Object.keys(v).length ? 'Останній результат: ' + Object.entries(v).map(([a, ys]) => AGN[a] + ' ' + Object.keys(ys).sort().map((y) => y + ' — ' + nf(ys[y] * 100, 1) + '%').join(', ')).join('; ') + '.' : '',
    recheck: (v) => v && v.checked ? 'Останній результат: ' + v.ok + ' з ' + v.checked + ' збігаються' + (v.retried ? ', повторний запит знадобився ' + v.retried + ' раз(и)' : '') + '.' : '',
    fcstatus: (v) => v ? 'Останній фактчек (вибірка ' + v.seed + (v.model ? ', ' + v.model : '') + '): підтверджено ' + Math.round(v.confirmedShare * 1000) / 10 + '% перевірених тверджень, критичних розбіжностей — ' + v.critical + ', неперевірених — ' + Math.round(v.unverifiableShare * 100) + '%.' : '<b>Перший запуск готується:</b> результати опублікуємо після першої перевірки.',
    goldstatus: (v) => v ? '' : '<b>Цей рівень зараз готується:</b> вибірку розмічає людина; точність опублікуємо, щойно розмітку буде завершено.',
    patterns: (v) => Object.entries(v).map(([k, p]) => '<p><b>' + esc(k) + '</b></p><pre>' + esc(p) + '</pre>').join(''),
    agencies: (v) => '<table><thead><tr><th>Відомство</th><th>Коди програм (КПКВК)</th></tr></thead><tbody>' + v.map((a) => {
      const pf = Object.entries(a.prefixFrom || {});
      return '<tr><td>' + esc(a.name) + '</td><td>' + (pf.length ? esc(a.prefix) + '… — до ' + (Number(pf[0][0]) - 1) + ' року; ' + pf.map(([y, p]) => esc(p) + '… — з ' + y + ' року').join('; ') : esc(a.prefix) + '…') + '</td></tr>';
    }).join('') + '</tbody></table>',
    cpv: (v) => '<table><thead><tr><th>Група</th><th>Коди ДК 021</th></tr></thead><tbody>' + Object.values(v).map((g) => '<tr><td>' + esc(g.name) + '</td><td>' + g.cpv.map(([c, n]) => '<code>' + esc(c) + '</code> ' + esc(n)).join('<br>') + '</td></tr>').join('') + '</tbody></table>',
    corrections: (v) => v && v.length ? '<ul>' + v.map((c) => '<li><b>' + new Date(c.date).toLocaleDateString('uk-UA') + '.</b> ' + esc(c.text) + '</li>').join('') + '</ul>' : '<p class="note">Виправлень поки немає.</p>',
  };
  const j = (u) => fetch(u).then((r) => (r.ok ? r.json() : null)).catch(() => null);
  Promise.all([j('../data/methodology.json'), j('../data/corrections.json')]).then(([m, c]) => {
    if (!m) return;
    m.corrections = c ? c.corrections : [];
    document.querySelectorAll('[data-m]').forEach((n) => {
      const v = get(m, n.dataset.m);
      if (v == null && /^(fcstatus|goldstatus)$/.test(n.dataset.f)) { n.innerHTML = F[n.dataset.f](null); return; }
      if (v == null) { if (n.classList.contains('result')) n.remove(); else n.textContent = '—'; return; }
      const f = F[n.dataset.f];
      const out = f ? f(v) : esc(v);
      if (/^(patterns|agencies|cpv|corrections|goldstatus|fcstatus)$/.test(n.dataset.f)) n.innerHTML = out; else n.innerHTML = out;
      if (n.classList.contains('result') && !out) n.remove();
    });
  });
})();

// ---------- Віконце «Спитати, як це працює» (/api/ask) ----------
(function () {
  const f = document.getElementById('ask-form'); if (!f) return;
  const q = document.getElementById('ask-q'), b = document.getElementById('ask-btn'), a = document.getElementById('ask-a');
  const esc = (t) => t.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const okUrl = (u) => /^(https:\/\/(budgets\.promedia\.report|prozorro\.gov\.ua|atlas\.promedia\.report|spending\.gov\.ua|openbudget\.gov\.ua)\/|#|\/)/.test(u);
  const md = (t) => {
    let h = esc(t)
      .replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (m, x, u) => okUrl(u) ? '<a href="' + u.replace('https://budgets.promedia.report/methodology/', '') + '">' + x + '</a>' : x)
      .replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>');
    const lines = h.split(/\n/); let out = '', inList = false;
    lines.forEach((l) => { const m = l.match(/^\s*[-•]\s+(.*)/);
      if (m) { if (!inList) { out += '<ul>'; inList = true; } out += '<li>' + m[1] + '</li>'; }
      else { if (inList) { out += '</ul>'; inList = false; } if (l.trim()) out += '<p>' + l + '</p>'; } });
    return out + (inList ? '</ul>' : '');
  };
  f.addEventListener('submit', async (e) => {
    e.preventDefault();
    const question = q.value.trim(); if (question.length < 3) return;
    b.disabled = true; a.innerHTML = '<p class="note">Шукаю в методології й даних…</p>';
    try {
      const r = await fetch('/api/ask', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ question }) });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) a.innerHTML = '<p class="err">' + esc(d.message || 'Не вдалося отримати відповідь.') + '</p>';
      else a.innerHTML = '<div class="ans">' + md(d.answer || '') + '</div><p class="note">Відповідь ШІ за методологією й даними сайту. Перевіряйте цифри за посиланнями «джерело».</p>';
    } catch (err) { a.innerHTML = '<p class="err">Немає з’єднання. Спробуйте ще раз.</p>'; }
    b.disabled = false;
  });
  q.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); f.requestSubmit(); } });
})();
