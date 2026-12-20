/*!
 * Віджет «Видатки місцевих бюджетів на медіа» — ProMedia
 * Дані: api.openbudget.gov.ua (ФКВ 0830 «Медіа»), зібрані скриптом collector/collect.py.
 * Потрібен d3 v7 (https://cdn.jsdelivr.net/npm/d3@7).
 *
 * Вставка:
 *   <link rel="stylesheet" href="media-widget.css">
 *   <div id="pm-media-budgets" data-data="data/media.json" data-geo="data/ua-regions.geo.json"></div>
 *   <script src="https://cdn.jsdelivr.net/npm/d3@7.9.0/dist/d3.min.js"></script>
 *   <script src="media-widget.js"></script>
 */
(function () {
  'use strict';

  const MONTHS = ['січ', 'лют', 'бер', 'кві', 'тра', 'чер', 'лип', 'сер', 'вер', 'жов', 'лис', 'гру'];
  const MONTHS_GEN = ['січень', 'лютий', 'березень', 'квітень', 'травень', 'червень', 'липень', 'серпень', 'вересень', 'жовтень', 'листопад', 'грудень'];
  const KYIV = [30.52, 50.45];
  const ECON_NAMES = {
    '2610': 'Дотації комунальним медіа (2610)',
    '2240': 'Оплата послуг (2240)',
    '3210': 'Капітальні трансферти (3210)',
    '2210': 'Матеріали, обладнання (2210)',
    '2282': 'Окремі заходи регіональних програм (2282)',
    '2111': 'Заробітна плата (2111)',
    '2120': 'Нарахування на зарплату (2120)',
    '2730': 'Інші виплати населенню (2730)'
  };

  const fmtM = (v) => (v / 1e6).toLocaleString('uk-UA', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const fmtMoney = (v) => {
    if (Math.abs(v) >= 1e6) return fmtM(v) + ' млн грн';
    if (Math.abs(v) >= 1e3) return (v / 1e3).toLocaleString('uk-UA', { maximumFractionDigits: 0 }) + ' тис. грн';
    return Math.round(v).toLocaleString('uk-UA') + ' грн';
  };
  const fmtPct = (v) => (v > 0 ? '+' : '') + v.toLocaleString('uk-UA', { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + '%';
  // Першоджерела: запит до API Є-Data, який повертає саме цей платіж (за кодом платника або отримувача й датою)
  const edataUrl = (date, payer, recip) => {
    const code = /^\d{8,10}$/.test(payer || '') ? 'payers_edrpous=' + payer : /^\d{8,10}$/.test(recip || '') ? 'recipt_edrpous=' + recip : null;
    return code ? 'https://api.spending.gov.ua/api/v2/api/transactions/?' + code + '&startdate=' + date + '&enddate=' + date : null;
  };
  const obLocalUrl = (code, y) => 'https://api.openbudget.gov.ua/api/public/localBudgetData?budgetCode=' + code + '&budgetItem=EXPENSES&classificationType=PROGRAM&period=MONTH&year=' + y;
  const obStateUrl = (y) => 'https://api.openbudget.gov.ua/api/public/generalData?budgetItem=EXPENSES&classificationType=PROGRAM&year=' + y;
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


  function sumMonths(yearData, upto) {
    if (!yearData) return 0;
    const n = upto == null ? yearData.monthly.length : Math.min(upto, yearData.monthly.length);
    let s = 0;
    for (let i = 0; i < n; i++) s += yearData.monthly[i];
    return s;
  }

  // «Бюджет Дніпровської міської територіальної громади» -> «Дніпровська міська громада»
  function shortName(name) {
    if (name === 'Бюджет міста Києва') return 'м. Київ';
    const m = /^Бюджет\s+(.+?)\s+територіальної громади$/.exec(name);
    if (m) return m[1].split(' ').map((w) => w.replace(/ьої$/, 'я').replace(/ої$/, 'а')).join(' ') + ' громада';
    return name.replace(/^Бюджет\s+/, '');
  }

  function mount(root) {
    const dataUrl = root.dataset.data || 'data/media.json';
    const geoUrl = root.dataset.geo || 'data/ua-regions.geo.json';
    const recUrl = root.dataset.recipients || dataUrl.replace(/media\.json(\?.*)?$/, 'recipients.json');
    const stUrl = dataUrl.replace(/media\.json(\?.*)?$/, 'state.json');
    const recStUrl = dataUrl.replace(/media\.json(\?.*)?$/, 'recipients-state.json');
    const covUrl = dataUrl.replace(/media\.json(\?.*)?$/, 'coverage.json');
    const opt = (u) => fetch(u).then((r) => (r.ok ? r.json() : null)).catch(() => null);
    root.classList.add('pmw');
    rc(root, el('p', { class: 'pmw-muted' }, 'Завантаження даних…'));
    Promise.all([fetch(dataUrl).then((r) => r.json()), fetch(geoUrl).then((r) => r.json()),
      opt(recUrl), opt(stUrl), opt(recStUrl), opt(covUrl)])
      .then(([data, geo, rec, st, recSt, cov]) => build(root, data, geo, rec, st, recSt, cov))
      .catch((e) => { rc(root, el('p', { class: 'pmw-err' }, 'Не вдалося завантажити дані віджета.')); console.error(e); });
  }

  function build(root, data, geo, recLocal, st, recSt, cov) {
    const years = data.years.slice().sort();
    const SRC = ['0830', 'coverage', 'prozorro'];
    const srcFromUrl = () => { try { const v = new URLSearchParams(location.search).get('src'); return SRC.includes(v) ? v : '0830'; } catch (e) { return '0830'; } };
    const state = { year: years[years.length - 1], region: null, budget: null, org: null, level: 'local', cov: null, covAll: false, src: srcFromUrl(), covQ: '', covKind: '' };
    const show0830 = () => state.src === '0830', showOther = () => state.src !== '0830';
    const showCov = () => state.src === 'coverage', showPz = () => state.src === 'prozorro';
    function setSrc(v) {
      state.src = v;
      try { const u = new URL(location.href); if (v === '0830') u.searchParams.delete('src'); else u.searchParams.set('src', v); history.replaceState(null, '', u); } catch (e) { /* поза браузером */ }
      render();
    }
    let rec = recLocal, orgs = rec ? rec.orgs : [], orgByE = new Map(orgs.map((o) => [o.edrpou, o]));
    const CAT = (recLocal || recSt || {}).categories || {};
    const isState = () => state.level === 'state';
    const programs = st ? st.programs : [];
    const progByCode = new Map(programs.map((p) => [p.code, p]));
    // Коротка назва програми; програми з різними кодами (до і після реорганізації 2026 року) об'єднуються за нею
    const PROG_LABELS = [
      [/суспільн/i, 'Суспільне (НСТУ)'],
      [/JICA/i, 'Обладнання для Суспільного (грант JICA)'],
      [/виробництво та трансляц|збирання, обробка/i, 'Марафон «Єдині новини», Укрінформ, іномовлення'],
      [/контролю у сфері/i, 'Нацрада з питань телебачення і радіомовлення'],
      [/Верховної Ради/i, 'Парламентське мовлення (телеканал «Рада», «Голос України»)'],
      [/Урядовий кур/i, 'Газета «Урядовий кур\u2019єр»'],
      [/творчих спілок/i, 'Творчі спілки та друковані медіа'],
      [/у сфері телебачення і радіомовлення/i, 'Апарат Держкомтелерадіо'],
      [/у сфері культури/i, 'Апарат Мінкультури'],
      [/суверенітет/i, 'Інформаційний суверенітет, мови корінних народів'],
    ];
    const progLabel = (p) => { for (const [rx, l] of PROG_LABELS) if (rx.test(p.name)) return l; return p.name; };
    const groups = new Map();
    programs.forEach((p) => { const l = progLabel(p); if (!groups.has(l)) groups.set(l, []); groups.get(l).push(p); });
    const codeLabel = new Map(programs.map((p) => [p.code, progLabel(p)]));
    const selProgs = () => (state.budget && groups.get(state.budget)) || programs;
    function setLevel(lv) {
      state.level = lv; state.region = null; state.budget = null; state.org = null; state.showAll = false; state.rankAll = false; state.covAll = false;
      rec = lv === 'state' ? recSt : recLocal; orgs = rec ? rec.orgs : []; orgByE = new Map(orgs.map((o) => [o.edrpou, o]));
      render();
    }
    const budgets = data.budgets;
    const stubs = (data.noSpend || []).map(([code, name, region, kind]) => ({ code, name, region, kind, years: {}, none: true }));
    const byCode = new Map(budgets.concat(stubs).map((b) => [b.code, b]));
    const regionNames = Array.from(new Set(budgets.map((b) => b.region))).sort((a, b) => a.localeCompare(b, 'uk'));

    const lastMonth = (y) => Number(((isState() ? st : data).lastMonth || {})[y] || 12);
    const periodLabel = (y) => lastMonth(y) >= 12 ? y + ' рік' : 'січень–' + MONTHS_GEN[lastMonth(y) - 1] + ' ' + y;
    const scoped = () => budgets.filter((b) => !state.region || b.region === state.region);
    const total = (list, y, upto) => list.reduce((a, b) => a + sumMonths(b.years[y], upto), 0);
    const regionTotals = (y, upto) => {
      const m = new Map(regionNames.map((r) => [r, 0]));
      budgets.forEach((b) => m.set(b.region, m.get(b.region) + sumMonths(b.years[y], upto)));
      return m;
    };

    // ---------- каркас ----------
    rc(root);
    const lead = el('p', { class: 'pmw-lead' });
    const yearSeg = el('div', { class: 'pmw-seg', role: 'group', 'aria-label': 'Рік' },
      years.map((y) => el('button', { 'data-year': y, onclick: () => { state.year = y; render(); } }, lastMonth(y) >= 12 ? y : y + ' (січ–' + MONTHS[lastMonth(y) - 1] + ')')));
    const chipBox = el('span');
    const levelSeg = el('div', { class: 'pmw-seg', role: 'group', 'aria-label': 'Бюджет' },
      el('button', { 'data-level': 'local', onclick: () => setLevel('local') }, 'Місцеві бюджети'),
      st ? el('button', { 'data-level': 'state', onclick: () => setLevel('state') }, 'Державний бюджет') : null);
    const dlBtn = el('button', { class: 'pmw-btn', onclick: downloadCsv }, 'Завантажити CSV');
    const srcSeg = el('div', { class: 'pmw-seg pmw-srcseg pmw-tabs', role: 'tablist', 'aria-label': 'Що показати' },
      el('button', { 'data-src': '0830', role: 'tab', onclick: () => setSrc('0830') }, 'Видатки на медіа'),
      el('button', { 'data-src': 'coverage', role: 'tab', onclick: () => setSrc('coverage') }, 'Оплата медіа з інших статей'),
      el('button', { 'data-src': 'prozorro', role: 'tab', onclick: () => setSrc('prozorro') }, 'Договори в Prozorro'));
    const srcNote = el('p', { class: 'pmw-note pmw-srcnote' });
    const titleH = el('h2');
    const subP = el('p', { class: 'pmw-muted' });
    const sub0830 = 'Гроші, які бюджети самі обліковують як видатки на медіа (код 0830 «Медіа»), — фактично витрачені, а не заплановані. Дані порталу «Відкритий бюджет», оновлено ' + new Date(data.generatedAt).toLocaleDateString('uk-UA') + '.' + (data.verification ? ' Підсумки звірено зі зведеним звітом Казначейства про виконання місцевих бюджетів.' : '');
    const SRC_TEXT = {
      '0830': ['Скільки бюджети витрачають на медіа', null],
      coverage: ['Як влада платить медіа з інших статей', 'Ради, адміністрації й міністерства часто платять редакціям за «висвітлення діяльності», публікації, ефіри й рекламу не з видатків на медіа, а зі своїх витрат на утримання апарату. Ці гроші в офіційну суму «видатків на медіа» не потрапляють, тому показуємо їх окремо — за казначейськими платежами (Є-Data).'],
      prozorro: ['Договори на медійні послуги в Prozorro', 'Тут видно ще й тих замовників, яких немає в казначейських даних: комунальні й державні підприємства, університети, лікарні, заклади культури. Рахуємо лише виконані договори й суми, фактично сплачені за ними (за звітом замовника про виконання); діючі договори показуємо окремо, без суми.'],
    };
    const srcHelp = el('details', { class: 'pmw-srchelp' }, el('summary', null, 'Чому три вкладки і чому їхні суми не можна додавати?'),
      el('p', null, 'Бюджет обліковує гроші за власною системою кодів. «Видатки на медіа» — це те, що бюджет сам позначив як витрати на медіа (код 0830 «Медіа»). Але влада платить медіа й з інших статей — переважно з витрат на роботу апарату, — і такі платежі видно лише в казначейських даних. Договори в Prozorro — це інша система, закупівлі: частину договорів оплачують із тих самих бюджетних грошей, що вже є на перших двох вкладках, а частину — з власних коштів комунальних і державних підприємств.'),
      el('p', null, 'Тому кожна вкладка — окремий погляд на гроші, а не частина однієї суми. Скласти їх означало б порахувати ті самі гривні двічі. Детально — у ', el('a', { href: 'methodology/#4.4' }, 'методології'), '.'));
    root.append(
      el('div', null, titleH, subP),
      lead,
      el('div', { class: 'pmw-controls' }, srcSeg),
      srcNote, srcHelp,
      el('div', { class: 'pmw-controls' }, levelSeg, yearSeg, chipBox, dlBtn)
    );

    const mapBox = el('div', { class: 'pmw-chart pmw-map' });
    const mapTitle = el('h3');
    const mapNote = el('p', { class: 'pmw-muted' });
    const mapModeSeg = el('div', { class: 'pmw-seg', role: 'group', 'aria-label': 'Рівень карти' },
      el('button', { 'data-mode': 'regions', onclick: () => { state.mapMode = 'regions'; renderMap(); } }, 'Області'),
      el('button', { 'data-mode': 'hromady', onclick: () => { state.mapMode = 'hromady'; renderMap(); } }, 'Громади'));
    let hromGeo = null, hromLoading = false;
    const legend = el('div', { class: 'pmw-legend' });
    const rankTitle = el('h3');
    const rankNote = el('p', { class: 'pmw-muted' });
    const rankBox = el('div', { class: 'pmw-chart pmw-rank' });
    const stTitle = el('h3');
    const stNote = el('p', { class: 'pmw-muted' });
    const stBox = el('div', { class: 'pmw-table-wrap' });
    const stCard = el('section', { class: 'pmw-card', hidden: '' }, stTitle, stNote, stBox);
    root.append(stCard);
    const localGrid = el('div', { class: 'pmw-grid' },
      el('section', { class: 'pmw-card' }, mapTitle, mapModeSeg, mapNote, mapBox, legend),
      el('section', { class: 'pmw-card' }, rankTitle, rankNote, rankBox)
    );
    root.append(localGrid);

    // хто отримує гроші
    const recTitle = el('h3');
    const recNote = el('p', { class: 'pmw-muted' });
    const recBox = el('div', { class: 'pmw-rec' });
    const orgBox = el('div', { class: 'pmw-org' });
    const recCard = el('section', { class: 'pmw-card', id: 'pmw-recipients' }, recTitle, recNote, recBox, orgBox);
    if (recLocal || recSt) root.append(recCard);
    const covTitle = el('h3');
    const covNote = el('p', { class: 'pmw-muted' });
    const covBox = el('div', { class: 'pmw-rec' });
    const covOrgBox = el('div', { class: 'pmw-org' });
    const covWarn = el('p', { class: 'pmw-callout', hidden: '' }, el('b', null, 'Дані неповні. '), 'Перевірка показала, що джерело (Є-Data) часом віддавало неповні відповіді, тож частини платежів тут немає. Ми повільно перезбираємо розділ, перевіряючи кожен день двічі. Відсутність громади чи суми тут не означає, що вона не платила медіа — дивіться також договори в Prozorro.');
    const covCard = el('section', { class: 'pmw-card', id: 'pmw-coverage' }, covTitle, covWarn, covNote, covBox, covOrgBox);
    if (cov) root.append(covCard);

    // пошук
    const input = el('input', { type: 'search', placeholder: 'Знайдіть громаду, район або область…', 'aria-label': 'Пошук бюджету', autocomplete: 'off' });
    const sugg = el('ul', { class: 'pmw-suggest', role: 'listbox', hidden: '' });
    const budgetBox = el('div', { class: 'pmw-budget' });
    const searchCard = el('section', { class: 'pmw-card' },
      el('h3', null, 'Пошук громади'),
      el('div', { class: 'pmw-search' }, input, sugg),
      budgetBox);
    root.append(searchCard);

    const monthsTitle = el('h3');
    const monthsBox = el('div', { class: 'pmw-chart pmw-months' });
    const monthsLegend = el('div', { class: 'pmw-legend' });
    const monthsCard = el('section', { class: 'pmw-card' }, monthsTitle, el('p', { class: 'pmw-muted' }, 'Помісячні видатки, млн грн. Грудень зазвичай найбільший: наприкінці року доплачують дотації.'), monthsBox, monthsLegend);
    root.append(monthsCard);

    root.append(el('details', null, el('summary', null, 'Технічні деталі джерел і розрахунків'),
      el('p', null, 'Джерело: публічне API порталу «Відкритий бюджет» Міністерства фінансів (api.openbudget.gov.ua, метод localBudgetData: видатки за програмною класифікацією, щомісячно). Ураховано всі чинні місцеві бюджети: обласні, районні, бюджети територіальних громад і бюджет міста Києва; разом загальний і спеціальний фонди. Відібрано видатки за функціональною класифікацією 0830 «Медіа» (програми 8410 «Фінансова підтримка медіа», 8420 «Інші заходи у сфері медіа»).'),
      el('p', null, 'Перевірка: після кожного оновлення загальні суми за кожен місяць автоматично звіряються з незалежним джерелом — зведеним звітом Казначейства про виконання місцевих бюджетів (розбіжність понад 0,5% зупиняє оновлення). Також перевіряється узгодженість даних кожного бюджету та порівняння з попередньою версією: закриті роки не можуть непомітно змінитися.'),
      el('p', null, 'Державний бюджет: виконання за бюджетними програмами (КПКВК) зі зведеного звіту Казначейства (api.openbudget.gov.ua, generalData), відібрано програми з функціональною класифікацією 0830 «Медіа» за довідником програмної класифікації. Сума програм щоразу звіряється з рядком 0830 держбюджету. Отримувачів видно з казначейських платежів Є-Data за цими програмами.'),
      el('p', null, 'Оплата висвітлення діяльності: казначейські платежі Є-Data з адміністративних програм місцевих бюджетів (коди 0150, 0160, 0180 рад, виконкомів і управлінь), відібрані за текстом призначення (висвітлення діяльності, публікації, ефір, розміщення інформації в ЗМІ, реклама) і статтею витрат 2240/2210; правові бази, програмне забезпечення, передплата, рекламні щити й навчання відсіяні. Ці суми не входять у видатки за кодом 0830.'),
      el('p', null, 'Хто отримує гроші: казначейські платежі з порталу Є-Data (spending.gov.ua) за програмами 8410 і 8420 місцевих бюджетів. Якщо платить сам медійний заклад (комунальне медіа з казначейським рахунком), він показаний як отримувач фінансування, а його платежі розкладено на категорії за текстом призначення. Якщо платить орган влади (рада, адміністрація, департамент), отримувач показаний як надавач медійних послуг. Прив’язку до Атласу медіа зроблено за ЄДРПОУ. Зарплати окремих людей у казначейських даних не видно, лише загальний фонд оплати праці. Платежі фізичним особам показано так, як їх публікує Казначейство, з іменами та призначенням платежу. За 2025 рік платежі Є-Data покривають 98% видатків за звітами бюджетів; найбільша прогалина — Донецька область (51%), де частина громад працює з релокації.'),
      el('p', null, 'Суми за область — це сума всіх місцевих бюджетів на її території. Поточний рік неповний, тому зміна рахується порівняно з тими самими місяцями попереднього року. Видатки на висвітлення діяльності, які розпорядники оплачують з власних адміністративних програм, сюди не входять. Даних щодо тимчасово окупованих АР Крим і Севастополя немає; дані Луганської області відсутні або неповні.')));

    // ---------- події пошуку ----------
    let active = -1, items = [];
    const norm = (s) => s.toLowerCase().replace(/[’'ʼ`]/g, '');
    const searchIndex = budgets.concat(stubs).map((b) => ({ b, key: norm(b.name + ' ' + shortName(b.name) + ' ' + b.region) }));
    function showSuggest() {
      const q = norm(input.value.trim());
      rc(sugg);
      if (q.length < 2) { sugg.hidden = true; return; }
      const parts = q.split(/\s+/);
      items = searchIndex.filter((x) => parts.every((p) => x.key.includes(p))).slice(0, 12).map((x) => x.b);
      active = -1;
      if (!items.length) { sugg.append(el('li', { 'aria-disabled': 'true' }, 'Нічого не знайдено')); sugg.hidden = false; return; }
      items.forEach((b, i) => sugg.append(el('li', { role: 'option', id: 'pmw-o' + i, onmousedown: (e) => { e.preventDefault(); pick(b); } },
        el('span', null, shortName(b.name)), el('small', null, b.region + (b.none ? ' · без видатків' : '')))));
      sugg.hidden = false;
    }
    function pick(b) { state.budget = b.code; input.value = shortName(b.name); sugg.hidden = true; render(); budgetBox.scrollIntoView({ behavior: 'smooth', block: 'nearest' }); }
    input.addEventListener('input', showSuggest);
    input.addEventListener('blur', () => setTimeout(() => (sugg.hidden = true), 100));
    input.addEventListener('keydown', (e) => {
      if (sugg.hidden || !items.length) return;
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        active = (active + (e.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length;
        sugg.querySelectorAll('li').forEach((li, i) => li.setAttribute('aria-selected', String(i === active)));
      } else if (e.key === 'Enter' && active >= 0) { e.preventDefault(); pick(items[active]); }
      else if (e.key === 'Escape') sugg.hidden = true;
    });

    // ---------- рендер ----------
    function render() {
      root.dispatchEvent(new CustomEvent('pmw:render', { detail: { level: state.level, year: state.year, region: state.region, src: state.src } }));
      srcSeg.querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.src === state.src)));
      titleH.textContent = SRC_TEXT[state.src][0];
      subP.textContent = state.src === '0830' ? sub0830 : SRC_TEXT[state.src][1];
      srcNote.hidden = true;
      lead.hidden = !show0830(); monthsCard.hidden = !show0830(); dlBtn.hidden = !show0830();
      yearSeg.querySelectorAll('button').forEach((b) => {
        b.setAttribute('aria-pressed', String(b.dataset.year === state.year));
        const y = b.dataset.year; b.textContent = lastMonth(y) >= 12 ? y : y + ' (січ–' + MONTHS[lastMonth(y) - 1] + ')';
      });
      levelSeg.querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.level === state.level)));
      localGrid.hidden = isState() || !show0830(); searchCard.hidden = isState(); stCard.hidden = !isState() || !show0830(); covCard.hidden = isState() || !cov || !showCov();
      recCard.hidden = !rec || !show0830();
      rc(chipBox);
      if (isState() && state.budget) chipBox.append(el('span', { class: 'pmw-chip' }, state.budget,
        el('button', { 'aria-label': 'Скинути програму', onclick: () => { state.budget = null; render(); } }, '×')));
      if (isState()) {
        if (state.org && !scopeOrgs().some((o) => o.edrpou === state.org)) state.org = null;
        renderStateLead(); renderState(); renderMonths(); if (rec) { renderRecipients(); renderOrg(); }
        return;
      }
      if (state.region) chipBox.append(el('span', { class: 'pmw-chip' }, state.region === 'м. Київ' ? 'м. Київ' : state.region + ' область',
        el('button', { 'aria-label': 'Скинути область', onclick: () => { state.region = null; render(); } }, '×')));
      if (state.org && !scopeOrgs().some((o) => o.edrpou === state.org)) state.org = null;
      renderLead(); renderMap(); renderRank(); renderBudget(); renderMonths(); if (rec) { renderRecipients(); renderOrg(); } if (cov) { renderCoverage(); renderCovOrg(); }
    }

    const progFact = (p, y, upto) => sumMonths(p.years[y], upto);
    function renderStateLead() {
      const y = state.year, L = lastMonth(y), prevY = String(Number(y) - 1);
      const list = selProgs();
      const cur = d3.sum(list, (p) => progFact(p, y));
      rc(lead, 'За ' + periodLabel(y) + ' державний бюджет витратив на медіа' + (state.budget ? ' за напрямом «' + state.budget + '»' : '') + ' ', el('b', null, fmtM(cur) + ' млн грн'), '.');
      const prev = d3.sum(list, (p) => progFact(p, prevY, L));
      if (prev > 0) { const ch = (cur / prev - 1) * 100; lead.append(' Це ', el('b', { class: ch >= 0 ? 'pmw-up' : 'pmw-down' }, fmtPct(ch)), ' порівняно з ' + (L >= 12 ? prevY + ' роком' : 'тими самими місяцями ' + prevY + ' року') + ' (' + fmtM(prev) + ' млн).'); }
      if (!state.budget) {
        const loc = total(budgets, y, Math.min(L, Number(data.lastMonth[y] || 12)));
        if (loc > 0 && Number(data.lastMonth[y] || 0) === L) lead.append(' Це в ', el('b', null, (cur / loc).toLocaleString('uk-UA', { maximumFractionDigits: 1 }) + ' раза'), ' більше, ніж усі місцеві бюджети разом (' + fmtM(loc) + ' млн).');
      }
    }
    function renderState() {
      const y = state.year, L = lastMonth(y), prevY = String(Number(y) - 1);
      stTitle.textContent = 'На що держбюджет витрачає гроші на медіа, млн грн';
      stNote.textContent = periodLabel(y) + '. Бюджетні програми з функціональною класифікацією 0830 «Медіа». Натисніть на рядок, щоб побачити, хто отримує гроші.' + (st.verification && st.verification.length ? ' Сума програм звірена з рядком 0830 держбюджету у зведеному звіті Казначейства.' : '');
      const rows = Array.from(groups.entries()).map(([label, ps]) => ({
        label, ps, v: d3.sum(ps, (p) => progFact(p, y)), prev: d3.sum(ps, (p) => progFact(p, prevY, L)),
        plan: d3.sum(ps, (p) => (p.years[y] || {}).plan || 0) })).filter((r) => r.v || r.plan).sort((a, b) => b.v - a.v);
      const max = d3.max(rows, (r) => Math.max(r.v, r.plan)) || 1;
      const tot = d3.sum(rows, (r) => r.v) || 1;
      const box = el('div', { class: 'pmw-bars' });
      rows.forEach((r) => {
        const ch = r.prev > 0 ? (r.v / r.prev - 1) * 100 : null;
        const fact = el('i', { class: 'pmw-bar-fact' }); fact.style.width = (r.v / max * 100) + '%';
        const plan = el('i', { class: 'pmw-bar-plan' }); plan.style.width = (r.plan / max * 100) + '%';
        const row = el('button', { class: 'pmw-barrow' + (state.budget === r.label ? ' on' : ''), 'aria-pressed': String(state.budget === r.label),
          onclick: () => { state.budget = state.budget === r.label ? null : r.label; state.org = null; render(); } },
          el('span', { class: 'pmw-barlabel' }, r.label, el('small', null, 'КПКВК ' + r.ps.map((p) => p.code).join(', '))),
          el('span', { class: 'pmw-bartrack' }, plan, fact),
          el('span', { class: 'pmw-barval' }, el('b', null, fmtM(r.v)), el('small', null, Math.round(r.v / tot * 100) + '%' + (ch == null ? '' : ' · ' + fmtPct(ch)))));
        box.append(row);
      });
      const lg = el('div', { class: 'pmw-legend' });
      const s1 = el('i', { class: 'pmw-sw' }); s1.style.background = 'var(--pmw-accent)';
      const s2 = el('i', { class: 'pmw-sw' }); s2.style.background = 'var(--pmw-line)';
      lg.append(el('span', null, s1, 'виконано за ' + periodLabel(y)), el('span', null, s2, 'річний план зі змінами' + (lastMonth(y) < 12 ? ' (на весь рік, тож виконання за неповний рік природно менше)' : '')), el('span', null, '% — частка від усіх видатків держбюджету на медіа; зміна — до ' + (L >= 12 ? prevY + ' року' : 'того самого періоду ' + prevY + ' року')));
      rc(stBox, box, lg, el('p', { class: 'pmw-note' }, 'Першоджерело: ', el('a', { href: obStateUrl(y), target: '_blank', rel: 'noopener' }, 'звіт Казначейства про виконання держбюджету за програмами, ' + y + ' (CSV, «Відкритий бюджет»)'), '.'));
    }

    function renderLead() {
      const y = state.year, L = lastMonth(y), prevY = String(Number(y) - 1);
      const list = scoped();
      const cur = total(list, y);
      const where = state.region ? (state.region === 'м. Київ' ? 'бюджет Києва витратив' : 'місцеві бюджети ' + state.region.replace(/а$/, 'ої') + ' області витратили') : 'місцеві бюджети України витратили';
      rc(lead, 'За ' + periodLabel(y) + ' ' + where + ' на медіа ', el('b', null, fmtM(cur) + ' млн грн'), '.');
      if (years.includes(prevY)) {
        const prev = total(list, prevY, L);
        if (prev > 0) {
          const ch = (cur / prev - 1) * 100;
          lead.append(' Це ', el('b', { class: ch >= 0 ? 'pmw-up' : 'pmw-down' }, fmtPct(ch)), ' порівняно з ' + (L >= 12 ? prevY + ' роком' : 'тими самими місяцями ' + prevY + ' року') + ' (' + fmtM(prev) + ' млн).');
        }
      }
      if (!state.region) {
        const rt = Array.from(regionTotals(y)).sort((a, b) => b[1] - a[1]);
        if (rt.length && cur > 0) lead.append(' Найбільше витрачає ' + (rt[0][0] === 'м. Київ' ? 'Київ' : rt[0][0] + ' область') + ': ', el('b', null, Math.round(rt[0][1] / cur * 100) + '%'), ' усієї суми.');
      }
    }

    function renderHromady() {
      const y = state.year;
      mapTitle.textContent = 'Карта громад: видатки на медіа, ' + periodLabel(y);
      mapNote.textContent = 'Видатки бюджету кожної громади за кодом 0830 (у великих містах разом із бюджетами районів міста). Обласні й районні бюджети не мають території громади й на цій карті не показані. Натисніть на громаду, щоб побачити її бюджет.' + (state.region ? ' Показано: ' + (state.region === 'м. Київ' ? 'м. Київ' : state.region + ' область') + '.' : '');
      if (!hromGeo) {
        rc(mapBox, el('p', { class: 'pmw-muted' }, 'Завантаження меж громад…'));
        if (!hromLoading && window.topojson) {
          hromLoading = true;
          const base = (root.dataset.data || 'data/media.json').replace(/media\.json(\?.*)?$/, '');
          fetch(base + 'hromady.topo.json').then((r) => r.json()).then((t) => { hromGeo = topojson.feature(t, t.objects.hromady); renderHromady(); })
            .catch(() => rc(mapBox, el('p', { class: 'pmw-err' }, 'Не вдалося завантажити межі громад.')));
        }
        return;
      }
      const val = (f) => (f.properties.b ? f.properties.b.split(',') : []).reduce((a, c) => a + (byCode.get(c) ? sumMonths(byCode.get(c).years[y]) : 0), 0);
      const reg = (f) => { const c = (f.properties.b || '').split(',')[0]; return c && byCode.get(c) ? byCode.get(c).region : null; };
      const feats = hromGeo.features.filter((f) => !state.region || reg(f) === state.region);
      const fc = { type: 'FeatureCollection', features: feats };
      const w = mapBox.clientWidth || 600, h = Math.max(240, Math.round(w * (state.region ? 0.8 : 0.66)));
      rc(mapBox);
      const proj = d3.geoMercator().fitSize([w, h], fc);
      const path = d3.geoPath(proj);
      const vals = feats.map(val);
      const op = d3.scaleLog().domain([1e4, Math.max(d3.max(vals) || 1, 1e6)]).range([0.12, 1]).clamp(true);
      const svg = d3.select(mapBox).append('svg').attr('width', w).attr('height', h).attr('role', 'img').attr('aria-label', 'Карта видатків громад на медіа, ' + periodLabel(y));
      const tip = d3.select(mapBox).append('div').attr('class', 'pmw-tip').style('display', 'none');
      svg.append('g').selectAll('path').data(feats).join('path').attr('d', path)
        .style('fill', (f) => (val(f) > 0 ? 'var(--pmw-accent)' : 'var(--pmw-bg)')).style('fill-opacity', (f) => (val(f) > 0 ? op(val(f)) : 1))
        .style('stroke', (f) => (state.budget && (f.properties.b || '').split(',').includes(state.budget) ? 'var(--pmw-fg)' : 'var(--pmw-line)'))
        .style('stroke-width', (f) => (state.budget && (f.properties.b || '').split(',').includes(state.budget) ? 2 : 0.4)).style('cursor', 'pointer')
        .on('mousemove', (ev, f) => {
          const box = mapBox.getBoundingClientRect(), v = val(f);
          tip.style('display', 'block').html('');
          tip.append('b').text(f.properties.n);
          tip.append('span').text((reg(f) || '') + ' · ' + (v ? fmtMoney(v) : 'видатків на медіа немає'));
          let x = ev.clientX - box.left + 12; const tw = tip.node().offsetWidth; if (x + tw > w) x = x - tw - 24;
          tip.style('left', Math.max(0, x) + 'px').style('top', (ev.clientY - box.top + 12) + 'px');
        })
        .on('mouseleave', () => tip.style('display', 'none'))
        .on('click', (ev, f) => { const c = (f.properties.b || '').split(',')[0]; const b = c && byCode.get(c); if (b) pick(b); });
      rc(legend);
      [[1e4, 'до 10 тис.'], [1e5, '0,1 млн'], [1e6, '1 млн+']].forEach(([v, t]) => { const sw = el('i', { class: 'pmw-sw' }); sw.style.background = 'var(--pmw-accent)'; sw.style.opacity = op(v); legend.append(el('span', null, sw, t)); });
      const sw = el('i', { class: 'pmw-sw' }); sw.style.background = 'var(--pmw-bg)'; sw.style.border = '1px solid var(--pmw-line)';
      legend.append(el('span', null, sw, 'немає видатків'), el('span', null, 'Межі: © учасники OpenStreetMap (ODbL), реєстр КАТОТТГ'));
    }

    function colorOpacity(max) { return d3.scaleLog().domain([1e5, Math.max(max, 1e6)]).range([0.12, 1]).clamp(true); }

    function renderMap() {
      mapModeSeg.querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.mode === (state.mapMode || 'regions'))));
      if (state.mapMode === 'hromady') return renderHromady();
      mapTitle.textContent = 'Карта: видатки за областями, млн грн';
      mapNote.textContent = 'Натисніть на область, щоб побачити її громади. Київ позначено кружком.';
      const y = state.year, rt = regionTotals(y);
      const w = mapBox.clientWidth || 600, h = Math.max(240, Math.round(w * 0.66));
      rc(mapBox);
      const proj = d3.geoMercator().fitSize([w, h], geo);
      const path = d3.geoPath(proj);
      const op = colorOpacity(d3.max(Array.from(rt.values())) || 1);
      const svg = d3.select(mapBox).append('svg').attr('width', w).attr('height', h).attr('role', 'img').attr('aria-label', 'Карта видатків на медіа за областями, ' + periodLabel(y));
      const tip = d3.select(mapBox).append('div').attr('class', 'pmw-tip').style('display', 'none');
      const show = (ev, name) => {
        const v = rt.get(name), box = mapBox.getBoundingClientRect();
        tip.style('display', 'block').html('');
        tip.append('b').text(name === 'м. Київ' ? 'м. Київ' : name + ' область');
        tip.append('span').text(v ? fmtMoney(v) : 'немає даних');
        let x = ev.clientX - box.left + 12; const tw = tip.node().offsetWidth; if (x + tw > w) x = x - tw - 24;
        tip.style('left', Math.max(0, x) + 'px').style('top', (ev.clientY - box.top + 12) + 'px');
      };
      const fill = (name) => (rt.get(name) > 0 ? 'var(--pmw-accent)' : 'var(--pmw-bg)');
      const fop = (name) => (rt.get(name) > 0 ? op(rt.get(name)) : 1);
      svg.append('g').selectAll('path').data(geo.features).join('path')
        .attr('d', path)
        .style('fill', (f) => fill(f.properties.name)).style('fill-opacity', (f) => fop(f.properties.name))
        .style('stroke', (f) => f.properties.name === state.region ? 'var(--pmw-fg)' : 'var(--pmw-line)')
        .style('stroke-width', (f) => f.properties.name === state.region ? 2 : 0.8)
        .style('cursor', (f) => rt.get(f.properties.name) > 0 ? 'pointer' : 'default')
        .on('mousemove', (ev, f) => show(ev, f.properties.name)).on('mouseleave', () => tip.style('display', 'none'))
        .on('click', (ev, f) => { if (rt.get(f.properties.name) > 0) { state.region = state.region === f.properties.name ? null : f.properties.name; state.budget = null; render(); } });
      const lab = svg.append('g').attr('pointer-events', 'none');
      geo.features.forEach((f) => {
        const v = rt.get(f.properties.name); if (!v) return;
        let [x, yy] = path.centroid(f); if (f.properties.name === 'Київська') yy += Math.max(14, w / 40);
        lab.append('text').attr('x', x).attr('y', yy).attr('text-anchor', 'middle').attr('dy', '0.35em')
          .style('font-size', w < 500 ? '9px' : '11px').style('font-variant-numeric', 'tabular-nums')
          .style('fill', fop(f.properties.name) > 0.6 ? 'var(--pmw-bg)' : 'var(--pmw-fg)')
          .text(v >= 1e7 ? Math.round(v / 1e6) : fmtM(v));
      });
      const kv = rt.get('м. Київ');
      if (kv) {
        const [cx, cy] = proj(KYIV);
        svg.append('circle').attr('cx', cx).attr('cy', cy).attr('r', Math.max(6, w / 90))
          .style('fill', 'var(--pmw-accent)').style('fill-opacity', op(kv))
          .style('stroke', 'var(--pmw-fg)').style('stroke-width', state.region === 'м. Київ' ? 3 : 1.5).style('cursor', 'pointer')
          .on('mousemove', (ev) => show(ev, 'м. Київ')).on('mouseleave', () => tip.style('display', 'none'))
          .on('click', () => { state.region = state.region === 'м. Київ' ? null : 'м. Київ'; state.budget = null; render(); });
        lab.append('text').attr('x', cx + Math.max(9, w / 70)).attr('y', cy - 8).style('font-size', w < 500 ? '10px' : '12px').style('font-weight', 600).style('fill', 'var(--pmw-fg)').text('Київ ' + Math.round(kv / 1e6));
      }
      rc(legend);
      [[1e5, 'до 0,1 млн'], [1e6, '1 млн'], [1e7, '10 млн'], [1e8, '100 млн+']].forEach(([v, t]) => {
        const sw = el('i', { class: 'pmw-sw' }); sw.style.background = 'var(--pmw-accent)'; sw.style.opacity = op(v);
        legend.append(el('span', null, sw, t));
      });
      const sw = el('i', { class: 'pmw-sw' }); sw.style.background = 'var(--pmw-bg)'; sw.style.border = '1px solid var(--pmw-line)';
      legend.append(el('span', null, sw, 'немає даних'));
    }

    const RANK_TOP = 10, LIST_TOP = 5;
    // Кнопка «показати всі / згорнути»; після згортання повертає до початку списку
    function moreBtn(open, n, label, toggle, box) {
      return el('button', { class: 'pmw-btn pmw-more', 'aria-expanded': String(!!open), onclick: () => { toggle(); if (open && box) box.scrollIntoView({ behavior: 'smooth', block: 'start' }); } },
        open ? 'Згорнути ▴' : label + ' (' + n + ') ▾');
    }

    function renderRank() {
      const y = state.year, L = lastMonth(y), prevY = String(Number(y) - 1), hasPrev = years.includes(prevY);
      rc(rankBox);
      let rows;
      if (!state.region) {
        rankTitle.textContent = 'Рейтинг областей, млн грн';
        rankNote.textContent = periodLabel(y) + '. Натисніть на рядок, щоб відкрити громади області.';
        const cur = regionTotals(y), prev = hasPrev ? regionTotals(prevY, L) : null;
        rows = regionNames.map((r) => ({ key: r, name: r, v: cur.get(r), ch: prev && prev.get(r) > 0 ? (cur.get(r) / prev.get(r) - 1) * 100 : null }));
      } else {
        rankTitle.textContent = (state.region === 'м. Київ' ? 'м. Київ' : state.region + ' область') + ': бюджети, млн грн';
        rankNote.textContent = periodLabel(y) + '. Натисніть на рядок, щоб побачити деталі.';
        rows = scoped().map((b) => {
          const v = sumMonths(b.years[y]); const p = hasPrev ? sumMonths(b.years[prevY], L) : 0;
          return { key: b.code, name: shortName(b.name), v, ch: p > 0 ? (v / p - 1) * 100 : null };
        }).filter((r) => r.v > 0 || r.ch != null);
      }
      rows.sort((a, b) => b.v - a.v);
      const tbl = el('table', { class: 'pmw-table' },
        el('thead', null, el('tr', null, el('th', null, state.region ? 'Бюджет' : 'Область'), el('th', null, 'Млн грн'), el('th', null, hasPrev ? 'Зміна' : ''))),
        el('tbody', null, rows.slice(0, state.rankAll ? 1000 : RANK_TOP).map((r) => {
          const tr = el('tr', { class: 'pmw-click', tabindex: '0' },
            el('td', null, r.name),
            el('td', null, fmtM(r.v)),
            el('td', { class: r.ch == null ? '' : r.ch >= 0 ? 'pmw-up' : 'pmw-down' }, r.ch == null ? '—' : fmtPct(r.ch)));
          const go = () => { if (state.region) { state.budget = r.key; input.value = shortName(byCode.get(r.key).name); } else { state.region = r.key; state.budget = null; state.rankAll = false; state.showAll = false; } render(); };
          tr.addEventListener('click', go); tr.addEventListener('keydown', (e) => { if (e.key === 'Enter') go(); });
          return tr;
        })));
      if (!rows.length) rankBox.append(el('p', { class: 'pmw-muted' }, 'Видатків на медіа за цей період не знайдено.'));
      else rankBox.append(el('div', { class: 'pmw-table-wrap' }, tbl));
      if (rows.length > RANK_TOP) rankBox.append(moreBtn(state.rankAll, rows.length, state.region ? 'Усі бюджети' : 'Усі області', () => { state.rankAll = !state.rankAll; renderRank(); }, rankBox));
      if (hasPrev && L < 12) rankBox.append(el('p', { class: 'pmw-note' }, 'Зміна — порівняно з січнем–' + MONTHS_GEN[L - 1] + ' ' + prevY + ' року.'));
    }

    function orgTotal(o, y) { return (o.years[y] && o.years[y].total) || 0; }
    function scopeOrgs() {
      const b = state.budget;
      if (isState()) { if (!b) return orgs; const codes = new Set((groups.get(b) || []).map((p) => p.code)); return orgs.filter((o) => o.budgets.some((c) => codes.has(c))); }
      return orgs.filter((o) => b ? o.budgets.includes(b) : (!state.region || o.region === state.region));
    }
    function renderRecipients() {
      const y = state.year;
      const list = scopeOrgs().filter((o) => orgTotal(o, y) > 0).sort((a, b) => orgTotal(b, y) - orgTotal(a, y));
      const scopeName = isState() ? (state.budget ? state.budget : 'державний бюджет') : state.budget ? shortName(byCode.get(state.budget).name) : state.region ? (state.region === 'м. Київ' ? 'м. Київ' : state.region + ' область') : 'Україна';
      recTitle.textContent = 'Хто отримує гроші: ' + scopeName;
      const L = lastMonth(y);
      const upto = (o) => ((o.years[y] && o.years[y].monthly) || []).slice(0, L).reduce((x, v) => x + v, 0);
      const sum = d3.sum(list, (o) => orgTotal(o, y));
      const sumL = d3.sum(list, upto);
      const bud = isState() ? d3.sum(selProgs(), (p) => progFact(p, y)) : state.budget ? sumMonths((byCode.get(state.budget).years || {})[y]) : total(scoped(), y);
      const edLast = d3.max(list, (o) => ((o.years[y] && o.years[y].monthly) || []).length) || 0;
      const genDate = new Date(rec.generatedAt);
      const isCur = Number(y) === genDate.getUTCFullYear();
      const edPeriod = isCur ? y + ' рік, по ' + genDate.toLocaleDateString('uk-UA') : edLast >= 12 ? y + ' рік' : 'січень–' + MONTHS_GEN[Math.max(0, edLast - 1)] + ' ' + y;
      let note = edPeriod + (isState() ? '. Казначейські платежі за програмами держбюджету на медіа (Є-Data): ' : '. Казначейські платежі за програмами 8410 і 8420 (Є-Data): ') + fmtM(sum) + ' млн грн.';
      if (bud > 0) note += ' Звірка зі звітами бюджетів за ' + periodLabel(y) + ': платежі покривають ' + Math.round(sumL / bud * 100) + '% видатків.';
      if (edLast > L) note += ' Є-Data оновлюється щодня, тому тут уже є платежі за місяці, яких ще немає у звітах бюджетів.';
      recNote.textContent = note + ' Натисніть на організацію, щоб побачити, на що пішли гроші.';
      rc(recBox);
      if (!list.length) { recBox.append(el('p', { class: 'pmw-muted' }, 'Платежів за цей період не знайдено.')); return; }
      const max = orgTotal(list[0], y);
      const ul = el('div', { class: 'pmw-reclist' });
      list.slice(0, state.showAll ? 500 : LIST_TOP).forEach((o) => {
        const v = orgTotal(o, y);
        const bar = el('i', { class: 'pmw-recbar' }); bar.style.width = Math.max(1, v / max * 100) + '%';
        const row = el('button', { class: 'pmw-recrow' + (state.org === o.edrpou ? ' on' : ''), onclick: () => { state.org = state.org === o.edrpou ? null : o.edrpou; renderRecipients(); renderOrg(); orgBox.scrollIntoView({ behavior: 'smooth', block: 'nearest' }); } },
          el('span', { class: 'pmw-recname' }, o.name, el('small', null, ({ media: 'медіа', payer: 'платник за програмами медіа', service: 'надавач медійних послуг' }[o.role] || '') + (isState() ? ' · ' + (codeLabel.get(o.budget) || o.budget) : o.region ? ' · ' + o.region : ''))),
          el('span', { class: 'pmw-recval' }, fmtMoney(v)), bar);
        ul.append(row);
      });
      recBox.append(ul);
      if (list.length > LIST_TOP) recBox.append(moreBtn(state.showAll, list.length, 'Усі отримувачі', () => { state.showAll = !state.showAll; renderRecipients(); }, recBox));
    }
    function renderOrg() {
      rc(orgBox);
      const o = state.org && orgByE.get(state.org);
      if (!o) return;
      const y = state.year;
      orgBox.append(el('div', null, el('h3', null, o.name), el('p', { class: 'pmw-muted' }, (o.masked ? 'ФОП або фізична особа (код приховано Казначейством)' : 'ЄДРПОУ ' + o.edrpou) + (o.budgetName ? ' · ' + shortName(o.budgetName) : '') + (o.region ? ' · ' + o.region : ''))));
      const atl = o.atlas.filter((a, i, arr) => arr.findIndex((b) => b.url === a.url) === i);
      if (atl.length) orgBox.append(el('p', null, 'В Атласі медіа: ', ...atl.map((a, i) => [i ? ', ' : '', el('a', { href: a.url, target: '_blank', rel: 'noopener' }, a.name || 'картка медіа'), a.city ? ' (' + a.city + ')' : '']).flat()));
      const k = el('div', { class: 'pmw-kpis' });
      years.forEach((yy) => { if (o.years[yy]) { const n = o.years[yy].monthly.length; const gd = new Date(rec.generatedAt); k.append(el('div', { class: 'pmw-kpi' }, el('span', null, Number(yy) === gd.getUTCFullYear() ? yy + ', по ' + gd.toLocaleDateString('uk-UA') : n >= 12 ? yy + ' рік' : 'січень–' + MONTHS_GEN[n - 1] + ' ' + yy), el('b', null, fmtMoney(o.years[yy].total)))); } });
      orgBox.append(k);
      const yd = o.years[y];
      const dataBase = (root.dataset.data || 'data/media.json').replace(/media\.json(\?.*)?$/, '');
      const payP = o.detail ? fetch(dataBase + 'orgs/' + o.detail + '.json').then((r) => r.json()).catch(() => null) : Promise.resolve(null);
      const self = (o.name || '').toLowerCase();
      if (yd) {
        // «На що витрачено» за обраний рік; рядок розкривається до контрагентів, контрагент — до платежів
        const cats = Object.entries(yd.cats).sort((a, b) => b[1] - a[1]);
        const t = yd.total || 1;
        const tb = el('tbody');
        const caret = (open) => el('span', { class: 'pmw-caret', 'aria-hidden': 'true' }, open ? '▾' : '▸');
        const payRows = (list) => el('table', { class: 'pmw-table pmw-paytable pmw-nested' }, el('tbody', null, list.slice(0, 200).map((p) => {
          const u = edataUrl(p[0], p[7], p[8]);
          return el('tr', null, el('td', null, new Date(p[0]).toLocaleDateString('uk-UA'), u ? el('div', null, el('a', { href: u, class: 'pmw-src', 'data-id': p[6] || '', target: '_blank', rel: 'noopener', title: 'Показати запис Казначейства (живий запит до Є-Data)' }, 'джерело')) : null),
            el('td', null, el('div', { class: 'pmw-muted' }, p[5])), el('td', null, fmtMoney(p[2])));
        }), list.length > 200 ? el('tr', null, el('td', { colspan: '3', class: 'pmw-muted' }, 'Показано 200 з ' + list.length + ' платежів; решту знайдете в пошуку платежів нижче.')) : null));
        const openCat = (tr, label, v) => {
          const nx = tr.nextElementSibling;
          if (nx && nx.classList.contains('pmw-detrow')) { nx.remove(); tr.setAttribute('aria-expanded', 'false'); tr.firstChild.firstChild.replaceWith(caret(false)); return; }
          tr.setAttribute('aria-expanded', 'true'); tr.firstChild.firstChild.replaceWith(caret(true));
          const box = el('div', { class: 'pmw-det' }, el('p', { class: 'pmw-muted' }, 'Завантаження платежів…'));
          tr.after(el('tr', { class: 'pmw-detrow' }, el('td', { colspan: '3' }, box)));
          payP.then((d) => {
            if (!d) { rc(box, el('p', { class: 'pmw-muted' }, 'Платежі цієї організації недоступні.')); return; }
            const rows = d.payments.filter((p) => p[0].startsWith(y) && p[4] === label);
            const by = new Map();
            rows.forEach((p) => { const k = (o.role === 'service' && (p[1] || '').toLowerCase() === self) ? '—' : p[1]; if (!by.has(k)) by.set(k, []); by.get(k).push(p); });
            const groups = Array.from(by.entries()).map(([k, ps]) => ({ k, ps, s: ps.reduce((a, p) => a + p[2], 0) })).sort((a, b) => b.s - a.s);
            const sumRows = groups.reduce((a, g) => a + g.s, 0);
            const inner = el('tbody');
            groups.forEach((g) => {
              const r = el('tr', { class: 'pmw-exp', tabindex: '0', role: 'button', 'aria-expanded': 'false' },
                el('td', null, caret(false), ' ' + g.k, el('small', { class: 'pmw-muted' }, ' · ' + g.ps.length + ' плат.')), el('td', null, fmtMoney(g.s)), el('td', null, Math.round(g.s / (v || 1) * 100) + '%'));
              const toggle = () => {
                const n2 = r.nextElementSibling;
                if (n2 && n2.classList.contains('pmw-detrow2')) { n2.remove(); r.setAttribute('aria-expanded', 'false'); r.firstChild.firstChild.replaceWith(caret(false)); return; }
                r.setAttribute('aria-expanded', 'true'); r.firstChild.firstChild.replaceWith(caret(true));
                r.after(el('tr', { class: 'pmw-detrow2' }, el('td', { colspan: '3' }, payRows(g.ps.sort((a, b) => (a[0] < b[0] ? 1 : -1))))));
              };
              r.addEventListener('click', (ev) => { if (!ev.target.closest('a')) toggle(); });
              r.addEventListener('keydown', (ev) => { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); toggle(); } });
              inner.append(r);
            });
            const parts = [el('table', { class: 'pmw-table pmw-nested' }, el('thead', null, el('tr', null, el('th', null, o.role === 'service' ? 'Хто платив, ' + y : 'Кому заплатили, ' + y), el('th', null, 'Сума'), el('th', null, 'Частка статті'))), inner)];
            if (!rows.length) parts.unshift(el('p', { class: 'pmw-muted' }, 'Окремих платежів цієї статті за ' + y + ' рік у файлі немає.'));
            else if (sumRows < v * 0.99) parts.push(el('p', { class: 'pmw-note' }, 'Деталізація неповна: у файлі платежів ' + fmtMoney(sumRows) + ' з ' + fmtMoney(v) + ' за цією статтею' + (d.paymentsTotal > d.payments.length ? ' (файл містить останні ' + d.payments.length.toLocaleString('uk-UA') + ' з ' + d.paymentsTotal.toLocaleString('uk-UA') + ' платежів)' : '') + '.'));
            if (/зарплат/i.test(label)) parts.push(el('p', { class: 'pmw-note' }, 'Зарплату перераховують на банк однією сумою на всіх працівників, тому зарплату окремої людини з казначейських даних не видно.'));
            rc(box, ...parts);
          });
        };
        cats.forEach(([c, v]) => {
          const label = CAT[c] || c;
          const tr = el('tr', { class: 'pmw-exp', tabindex: '0', role: 'button', 'aria-expanded': 'false', title: 'Розкрити: контрагенти й платежі' },
            el('td', null, caret(false), ' ' + label), el('td', null, fmtMoney(v)), el('td', null, Math.round(v / t * 100) + '%'));
          tr.addEventListener('click', () => openCat(tr, label, v));
          tr.addEventListener('keydown', (ev) => { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); openCat(tr, label, v); } });
          tb.append(tr);
        });
        const tbl = el('table', { class: 'pmw-table' }, el('thead', null, el('tr', null, el('th', null, (o.role !== 'service' ? 'На що витрачено, ' : 'Отримано, ') + y), el('th', null, 'Сума'), el('th', null, 'Частка'))), tb);
        if (yd.received) orgBox.append(el('p', { class: 'pmw-note' }, 'Окрім власних видатків, у ' + y + ' році організація отримала від органів влади ' + fmtMoney(yd.received) + ' за тими самими програмами 8410/8420. Ця сума не входить у видатки вище, щоб ті самі гроші не порахувалися двічі: коли їх заплатили організації і коли вона їх витратила.'));
        orgBox.append(el('div', { class: 'pmw-table-wrap' }, tbl), o.detail ? el('p', { class: 'pmw-note' }, 'Натисніть на статтю, щоб побачити, кому саме й за що заплачено у ' + y + ' році.') : null);
      } else orgBox.append(el('p', { class: 'pmw-muted' }, 'За ' + y + ' рік платежів цієї організації немає. Оберіть інший рік угорі.'));
      if (!o.detail) {
        if (o.payers.length) orgBox.append(el('div', null, el('h3', null, 'Хто платив (усі роки)'),
          el('div', { class: 'pmw-table-wrap' }, el('table', { class: 'pmw-table' }, el('tbody', null, o.payers.map((p) => el('tr', null, el('td', null, p.name), el('td', null, fmtMoney(p.amount)))))))));
        if (o.counterparties.length) orgBox.append(el('div', null, el('h3', null, 'Найбільші контрагенти (усі роки)'),
          el('div', { class: 'pmw-table-wrap' }, el('table', { class: 'pmw-table' }, el('tbody', null, o.counterparties.map((c) => el('tr', null, el('td', null, c.name), el('td', null, fmtMoney(c.amount)), el('td', { class: 'pmw-muted' }, c.n + ' плат.'))))))));
      }
      if (o.detail) {
        const payBox = el('div', { class: 'pmw-pay' }, el('p', { class: 'pmw-muted' }, 'Завантаження платежів…'));
        orgBox.append(el('div', null, el('h3', null, 'Пошук платежів'), payBox));
        payP.then((d) => {
          if (!d) throw new Error('no data');
          if (state.org !== o.edrpou) return;
          let q = '', lim = 40, yr = String(y);
          const inp = el('input', { type: 'search', class: 'pmw-payq', placeholder: 'Пошук за отримувачем або призначенням…', 'aria-label': 'Пошук платежів' });
          const ysel = el('select', { class: 'pmw-paysel', 'aria-label': 'Рік' }, el('option', { value: '' }, 'Усі роки'), years.map((yy) => el('option', { value: yy }, yy)));
          ysel.value = yr;
          const tb = el('tbody'); const info = el('p', { class: 'pmw-note' }); const more = el('button', { class: 'pmw-btn' }, 'Показати ще');
          const draw = () => {
            const qq = q.toLowerCase();
            const rows = d.payments.filter((p) => (!yr || p[0].startsWith(yr)) && (!qq || (p[1] + ' ' + p[5]).toLowerCase().includes(qq)));
            rc(tb, ...rows.slice(0, lim).map((p) => { const u = edataUrl(p[0], p[7], p[8]); return el('tr', null, el('td', null, new Date(p[0]).toLocaleDateString('uk-UA'), u ? el('div', null, el('a', { href: u, class: 'pmw-src', 'data-id': p[6] || '', target: '_blank', rel: 'noopener', title: 'Показати запис Казначейства (живий запит до Є-Data)' }, 'джерело')) : null), el('td', null, p[1], el('div', { class: 'pmw-muted' }, p[5])), el('td', null, fmtMoney(p[2]))); }));
            info.textContent = 'Показано ' + Math.min(lim, rows.length) + ' з ' + rows.length + ' платежів на ' + fmtMoney(d3.sum(rows, (p) => p[2])) + (d.paymentsTotal > d.payments.length ? ' (у файлі останні ' + d.payments.length + ' з ' + d.paymentsTotal + ')' : '') + '. Дані Є-Data без змін, включно з іменами фізосіб.';
            more.hidden = rows.length <= lim;
          };
          inp.addEventListener('input', () => { q = inp.value.trim(); lim = 40; draw(); });
          ysel.addEventListener('change', () => { yr = ysel.value; lim = 40; draw(); });
          more.addEventListener('click', () => { lim += 100; draw(); });
          rc(payBox, el('div', { class: 'pmw-controls' }, inp, ysel), el('div', { class: 'pmw-table-wrap pmw-paywrap' }, el('table', { class: 'pmw-table pmw-paytable' }, el('thead', null, el('tr', null, el('th', null, 'Дата'), el('th', null, 'Кому й за що'), el('th', null, 'Сума'))), tb)), info, more);
          draw();
        }).catch(() => rc(payBox, el('p', { class: 'pmw-muted' }, 'Не вдалося завантажити платежі.')));
      }
      orgBox.append(el('p', { class: 'pmw-note' }, 'Зарплати видно лише загальним фондом оплати праці: банк отримує одну суму на всіх працівників, тому зарплату окремої людини з казначейських даних не видно. Інші платежі фізособам (гонорари, допомога, компенсації тощо) показано з іменами, як їх публікує Казначейство.'));
      if (!o.masked) orgBox.append(el('div', null, el('a', { class: 'pmw-btn', href: 'https://spending.gov.ua/new/', target: '_blank', rel: 'noopener', title: 'Введіть ЄДРПОУ ' + o.edrpou + ' у пошук транзакцій' }, 'Перевірити на spending.gov.ua (ЄДРПОУ ' + o.edrpou + ')'), ' ', el('button', { class: 'pmw-btn', onclick: () => { state.org = null; renderRecipients(); renderOrg(); } }, 'Закрити')));
      else orgBox.append(el('div', null, el('button', { class: 'pmw-btn', onclick: () => { state.org = null; renderRecipients(); renderOrg(); } }, 'Закрити')));
    }

    // Договори Prozorro органів влади громади (за кодом ЄДРПОУ замовника → бюджет)
    let pzCache = null;
    function pzLine(code) {
      const box = el('div', { class: 'pmw-pzline' });
      const base = (root.dataset.data || 'data/media.json').replace(/media\.json(\?.*)?$/, '');
      pzCache = pzCache || Promise.all([fetch(base + 'prozorro.json').then((r) => r.json()), fetch(base + 'edrpou-budget.json').then((r) => r.json())]).catch(() => [null, null]);
      pzCache.then(([pz, eb]) => {
        if (!pz || !eb || !pz.fields.includes('buyerId')) return;
        const F = Object.fromEntries(pz.fields.map((k, i) => [k, i]));
        const all = pz.contracts.filter((r) => r[F.media] && r[F.buyerId] && eb[r[F.buyerId]] === code);
        if (!all.length) return;
        const hasPaid = F.paid != null && !!pz.paidChecked;
        const isDone = (r) => r[F.status] === 'terminated' && r[F.paid] > 0;
        const rows = hasPaid ? all.filter(isDone) : all;
        const v = (r) => (hasPaid ? r[F.paid] : r[F.amount]);
        const by = {}; rows.forEach((r) => { const y = r[F.week].slice(0, 4); by[y] = (by[y] || 0) + v(r); });
        rows.sort((a, b) => v(b) - v(a));
        const openN = all.length - rows.length;
        box.append(el('p', { class: 'pmw-note' }, hasPaid ? 'Сплачено за виконаними договорами Prozorro органів влади громади на медійні послуги: ' : 'Договори Prozorro органів влади громади на медійні послуги: ',
          rows.length ? Object.entries(by).sort().map(([y, x]) => y + ' — ' + fmtMoney(x)).join('; ') : 'виконаних договорів зі звітом про оплату немає',
          hasPaid ? (openN ? ' Ще ' + openN + ' договорів діють або не мають звіту про виконання — не враховано.' : '') : ' (вартість договорів, не оплати; окремий шар, не додається до інших сум).', rows.length ? ' Найбільші:' : ''),
          el('ul', { class: 'pmw-qa-list' }, rows.slice(0, 5).map((r) => el('li', null, el('a', { href: 'https://prozorro.gov.ua/tender/' + r[F.tenderID], target: '_blank', rel: 'noopener' }, fmtMoney(v(r))), ' — ' + (Array.isArray(r[F.suppliers]) ? r[F.suppliers].join(', ') : r[F.suppliers]) + ': ' + String(r[F.title]).slice(0, 140)))));
      });
      return box;
    }

    // Оплата висвітлення діяльності органами влади громади з адміністративних видатків (інший шар, не додається до 0830)
    function covLine(code) {
      if (!cov) return null;
      const ps = cov.payers.filter((p) => p.budget === code);
      const ys = years.map((y) => [y, ps.reduce((a, p) => a + ((p.years[y] && p.years[y].total) || 0), 0), ps.reduce((a, p) => a + ((p.years[y] && p.years[y].n) || 0), 0)]).filter((x) => x[1] > 0);
      if (!ys.length) return null;
      return el('p', { class: 'pmw-note' }, 'Окремо органи влади громади платили медіа за висвітлення діяльності з адміністративних видатків: ',
        ys.map(([y, v, n]) => y + ' — ' + fmtMoney(v) + ' (' + n + ' плат.)').join('; '), '. Ця сума не входить у видатки за кодом 0830; деталі — у розділі «Оплата висвітлення діяльності» нижче.' + (cov.incomplete ? ' Дані цього розділу поки неповні.' : ''));
    }

    // ---------- оплата висвітлення діяльності ----------
    const covTotal = (r, y) => (r.years[y] && r.years[y].total) || 0;
    function covScope() {
      if (!cov) return [];
      const b = state.budget;
      return cov.recipients.filter((r) => b ? r.budgets.includes(b) : (!state.region || r.region === state.region));
    }
    function renderCoverage() {
      const y = state.year;
      const cq = state.covQ.trim().toLowerCase();
      const list = covScope().filter((r) => covTotal(r, y) > 0 && (!state.covKind || (state.covKind === 'fop' ? r.masked : !r.masked)) &&
        (!cq || (r.name + ' ' + r.key + ' ' + r.payers.map((p) => p.name).join(' ')).toLowerCase().includes(cq))).sort((a, b) => covTotal(b, y) - covTotal(a, y));
      const scopeName = state.budget ? shortName(byCode.get(state.budget).name) : state.region ? (state.region === 'м. Київ' ? 'м. Київ' : state.region + ' область') : 'Україна';
      covTitle.textContent = 'Оплата висвітлення діяльності влади: ' + scopeName;
      const sum = d3.sum(list, (r) => covTotal(r, y));
      const n = d3.sum(list, (r) => (r.years[y] || {}).n || 0);
      const gd = new Date(cov.generatedAt);
      const per = Number(y) === gd.getUTCFullYear() ? y + ' рік, по ' + gd.toLocaleDateString('uk-UA') : y + ' рік';
      covWarn.hidden = !(cov && cov.incomplete);
      covNote.textContent = per + '. Ради, виконкоми й управління платять медіа за «висвітлення діяльності», публікації, ефіри й розміщення інформації зі своїх адміністративних програм, а не з програм на медіа. Знайдено ' + n.toLocaleString('uk-UA') + ' платежів на ' + fmtM(sum) + ' млн грн у ' + list.length + ' отримувачів. Це окремі гроші, вони не входять у суми вище.';
      rc(covBox);
      const cinp = el('input', { type: 'search', class: 'pmw-payq pmw-covq', placeholder: 'Фільтр: отримувач, ЄДРПОУ або хто платив…', value: state.covQ, 'aria-label': 'Фільтр отримувачів оплати висвітлення' });
      cinp.addEventListener('input', () => { state.covQ = cinp.value; state.covAll = false; const pos = cinp.selectionStart; renderCoverage(); const ni = covBox.querySelector('.pmw-covq'); ni.focus(); ni.setSelectionRange(pos, pos); });
      covBox.append(el('div', { class: 'pmw-controls' }, cinp,
        el('div', { class: 'pmw-seg', role: 'group', 'aria-label': 'Тип отримувача' }, [['', 'Усі отримувачі'], ['org', 'Юридичні особи'], ['fop', 'ФОП і фізособи']].map(([k, t]) =>
          el('button', { 'aria-pressed': String(state.covKind === k), onclick: () => { state.covKind = k; state.covAll = false; renderCoverage(); } }, t)))));
      if (!list.length) { covBox.append(el('p', { class: 'pmw-muted' }, (cq || state.covKind) ? 'За цим фільтром нічого не знайдено.' : 'Таких платежів за цей період не знайдено.')); return; }
      const max = covTotal(list[0], y);
      const ul = el('div', { class: 'pmw-reclist' });
      list.slice(0, state.covAll ? 1000 : LIST_TOP).forEach((r) => {
        const v = covTotal(r, y);
        const bar = el('i', { class: 'pmw-recbar' }); bar.style.width = Math.max(1, v / max * 100) + '%';
        const np = r.payers.length;
        ul.append(el('button', { class: 'pmw-recrow' + (state.cov === r.key ? ' on' : ''), onclick: () => { state.cov = state.cov === r.key ? null : r.key; renderCoverage(); renderCovOrg(); covOrgBox.scrollIntoView({ behavior: 'smooth', block: 'nearest' }); } },
          el('span', { class: 'pmw-recname' }, r.name, el('small', null, (r.region || '') + ' · платників: ' + (np >= 15 ? '15+' : np) + ' · платежів: ' + ((r.years[y] || {}).n || 0))),
          el('span', { class: 'pmw-recval' }, fmtMoney(v)), bar));
      });
      covBox.append(ul);
      if (list.length > LIST_TOP) covBox.append(moreBtn(state.covAll, list.length, 'Усі отримувачі', () => { state.covAll = !state.covAll; renderCoverage(); }, covBox));
    }
    function renderCovOrg() {
      rc(covOrgBox);
      const r = state.cov && cov.recipients.find((x) => x.key === state.cov);
      if (!r) return;
      covOrgBox.append(el('div', null, el('h3', null, r.name), el('p', { class: 'pmw-muted' }, (r.masked ? 'ФОП або фізична особа (код приховано Казначейством)' : 'ЄДРПОУ ' + r.key) + (r.region ? ' · ' + r.region : ''))));
      const k = el('div', { class: 'pmw-kpis' });
      years.forEach((yy) => { if (r.years[yy]) k.append(el('div', { class: 'pmw-kpi' }, el('span', null, yy), el('b', null, fmtMoney(r.years[yy].total)), el('span', null, r.years[yy].n + ' платежів'))); });
      covOrgBox.append(k);
      covOrgBox.append(el('div', null, el('h3', null, 'Хто платив (усі роки)'), el('div', { class: 'pmw-table-wrap' }, el('table', { class: 'pmw-table' }, el('tbody', null,
        r.payers.map((p) => el('tr', null, el('td', null, p.name, byCode.get(p.budget) ? el('div', { class: 'pmw-muted' }, shortName(byCode.get(p.budget).name)) : null), el('td', null, fmtMoney(p.amount)), el('td', { class: 'pmw-muted' }, p.n + ' плат.'))))))));
      if (r.examples.length) covOrgBox.append(el('div', null, el('h3', null, 'Приклади призначень платежів'),
        el('ul', { class: 'pmw-examples' }, r.examples.map((e) => { const u = edataUrl(e.date, e.payerCode, /^\d+$/.test(r.key) ? r.key : null); return el('li', null, el('b', null, new Date(e.date).toLocaleDateString('uk-UA') + ' · ' + fmtMoney(e.amount)), ' · ' + e.payer, u ? [' · ', el('a', { href: u, class: 'pmw-src', 'data-id': e.id || '', target: '_blank', rel: 'noopener' }, 'джерело')] : null, el('div', null, '«' + e.details + '»')); }))));
      covOrgBox.append(el('p', { class: 'pmw-note' }, 'Це матеріал для перевірки, а не готовий висновок. Платежі відібрано автоматично за текстом призначення (висвітлення, публікації, ефір, розміщення інформації в ЗМІ, реклама) з адміністративних програм місцевих бюджетів. Можливі поодинокі помилки класифікації: перевіряйте за прикладами.'));
      covOrgBox.append(el('div', null, el('button', { class: 'pmw-btn', onclick: () => { state.cov = null; renderCoverage(); renderCovOrg(); } }, 'Закрити')));
    }

    // Підказка у вкладці «Видатки на медіа»: чи є гроші цієї громади на інших вкладках (без сум, щоб не змішувати)
    function otherHint(code) {
      const box = el('p', { class: 'pmw-note', hidden: '' });
      const links = [];
      const show = () => {
        if (!links.length) return;
        rc(box, 'Ця громада платила медіа й іншими шляхами: ', links.flatMap((l, i) => (i ? [' · ', l] : [l])), '. Ці суми не додаються до видатків на медіа.');
        box.hidden = false;
      };
      if (cov && cov.recipients.some((r) => r.budgets.includes(code))) links.push(el('button', { class: 'pmw-linkbtn', onclick: () => setSrc('coverage') }, 'оплата з інших статей'));
      show();
      const base = (root.dataset.data || 'data/media.json').replace(/media\.json(\?.*)?$/, '');
      pzCache = pzCache || Promise.all([fetch(base + 'prozorro.json').then((r) => r.json()), fetch(base + 'edrpou-budget.json').then((r) => r.json())]).catch(() => [null, null]);
      pzCache.then(([pz, eb]) => {
        if (!pz || !eb || !pz.fields.includes('buyerId')) return;
        const F = Object.fromEntries(pz.fields.map((k, i) => [k, i]));
        const okP = !(F.paid != null && pz.paidChecked) ? () => true : (r) => r[F.status] === 'terminated' && r[F.paid] > 0;
        if (pz.contracts.some((r) => r[F.media] && r[F.buyerId] && eb[r[F.buyerId]] === code && okP(r))) { links.push(el('button', { class: 'pmw-linkbtn', onclick: () => setSrc('prozorro') }, 'договори в Prozorro')); show(); }
      });
      return box;
    }
    function renderBudget() {
      rc(budgetBox);
      const b = state.budget && byCode.get(state.budget);
      if (!b) { budgetBox.append(el('p', { class: 'pmw-muted' }, 'Почніть вводити назву громади, наприклад «Луцька» або «Обласний бюджет Львівської». У пошуку є всі ' + (budgets.length + stubs.length).toLocaleString('uk-UA') + ' місцевих бюджетів; видатки на медіа у ' + years[0] + '–' + years[years.length - 1] + ' роках мали ' + budgets.length + ' з них.')); return; }
      budgetBox.append(el('div', null, el('h3', null, shortName(b.name)), el('p', { class: 'pmw-muted' }, (b.region === 'м. Київ' ? 'м. Київ' : b.region + ' область') + ' · ' + b.kind + ' · код бюджету ' + b.code)));
      if (!show0830()) {
        if (showPz()) budgetBox.append(pzLine(b.code));
        else budgetBox.append(covLine(b.code) || el('p', { class: 'pmw-muted' }, cov && cov.incomplete ? 'Платежів органів влади цієї громади за висвітлення діяльності в наших даних поки не знайдено, але ці дані неповні й перезбираються.' : 'Платежів органів влади цієї громади за висвітлення діяльності не знайдено.'));
        budgetBox.append(el('div', null, el('button', { class: 'pmw-btn', onclick: () => { state.budget = null; input.value = ''; render(); } }, 'Закрити')));
        return;
      }
      if (b.none) { budgetBox.append(el('p', null, 'У ' + years[0] + '–' + years[years.length - 1] + ' роках цей бюджет не мав видатків на медіа (код 0830 «Медіа»).'), otherHint(b.code), el('div', null, el('button', { class: 'pmw-btn', onclick: () => { state.budget = null; input.value = ''; render(); } }, 'Закрити'))); return; }
      const kpis = el('div', { class: 'pmw-kpis' });
      years.forEach((y, i) => {
        const v = sumMonths(b.years[y]); const L = lastMonth(y);
        const k = el('div', { class: 'pmw-kpi' }, el('span', null, periodLabel(y)), el('b', null, fmtMoney(v)));
        if (i > 0) {
          const p = sumMonths(b.years[years[i - 1]], L);
          if (p > 0) { const ch = (v / p - 1) * 100; k.append(el('i', { class: ch >= 0 ? 'pmw-up' : 'pmw-down' }, ' ' + fmtPct(ch) + (L < 12 ? ' до того ж періоду' : ''))); }
        }
        const yd = b.years[y];
        if (yd && yd.plan > 0 && L < 12) k.append(el('span', null, 'Річний план зі змінами: ' + fmtMoney(yd.plan)));
        kpis.append(k);
      });
      budgetBox.append(kpis);
      const yd = b.years[state.year];
      if (yd) {
        const pr = yd.programs || {};
        const ec = Object.entries(yd.econ || {}).sort((a, b) => b[1] - a[1]);
        const t = el('table', { class: 'pmw-table' }, el('thead', null, el('tr', null, el('th', null, 'Структура, ' + periodLabel(state.year)), el('th', null, 'Сума'))),
          el('tbody', null,
            pr['8410'] ? el('tr', null, el('td', null, '8410 Фінансова підтримка медіа'), el('td', null, fmtMoney(pr['8410']))) : null,
            pr['8420'] ? el('tr', null, el('td', null, '8420 Інші заходи у сфері медіа'), el('td', null, fmtMoney(pr['8420']))) : null,
            pr.other ? el('tr', null, el('td', null, 'Інші програми в межах 0830'), el('td', null, fmtMoney(pr.other))) : null,
            ec.map(([k, v]) => el('tr', null, el('td', { class: 'pmw-muted' }, '— ' + (ECON_NAMES[k] || 'КЕКВ ' + k)), el('td', null, fmtMoney(v))))));
        budgetBox.append(el('div', { class: 'pmw-table-wrap' }, t));
      }
      const chk = rec && rec === recLocal && (recLocal.check || []).find((c) => c.budget === b.code && c.year === state.year);
      const src = el('p', { class: 'pmw-note' }, 'Першоджерело: ', el('a', { href: obLocalUrl(b.code, state.year), target: '_blank', rel: 'noopener' }, 'звіт про виконання бюджету за ' + state.year + ' рік (CSV, «Відкритий бюджет»)'), '. ');
      if (chk && chk.edataMonthly && yd) {
        const L = lastMonth(state.year), ob = sumMonths(yd), ed = (chk.edataMonthly || []).slice(0, L).reduce((a, v) => a + v, 0);
        if (ob > 0) {
          const c = ed / ob * 100;
          src.append(el('span', { class: c >= 90 && c <= 110 ? '' : 'pmw-warn' }, 'Звірка: казначейські платежі Є-Data за програмами 8410 і 8420 за ' + periodLabel(state.year) + ' — ' + fmtMoney(ed) + ', це ' + Math.round(c) + '% звітних видатків' + (c >= 90 && c <= 110 ? ' (дані узгоджені).' : '. Розбіжність понад 10%: частину видатків могли провести іншим способом або не опублікувати в Є-Data; перевіряйте за першоджерелом.')));
        }
      }
      budgetBox.append(src);
      budgetBox.append(otherHint(b.code));
      budgetBox.append(el('div', null, el('button', { class: 'pmw-btn', onclick: () => { state.budget = null; input.value = ''; render(); } }, 'Закрити')));
    }

    function renderMonths() {
      let b, list;
      if (isState()) {
        list = selProgs();
        monthsTitle.textContent = 'Динаміка по місяцях: ' + (state.budget || 'державний бюджет');
      } else {
        b = state.budget && byCode.get(state.budget);
        list = b ? [b] : scoped();
        monthsTitle.textContent = 'Динаміка по місяцях: ' + (b ? shortName(b.name) : state.region ? (state.region === 'м. Київ' ? 'м. Київ' : state.region + ' область') : 'усі місцеві бюджети');
      }
      const series = years.map((y) => {
        const arr = new Array(lastMonth(y)).fill(0);
        list.forEach((x) => { const yd = x.years[y]; if (yd) yd.monthly.forEach((v, i) => { if (i < arr.length) arr[i] += v; }); });
        return { y, vals: arr };
      });
      rc(monthsBox); rc(monthsLegend);
      const w = monthsBox.clientWidth || 600, h = 240, m = { t: 10, r: 12, b: 24, l: 44 };
      const x = d3.scalePoint().domain(d3.range(12)).range([m.l, w - m.r]).padding(0.3);
      const ymax = d3.max(series, (s) => d3.max(s.vals)) || 1;
      const yS = d3.scaleLinear().domain([0, ymax]).nice().range([h - m.b, m.t]);
      const svg = d3.select(monthsBox).append('svg').attr('width', w).attr('height', h).attr('role', 'img').attr('aria-label', monthsTitle.textContent);
      svg.append('g').attr('class', 'pmw-axis').attr('transform', `translate(0,${h - m.b})`).call(d3.axisBottom(x).tickFormat((i) => MONTHS[i]).tickSizeOuter(0)).call((g) => { if (w < 420) g.selectAll('text').filter((d, i) => i % 2).remove(); });
      svg.append('g').attr('class', 'pmw-axis').attr('transform', `translate(${m.l},0)`).call(d3.axisLeft(yS).ticks(5).tickFormat((v) => (v / 1e6).toLocaleString('uk-UA', { maximumFractionDigits: 1 })).tickSizeOuter(0)).call((g) => g.select('.domain').remove());
      const colors = ['#9db7dd', '#5b8bd0', 'var(--pmw-accent)', '#0f3a7a'];
      const ci = (i) => colors[Math.max(0, colors.length - series.length + i)];
      series.forEach((s, i) => {
        const line = d3.line().x((v, j) => x(j)).y((v) => yS(v));
        svg.append('path').attr('d', line(s.vals)).style('fill', 'none').style('stroke', ci(i)).style('stroke-width', s.y === state.year ? 3 : 1.8);
        svg.append('g').selectAll('circle').data(s.vals).join('circle').attr('cx', (v, j) => x(j)).attr('cy', (v) => yS(v)).attr('r', s.y === state.year ? 3.5 : 2.5).style('fill', ci(i));
        const sw = el('i', { class: 'pmw-sw' }); sw.style.background = ci(i);
        monthsLegend.append(el('span', null, sw, periodLabel(s.y) + ': ' + fmtM(d3.sum(s.vals)) + ' млн'));
      });
      const tip = d3.select(monthsBox).append('div').attr('class', 'pmw-tip').style('display', 'none');
      svg.append('rect').attr('x', m.l).attr('y', m.t).attr('width', w - m.l - m.r).attr('height', h - m.t - m.b).style('fill', 'transparent')
        .on('mousemove', (ev) => {
          const [px] = d3.pointer(ev); const step = x.step(); const j = Math.max(0, Math.min(11, Math.round((px - x(0)) / step)));
          tip.style('display', 'block').html(''); tip.append('b').text(MONTHS_GEN[j]);
          series.forEach((s) => { if (j < s.vals.length) tip.append('div').text(s.y + ': ' + fmtMoney(s.vals[j])); });
          let tx = x(j) + 12; const tw = tip.node().offsetWidth; if (tx + tw > w) tx = x(j) - tw - 12;
          tip.style('left', tx + 'px').style('top', m.t + 'px');
        }).on('mouseleave', () => tip.style('display', 'none'));
    }

    function downloadCsv() {
      if (isState()) {
        const lines = [['kpk', 'name'].concat(years.flatMap((y) => ['fact_' + y, 'plan_' + y])).join(';')];
        programs.forEach((p) => lines.push([p.code, '"' + p.name.replace(/"/g, '""') + '"'].concat(years.flatMap((y) => [Math.round(progFact(p, y)), Math.round((p.years[y] || {}).plan || 0)])).join(';')));
        const blob = new Blob(['\ufeff' + lines.join('\n')], { type: 'text/csv;charset=utf-8' });
        const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = 'media-vydatky-derzhbiudzhet.csv';
        document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
        return;
      }
      const head = ['code', 'name', 'region', 'kind'];
      years.forEach((y) => head.push('fact_' + y, 'plan_' + y, 'p8410_' + y, 'p8420_' + y));
      const lines = [head.join(';')];
      scoped().forEach((b) => {
        const r = [b.code, '"' + b.name.replace(/"/g, '""') + '"', b.region, b.kind];
        years.forEach((y) => { const yd = b.years[y] || {}; const p = yd.programs || {}; r.push(Math.round(sumMonths(yd.monthly ? yd : null)), Math.round(yd.plan || 0), Math.round(p['8410'] || 0), Math.round(p['8420'] || 0)); });
        lines.push(r.join(';'));
      });
      const blob = new Blob(['\ufeff' + lines.join('\n')], { type: 'text/csv;charset=utf-8' });
      const a = document.createElement('a'); a.href = URL.createObjectURL(blob);
      a.download = 'media-vydatky' + (state.region ? '-' + state.region : '') + '.csv';
      document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    }

    let rw = root.clientWidth;
    new ResizeObserver(() => { if (Math.abs(root.clientWidth - rw) > 20) { rw = root.clientWidth; if (!isState()) renderMap(); renderMonths(); } }).observe(root);
    render();
  }

  function init() { document.querySelectorAll('#pm-media-budgets, [data-pm-media-budgets]').forEach(mount); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
