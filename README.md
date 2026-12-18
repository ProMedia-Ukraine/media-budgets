# Видатки місцевих бюджетів на медіа: інструмент для розділу «Дані» ProMedia

Інтерактивний віджет показує, скільки кожна область і кожна громада витрачає на медіа
(функціональна класифікація видатків 0830 «Медіа»). Дані беруться з офіційного публічного API
порталу «Відкритий бюджет» Мінфіну й оновлюються автоматично щокварталу.

## Що в пакеті

```
collector/collect.py              збирач даних (Python 3.9+, без сторонніх бібліотек)
widget/index.html                 сторінка budgets.promedia.report (шапка й підвал ПроМедіа, аналітика)
widget/media-widget.js            код віджета (потрібен d3 v7)
widget/media-widget.css           стилі; кольори й шрифт задаються CSS-змінними --pmw-*
widget/data/media.json            зібрані дані (оновлюються автоматично)
widget/data/ua-regions.geo.json   межі областей для карти (OpenStreetMap, спрощено)
.github/workflows/update-data.yml щоквартальне оновлення даних
.github/workflows/deploy.yml      розгортання на Cloudflare (budgets.promedia.report)
wrangler.toml                     налаштування воркера й піддомену
widget/img/og.png                 обкладинка для соцмереж і картки у вітрині «Дані»
```

## Що вміє віджет

- **Карта і рейтинг областей.** Клік по області відкриває список її бюджетів (обласний, районні, громади).
- **Пошук громади.** Показує суми за кожен рік, зміну до того самого періоду минулого року,
  розподіл за програмами (8410, 8420) та статтями витрат (дотації 2610, послуги 2240 тощо).
- **Динаміка по місяцях** для всієї країни, обраної області або громади.
- **Завантаження CSV** з даними поточної вибірки.

Поточний рік неповний (портал публікує дані з затримкою приблизно місяць), тому всі зміни
рахуються до тих самих місяців попереднього року.

## Розгортання (budgets.promedia.report)

Як і решта проєктів ПроМедіа (Атлас, Рейтинг журфаків), інструмент — статичний Cloudflare Worker
з власним піддоменом (`wrangler.toml`). Cloudflare сам створює DNS-запис і сертифікат для
`budgets.promedia.report`, якщо зона promedia.report у тому самому акаунті.

Одноразово:
1. **Settings → Secrets and variables → Actions** цього репозиторію: додати `CLOUDFLARE_API_TOKEN`
   (права Workers Scripts: Edit, Workers Routes: Edit, Zone: DNS Edit для promedia.report)
   і `CLOUDFLARE_ACCOUNT_ID` — ті самі значення, що в репозиторіях promedia-news / promedia-atlas.
2. **Actions → «Розгортання budgets.promedia.report» → Run workflow.**

Далі все автоматично:
- `deploy.yml` — розгортає сайт при кожному пуші в `main`, що змінює `widget/`;
- `update-data.yml` — щокварталу (25 лютого, травня, серпня, листопада) збирає свіжі дані з API (40–90 хв), комітить `media.json` і розгортає.
  Його можна запустити й уручну (Run workflow).

Картка у вітрині «Дані» (data.promedia.report) додається записом у `hubs-site/build.py` репозиторію promedia-news.

### Вставка в інші сторінки

Віджет можна вставити й на іншу сторінку сайту:
```html
<link rel="stylesheet" href="https://budgets.promedia.report/media-widget.css">
<div id="pm-media-budgets"
     data-data="https://budgets.promedia.report/data/media.json"
     data-geo="https://budgets.promedia.report/data/ua-regions.geo.json"></div>
<script src="https://cdn.jsdelivr.net/npm/d3@7.9.0/dist/d3.min.js"></script>
<script src="https://budgets.promedia.report/media-widget.js"></script>
```
Кольори перевизначаються змінними `--pmw-*` (див. `widget/media-widget.css`).
Для вставки з іншого домену в `wrangler.toml` треба буде дозволити CORS для `data/`.

## Чому не напряму з API в браузері

API порталу не дозволяє запити з інших сайтів (немає CORS), а для повної картини потрібно понад 1,5 тис. запитів.
Тому дані збираються заздалегідь на сервері, а віджет читає один готовий файл (~1–2 МБ).

## Джерело та методика

- API: `https://api.openbudget.gov.ua/api/public/localBudgetData?budgetCode=…&budgetItem=EXPENSES&classificationType=PROGRAM&period=MONTH&year=…`
  ([документація](https://confluence-ext.spending.gov.ua/spaces/OpenBudget/pages/364559)).
- Довідник бюджетів: `https://api.openbudget.gov.ua/items/BUDG` (чинні бюджети з `details=1`).
- Ураховано загальний і спеціальний фонди разом (`FUND_TYP = T`), фактичне виконання (`FAKT_AMT`),
  річний розпис зі змінами (`ZAT_AMT`) як план. Накопичувальні місячні суми перераховано в помісячні.
- Суми за область = сума всіх місцевих бюджетів на її території.
- Не враховано: видатки на висвітлення, які розпорядники оплачують з власних адміністративних
  програм (вони не відокремлені в звітності), тимчасово окуповані АР Крим і Севастополь.

## Перевірка

Суми за всіма 24 регіонами за 2024, 2025 і січень–жовтень 2026 року збігаються з BOOST-аналізом на openbudget.gov.ua (місцеві бюджети, ФКВ 0830) до копійки. Станом на 18.12.2026 видатки на медіа мали 190 з 1 646 чинних місцевих бюджетів; решта є в пошуку з позначкою «без видатків».
