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
  // replaceChildren/append перетворюють null на текст «null» — відкидаємо порожні елементи
  const rc = (node, ...kids) => node.replaceChildren(...kids.flat().filter((k) => k != null && k !== false));

  const fmtM = (v) => (v / 1e6).toLocaleString('uk-UA', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const fmtMoney = (v) => {
    if (Math.abs(v) >= 1e6) return fmtM(v) + ' млн грн';
    if (Math.abs(v) >= 1e3) return (v / 1e3).toLocaleString('uk-UA', { maximumFractionDigits: 0 }) + ' тис. грн';
    return Math.round(v).toLocaleString('uk-UA') + ' грн';
  };
  const edataUrl = (date, payer, recip) => {
    const code = /^\d{8,10}$/.test(payer || '') ? 'payers_edrpous=' + payer : /^\d{8,10}$/.test(recip || '') ? 'recipt_edrpous=' + recip : null;
    return code ? 'https://api.spending.gov.ua/api/v2/api/transactions/?' + code + '&startdate=' + date + '&enddate=' + date : null;
  };
  const srcA = (u, id) => (u ? el('a', { href: u, class: 'pmw-src', 'data-id': id || '', target: '_blank', rel: 'noopener', title: 'Показати запис Казначейства (живий запит до Є-Data)' }, 'джерело') : null);

  // Картка платежу: по кліку «джерело» робимо живий запит до API Казначейства (Є-Data) і показуємо офіційний запис.
  // Портал spending.gov.ua не має окремої адреси для платежу, тому показуємо запис тут і пояснюємо, як знайти його там.
  function showSource(a) {
    const host = a.closest('tr') || a.closest('li');
    if (!host) return false;
    const next = host.nextElementSibling;
    if (next && next.classList.contains('pmw-srcrow')) { next.remove(); return true; }
    const url = a.href, id = a.dataset.id;
    const box = el('div', { class: 'pmw-srcbox' }, el('p', { class: 'pmw-muted' }, 'Запит до Казначейства (Є-Data)…'));
    const row = host.tagName === 'TR' ? el('tr', { class: 'pmw-srcrow' }, el('td', { colspan: String(host.children.length) }, box)) : el('li', { class: 'pmw-srcrow' }, box);
    host.after(row);
    const q = new URL(url).searchParams;
    const code = q.get('payers_edrpous') || q.get('recipt_edrpous'), who = q.get('payers_edrpous') ? 'платника' : 'отримувача', day = q.get('startdate');
    fetch(url).then((r) => r.json()).then((rows) => {
      const t = Array.isArray(rows) ? (rows.find((x) => String(x.id) === String(id)) || (id ? null : rows[0])) : null;
      const how = el('p', { class: 'pmw-note' }, 'Як знайти цей платіж на порталі: ', el('a', { href: 'https://spending.gov.ua/new/transactions', target: '_blank', rel: 'noopener' }, 'spending.gov.ua → Пошук за трансакціями'), ' → «Фільтри» → дата оплати ' + new Date(day).toLocaleDateString('uk-UA') + ', код ЄДРПОУ ' + who + ' ' + code + '. ', el('a', { href: url, target: '_blank', rel: 'noopener' }, 'Відповідь API'), ' (JSON).');
      if (!t) { rc(box, el('p', { class: 'pmw-warn' }, 'Казначейство зараз не повернуло цього запису (номер ' + (id || '—') + '). Можливо, портал тимчасово недоступний; спробуйте пізніше або знайдіть платіж вручну.'), how); return; }
      const f = (k, v) => (v || v === 0 ? el('tr', null, el('th', null, k), el('td', null, String(v))) : null);
      rc(box, 
        el('p', null, el('b', null, 'Запис Казначейства № ' + t.id), el('span', { class: 'pmw-muted' }, ' · отримано щойно з Є-Data (api.spending.gov.ua)')),
        el('table', { class: 'pmw-table pmw-srctable' }, el('tbody', null,
          f('Дата оплати', t.trans_date && new Date(t.trans_date).toLocaleDateString('uk-UA')),
          f('Сума', fmtMoney(Number(t.amount)) + ' ' + (t.currency || '')),
          f('Платник', (t.payer_name || '') + ' (ЄДРПОУ ' + t.payer_edrpou + ')'),
          f('Отримувач', (t.recipt_name || '') + (t.recipt_edrpou ? ' (ЄДРПОУ ' + t.recipt_edrpou + ')' : '')),
          f('Призначення', t.payment_details),
          f('КПКВК / КЕКВ', [t.kpk, t.kekv].filter(Boolean).join(' / ')),
          f('Документ', [t.doc_number && '№ ' + t.doc_number, t.doc_date && 'від ' + new Date(t.doc_date).toLocaleDateString('uk-UA')].filter(Boolean).join(' ')),
          f('Код бюджету', t.budgetCode))),
        how);
    }).catch(() => rc(box, el('p', { class: 'pmw-warn' }, 'Не вдалося зв’язатися з Є-Data. Спробуйте пізніше або відкрийте '), el('a', { href: url, target: '_blank', rel: 'noopener' }, 'відповідь API')));
    return true;
  }
  const sum = (a, f) => a.reduce((x, v) => x + (f ? f(v) : v), 0);
  // Таблиця; довгі (понад TOP рядків) спершу згорнуті до TOP рядків
  const TOP = 10;
  const table = (head, rows) => {
    const trs = rows.map((r) => el('tr', null, r.map((c) => el('td', null, c))));
    const wrap = el('div', { class: 'pmw-table-wrap' }, el('table', { class: 'pmw-table' },
      head ? el('thead', null, el('tr', null, head.map((h) => el('th', null, h)))) : null, el('tbody', null, trs)));
    if (trs.length <= TOP + 2) return wrap;
    let open = false;
    const btn = el('button', { class: 'pmw-btn pmw-more' });
    const apply = () => { trs.forEach((tr, i) => { tr.hidden = !open && i >= TOP; }); btn.textContent = open ? 'Згорнути ▴' : 'Показати всі (' + trs.length + ') ▾'; btn.setAttribute('aria-expanded', String(open)); };
    btn.addEventListener('click', () => { open = !open; apply(); if (!open) wrap.scrollIntoView({ behavior: 'smooth', block: 'start' }); });
    apply();
    return el('div', null, wrap, btn);
  };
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
        rc(tb, ...rows.slice(0, lim).map((p) => el('tr', null, cols(p))));
        info.textContent = 'Показано ' + Math.min(lim, rows.length) + ' з ' + rows.length + ' платежів на ' + fmtMoney(sum(rows, (p) => p[2])) +
          (d.paymentsTotal > d.payments.length ? ' (у файлі останні ' + d.payments.length + ' з ' + d.paymentsTotal + ')' : '') + '. Дані Є-Data без змін.';
        more.hidden = rows.length <= lim;
      };
      inp.addEventListener('input', () => { q = inp.value.trim(); lim = 40; draw(); });
      ysel.addEventListener('change', () => { yr = ysel.value; lim = 40; draw(); });
      more.addEventListener('click', () => { lim += 100; draw(); });
      rc(box, el('div', { class: 'pmw-controls' }, inp, ysel),
        el('div', { class: 'pmw-table-wrap pmw-paywrap' }, el('table', { class: 'pmw-table pmw-paytable' },
          el('thead', null, el('tr', null, el('th', null, 'Дата'), el('th', null, 'Кому й за що'), el('th', null, 'Сума'))), tb)), info, more);
      draw();
    }).catch(() => rc(box, el('p', { class: 'pmw-muted' }, 'Не вдалося завантажити платежі.')));
    return box;
  }

  function mount(root) {
    const base = (root.dataset.data || 'data/media.json').replace(/media\.json(\?.*)?$/, '');
    const ctx = { level: 'local', year: null, region: null, src: '0830' };
    let ag = null, cs = null, sg = null;
    const agCard = el('section', { class: 'pmw-card', id: 'pmw-agencies', hidden: '' });
    const csCard = el('section', { class: 'pmw-card', id: 'pmw-state-coverage', hidden: '' });
    const sgCard = el('section', { class: 'pmw-card', id: 'pmw-signals', hidden: '' });
    const qaCard = el('section', { class: 'pmw-card', id: 'pmw-qa' });
    const pzCard = el('section', { class: 'pmw-card', id: 'pmw-prozorro', hidden: '' });
    let qa = null, pz = null;
    root.addEventListener('click', (ev) => {
      const a = ev.target.closest && ev.target.closest('a.pmw-src');
      if (a && !ev.ctrlKey && !ev.metaKey && showSource(a)) ev.preventDefault();
    });
    const ui = { agency: 'mincult', tab: 'programs', cs: null, csWhy: 'coverage', csAll: false, sgType: '', sgQ: '', sgLim: 6 };

    function place() {
      if (agCard.isConnected) return;
      const anchor = root.querySelector(':scope > #pmw-coverage') || root.querySelector(':scope > #pmw-recipients');
      const det = root.querySelector(':scope > details');
      if (anchor) anchor.after(agCard, csCard, pzCard, sgCard);
      else [agCard, csCard, pzCard, sgCard].forEach((c) => (det ? root.insertBefore(c, det) : root.append(c)));
      if (det) root.insertBefore(qaCard, det); else root.append(qaCard);
    }
    root.addEventListener('pmw:render', (e) => {
      Object.assign(ctx, e.detail);
      setTimeout(() => { place(); renderAll(); }, 0);
    });
    Promise.all([loadOpt(base + 'agencies.json'), loadOpt(base + 'coverage-state.json'), loadOpt(base + 'signals.json'), loadOpt(base + 'qa.json'), loadOpt(base + 'prozorro.json'), loadOpt(base + 'corrections.json'), loadOpt(base + 'methodology.json')])
      .then(([a, c, s, q, p, cr, mj]) => { ag = a; cs = c; sg = s; qa = q || {}; if (cr) qa.corrections = cr.corrections; if (mj) qa.factcheck = mj.factcheck; pz = p; place(); renderAll(); });

    function renderAll() {
      const st = ctx.level === 'state';
      const s0830 = ctx.src === '0830', sOther = ctx.src === 'coverage';
      agCard.hidden = !(st && ag && s0830); csCard.hidden = !(st && cs && sOther); sgCard.hidden = !(sg && s0830);
      if (st && ag && s0830) renderAgencies();
      if (st && cs && sOther) renderStateCoverage();
      const sPz = ctx.src === 'prozorro';
      pzCard.hidden = !(pz && sPz); if (pz && sPz) renderProzorro();
      if (sg && s0830) renderSignals();
      renderQA();
    }

    // ---------------- Методологія: звідки дані й як ми їх перевіряємо ----------------
    function renderQA() {
      const pct = (v) => (v == null ? '—' : (v * 100).toLocaleString('uk-UA', { maximumFractionDigits: 1 }) + '%');
      const A = (href, text) => el('a', { href, target: '_blank', rel: 'noopener' }, text);
      const H = (t) => el('h4', { class: 'pmw-h4' }, t);
      const live = [];
      if (qa) {
        const d = new Date(qa.generatedAt).toLocaleDateString('uk-UA');
        if (qa.recheck) live.push(el('li', null, el('b', null, 'Повторна вибірка (' + d + '): '), qa.recheck.ok + ' з ' + qa.recheck.checked + ' випадкових опублікованих платежів знайдено в Є-Data з тим самим номером, датою й сумою' + (qa.recheck.errors.length ? '; розбіжностей: ' + qa.recheck.errors.length + '.' : ', розбіжностей немає.')));
        if (qa.completeness && qa.completeness.days) qa.completeness.days.filter((x) => !x.error).forEach((x) => live.push(el('li', null, el('b', null, 'Повнота, ' + new Date(x.date).toLocaleDateString('uk-UA') + ': '),
          'перевірено всі ' + x.payments.toLocaleString('uk-UA') + ' казначейських платежів країни за день. Медійних платежів місцевих бюджетів у наших даних ' + x.local[0] + ' з ' + x.local[1] + ', органів держвлади — ' + x.state[0] + ' з ' + x.state[1] + '.')));
        if (qa.gold && qa.gold.confirmed) live.push(el('li', null, el('b', null, 'Еталонна вибірка: '), qa.gold.items + ' платежів, розмічених людиною. Правила відбору правильно визначили ' + pct(qa.gold.accuracy) + '; з того, що вони вважають медійним, справді медійне ' + pct(qa.gold.precision) + '; знайдено ' + pct(qa.gold.recall) + ' усіх медійних платежів вибірки.'));
        const ev = (qa.sources || {}).edata_vs_reports_local || {};
        Object.keys(ev).sort().forEach((y) => { const v = ev[y]; if (v.openbudget) live.push(el('li', null, el('b', null, 'Платежі проти звітів, місцеві бюджети, ' + y + ': '), 'казначейські платежі покривають ' + pct(v.edata / v.openbudget) + ' видатків на медіа за звітами; у ' + v.within10 + ' з ' + v.budgets + ' бюджетів розбіжність не перевищує 10%.')); });
        const ea = (qa.sources || {}).edata_vs_treasury_agencies || [];
        ea.filter((v) => v.fact).forEach((v) => live.push(el('li', null, el('b', null, 'Платежі проти касових видатків, ' + ({ mincult: 'Мінкульт', derzhkom: 'Держкомтелерадіо', natsrada: 'Нацрада', rada: 'Апарат ВР' }[v.agency] || v.agency) + ', ' + v.year + ': '), pct(v.edata / v.fact) + '.')));
        if (qa.problems && qa.problems.length) live.push(el('li', { class: 'pmw-warn' }, el('b', null, 'Виявлені проблеми: '), qa.problems.join('; ') + '. Нові дані з такими проблемами на сайт не викладаються, доки їх не розгляне людина.'));
      }
      const corr = (qa && qa.corrections) || [];
      rc(qaCard, 
        el('h3', null, 'Методологія: звідки дані і як ми їх перевіряємо'),
        el('p', null, el('a', { class: 'pmw-btn', href: (base.replace(/data\/$/, '') || '') + 'methodology/' }, 'Повна методологія з усіма правилами й порогами →')),
        el('p', { class: 'pmw-callout' }, el('b', null, 'Для чого цей інструмент. '), 'Це робоча база для журналістів, дослідників і громадського контролю — відправна точка для перевірки, а не готові висновки. Частина даних — офіційна звітність як вона є. Інша частина — результат автоматичного відбору з виміряною, але не стовідсотковою точністю. Тому перш ніж писати про конкретний платіж, отримувача чи сигнал, відкрийте першоджерело за посиланням, перевірте документи й попросіть коментар у сторін.'),

        H('Де ми беремо дані, з яких реєстрів?'),
        el('p', null, 'Лише з державних відкритих джерел і власного Атласу медіа ПроМедіа. Цифри не вводяться вручну і не пишуться мовною моделлю: їх щомісяця завантажує й обчислює програма з відкритим кодом.'),
        el('ul', { class: 'pmw-qa-list' },
          el('li', null, el('b', null, '«Відкритий бюджет» Міністерства фінансів '), '(', A('https://api.openbudget.gov.ua/swagger-ui.html', 'api.openbudget.gov.ua'), '): щомісячні звіти про виконання кожного з 1600+ місцевих бюджетів за програмною класифікацією; зведені звіти Казначейства про виконання місцевих бюджетів і державного бюджету; довідники бюджетів, програм (КПКВК), функціональної (ФКВ) та економічної (КЕКВ) класифікацій.'),
          el('li', null, el('b', null, 'Є-Data — єдиний вебпортал використання публічних коштів '), '(', A('https://spending.gov.ua/new/', 'spending.gov.ua'), ', API api.spending.gov.ua): кожен казначейський платіж розпорядника бюджетних коштів — дата, сума, платник, отримувач, коди програми й економічної класифікації, призначення платежу. Ці дані держава оприлюднює за законом «Про відкритість використання публічних коштів».'),
          el('li', null, el('b', null, 'Prozorro '), '(', A('https://prozorro.gov.ua', 'prozorro.gov.ua'), '): договори про закупівлі, зокрема тих замовників, яких немає в казначейських даних (комунальні й державні підприємства).'),
          el('li', null, el('b', null, 'Атлас медіа ПроМедіа '), '(', A('https://atlas.promedia.report', 'atlas.promedia.report'), '): прив’язка отримувачів коштів до конкретних медіа за кодом ЄДРПОУ.'),
          el('li', null, el('b', null, 'Кодифікатор адміністративно-територіальних одиниць (КАТОТТГ) '), 'Мінрозвитку з межами громад з OpenStreetMap: для карти громад.')),

        H('Що ми визначаємо як «медійні витрати»?'),
        el('p', null, 'На сторінці три окремі шари. Ми не додаємо їх один до одного, бо частково це ті самі гроші, побачені з різних боків.'),
        el('ol', { class: 'pmw-qa-list' },
          el('li', null, el('b', null, 'Офіційні видатки на медіа. '), 'Видатки, які самі розпорядники й Мінфін відносять до функціональної класифікації 0830 «Медіа»: у місцевих бюджетах це програми 8410 «Фінансова підтримка медіа» та 8420 «Інші заходи у сфері медіа», у держбюджеті — програми Суспільного, телемарафону, Укрінформу й іномовлення, парламентського мовлення, «Урядового кур’єра», Нацради тощо. Тут ми нічого не класифікуємо самі: це державна класифікація і державна звітність.'),
          el('li', null, el('b', null, 'Оплата медійних послуг з інших статей. '), 'Органи влади платять медіа не лише з програм 0830, а й зі своїх адміністративних видатків: за висвітлення діяльності, оголошення, публікації, ефіри, рекламу, а також замовляють виробництво фільмів, серіалів і відеороликів. Такі платежі ми відбираємо автоматично з казначейських даних: за отримувачем (медіа з Атласу), за текстом призначення платежу і статтею витрат. Не вважаємо медійними: передплату газет, правові бази, інтернет і хостинг, зовнішню рекламу й банери, поліграфію, сувеніри, моніторинг ЗМІ, заходи.'),
          el('li', null, el('b', null, 'Закупівлі медійних послуг у Prozorro. '), 'Договори за кодами національного класифікатора ДК 021 для реклами, зв’язків із громадськістю, виробництва відео й фільмів, теле- й радіопослуг, послуг інформагентств. Сума — вартість договору, а не фактична оплата.')),

        H('Як ми перевіряємо дані? Скільки рівнів перевірок існує?'),
        el('p', null, 'Десять рівнів. Перші сім програма проходить автоматично щомісяця, перш ніж оновити сайт. Якщо хоч один не пройдено, нові дані на сайт не викладаються, лишаються попередні, а команда отримує звіт. Восьмий і десятий рівні — робота людей, дев’ятий — незалежна перевірка іншою ШІ-моделлю.'),
        el('ol', { class: 'pmw-qa-list' },
          el('li', null, el('b', null, 'Формат. '), 'Якщо держава змінила структуру даних в API (зникли поля, змінилися коди), збір зупиняється, а не «вгадує».'),
          el('li', null, el('b', null, 'Внутрішня узгодженість. '), 'Суми місяців дорівнюють річній, суми програм — підсумку, немає дублікатів.'),
          el('li', null, el('b', null, 'Звірка з незалежним звітом Казначейства. '), 'Суми всіх місцевих бюджетів щомісяця порівнюються зі зведеним звітом Казначейства, допуск 0,5%; програми держбюджету — з підсумковим рядком 0830.'),
          el('li', null, el('b', null, 'Звірка двох різних державних джерел. '), 'Окремі казначейські платежі (Є-Data) підсумовуються й порівнюються зі звітними видатками кожного бюджету й кожної програми відомств. Розбіжність показуємо на картці бюджету.'),
          el('li', null, el('b', null, 'Стабільність. '), 'Закриті роки не можуть непомітно змінитися: якщо суми впали чи зникли бюджети, оновлення зупиняється.'),
          el('li', null, el('b', null, 'Повторна вибірка. '), 'Кілька сотень випадкових опублікованих платежів заново завантажуються з Є-Data окремим запитом, без збережених копій, і порівнюються з тим, що показано на сайті.'),
          el('li', null, el('b', null, 'Повнота. '), 'Кілька випадкових днів завантажуються цілком — усі платежі країни за день — і перевіряється, що жоден платіж, який мав потрапити в дані, не загубився.'),
          el('li', null, el('b', null, 'Еталонна вибірка, розмічена людиною. '), 'Людина вручну позначає сотні платежів («висвітлення», «замовлення контенту», «не медіа»), не бачачи рішення програми, і ми міряємо, як часто програма помиляється.' + (qa && qa.gold && qa.gold.confirmed ? '' : ' Цей рівень зараз готується: точність опублікуємо, коли розмітку завершить людина.')),
          el('li', null, el('b', null, 'Незалежний фактчек іншою ШІ-моделлю. '), 'Перед кожною публікацією оновлення випадкову вибірку з ~110 тверджень сайту (суми, платежі, договори, сигнали, посилання) перевіряє модель іншого розробника — лише за першоджерелами, з посиланням на запис до кожного вердикту. Наші дані й код вона як доказ не використовує, а медійність платежу оцінює сама, не бачачи наших правил. Поріг: щонайменше 97% підтверджених тверджень і жодної критичної розбіжності; кожну розбіжність додатково перевіряє людина.' + (qa && qa.factcheck && qa.factcheck.result ? ' Останній результат: підтверджено ' + Math.round(qa.factcheck.result.confirmedShare * 1000) / 10 + '%.' : ' Перший запуск готується.')),
          el('li', null, el('b', null, 'Редакційна перевірка. '), 'Перед публікацією матеріалів на основі цих даних людина з редакції звіряє з першоджерелами цифри й висновки, які йдуть у текст.')),
        live.length ? el('div', null, el('p', null, el('b', null, 'Результати останньої автоматичної перевірки:')), el('ul', { class: 'pmw-qa-list' }, live)) : null,
        el('p', null, 'Будь-яку цифру можна перевірити самому: біля кожного платежу є посилання «джерело» — запит до державного API, який повертає саме цей запис Казначейства; біля бюджетів і програм — посилання на звіти «Відкритого бюджету»; біля договорів — на Prozorro. Код програми, усі правила відбору й повна історія змін даних відкриті: ', A('https://github.com/ProMedia-Ukraine/media-budgets', 'github.com/ProMedia-Ukraine/media-budgets'), '.'),

        H('Чи можуть траплятися помилки?'),
        el('p', null, 'Так. Перевірки зменшують їх кількість і не дають помилковим даним непомітно потрапити на сайт, але не можуть виключити їх повністю. Помилки бувають трьох видів:'),
        el('ul', { class: 'pmw-qa-list' },
          el('li', null, el('b', null, 'У державних джерелах. '), 'Є-Data містить не всі платежі: найбільша прогалина — Донецька область, де частина громад працює з релокації. Звіти бюджетів інколи уточнюють заднім числом. Коди програм змінюються при реорганізаціях: наприклад, у 2026 році Держкомтелерадіо перенесли в бюджетному розписі під Кабмін.'),
          el('li', null, el('b', null, 'У класифікації. '), 'Відбір платежів за текстом призначення може помилитися, бо формулювання бувають неоднозначні й скорочені. Тому кожен такий платіж показано разом із призначенням, а точність ми вимірюємо.'),
          el('li', null, el('b', null, 'У нашому коді. '), 'Перевірки вже виявили й допомогли виправити кілька наших помилок, наприклад пропуск платежів, проведених Казначейством у суботу, або неправильний підпис органу влади, назву якого записано скорочено. Усі такі виправлення записуємо в журнал нижче.')),
        el('p', null, '«Сигнали» — це підказки, де варто придивитися, а не висновки про порушення.'),

        H('Я побачив помилку. Як поскаржитися, щоб виправили?'),
        el('ol', { class: 'pmw-qa-list' },
          el('li', null, 'Напишіть на ', A('mailto:info@promedia.report?subject=' + encodeURIComponent('Видатки бюджетів на медіа: помилка'), 'info@promedia.report'), ' з темою «Видатки бюджетів на медіа: помилка» або відкрийте звернення на ', A('https://github.com/ProMedia-Ukraine/media-budgets/issues/new', 'GitHub'), '.'),
          el('li', null, 'Вкажіть, що саме неправильно (бюджет, отримувач, платіж, сума), як має бути і, якщо можете, посилання на документ, що це підтверджує.'),
          el('li', null, 'Ми перевіримо звернення за першоджерелом. Якщо помилка наша, виправимо дані або правила відбору й запишемо виправлення в журнал. Якщо помилка в державному реєстрі, зазначимо це на сторінці.')),
        el('details', { class: 'pmw-sub' }, el('summary', null, 'Журнал виправлень' + (corr.length ? ' (' + corr.length + ')' : '')),
          corr.length ? el('ul', { class: 'pmw-qa-list' }, corr.map((c) => el('li', null, el('b', null, new Date(c.date).toLocaleDateString('uk-UA') + '. '), c.text))) : el('p', { class: 'pmw-muted' }, 'Виправлень поки немає.')));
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
        body.append(box, el('p', { class: 'pmw-note' }, 'Млн грн. Помаранчеве — касові видатки, сіре — план на рік. Першоджерело: ', el('a', { href: 'https://api.openbudget.gov.ua/api/public/generalData?budgetItem=EXPENSES&classificationType=PROGRAM&year=' + y, target: '_blank', rel: 'noopener' }, 'звіт Казначейства за програмами, ' + y + ' (CSV)'), '.'));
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
          el('td', null, new Date(p[0]).toLocaleDateString('uk-UA'), el('div', null, srcA(edataUrl(p[0], p[8], p[9]), p[7]))),
          el('td', null, p[1], el('div', { class: 'pmw-muted' }, 'КЕКВ ' + p[3] + ' · КПКВК ' + p[4] + ' · ' + (p[5] || '')), el('div', { class: 'pmw-muted' }, p[6])),
          el('td', null, fmtMoney(p[2]))]));
      }
      const chk = (ag.check || []).filter((c) => c.agency === A.id && c.year === y);
      const cf = sum(chk, (c) => c.fact), ce = sum(chk, (c) => Math.min(c.edata, c.fact * 1.5));
      rc(agCard, 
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
      list.slice(0, ui.csAll ? 1000 : 5).forEach((r) => {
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
          r.atlas ? el('p', null, 'В Атласі медіа: ', el('a', { href: r.atlas.url || ('https://atlas.promedia.report/media/' + r.atlas.id), target: '_blank', rel: 'noopener' }, r.atlas.name || r.atlas.id)) : null,
          el('h3', null, 'Хто платив (усі роки)'),
          table(null, r.payers.map(([e, v]) => [(pn.get(e) || {}).name || e, ((pn.get(e) || {}).head || ''), fmtMoney(v)])),
          el('h3', null, 'Найбільші платежі'),
          el('ul', { class: 'pmw-examples' }, r.examples.map((e) => el('li', null, el('b', null, new Date(e[0]).toLocaleDateString('uk-UA') + ' · ' + fmtMoney(e[2])), ' · ' + e[1], e[6] || /^\d+$/.test(r.key) ? [' · ', srcA(edataUrl(e[0], e[6], /^\d+$/.test(r.key) ? r.key : null), e[5])] : null, el('div', null, '«' + e[3] + '»')))),
          el('button', { class: 'pmw-btn', onclick: () => { ui.cs = null; renderStateCoverage(); } }, 'Закрити'));
      }
      const gd = new Date(cs.generatedAt);
      rc(csCard, 
        el('h3', null, 'Органи державної влади платять медіа'),
        cs.incomplete && cs.incomplete.missingDays ? el('p', { class: 'pmw-callout' }, el('b', null, 'Тестові неповні дані. '), 'Бракує ' + cs.incomplete.missingDays + ' днів (' + cs.incomplete.missingFrom.join('') + ' — ' + cs.incomplete.missingTo.join('') + '): їх дозбере щомісячне оновлення. Суми нижче занижені.') : null,
        el('p', { class: 'pmw-muted' }, (Number(y) === gd.getUTCFullYear() ? y + ' рік, по ' + gd.toLocaleDateString('uk-UA') : y + ' рік') +
          '. Міністерства та інші центральні органи, обласні й районні державні (військові) адміністрації, суди, прокуратура, податкова платять медіа за висвітлення діяльності, оголошення, публікації, ефіри, рекламу, а також замовляють виробництво фільмів, серіалів і відеороликів. Ці гроші йдуть не з програм на медіа, а з програм «керівництва та управління» й інформаційних програм. Знайдено ' + n.toLocaleString('uk-UA') + ' платежів на ' + fmtM(s) + ' млн грн у ' + list.length + ' отримувачів.'),
        seg,
        payerTop.length ? el('details', { class: 'pmw-sub' }, el('summary', null, 'Хто з органів влади платить найбільше'),
          table(['Платник', 'Головний розпорядник', y], payerTop.map((p) => [p.name, p.head || '', fmtMoney(p.years[y].total)]))) : null,
        ul,
        list.length > 5 ? el('button', { class: 'pmw-btn pmw-more', onclick: () => { const was = ui.csAll; ui.csAll = !ui.csAll; renderStateCoverage(); if (was) csCard.scrollIntoView({ behavior: 'smooth', block: 'start' }); } }, ui.csAll ? 'Згорнути ▴' : 'Усі отримувачі (' + list.length + ') ▾') : null,
        detail,
        el('p', { class: 'pmw-note' }, 'Автоматичний відбір — матеріал для перевірки, не готовий висновок. Як відібрано: усі платежі програм «керівництва та управління» кожного головного розпорядника держбюджету й інформаційних програм (Є-Data, кожен робочий день). Медійним платіж вважається, якщо отримувач є в Атласі медіа ПроМедіа, або в призначенні прямо сказано про висвітлення, рекламу, ефір, публікацію, розміщення в ЗМІ чи виробництво фільму, серіалу, відеоролика. Правові бази, програмне забезпечення, моніторинг ЗМІ, передплату, банери, навчання відсіяно. Можливі поодинокі помилки класифікації: перевіряйте за призначеннями платежів.'));
    }

    // ---------------- Prozorro ----------------
    function renderProzorro() {
      const y = ctx.year || String(new Date().getFullYear());
      const F = pz.fields.reduce((o, k, i) => ((o[k] = i), o), {});
      const hasM = F.media != null;
      // Рішення від 20.12.2026: у суму йдуть лише виконані договори і фактично сплачені за ними суми (звіт замовника про виконання)
      const hasPaid = F.paid != null && !!pz.paidChecked;
      const isDone = (r) => r[F.status] === 'terminated' && r[F.paid] != null && r[F.paid] > 0;
      const val = (r) => (hasPaid && isDone(r) ? r[F.paid] : r[F.amount]);
      if (ui.pzView == null) ui.pzView = 'done';
      const allYear = pz.contracts.filter((r) => r[F.week].startsWith(y));
      const other = hasM ? allYear.filter((r) => !r[F.media]) : [];
      const mediaYear = hasM ? allYear.filter((r) => r[F.media]) : allYear;
      const done = hasPaid ? mediaYear.filter(isDone) : [];
      const open = hasPaid ? mediaYear.filter((r) => !isDone(r)) : [];
      const inYear = ui.pzOther ? other : hasPaid ? (ui.pzView === 'done' ? done : open) : mediaYear;
      const types = {}; inYear.forEach((r) => { types[r[F.buyerType]] = (types[r[F.buyerType]] || 0) + val(r); });
      const q = (ui.pzQ || '').toLowerCase();
      const list = inYear.filter((r) => (!ui.pzType || r[F.buyerType] === ui.pzType) && (!ui.pzGroup || r[F.group] === ui.pzGroup) &&
        (!q || (r[F.buyer] + ' ' + r[F.suppliers] + ' ' + r[F.title] + ' ' + r[F.contractID]).toLowerCase().includes(q))).sort((a, b) => val(b) - val(a));
      const tsum = sum(Object.values(types));
      const tmax = Math.max(1, ...Object.values(types));
      const tbox = el('div', { class: 'pmw-reclist' }, Object.entries(types).sort((a, b) => b[1] - a[1]).map(([t, v]) => {
        const bar = el('i', { class: 'pmw-recbar' }); bar.style.width = Math.max(1, v / tmax * 100) + '%';
        return el('button', { class: 'pmw-recrow' + (ui.pzType === t ? ' on' : ''), onclick: () => { ui.pzType = ui.pzType === t ? '' : t; ui.pzLim = 10; renderProzorro(); } },
          el('span', { class: 'pmw-recname' }, t, el('small', null, Math.round(v / (tsum || 1) * 100) + '% суми договорів')), el('span', { class: 'pmw-recval' }, fmtMoney(v)), bar);
      }));
      const gseg = el('div', { class: 'pmw-chips' }, el('button', { class: 'pmw-chipbtn', 'aria-pressed': String(!ui.pzGroup), onclick: () => { ui.pzGroup = ''; renderProzorro(); } }, 'Усі послуги'),
        Object.entries(pz.groups).map(([k, t]) => el('button', { class: 'pmw-chipbtn', 'aria-pressed': String(ui.pzGroup === k), onclick: () => { ui.pzGroup = k; ui.pzLim = 10; renderProzorro(); } }, t)));
      const inp = el('input', { type: 'search', class: 'pmw-payq', placeholder: 'Пошук за замовником, постачальником, предметом, номером…', value: ui.pzQ || '', 'aria-label': 'Пошук договорів' });
      inp.addEventListener('input', () => { ui.pzQ = inp.value; ui.pzLim = 10; const pos = inp.selectionStart; renderProzorro(); const ni = pzCard.querySelector('.pmw-payq'); ni.focus(); ni.setSelectionRange(pos, pos); });
      const lim = ui.pzLim || 10;
      const tb = el('tbody', null, list.slice(0, lim).map((r) => el('tr', null,
        el('td', null, el('a', { href: 'https://prozorro.gov.ua/tender/' + r[F.tenderID], target: '_blank', rel: 'noopener', title: 'Закупівля в Prozorro' }, r[F.contractID])),
        el('td', null, r[F.buyer], el('div', { class: 'pmw-muted' }, r[F.buyerType] + ' · постачальник: ' + r[F.suppliers]), el('div', { class: 'pmw-muted' }, r[F.title])),
        el('td', null, fmtMoney(val(r)), hasPaid && isDone(r) && Math.abs(r[F.paid] - r[F.amount]) >= 1 ? el('div', { class: 'pmw-muted' }, 'вартість договору ' + fmtMoney(r[F.amount])) : null,
          hasPaid && !isDone(r) && !ui.pzOther ? el('div', { class: 'pmw-muted' }, r[F.status] === 'terminated' ? 'закритий без суми оплати' : r[F.status] === 'active' ? 'діючий, звіту немає' : r[F.status]) : null))));
      const doneSum = sum(done, (r) => r[F.paid]), openSum = sum(open, (r) => r[F.amount]);
      const pdate = pz.paidChecked ? new Date(pz.paidChecked).toLocaleDateString('uk-UA') : '';
      rc(pzCard, 
        el('h3', null, 'Закупівлі медійних послуг у Prozorro'),
        el('p', { class: 'pmw-muted' }, y + ' рік. Договори на рекламу, зв\u2019язки з громадськістю, виробництво відео й фільмів, теле- й радіопослуги та послуги інформагентств (за кодами ДК 021). Тут видно замовників, яких немає в казначейських даних: комунальні й державні підприємства, а також університети, лікарні, заклади культури. Зовнішню рекламу, поліграфію, сувеніри й заходи відсіяно за предметом закупівлі. Договори з кодами реклами й PR враховуємо як медійні лише тоді, коли предмет прямо вказує на медіа (ефір, газета, ЗМІ, публікації, розміщення матеріалів); решту показуємо окремо. ' + (hasPaid
          ? 'Рахуємо лише виконані договори й суми, які за ними фактично сплачено, — за звітом про виконання, який замовник вносить у Prozorro, коли закриває договір (дані на ' + pdate + '). Договори, які ще діють або які замовник не закрив, показуємо окремо і в суму не додаємо: ціна в договорі — лише намір, суму можуть змінити, договір — розірвати.'
          : 'Суми — вартість договорів (зазвичай з ПДВ), а не фактичні оплати.')),
        hasPaid && !ui.pzOther ? el('div', { class: 'pmw-kpis' },
          el('div', { class: 'pmw-kpi' }, el('span', null, 'Сплачено за виконаними договорами, ' + y), el('b', null, fmtMoney(doneSum)), el('span', null, done.length.toLocaleString('uk-UA') + ' договорів')),
          el('div', { class: 'pmw-kpi' }, el('span', null, 'Діючі або без звіту про виконання (не враховано)'), el('b', { class: 'pmw-muted' }, fmtMoney(openSum)), el('span', null, open.length.toLocaleString('uk-UA') + ' договорів, вартість за договором'))) : null,
        hasPaid ? el('div', { class: 'pmw-chips' },
          el('button', { class: 'pmw-chipbtn', 'aria-pressed': String(!ui.pzOther && ui.pzView === 'done'), onclick: () => { ui.pzOther = false; ui.pzView = 'done'; ui.pzLim = 10; renderProzorro(); } }, 'Виконані договори'),
          el('button', { class: 'pmw-chipbtn', 'aria-pressed': String(!ui.pzOther && ui.pzView === 'open'), onclick: () => { ui.pzOther = false; ui.pzView = 'open'; ui.pzLim = 10; renderProzorro(); } }, 'Діючі та без звіту')) : null,
        tbox, gseg,
        hasM ? el('div', { class: 'pmw-chips' },
          hasPaid ? null : el('button', { class: 'pmw-chipbtn', 'aria-pressed': String(!ui.pzOther), onclick: () => { ui.pzOther = false; ui.pzLim = 10; renderProzorro(); } }, 'Медійні за предметом'),
          el('button', { class: 'pmw-chipbtn', 'aria-pressed': String(!!ui.pzOther), onclick: () => { ui.pzOther = true; ui.pzLim = 10; renderProzorro(); } }, 'Інша або невизначена реклама (' + other.length.toLocaleString('uk-UA') + ' дог., ' + fmtM(sum(other, (r) => r[F.amount])) + ' млн)')) : null,
        ui.pzOther ? el('p', { class: 'pmw-note' }, 'Ці договори мають рекламні чи медійні коди ДК 021, але з предмета закупівлі не видно, що гроші йдуть медіа: вакансії на job-сайтах, наліпки, SEO, ведення власних сторінок у соцмережах, загальне «рекламні та маркетингові послуги», помилкові коди. До суми медійних закупівель вони не входять. Частина з них може бути медійною — перевіряйте за посиланням.') : null,
        el('div', { class: 'pmw-controls' }, inp),
        el('div', { class: 'pmw-table-wrap pmw-paywrap' }, el('table', { class: 'pmw-table pmw-paytable' }, el('thead', null, el('tr', null, el('th', null, 'Договір'), el('th', null, 'Замовник, постачальник, предмет'), el('th', null, 'Сума'))), tb)),
        el('p', { class: 'pmw-note' }, 'Показано ' + Math.min(lim, list.length) + ' з ' + list.length + ' договорів на ' + fmtMoney(sum(list, val)) + (hasPaid && !ui.pzOther && ui.pzView === 'done' ? ' (сплачено)' : ' (вартість за договорами)') + '. Номер договору веде на закупівлю в Prozorro. Відбір автоматичний за кодами й предметом закупівлі: перевіряйте кожен договір за посиланням.'),
        el('div', { class: 'pmw-morebar' },
          list.length > lim ? el('button', { class: 'pmw-btn pmw-more', onclick: () => { ui.pzLim = lim + 50; renderProzorro(); } }, 'Показати ще ▾') : null,
          lim > 10 ? el('button', { class: 'pmw-btn pmw-more', onclick: () => { ui.pzLim = 10; renderProzorro(); pzCard.scrollIntoView({ behavior: 'smooth', block: 'start' }); } }, 'Згорнути ▴') : null));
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
        el('button', { class: 'pmw-chipbtn', 'aria-pressed': String(!ui.sgType), onclick: () => { ui.sgType = ''; ui.sgLim = 6; renderSignals(); } }, 'Усі (' + base0.length + ')'),
        Object.keys(TYPES).filter((k) => cnt[k]).map((k) => el('button', { class: 'pmw-chipbtn', 'aria-pressed': String(ui.sgType === k), onclick: () => { ui.sgType = k; ui.sgLim = 6; renderSignals(); } }, TYPES[k] + ' (' + cnt[k] + ')')));
      const inp = el('input', { type: 'search', class: 'pmw-payq', placeholder: 'Пошук за назвою громади, медіа, отримувача…', value: ui.sgQ, 'aria-label': 'Пошук сигналів' });
      inp.addEventListener('input', () => { ui.sgQ = inp.value; ui.sgLim = 6; const pos = inp.selectionStart; renderSignals(); const ni = sgCard.querySelector('.pmw-payq'); ni.focus(); ni.setSelectionRange(pos, pos); });
      const ul = el('ul', { class: 'pmw-signals' }, list.slice(0, ui.sgLim).map((s) => el('li', { class: 'pmw-signal pmw-sig-' + s.type },
        el('span', { class: 'pmw-sigtype' }, TYPES[s.type] || s.type),
        el('b', null, s.title),
        el('p', null, s.text),
        el('small', { class: 'pmw-muted' }, [s.region, s.year, s.amount ? 'сума сигналу: ' + fmtMoney(s.amount) : null].filter(Boolean).join(' · ')))));
      rc(sgCard, 
        el('h3', null, 'Сигнали для перевірки'),
        el('p', { class: 'pmw-muted' }, 'Автоматично знайдені відхилення від звичного: різкі зміни видатків, грудневі сплески, концентрація коштів на одному отримувачі, нові великі отримувачі, серії платежів трохи нижче порогу відкритих торгів, великі виплати фізособам. Перераховуються щомісяця разом з даними. ' + (sg.note || '') + (ctx.region && ctx.level !== 'state' ? ' Показано сигнали для: ' + ctx.region + '.' : '')),
        el('div', { class: 'pmw-controls' }, inp), chips, ul,
        el('div', { class: 'pmw-morebar' },
          list.length > ui.sgLim ? el('button', { class: 'pmw-btn pmw-more', onclick: () => { ui.sgLim += 20; renderSignals(); } }, 'Показати ще (' + (list.length - ui.sgLim) + ') ▾') : null,
          ui.sgLim > 6 ? el('button', { class: 'pmw-btn pmw-more', onclick: () => { ui.sgLim = 6; renderSignals(); sgCard.scrollIntoView({ behavior: 'smooth', block: 'start' }); } }, 'Згорнути ▴') : null),
        !list.length ? el('p', { class: 'pmw-muted' }, 'Сигналів не знайдено.') : null);
    }
  }

  function init() { document.querySelectorAll('#pm-media-budgets, [data-pm-media-budgets]').forEach(mount); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
