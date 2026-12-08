# ⚡ Chernivtsi Outages — графік відключень Чернівціобленерго для Home Assistant

[![hacs][hacs-badge]][hacs-url] [![Validate][validate-badge]][validate-url]

Інтеграція для [Home Assistant](https://www.home-assistant.io/) з графіком погодинних
відключень (ГПВ) **АТ «Чернівціобленерго»**: стан зараз, наступне відключення,
графік на сьогодні й завтра, календар і подія про зміну графіка.

Дані беруться зі сторінки [oblenergo.cv.ua/shutdowns](https://oblenergo.cv.ua/shutdowns/)
(та вкладки «завтра» `?next`). Це неофіційна інтеграція, з обленерго не повʼязана.

## Можливості

- Групи 1–12, кілька груп — кілька записів інтеграції.
- Півгодинні слоти з трьома станами, як на сайті: **З** (заживлені), **В** (відключені),
  **МЗ** (можливо заживлені).
- Графік на завтра зʼявляється автоматично, щойно обленерго його публікує (зазвичай увечері).
- Опитування раз на 5 хв (налаштовується, 2–60 хв). Стани перемикаються рівно о :00 і :30
  без зайвих запитів до сайту.
- Якщо сайт ненадовго недоступний, сутності працюють за вже завантаженим графіком.
- Подія при кожній новій версії графіка — зручно для сповіщень і автоматизацій
  (зарядка акумулятора перед відключенням тощо).
- Переклади: українська, англійська, російська.

## Встановлення

[![Відкрити ваш Home Assistant і додати репозиторій у HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=nickcheban&repository=ha-chernivtsi-outages&category=integration)
[![Відкрити ваш Home Assistant і почати налаштування інтеграції.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=chernivtsi_outages)

### HACS (рекомендовано)

1. HACS → ⋮ → **Custom repositories** → URL `https://github.com/nickcheban/ha-chernivtsi-outages`,
   категорія **Integration**.
2. Знайдіть **Chernivtsi Outages**, встановіть і перезапустіть Home Assistant.
3. **Налаштування → Пристрої та служби → Додати інтеграцію → Chernivtsi Outages**, оберіть групу.

Свою групу можна знайти на [сторінці відключень](https://oblenergo.cv.ua/shutdowns/) (пошук за адресою).

### Вручну

Скопіюйте `custom_components/chernivtsi_outages` у `config/custom_components/` і перезапустіть HA.

## Сутності

Пристрій «Відключення: група N». Імена сутностей залежать від мови HA; нижче — українською.

| Сутність | Тип | Що показує |
|---|---|---|
| Світло за графіком | binary_sensor (power) | `on`, якщо зараз за графіком є світло |
| Стан зараз | sensor (enum) | `on` / `off` / `maybe` — поточний слот як на сайті |
| Наступне відключення | sensor (timestamp) | Початок наступного відключення, яке ще не почалось |
| Кінець відключення | sensor (timestamp) | Кінець поточного (або найближчого) відключення |
| Без світла сьогодні / завтра | sensor (год) | Скільки годин без світла за графіком |
| Графік сьогодні / завтра | sensor | 48 символів: `1` З, `0` В, `m` МЗ. Атрибути: `date`, `as_of` (версія «станом на»), `slots`, `windows` |
| Відключення | calendar | Інтервали «Відключення» і «Можливо заживлені» на сьогодні й завтра |
| Оновлення графіка | event | `tomorrow_published` або `schedule_changed`; атрибути `date`, `as_of`, `previous`, `current` |
| Остання зміна графіка | sensor (діагностика) | Час останньої зміни; атрибути `fingerprint`, `fetched_at`, `last_update_success` |

### «Можливо заживлені» (МЗ)

Опція **«Вважати МЗ відключенням»** (увімкнена за замовчуванням) визначає, як МЗ рахується для
«Світло за графіком», «Наступне відключення», «Кінець відключення» і годин без світла.
Обленерго пише, що зміни в графік вносять насамперед за рахунок слотів МЗ, тому для
планування резерву безпечніше вважати їх відключенням. «Стан зараз», графіки й календар
завжди показують МЗ окремо.

## Приклади автоматизацій

Сповіщення, коли опубліковано графік на завтра або змінився графік:

```yaml
triggers:
  - trigger: state
    entity_id: event.vidkliuchennia_grupa_8_onovlennia_grafika
conditions:
  - condition: template
    value_template: "{{ trigger.to_state.state not in ['unknown', 'unavailable'] }}"
actions:
  - action: notify.notify
    data:
      title: >-
        {{ 'Графік на завтра' if trigger.to_state.attributes.event_type == 'tomorrow_published'
           else 'Графік змінено' }} ({{ trigger.to_state.attributes.date }})
      message: >-
        Станом на {{ trigger.to_state.attributes.as_of }}.
        Наступне відключення:
        {{ states('sensor.vidkliuchennia_grupa_8_nastupne_vidkliuchennia') | as_datetime | as_local }}
```

Нагадування за 30 хв до відключення:

```yaml
triggers:
  - trigger: calendar
    event: start
    entity_id: calendar.vidkliuchennia_grupa_8_vidkliuchennia
    offset: "-00:30:00"
conditions:
  - condition: template
    value_template: "{{ trigger.calendar_event.summary == 'Відключення' }}"
actions:
  - action: notify.notify
    data:
      message: "Через 30 хв відключення до {{ trigger.calendar_event.end }}"
```

Точні `entity_id` подивіться в **Налаштування → Пристрої та служби → Chernivtsi Outages**.

## Обмеження

- Інтеграція читає HTML-сторінку. Якщо обленерго змінить розмітку, вона перестане оновлюватись
  (сутність «Остання зміна графіка» покаже `last_update_success: false`, а в журналі буде помилка).
- Аварійні та екстрені відключення поза графіком сайт не публікує — інтеграція їх не бачить.
- Будь ласка, не ставте інтервал опитування менше кількох хвилин: сайт оновлює графік не частіше
  ніж раз на 30 хв.

## Розробка

```bash
pip install -r requirements_test.txt
pytest -q
```

Тести використовують реальну сторінку від 08.12.2026 (`tests/fixtures`).

## Автори

Проєкт веде Nick ([@nickcheban](https://github.com/nickcheban)): ідея, вимоги, перевірка на
реальній системі. Аналіз розмітки сайту, код і тести підготовлено з допомогою
Claude (Anthropic).

Ліцензія MIT.

---

### English

Unofficial Home Assistant integration for the hourly outage schedule of Chernivtsioblenergo
(Chernivtsi, Ukraine). Scrapes `oblenergo.cv.ua/shutdowns/` (+ `?next` for tomorrow) and provides
a power binary sensor, current state, next outage / outage end timestamps, today/tomorrow
schedules with 48 half-hour slots (`on` / `off` / `maybe`), a calendar and an event entity that
fires when the schedule changes or tomorrow's schedule is published. Install via HACS as a custom
repository, then add **Chernivtsi Outages** and pick your group (1–12).

[hacs-badge]: https://img.shields.io/badge/HACS-Custom-orange.svg
[hacs-url]: https://hacs.xyz/docs/faq/custom_repositories/
[validate-badge]: https://github.com/nickcheban/ha-chernivtsi-outages/actions/workflows/validate.yml/badge.svg
[validate-url]: https://github.com/nickcheban/ha-chernivtsi-outages/actions/workflows/validate.yml
