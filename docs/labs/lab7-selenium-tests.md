# Лабораторная №7 — Selenium-тесты Django Admin

## Область проверки

Selenium проверяет административный интерфейс Django в браузере:

1. Вход администратора.
2. Просмотр списка заявок.
3. Поиск конкретной заявки.
4. Фильтрация списка по статусу.
5. Закрытие заявки административным действием.
6. Проверка обновленного статуса в интерфейсе и базе данных.
7. Отрицательная проверка: обычный пользователь не может войти в Django Admin.

Проверки бизнес-логики и доступности кабинки после закрытия заявки также
покрыты отдельным Django-тестом
[`apps/maintenance/test_admin.py`](../../backend/apps/maintenance/test_admin.py).
Selenium-тесты проверяют пользовательское взаимодействие через браузер и не
заменяют эти тесты.

## Запуск

Установить тестовые зависимости:

```bash
cd backend
.venv/bin/python -m pip install -r requirements-test.txt
```

Для Firefox, установленного обычным системным пакетом, запустить:

```bash
.venv/bin/python manage.py test \
  apps.maintenance.test_admin_selenium \
  --settings=config.test_settings
```

Тесты работают с отдельной временной SQLite-базой из `config.test_settings`;
основная PostgreSQL-база проекта не используется.

Если Firefox или geckodriver установлены нестандартно, их расположения можно
передать через `FIREFOX_BINARY` и `GECKODRIVER`. Для Snap-установки Firefox
команда на проверенной машине:

```bash
FIREFOX_BINARY=/snap/firefox/current/usr/lib/firefox/firefox \
GECKODRIVER=/snap/firefox/current/usr/lib/firefox/geckodriver \
.venv/bin/python manage.py test \
  apps.maintenance.test_admin_selenium \
  --settings=config.test_settings
```

По умолчанию браузер запускается в headless-режиме. Чтобы видеть окно Firefox,
установить `SELENIUM_HEADLESS=0`:

```bash
SELENIUM_HEADLESS=0 \
FIREFOX_BINARY=/snap/firefox/current/usr/lib/firefox/firefox \
GECKODRIVER=/snap/firefox/current/usr/lib/firefox/geckodriver \
.venv/bin/python manage.py test \
  apps.maintenance.test_admin_selenium \
  --settings=config.test_settings \
  --verbosity=2
```

Для видимого окна требуется графическая сессия. Тестовые учетные данные
создаются в коде тестов и используются только в изолированной тестовой базе.

## Результат прогона

Прогон выполнен 05.12.2026:

| Компонент | Версия |
|---|---|
| Python | 3.14.4 |
| Django | 6.1.2 |
| Selenium | 4.38.0 |
| Firefox | 158.0.1 |
| geckodriver | 0.37.1 |
| База Selenium-прогона | SQLite in-memory (`config.test_settings`) |

Результат: **5 Selenium-тестов пройдены, ошибок нет**. Проверка относится к
браузерному пользовательскому потоку Django Admin на временной SQLite и не
подтверждает поведение PostgreSQL или мобильного приложения.
