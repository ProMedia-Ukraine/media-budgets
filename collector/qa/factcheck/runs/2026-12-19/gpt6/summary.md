# Видатки бюджетів на медіа · незалежний фактчек

**ПроМедіа · [2026-12-19](https://github.com/ProMedia-Ukraine/media-budgets/blob/3817dd1d8482f755e53fa777dac9768ff2e7dd14/collector/qa/factcheck/sample.json) · 20 грудня 2026 року**  
Вибірку сформовано 2026-12-19T10:43:06Z · 110 тверджень · OpenAI GPT-6 (Codex). Інших відомостей про версію моделі немає.

**Рекомендація — відкласти публікацію оновлення до виправлень.** Скрипт врахував 95 підтверджених зі 107 оцінених тверджень (88,8% за мінімуму 97%). Є 8 критичних, 1 суттєва й 1 незначна розбіжність. Дві з критичних стосуються приписування платежів конкретним людям. У трьох сплутано медійні й загальні видатки.

Усі 34 суми касових видатків і 10 річних планів збіглися до копійки. Усі 12 перевірених договорів Prozorro та 8 зв’язків із картками Атласу відтворено. Неперевірених 3 зі 110 (2,7% за допустимих 15%). За призначенням платежів на висвітлення 12 зараховано, один виключено й один лишився неясним. За формулою ТЗ це 12/13, або 92,3% за мінімуму 90%.

## Підсумок за типами

| Тип | Підтверджено | Розбіжність | Хибне формулювання | Не вдалося перевірити | Разом |
|---|---:|---:|---:|---:|---:|
| budget\_total | 16 | 0 | 0 | 0 | 16 |
| budget\_program | 8 | 0 | 0 | 0 | 8 |
| state\_program | 9 | 1 | 0 | 0 | 10 |
| org\_payment | 12 | 2 | 0 | 0 | 14 |
| agency\_payment | 14 | 0 | 0 | 0 | 14 |
| org\_year\_total | 3 | 3 | 0 | 0 | 6 |
| coverage\_payment | 13 | 1 | 0 | 0 | 14 |
| prozorro\_contract | 12 | 0 | 0 | 0 | 12 |
| atlas\_link | 8 | 0 | 0 | 0 | 8 |
| signal | 0 | 3 | 2 | 3 | 8 |
| **Разом** | 95 | 10 | 2 | 3 | 110 |

## Вісім критичних розбіжностей

### Двом людям приписано суми за різними іменами

Для сигналів про підрядників немає дат. Робочий період для контрольного підрахунку — 01.01.2025–19.12.2026. В обох випадках сума з вибірки до копійки дорівнює сумі платежів на чотири різні імена зі спільною маскою коду `xxxxxxxxxx`. Це доводить проблему атрибуції за досліджений період. Причину в коді не досліджували. Висновок не стосується доброчесності одержувачів.

| Запис і платник | У вибірці | За іменем в Є-Data | Розрахунок |
|---|---:|---:|---|
| [signal-01](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=38694489&startdate=2025-01-01&enddate=2025-03-31) · управління Миколаївської ОДА | 4 903 370,30 грн, 74% | Володимир Миронов, 2 450 400 грн | 28 оплат, 655 900 + 1 794 500. З 6 733 721,04 грн це 36,39% |
| [signal-08](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=13996018&startdate=2025-04-01&enddate=2025-06-30) · КП «ТРК “Акцент”» | 968 808,99 грн, 58% | Лідія Терешенок, 200 853 грн | 18 оплат, 121 903 + 78 950. З 1 678 560,84 грн це 11,97% |

У першому випадку серед 58 рядків із прихованим кодом інші імена дають 1 950 000 + 278 990 + 223 980,30 грн. Для звірки див. id 301346625 і 301497412. У другому серед 25 рядків різницю пояснюють 321 070 + 399 988,99 + 46 897 грн. Приклади — id 308088291 і 308175322. Не групувати людей за маскою. Варіанти ПІБ звіряти окремо. Якщо надійної ідентифікації немає, не виводити персональний сигнал.

### У двох платежах отримувача продубльовано як платника

- [org_payment-01](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=38207692&startdate=2026-03-18&enddate=2026-03-18) · 18.03.2026, id 325809389, 5 000 грн. Департамент Закарпатської ОДА (38207692) заплатив ФОП Сохіну О. А. за харчування. У вибірці ФОП стоїть з обох боків. Службовий ключ `name:` потрапив у поле ЄДРПОУ.
- [org_payment-12](https://api.spending.gov.ua/api/v2/api/transactions/?recipt_edrpous=02471407&startdate=2025-07-31&enddate=2025-07-31) · 31.07.2025, id 310726363, 2 500 грн. Департамент інформаційної діяльності ОДА (38444900) заплатив редакції «Трудова слава» (02471407) за висвітлення діяльності Вінницької ОВА. Редакція вказана також платником.

### У трьох твердженнях переплутано обсяг підрахунку

І текст, і поле `how` вимагають усіх платежів установи за 2025 рік. Суми у вибірці точно відповідають одній програмі. Розбіжності понад 10% є критичними за ТЗ. **Виправити опис і фільтр перевірки. Зберегти медійні суми.** Підсумки всіх платежів тут наведено лише для контролю.

| Запис | Установа | Сума у вибірці та за медійною програмою | Усі платежі |
|---|---|---:|---:|
| [org_year_total-03](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=04057406&startdate=2025-10-01&enddate=2025-12-31) | Виконком Гребінки | 594 957,50 грн · 12 платежів за 0218420 | 68 609 428,97 грн · 3 618 |
| [org_year_total-04](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=04411007&startdate=2025-10-01&enddate=2025-12-31) | Виконком Маньківки | 14 713,10 грн · 5 за 0218420 | 46 217 239,52 грн · 1 637 |
| [org_year_total-06](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=04376937&startdate=2025-10-01&enddate=2025-12-31) | Мигіївська сільрада | 97 000 грн · 12 за 0118420 | 37 067 249,58 грн · 1 045 |

### Тисмениця · рекламна продукція за 30 000 грн

[coverage_payment-02](https://api.spending.gov.ua/api/v2/api/transactions/?recipt_edrpous=39121229&startdate=2025-10-02&enddate=2025-10-02) · 02.10.2025, id 314792366. Тисменицька міська рада оплатила ТОВ «Довідка для людей» виготовлення рекламної продукції за накладною №410, КЕКВ 2210. [Договір і акт Є-Data](https://api.spending.gov.ua/api/v2/disposers/contracts/2558006410) не розкривають складу комплекту. [Prozorro](https://public-api.prozorro.gov.ua/api/2.5/contracts/3cbd36c0d1494994b9cab39f414baa15) фіксує товар, CPV 22460000-2, 100 штук × 300 грн. [У закупівлі](https://prozorro.gov.ua/tender/UA-2025-09-22-006565-a) немає специфікації з переліком вмісту.

**Що саме входило до комплекту, невідомо.** Оцінка `media_fit=no` стосується зарахування оплати товару до послуг висвітлення. Виробництва контенту, публікації чи ефіру документи не засвідчують. До отримання специфікації тримати цей платіж поза сумою за висвітлення. Називати його поліграфією, сувенірами або конкретним видом товару немає підстав. Навіть перенесення запису в неясні не змінить загального рішення.

## Інші розбіжності

- **Суттєва** · [signal-05](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=04325621&startdate=2025-01-01&enddate=2025-03-31). Ладижинська міська рада сплатила ФОП Міщенковій 1 323 292 грн (18 оплат). Серед 53 явних медійних оплат на 1 759 916,40 грн це 75,19%. Додавання ще 17 на 226 950 грн дає 66,60%, тобто заявлені 67%. Для 15 із 17 [договори](https://api.spending.gov.ua/api/v2/disposers/contracts?disposerId=04325621&documentDateFrom=2025-01-01&documentDateTo=2026-12-19) підтвердили стенд на 2 100 грн, друковані товари на 23 450 грн і плакати на 181 900 грн. Для контролю — договори №105, 125, 188, 223, 330, 376, 446, 485, 117, 181, 182, 203, 234. Якщо зарахувати дві непевні оплати за №259 і 274 на 19 500 грн, виходить 74,37%. Межі 74,37–75,19% стосуються розглянутих платежів. Точний склад знаменника на сайті невідомий.
- **Незначна** · [state_program-07](https://api.openbudget.gov.ua/api/public/generalData?budgetItem=EXPENSES&classificationType=PROGRAM&year=2024). Суму і план за 0111090 у 2024 році підтверджено. У назві 2024 року є «через засоби телебачення і радіомовлення». У твердженні вжито назву з [бюджету 2025 року](https://api.openbudget.gov.ua/api/public/generalData?budgetItem=EXPENSES&classificationType=PROGRAM&year=2025).

## П’ять сигналів без остаточного висновку

- **Без періоду** · [signal-06](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=30169697&startdate=2026-10-01&enddate=2026-12-19). КП «МІС» виплатило «С-Колегії» 8 616 940 грн до 16.12.2026 (98,99%). 17 грудня додалося 909 340 грн. Разом 9 526 280 з 9 614 460,78 грн (99,08%).
- **Без періоду** · [signal-07](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=19149153&startdate=2026-10-01&enddate=2026-12-19). У КП «ДМСТ» на «Віпром» припадає 25 683 954,95 з 49 653 358,82 грн (51,73%). Відтворено округлену частку 52%. Знаменник у тексті 49,0 млн грн потребує дати та переліку вилучень.
- **Не перевірено повністю** · [signal-02](https://api.openbudget.gov.ua/api/public/generalData?budgetItem=EXPENSES&classificationType=PROGRAM&year=2025). За [2024 рік](https://api.openbudget.gov.ua/api/public/generalData?budgetItem=EXPENSES&classificationType=PROGRAM&year=2024) і [2025 рік](https://api.openbudget.gov.ua/api/public/generalData?budgetItem=EXPENSES&classificationType=PROGRAM&year=2025) суми 173 858 698,85 та 78 208 773,59 грн. Скорочення на 95 649 925,26 грн, або 55,02%. Поріг невідомий.
- **Не перевірено повністю** · [signal-03](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=22223982&startdate=2025-01-01&enddate=2025-03-31). Кіровоградська облрада, «Прайм-Тайм» — 1 172 368,37 грн за 20 оплатами, 100% однозначних медійних виплат. Ще 6 000 грн за [програмування сайту](https://api.spending.gov.ua/api/v2/disposers/contracts?disposerId=22223982&documentDateFrom=2025-07-18&documentDateTo=2025-07-18&documentNumber=56) дали б 99,49%. Їх зарахування сайтом не доведено. Знаменник і поріг потребують уточнення.
- **Не перевірено повністю** · [signal-04](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=00022510&startdate=2025-01-01&enddate=2025-03-31). Івано-Франківська облрада, редакція «Галичини» — 12 оплат на 1 млн грн, 100% після вилучення 357 500 грн зовнішньої реклами й плакатів. Поріг невідомий.

## Що уточнити перед публікацією

1. Для сигналів навести числовий поріг, обидві дати, склад знаменника і список платежів. [Методологія](https://budgets.promedia.report/methodology/) повертала HTTP 404. У наданому тексті є поріг 0,5% для звірки бюджетів, він не визначає умови сигналів.
2. Рекомендована заміна фрази про зарплати. «У частині платежів Є-Data видно ім’я людини, суму та призначення зарплатного переказу. Окремий переказ не показує повного заробітку за місяць». Приклад — [agency_payment-12](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=20064120&startdate=2026-11-27&enddate=2026-11-27), id 342344286, 22 330 грн, КЕКВ 2111. Перед публікацією переглянути потребу в поіменному показі.
3. Для [coverage_payment-03](https://api.spending.gov.ua/api/v2/api/transactions/?recipt_edrpous=02474015&startdate=2025-11-01&enddate=2025-11-30) саме призначення недостатньо конкретне. [Договір №92](https://api.spending.gov.ua/api/v2/disposers/contracts?disposerId=44265757&documentDateFrom=2025-11-18&documentDateTo=2025-11-18&documentNumber=92) окремо підтверджує розміщення у ЗМІ. Це та [coverage_payment-12](https://api.spending.gov.ua/api/v2/api/transactions/?recipt_edrpous=36475336&startdate=2025-12-13&enddate=2025-12-13) — державні програми 7831010 і 7861010. У тексті методології описано відбір місцевих адміністративних програм. Додати пояснення для державних.
4. У бюджетах 2026 року писати «за січень–жовтень», для плану — «річний зі змінами». Платежі Є-Data мають іншу кінцеву дату. У Prozorro показувати повну назву. У [prozorro_contract-02](https://public-api.prozorro.gov.ua/api/2.5/contracts/a2c51cafb82340538433c6afe893607b) частина предмета стосується туристичного сайту, у [prozorro_contract-07](https://public-api.prozorro.gov.ua/api/2.5/contracts/0fd573408055494d9a129b347c942a0b) — цифрових пам’ятників, у [prozorro_contract-10](https://public-api.prozorro.gov.ua/api/2.5/contracts/42035e4fdadf4c5d8b5920c171432b4f) — інформації про закупівлі. Самого CPV недостатньо для висновку про медіапослугу.
5. У підказках запитів використовувати дати YYYY-MM-DD та справжні коди платників. У двох підказках є `None`. Сервісний ключ і прихований код не є ідентифікаторами особи. Для контролю після виправлень повторно прогнати саме спірні записи цієї версії.

## Межі й контрольні запити

Дані Є-Data отримано 19.12.2026. Для 2026 року запит обмежено 19 грудня, в отриманих наборах останні платежі були за 17 грудня. 20 грудня повторна звірка частини джерел стала недоступною. У бюджетах узято накопичувальний підсумок на кінець періоду за двома фондами. Платежі, суми договорів, видатки програми й фінансування кінцевого одержувача не можна додавати між собою. [Атлас](https://atlas.promedia.report/data/media-directory.json) перевірено на відповідність карток і ЄДРПОУ. Це власний продукт ПроМедіа.

Контроль річних підсумків проведено за 72 місячними й 24 квартальними запитами зі звіркою ідентифікаторів. Для сигналів розрахунки за кожним платником перевірено також спільною вибіркою. Посилання нижче ведуть на квартали Є-Data.

- org_year_total-01 · 02469758 · 2026 [I](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=02469758&startdate=2026-01-01&enddate=2026-03-31) [II](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=02469758&startdate=2026-04-01&enddate=2026-06-30) [III](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=02469758&startdate=2026-07-01&enddate=2026-09-30) [IV](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=02469758&startdate=2026-10-01&enddate=2026-12-19)
- org_year_total-02 · 35151773 · 2025 [I](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=35151773&startdate=2025-01-01&enddate=2025-03-31) [II](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=35151773&startdate=2025-04-01&enddate=2025-06-30) [III](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=35151773&startdate=2025-07-01&enddate=2025-09-30) [IV](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=35151773&startdate=2025-10-01&enddate=2025-12-31)
- org_year_total-03 · 04057406 · 2025 [I](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=04057406&startdate=2025-01-01&enddate=2025-03-31) [II](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=04057406&startdate=2025-04-01&enddate=2025-06-30) [III](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=04057406&startdate=2025-07-01&enddate=2025-09-30) [IV](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=04057406&startdate=2025-10-01&enddate=2025-12-31)
- org_year_total-04 · 04411007 · 2025 [I](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=04411007&startdate=2025-01-01&enddate=2025-03-31) [II](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=04411007&startdate=2025-04-01&enddate=2025-06-30) [III](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=04411007&startdate=2025-07-01&enddate=2025-09-30) [IV](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=04411007&startdate=2025-10-01&enddate=2025-12-31)
- org_year_total-05 · 02919003 · 2025 [I](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=02919003&startdate=2025-01-01&enddate=2025-03-31) [II](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=02919003&startdate=2025-04-01&enddate=2025-06-30) [III](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=02919003&startdate=2025-07-01&enddate=2025-09-30) [IV](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=02919003&startdate=2025-10-01&enddate=2025-12-31)
- org_year_total-06 · 04376937 · 2025 [I](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=04376937&startdate=2025-01-01&enddate=2025-03-31) [II](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=04376937&startdate=2025-04-01&enddate=2025-06-30) [III](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=04376937&startdate=2025-07-01&enddate=2025-09-30) [IV](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=04376937&startdate=2025-10-01&enddate=2025-12-31)
- Сім платників для сигналів · 2025 [I](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=38694489,22223982,00022510,04325621,30169697,19149153,13996018&startdate=2025-01-01&enddate=2025-03-31) [II](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=38694489,22223982,00022510,04325621,30169697,19149153,13996018&startdate=2025-04-01&enddate=2025-06-30) [III](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=38694489,22223982,00022510,04325621,30169697,19149153,13996018&startdate=2025-07-01&enddate=2025-09-30) [IV](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=38694489,22223982,00022510,04325621,30169697,19149153,13996018&startdate=2025-10-01&enddate=2025-12-31) · 2026 [I](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=38694489,22223982,00022510,04325621,30169697,19149153,13996018&startdate=2026-01-01&enddate=2026-03-31) [II](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=38694489,22223982,00022510,04325621,30169697,19149153,13996018&startdate=2026-04-01&enddate=2026-06-30) [III](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=38694489,22223982,00022510,04325621,30169697,19149153,13996018&startdate=2026-07-01&enddate=2026-09-30) [IV](https://api.spending.gov.ua/api/v2/api/transactions/?payers_edrpous=38694489,22223982,00022510,04325621,30169697,19149153,13996018&startdate=2026-10-01&enddate=2026-12-19)

## Відтворення

У файлі `verdicts.jsonl` наведено URL, поля або ідентифікатори записів, хід перевірки та зауваження. Поле `checked_at` фіксує час оформлення вердикту в UTC. У `result.json` записано результат контрольного скрипту. Ідентифікатори тверджень повторюються між різними вибірками. Звіряти лише з [відповідним файлом](https://github.com/ProMedia-Ukraine/media-budgets/blob/3817dd1d8482f755e53fa777dac9768ff2e7dd14/collector/qa/factcheck/sample.json).

SHA-256 вибірки — `44bf06c976af15267c778574de4346bb114d91f6c550fbe0e007ca871a91a03f`. Перевірка формату пройшла, код завершення скрипту 1 означає невиконання критеріїв приймання. Це перевірка вибірки. Повноту всього порталу, частки покриття 98% і 51% та роботу автоматичних перевірок вона не встановлює. Дані віджета, код збирача й чужі вердикти як докази не використовувалися.
