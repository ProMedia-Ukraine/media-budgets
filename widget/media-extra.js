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
      if (!t) { box.replaceChildren(el('p', { class: 'pmw-warn' }, 'Казначейство зараз не повернуло цього запису (номер ' + (id || '—') + '). Можливо, портал тимчасово недоступний; спробуйте пізніше або знайдіть платіж вручну.'), how); return; }
      const f = (k, v) => (v || v === 0 ? el('tr', null, el('th', null, k), el('td', null, String(v))) : null);
      box.replaceChildren(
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
    }).catch(() => box.replaceChildren(el('p', { class: 'pmw-warn' }, 'Не вдалося зв’язатися з Є-Data. Спробуйте пізніше або відкрийте '), el('a', { href: url, target: '_blank', rel: 'noopener' }, 'відповідь API')));
    return true;
  }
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
    const qaCard = el('section', { class: 'pmw-card', id: 'pmw-qa' });
    const pzCard = el('section', { class: 'pmw-card', id: 'pmw-prozorro', hidden: '' });
    let qa = null, pz = null;
    root.addEventListener('click', (ev) => {
      const a = ev.target.closest && ev.target.closest('a.pmw-src');
      if (a && !ev.ctrlKey && !ev.metaKey && showSource(a)) ev.preventDefault();
    });
    const ui = { agency: 'mincult', tab: 'programs', cs: null, csWhy: '', csAll: false, sgType: '', sgQ: '', sgLim: 20 };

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
    Promise.all([loadOpt(base + 'agencies.json'), loadOpt(base + 'coverage-state.json'), loadOpt(base + 'signals.json'), loadOpt(base + 'qa.json'), loadOpt(base + 'prozorro.json'), loadOpt(base + 'corrections.json')])
      .then(([a, c, s, q, p, cr]) => { ag = a; cs = c; sg = s; qa = q || {}; if (cr) qa.corrections = cr.corrections; pz = p; place(); renderAll(); });

    function renderAll() {
      const st = ctx.level === 'state';
      agCard.hidden = !(st && ag); csCard.hidden = !(st && cs); sgCard.hidden = !sg;
      if (st && ag) renderAgencies();
      if (st && cs) renderStateCoverage();
      pzCard.hidden = !pz; if (pz) renderProzorro();
      if (sg) renderSignals();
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
      qaCard.replaceChildren(
        el('h3', null, 'Методологія: звідки дані і як ми їх перевіряємо'),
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
        el('p', null, 'Дев’ять рівнів. Перші сім програма проходить автоматично щомісяця, перш ніж оновити сайт. Якщо хоч один не пройдено, нові дані на сайт не викладаються, лишаються попередні, а команда отримує звіт. Останні два рівні — робота людей.'),
        el('ol', { class: 'pmw-qa-list' },
          el('li', null, el('b', null, 'Формат. '), 'Якщо держава змінила структуру даних в API (зникли поля, змінилися коди), збір зупиняється, а не «вгадує».'),
          el('li', null, el('b', null, 'Внутрішня узгодженість. '), 'Суми місяців дорівнюють річній, суми програм — підсумку, немає дублікатів.'),
          el('li', null, el('b', null, 'Звірка з незалежним звітом Казначейства. '), 'Суми всіх місцевих бюджетів щомісяця порівнюються зі зведеним звітом Казначейства, допуск 0,5%; програми держбюджету — з підсумковим рядком 0830.'),
          el('li', null, el('b', null, 'Звірка двох різних державних джерел. '), 'Окремі казначейські платежі (Є-Data) підсумовуються й порівнюються зі звітними видатками кожного бюджету й кожної програми відомств. Розбіжність показуємо на картці бюджету.'),
          el('li', null, el('b', null, 'Стабільність. '), 'Закриті роки не можуть непомітно змінитися: якщо суми впали чи зникли бюджети, оновлення зупиняється.'),
          el('li', null, el('b', null, 'Повторна вибірка. '), 'Кілька сотень випадкових опублікованих платежів заново завантажуються з Є-Data окремим запитом, без збережених копій, і порівнюються з тим, що показано на сайті.'),
          el('li', null, el('b', null, 'Повнота. '), 'Кілька випадкових днів завантажуються цілком — усі платежі країни за день — і перевіряється, що жоден платіж, який мав потрапити в дані, не загубився.'),
          el('li', null, el('b', null, 'Еталонна вибірка, розмічена людиною. '), 'Людина вручну позначає сотні платежів («висвітлення», «замовлення контенту», «не медіа»), не бачачи рішення програми, і ми міряємо, як часто програма помиляється.' + (qa && qa.gold && qa.gold.confirmed ? '' : ' Цей рівень зараз готується: точність опублікуємо, коли розмітку завершить людина.')),
          el('li', null, el('b', null, 'Редакційна перевірка й незалежний фактчек. '), 'Перед публікацією нових розділів і матеріалів на основі цих даних вибірку цифр і висновків звіряє з першоджерелами людина та незалежний перевіряльник, який не брав участі в розробці.' + (qa && qa.factcheck ? ' Остання перевірка: ' + qa.factcheck.who + ', ' + new Date(qa.factcheck.date).toLocaleDateString('uk-UA') + '.' : ''))),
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

    // ---------------- Prozorro ----------------
    function renderProzorro() {
      const y = ctx.year || String(new Date().getFullYear());
      const F = pz.fields.reduce((o, k, i) => ((o[k] = i), o), {});
      const inYear = pz.contracts.filter((r) => r[F.week].startsWith(y));
      const types = {}; inYear.forEach((r) => { types[r[F.buyerType]] = (types[r[F.buyerType]] || 0) + r[F.amount]; });
      const q = (ui.pzQ || '').toLowerCase();
      const list = inYear.filter((r) => (!ui.pzType || r[F.buyerType] === ui.pzType) && (!ui.pzGroup || r[F.group] === ui.pzGroup) &&
        (!q || (r[F.buyer] + ' ' + r[F.suppliers] + ' ' + r[F.title] + ' ' + r[F.contractID]).toLowerCase().includes(q))).sort((a, b) => b[F.amount] - a[F.amount]);
      const tsum = sum(Object.values(types));
      const tmax = Math.max(1, ...Object.values(types));
      const tbox = el('div', { class: 'pmw-reclist' }, Object.entries(types).sort((a, b) => b[1] - a[1]).map(([t, v]) => {
        const bar = el('i', { class: 'pmw-recbar' }); bar.style.width = Math.max(1, v / tmax * 100) + '%';
        return el('button', { class: 'pmw-recrow' + (ui.pzType === t ? ' on' : ''), onclick: () => { ui.pzType = ui.pzType === t ? '' : t; ui.pzLim = 30; renderProzorro(); } },
          el('span', { class: 'pmw-recname' }, t, el('small', null, Math.round(v / (tsum || 1) * 100) + '% суми договорів')), el('span', { class: 'pmw-recval' }, fmtMoney(v)), bar);
      }));
      const gseg = el('div', { class: 'pmw-chips' }, el('button', { class: 'pmw-chipbtn', 'aria-pressed': String(!ui.pzGroup), onclick: () => { ui.pzGroup = ''; renderProzorro(); } }, 'Усі послуги'),
        Object.entries(pz.groups).map(([k, t]) => el('button', { class: 'pmw-chipbtn', 'aria-pressed': String(ui.pzGroup === k), onclick: () => { ui.pzGroup = k; ui.pzLim = 30; renderProzorro(); } }, t)));
      const inp = el('input', { type: 'search', class: 'pmw-payq', placeholder: 'Пошук за замовником, постачальником, предметом, номером…', value: ui.pzQ || '', 'aria-label': 'Пошук договорів' });
      inp.addEventListener('input', () => { ui.pzQ = inp.value; ui.pzLim = 30; const pos = inp.selectionStart; renderProzorro(); const ni = pzCard.querySelector('.pmw-payq'); ni.focus(); ni.setSelectionRange(pos, pos); });
      const lim = ui.pzLim || 30;
      const tb = el('tbody', null, list.slice(0, lim).map((r) => el('tr', null,
        el('td', null, el('a', { href: 'https://prozorro.gov.ua/tender/' + r[F.tenderID], target: '_blank', rel: 'noopener', title: 'Закупівля в Prozorro' }, r[F.contractID])),
        el('td', null, r[F.buyer], el('div', { class: 'pmw-muted' }, r[F.buyerType] + ' · постачальник: ' + r[F.suppliers]), el('div', { class: 'pmw-muted' }, r[F.title])),
        el('td', null, fmtMoney(r[F.amount])))));
      pzCard.replaceChildren(
        el('h3', null, 'Закупівлі медійних послуг у Prozorro'),
        el('p', { class: 'pmw-muted' }, y + ' рік. Договори на рекламу, зв\u2019язки з громадськістю, виробництво відео й фільмів, теле- й радіопослуги та послуги інформагентств (за кодами ДК 021). Тут видно замовників, яких немає в казначейських даних: комунальні й державні підприємства, а також університети, лікарні, заклади культури. Зовнішню рекламу, поліграфію, сувеніри й заходи відсіяно за предметом закупівлі. Суми — вартість договорів, а не фактичні оплати. Знайдено ' + inYear.length.toLocaleString('uk-UA') + ' договорів на ' + fmtM(tsum) + ' млн грн.'),
        tbox, gseg, el('div', { class: 'pmw-controls' }, inp),
        el('div', { class: 'pmw-table-wrap pmw-paywrap' }, el('table', { class: 'pmw-table pmw-paytable' }, el('thead', null, el('tr', null, el('th', null, 'Договір'), el('th', null, 'Замовник, постачальник, предмет'), el('th', null, 'Сума'))), tb)),
        el('p', { class: 'pmw-note' }, 'Показано ' + Math.min(lim, list.length) + ' з ' + list.length + ' договорів на ' + fmtMoney(sum(list, (r) => r[F.amount])) + '. Номер договору веде на закупівлю в Prozorro. Відбір автоматичний за кодами й предметом закупівлі: перевіряйте кожен договір за посиланням.'),
        list.length > lim ? el('button', { class: 'pmw-btn', onclick: () => { ui.pzLim = lim + 100; renderProzorro(); } }, 'Показати ще') : null);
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
