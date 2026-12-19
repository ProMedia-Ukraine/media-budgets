/* ProMedia · Видатки бюджетів на медіа — додаткові розділи:
   «Відомства» (Мінкульт, Держкомтелерадіо, Нацрада, Апарат ВР у чотирьох розрізах класифікації),
   «Органи держвлади платять медіа» (ЦОВи, ОДА/ОВА, суди: висвітлення, реклама, замовлення контенту),
   «Сигнали» (автоматичні аномалії).
   Підключається після media-widget.js; слухає подію pmw:render, щоб знати рівень, рік і область. */
(function () {
  'use strict';
  const el = (tag, attrs, ...kids) => {
    const n = document.createElement(tag);
    if (attrs) for (const k in attrs) {
      if (k === 'class') n.className = attrs[k];
      else if (k.startsWith('on')) n.addEventListener(k.slice(2), attrs[k]);
      else if (attrs[k] != null) n.setAttribute(k, attrs[k]);
    }
    kids.flat().forEach((c) => c != null && n.append(c.nodeType ? c : document.createTextNode(String(c))));
    return n;
  };
  const fmtM = (v) => (v / 1e6).toLocaleString('uk-UA', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const fmtMoney = (v) => {
    if (Math.abs(v) >= 1e6) return fmtM(v) + ' млн грн';
    if (Math.abs(v) >= 1e3) return (v / 1e3).toLocaleString('uk-UA', { maximumFractionDigits: 0 }) + ' тис. грн';
    return Math.round(v).toLocaleString('uk-UA') + ' грн';
  };
  const sum = (a, f) => a.reduce((x, v) => x + (f ? f(v) : v), 0);
  const table = (head, rows) => el('div', { class: 'pmw-table-wrap' }, el('table', { class: 'pmw-table' },
    head ? el('thead', null, el('tr', null, head.map((h) => el('th', null, h)))) : null,
    el('tbody', null, rows.map((r) => el('tr', null, r.map((c) => el('td', null, c)))))));
  const loadOpt = (u) => fetch(u).then((r) => (r.ok ? r.json() : null)).catch(() => null);

  function payBrowser(url, cols) {
    const box = el('div', { class: 'pmw-pay' }, el('p', { class: 'pmw-muted' }, 'Завантаження платежів…'));
    fetch(url).then((r) => r.json()).then((d) => {
      let q = '', lim = 40, yr = '';
      const yrs = Array.from(new Set(d.payments.map((p) => p[0].slice(0, 4)))).sort().reverse();
      const inp = el('input', { type: 'search', class: 'pmw-payq', placeholder: 'Пошук за отримувачем, призначенням, кодом…', 'aria-label': 'Пошук платежів' });
      const ysel = el('select', { class: 'pmw-paysel', 'aria-label': 'Рік' }, el('option', { value: '' }, 'Усі роки'), yrs.map((y) => el('option', { value: y }, y)));
      const tb = el('tbody'); const info = el('p', { class: 'pmw-note' }); const more = el('button', { class: 'pmw-btn' }, 'Показати ще');
      const draw = () => {
        const qq = q.toLowerCase();
        const rows = d.payments.filter((p) => (!yr || p[0].startsWith(yr)) && (!qq || p.join(' ').toLowerCase().includes(qq)));
        tb.replaceChildren(...rows.slice(0, lim).map((p) => el('tr', null, cols(p))));
        info.textContent = 'Показано ' + Math.min(lim, rows.length) + ' з ' + rows.length + ' платежів на ' + fmtMoney(sum(rows, (p) => p[2])) +
          (d.paymentsTotal > d.payments.length ? ' (у файлі останні ' + d.payments.length + ' з ' + d.paymentsTotal + ')' : '') + '. Дані Є-Data без змін.';
        more.hidden = rows.length <= lim;
      };
      inp.addEventListener('input', () => { q = inp.value.trim(); lim = 40; draw(); });
      ysel.addEventListener('change', () => { yr = ysel.value; lim = 40; draw(); });
      more.addEventListener('click', () => { lim += 100; draw(); });
      box.replaceChildren(el('div', { class: 'pmw-controls' }, inp, ysel),
        el('div', { class: 'pmw-table-wrap pmw-paywrap' }, el('table', { class: 'pmw-table pmw-paytable' },
          el('thead', null, el('tr', null, el('th', null, 'Дата'), el('th', null, 'Кому й за що'), el('th', null, 'Сума'))), tb)), info, more);
      draw();
    }).catch(() => box.replaceChildren(el('p', { class: 'pmw-muted' }, 'Не вдалося завантажити платежі.')));
    return box;
  }

  function mount(root) {
    const base = (root.dataset.data || 'data/media.json').replace(/media\.json(\?.*)?$/, '');
    const ctx = { level: 'local', year: null, region: null };
    let ag = null, cs = null, sg = null;
    const agCard = el('section', { class: 'pmw-card', id: 'pmw-agencies', hidden: '' });
    const csCard = el('section', { class: 'pmw-card', id: 'pmw-state-coverage', hidden: '' });
    const sgCard = el('section', { class: 'pmw-card', id: 'pmw-signals', hidden: '' });
    const ui = { agency: 'mincult', tab: 'programs', cs: null, csWhy: '', csAll: false, sgType: '', sgQ: '', sgLim: 20 };

    function place() {
      if (agCard.isConnected) return;
      const anchor = root.querySelector(':scope > #pmw-coverage') || root.querySelector(':scope > #pmw-recipients');
      const det = root.querySelector(':scope > details');
      if (anchor) anchor.after(agCard, csCard, sgCard);
      else [agCard, csCard, sgCard].forEach((c) => (det ? root.insertBefore(c, det) : root.append(c)));
    }
    root.addEventListener('pmw:render', (e) => {
      Object.assign(ctx, e.detail);
      setTimeout(() => { place(); renderAll(); }, 0);
    });
    Promise.all([loadOpt(base + 'agencies.json'), loadOpt(base + 'coverage-state.json'), loadOpt(base + 'signals.json')])
      .then(([a, c, s]) => { ag = a; cs = c; sg = s; place(); renderAll(); });

    function renderAll() {
      const st = ctx.level === 'state';
      agCard.hidden = !(st && ag); csCard.hidden = !(st && cs); sgCard.hidden = !sg;
      if (st && ag) renderAgencies();
      if (st && cs) renderStateCoverage();
      if (sg) renderSignals();
    }

    // ---------------- Відомства ----------------
    function renderAgencies() {
      const y = ctx.year || String(Math.max(...ag.years));
      const A = ag.agencies.find((x) => x.id === ui.agency) || ag.agencies[0];
      const seg = el('div', { class: 'pmw-seg', role: 'group', 'aria-label': 'Відомство' },
        ag.agencies.map((x) => el('button', { 'aria-pressed': String(x.id === A.id), onclick: () => { ui.agency = x.id; renderAgencies(); } },
          x.name.replace(/ \(.*\)$/, '').replace('Державний комітет телебачення і радіомовлення', 'Держкомтелерадіо').replace('Національна рада з питань телебачення і радіомовлення', 'Нацрада').replace('Міністерство культури', 'Мінкульт'))));
      const fact = sum(A.programs, (p) => (p.years[y] || {}).fact || 0);
      const plan = sum(A.programs, (p) => (p.years[y] || {}).plan || 0);
      const lm = Number((ag.lastMonth || {})[y] || 12);
      const per = lm >= 12 ? y + ' рік' : 'січень–' + ['січня', 'лютого', 'березня', 'квітня', 'травня', 'червня', 'липня', 'серпня', 'вересня', 'жовтня', 'листопада', 'грудня'][lm - 1] + ' ' + y;
      const kpis = el('div', { class: 'pmw-kpis' },
        el('div', { class: 'pmw-kpi' }, el('span', null, 'Касові видатки, ' + per), el('b', null, fmtMoney(fact))),
        el('div', { class: 'pmw-kpi' }, el('span', null, 'План на ' + y + ' рік'), el('b', null, fmtMoney(plan))),
        el('div', { class: 'pmw-kpi' }, el('span', null, 'Платежів у Є-Data'), el('b', null, (A.paymentsTotal || 0).toLocaleString('uk-UA'))));
      const tabs = [['programs', 'Програми'], ['economic', 'Економічний розріз'], ['functional', 'Функціональний'], ['payers', 'Розпорядники'], ['recipients', 'Отримувачі'], ['payments', 'Усі платежі']];
      const tabSeg = el('div', { class: 'pmw-seg pmw-tabs', role: 'tablist' }, tabs.map(([k, t]) => el('button', { role: 'tab', 'aria-selected': String(ui.tab === k), 'aria-pressed': String(ui.tab === k), onclick: () => { ui.tab = k; renderAgencies(); } }, t)));
      const body = el('div');
      if (ui.tab === 'programs') {
        const rows = A.programs.map((p) => ({ p, v: (p.years[y] || {}).fact || 0, pl: (p.years[y] || {}).plan || 0 })).filter((r) => r.v || r.pl).sort((a, b) => b.v - a.v);
        const max = Math.max(1, ...rows.map((r) => Math.max(r.v, r.pl)));
        const box = el('div', { class: 'pmw-bars' });
        rows.forEach((r) => {
          const f = el('i', { class: 'pmw-bar-fact' }); f.style.width = (r.v / max * 100) + '%';
          const pl = el('i', { class: 'pmw-bar-plan' }); pl.style.width = (r.pl / max * 100) + '%';
          const fk = (r.p.years[y] || {}).fkv;
          box.append(el('div', { class: 'pmw-barrow' },
            el('span', { class: 'pmw-barlabel' }, r.p.name, el('small', null, 'КПКВК ' + r.p.code + (fk && fk[0] ? ' · ФКВ ' + fk[0] : ''))),
            el('span', { class: 'pmw-bartrack' }, pl, f),
            el('span', { class: 'pmw-barval' }, el('b', null, fmtM(r.v)), el('small', null, r.pl ? Math.round(r.v / r.pl * 100) + '% плану' : ''))));
        });
        body.append(box, el('p', { class: 'pmw-note' }, 'Млн грн. Помаранчеве — касові видатки (звіт Казначейства, «Відкритий бюджет»), сіре — план на рік.'));
      } else if (ui.tab === 'economic') {
        const e = (A.economic || {})[y] || [];
        const t = sum(e, (r) => r[2]) || 1;
        body.append(table(['КЕКВ', 'Стаття', 'Сума', 'Частка'], e.map((r) => [r[0], r[1] || '—', fmtMoney(r[2]), Math.round(r[2] / t * 100) + '%'])),
          el('p', { class: 'pmw-note' }, 'Економічна класифікація (на що саме витрачено) порахована з усіх казначейських платежів Є-Data за програмами відомства: «Відкритий бюджет» віддає цей розріз лише для держбюджету загалом. Є-Data містить платежі й за місяці, яких ще немає у звітах.'));
      } else if (ui.tab === 'functional') {
        const f = Object.entries((A.functional || {})[y] || {}).sort((a, b) => b[1] - a[1]);
        const t = sum(f, (r) => r[1]) || 1;
        body.append(table(['Функція (ФКВ)', 'Сума', 'Частка'], f.map(([k, v]) => [k, fmtMoney(v), Math.round(v / t * 100) + '%'])),
          el('p', { class: 'pmw-note' }, 'Функціональна класифікація кожної програми — за довідником програмної класифікації Мінфіну. Код 0830 — «Медіа».'));
      } else if (ui.tab === 'payers') {
        body.append(table(['Розпорядник (платник у Є-Data)', 'ЄДРПОУ', y], A.payers.filter((p) => p.years[y]).map((p) => [p.name, p.edrpou, fmtMoney(p.years[y])])),
          el('p', { class: 'pmw-note' }, 'Відомчий розріз: головний розпорядник і розпорядники нижчого рівня, які фактично платять з його програм.'));
      } else if (ui.tab === 'recipients') {
        const rs = A.recipients.filter((r) => r.years[y]).sort((a, b) => b.years[y] - a.years[y]);
        body.append(table(['Отримувач', 'Код', y, 'Платежів (усі роки)'], rs.slice(0, 100).map((r) => [r.name, r.key.startsWith('name:') ? 'прих.' : r.key, fmtMoney(r.years[y]), r.n])),
          el('p', { class: 'pmw-note' }, 'Перерахування на банки — це зарплатні картки працівників; податки й внески йдуть на рахунки Казначейства.'));
      } else {
        body.append(payBrowser(base + 'agencies/' + A.id + '.json', (p) => [
          el('td', null, new Date(p[0]).toLocaleDateString('uk-UA')),
          el('td', null, p[1], el('div', { class: 'pmw-muted' }, 'КЕКВ ' + p[3] + ' · КПКВК ' + p[4] + ' · ' + (p[5] || '')), el('div', { class: 'pmw-muted' }, p[6])),
          el('td', null, fmtMoney(p[2]))]));
      }
      const chk = (ag.check || []).filter((c) => c.agency === A.id && c.year === y);
      const cf = sum(chk, (c) => c.fact), ce = sum(chk, (c) => Math.min(c.edata, c.fact * 1.5));
      agCard.replaceChildren(
        el('h3', null, 'Відомства: бюджет у чотирьох розрізах'),
        el('p', { class: 'pmw-muted' }, 'Ключові державні органи у сфері медіа. ' + A.note + (cf ? ' Звірка: казначейські платежі Є-Data покривають ' + Math.round(ce / cf * 100) + '% касових видатків цих програм за ' + per + '.' : '')),
        seg, kpis, tabSeg, body);
    }

    // ---------------- Органи держвлади платять медіа ----------------
    const WHY = { content: 'замовлення контенту', purpose: 'висвітлення, реклама, публікації', atlas: 'медіа з Атласу', recipient: 'інформаційні послуги медіа' };
    function renderStateCoverage() {
      const y = ctx.year || String(Math.max(...cs.years));
      const tot = (r) => (r.years[y] || {}).total || 0;
      const whyOf = (r) => { const c = {}; r.examples.forEach((e) => { c[e[4]] = (c[e[4]] || 0) + e[2]; }); return Object.entries(c).sort((a, b) => b[1] - a[1]).map((x) => x[0])[0]; };
      const all = cs.recipients.filter((r) => tot(r) > 0);
      const list = all.filter((r) => !ui.csWhy || (ui.csWhy === 'content' ? whyOf(r) === 'content' : whyOf(r) !== 'content')).sort((a, b) => tot(b) - tot(a));
      const s = sum(list, tot), n = sum(list, (r) => (r.years[y] || {}).n || 0);
      const payerTop = cs.payers.filter((p) => p.years[y]).sort((a, b) => b.years[y].total - a.years[y].total).slice(0, 10);
      const seg = el('div', { class: 'pmw-seg' }, [['', 'Усе'], ['coverage', 'Висвітлення й реклама'], ['content', 'Замовлення контенту']].map(([k, t]) =>
        el('button', { 'aria-pressed': String(ui.csWhy === k), onclick: () => { ui.csWhy = k; ui.cs = null; renderStateCoverage(); } }, t)));
      const max = list.length ? tot(list[0]) : 1;
      const ul = el('div', { class: 'pmw-reclist' });
      list.slice(0, ui.csAll ? 1000 : 15).forEach((r) => {
        const bar = el('i', { class: 'pmw-recbar' }); bar.style.width = Math.max(1, tot(r) / max * 100) + '%';
        ul.append(el('button', { class: 'pmw-recrow' + (ui.cs === r.key ? ' on' : ''), onclick: () => { ui.cs = ui.cs === r.key ? null : r.key; renderStateCoverage(); } },
          el('span', { class: 'pmw-recname' }, r.name, el('small', null, (WHY[whyOf(r)] || '') + ' · платежів: ' + ((r.years[y] || {}).n || 0) + (r.atlas ? ' · в Атласі медіа' : '') + (r.masked ? '' : ' · ЄДРПОУ ' + r.key))),
          el('span', { class: 'pmw-recval' }, fmtMoney(tot(r))), bar));
      });
      const detail = el('div', { class: 'pmw-org' });
      const r = ui.cs && cs.recipients.find((x) => x.key === ui.cs);
      if (r) {
        const pn = new Map(cs.payers.map((p) => [p.edrpou, p]));
        detail.append(el('h3', null, r.name),
          r.atlas ? el('p', null, 'В Атласі медіа: ', el('a', { href: 'https://atlas.promedia.report/media/' + r.atlas.id, target: '_blank', rel: 'noopener' }, r.atlas.name || r.atlas.id)) : null,
          el('h3', null, 'Хто платив (усі роки)'),
          table(null, r.payers.map(([e, v]) => [(pn.get(e) || {}).name || e, ((pn.get(e) || {}).head || ''), fmtMoney(v)])),
          el('h3', null, 'Найбільші платежі'),
          el('ul', { class: 'pmw-examples' }, r.examples.map((e) => el('li', null, el('b', null, new Date(e[0]).toLocaleDateString('uk-UA') + ' · ' + fmtMoney(e[2])), ' · ' + e[1], el('div', null, '«' + e[3] + '»')))),
          el('button', { class: 'pmw-btn', onclick: () => { ui.cs = null; renderStateCoverage(); } }, 'Закрити'));
      }
      const gd = new Date(cs.generatedAt);
      csCard.replaceChildren(
        el('h3', null, 'Органи державної влади платять медіа'),
        el('p', { class: 'pmw-muted' }, (Number(y) === gd.getUTCFullYear() ? y + ' рік, по ' + gd.toLocaleDateString('uk-UA') : y + ' рік') +
          '. Міністерства та інші центральні органи, обласні й районні державні (військові) адміністрації, суди, прокуратура, податкова платять медіа за висвітлення діяльності, оголошення, публікації, ефіри, рекламу, а також замовляють виробництво фільмів, серіалів і відеороликів. Ці гроші йдуть не з програм на медіа, а з програм «керівництва та управління» й інформаційних програм. Знайдено ' + n.toLocaleString('uk-UA') + ' платежів на ' + fmtM(s) + ' млн грн у ' + list.length + ' отримувачів.'),
        seg,
        payerTop.length ? el('details', { class: 'pmw-sub' }, el('summary', null, 'Хто з органів влади платить найбільше'),
          table(['Платник', 'Головний розпорядник', y], payerTop.map((p) => [p.name, p.head || '', fmtMoney(p.years[y].total)]))) : null,
        ul,
        list.length > 15 ? el('button', { class: 'pmw-btn', onclick: () => { ui.csAll = !ui.csAll; renderStateCoverage(); } }, ui.csAll ? 'Згорнути' : 'Показати всіх (' + list.length + ')') : null,
        detail,
        el('p', { class: 'pmw-note' }, 'Як відібрано: усі платежі програм «керівництва та управління» кожного головного розпорядника держбюджету й інформаційних програм (Є-Data, кожен робочий день). Медійним платіж вважається, якщо отримувач є в Атласі медіа ПроМедіа, або в призначенні прямо сказано про висвітлення, рекламу, ефір, публікацію, розміщення в ЗМІ чи виробництво фільму, серіалу, відеоролика. Правові бази, програмне забезпечення, моніторинг ЗМІ, передплату, банери, навчання відсіяно. Можливі поодинокі помилки класифікації: перевіряйте за призначеннями платежів.'));
    }

    // ---------------- Сигнали ----------------
    const TYPES = { yoy: 'Різка зміна рік до року', plan: 'Розрив між планом і фактом', december: 'Грудневий сплеск', concentration: 'Один отримувач забирає більшість', new: 'Новий великий отримувач', split: 'Платежі трохи нижче тендерного порогу', person: 'Великі виплати фізособам' };
    function renderSignals() {
      const regionOk = (s) => !ctx.region || ctx.level === 'state' || !s.region || s.region === ctx.region;
      const levelOk = (s) => (ctx.level === 'state' ? s.level === 'state' || !s.level : s.level !== 'state');
      const base0 = sg.signals.filter((s) => levelOk(s) && regionOk(s));
      const q = ui.sgQ.toLowerCase();
      const list = base0.filter((s) => (!ui.sgType || s.type === ui.sgType) && (!q || (s.title + ' ' + s.text).toLowerCase().includes(q)));
      const cnt = {}; base0.forEach((s) => { cnt[s.type] = (cnt[s.type] || 0) + 1; });
      const chips = el('div', { class: 'pmw-chips' },
        el('button', { class: 'pmw-chipbtn', 'aria-pressed': String(!ui.sgType), onclick: () => { ui.sgType = ''; ui.sgLim = 20; renderSignals(); } }, 'Усі (' + base0.length + ')'),
        Object.keys(TYPES).filter((k) => cnt[k]).map((k) => el('button', { class: 'pmw-chipbtn', 'aria-pressed': String(ui.sgType === k), onclick: () => { ui.sgType = k; ui.sgLim = 20; renderSignals(); } }, TYPES[k] + ' (' + cnt[k] + ')')));
      const inp = el('input', { type: 'search', class: 'pmw-payq', placeholder: 'Пошук за назвою громади, медіа, отримувача…', value: ui.sgQ, 'aria-label': 'Пошук сигналів' });
      inp.addEventListener('input', () => { ui.sgQ = inp.value; ui.sgLim = 20; const pos = inp.selectionStart; renderSignals(); const ni = sgCard.querySelector('.pmw-payq'); ni.focus(); ni.setSelectionRange(pos, pos); });
      const ul = el('ul', { class: 'pmw-signals' }, list.slice(0, ui.sgLim).map((s) => el('li', { class: 'pmw-signal pmw-sig-' + s.type },
        el('span', { class: 'pmw-sigtype' }, TYPES[s.type] || s.type),
        el('b', null, s.title),
        el('p', null, s.text),
        el('small', { class: 'pmw-muted' }, [s.region, s.year, s.amount ? 'сума сигналу: ' + fmtMoney(s.amount) : null].filter(Boolean).join(' · ')))));
      sgCard.replaceChildren(
        el('h3', null, 'Сигнали для перевірки'),
        el('p', { class: 'pmw-muted' }, 'Автоматично знайдені відхилення від звичного: різкі зміни видатків, грудневі сплески, концентрація коштів на одному отримувачі, нові великі отримувачі, серії платежів трохи нижче порогу відкритих торгів, великі виплати фізособам. Перераховуються щомісяця разом з даними. ' + (sg.note || '') + (ctx.region && ctx.level !== 'state' ? ' Показано сигнали для: ' + ctx.region + '.' : '')),
        el('div', { class: 'pmw-controls' }, inp), chips, ul,
        list.length > ui.sgLim ? el('button', { class: 'pmw-btn', onclick: () => { ui.sgLim += 40; renderSignals(); } }, 'Показати ще (' + (list.length - ui.sgLim) + ')') : null,
        !list.length ? el('p', { class: 'pmw-muted' }, 'Сигналів не знайдено.') : null);
    }
  }

  function init() { document.querySelectorAll('#pm-media-budgets, [data-pm-media-budgets]').forEach(mount); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
