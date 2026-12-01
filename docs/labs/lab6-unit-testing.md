# Лабораторная №6 — модульное тестирование и покрытие

## Условия запуска

Дата: 30.11.2026. Исходный снимок приложения: `c826b8e`. Итоговый код с
лабораторными тестами и условной CSRF-политикой находится в коммите `2b58362`
и включен в `main` коммитом `dd4116b`. Coverage-команды запускались на дереве
`2b58362`, вошедшем в этот merge. Ubuntu 26.04.1 LTS x86_64; Python 3.14.4;
Django 6.1.2;
coverage.py 7.18.0; Flutter 3.50.0; Dart 3.14.0. Android debug APK собран
успешно.

Команды:

```bash
cd backend
SEED_USER_PASSWORD= .venv/bin/coverage run --branch --source=apps manage.py test
.venv/bin/coverage report -m
.venv/bin/coverage html
```

Для оценки именно production-кода, без выполнения строк самих тестов:

```bash
.venv/bin/coverage report --omit='*/test*.py,*/tests.py' -m
```

```bash
cd mobile
flutter test --coverage
flutter analyze
```

## Результаты

| Проверка | Результат |
|---|---|
| Django backend | 88 тестов пройдены; `manage.py check` без замечаний |
| Backend, исходная команда `--source=apps` | 98.08% coverage.py combined; 98.67% statement coverage; 93.89% branch coverage |
| Backend production, исключены `test*.py`/`tests.py` | 95.12% combined; 96.41% statements (457/474); 89.00% branches (89/100) |
| Flutter | 25 тестов пройдены |
| Flutter line coverage | 82.68% (506/612 строк из `mobile/coverage/lcov.info`) |
| Flutter analyzer | `No issues found` |
| Android | `flutter build apk --debug` успешно; APK создан в `mobile/build/app/outputs/flutter-apk/app-debug.apk` |
| Миграции и Django settings | `manage.py check` без замечаний; `makemigrations --check --dry-run` — `No changes detected` |

Первый показатель backend повторяет буквально команду из задания и включает
тестовые модули, поскольку они находятся внутри `apps`. Для оценки качества
production-кода показатель со снятыми тестовыми файлами — более корректный.
`coverage html` сформировал локальный отчет `backend/htmlcov/index.html`, а
Flutter сохранил LCOV в `mobile/coverage/lcov.info`. Оба каталога являются
генерируемыми/игнорируемыми Git-артефактами; команды выше воспроизводят их.
Сохраненные сводки: [backend](assets/lab6/backend-coverage.txt) и
[Flutter](assets/lab6/flutter-coverage.txt).

## Разделение тестов

### Django

| Тип | Что входит | Проверяемые свойства |
|---|---|---|
| Изолированные unit-тесты | `SubtractIntervalsTests` в `bookings/test_availability.py` (`SimpleTestCase`) | Вычитание, сортировка, объединение/перекрытие интервалов, клиппинг и некорректный рабочий интервал; ORM не используется |
| Django component/integration | `AvailableIntervalsQueryTests` в `bookings/test_availability.py`; граничный тест в `bookings/test_create_booking_api.py` | Проверки, использующие ORM, Django `TestCase` и доменные проверки с обращением к данным |
| Model | `*/test_models.py` | Связи, ограничения, допустимые длительности, строковое представление |
| API/component | booking, availability, auth, maintenance тесты, включая `test_create_booking_api.py` | HTTP-методы/коды, JSON, JWT, бизнес-валидация, ownership |
| Admin | `users/test_admin.py`, `users/test_admin_stats.py`, `maintenance/test_admin.py` | Регистрация моделей, поиск/фильтры, действие закрытия заявки, dashboard статистика |
| Management command | `users/tests.py` | Идемпотентность, настройки seed-пользователей, безопасность создания администратора |
| API integration workflow | maintenance API сценарий | Создание заявки меняет доступность кабинки; закрытие заявки возвращает ее в расписание |

Количество backend-тестов: 88, из них не все являются unit-тестами. «Django
component/integration» здесь означает совместную проверку нескольких
компонентов Django и ORM через тестовую базу; это не нагрузочный тест и не
проверка одновременных запросов к production PostgreSQL.

### Flutter

| Тип | Число | Область |
|---|---:|---|
| Repository/network unit tests | 13 | Авторизация, расписание, бронь, отмена, заявка, JWT interceptor, secure storage; HTTP-адаптер подменяется |
| Widget tests | 12 | Login/register, расписание, booking sheet, мои брони, maintenance form, router и базовый widget |
| Всего | 25 | Все тесты прошли |

Widget-тесты проверяют интерфейс и управляемые фейки, но не реальную сеть и не
реальный Django сервер. Отдельно добавлены: перебор граничных длительностей
бронирования `14, 15, 16, 29, 30, 31, 44, 45, 46` и три теста Flutter
`AuthRepository` на login, register, сохранение токенов и malformed response.

## Интерпретация покрытия

Backend production-кода: branch coverage ниже statement coverage. Непокрытые
ветви сосредоточены в основном в граничных/ошибочных ветках регистрации,
валидации брони, доступности и аутентификации. Представление booking/service
имеет 93% в комбинированном отчете; users view — 84%; Django Admin-модули
покрыты тестами.

Flutter: 82.68% строк; менее покрыты auth repository (81.48%), router (71.43%),
schedule screen (71.82%), maintenance screen (75.86%) и список броней
(76.56%). В этих участках остаются состояния загрузки/ошибки/пустого ответа,
навигационные ветви и обработка исключений. Не следует трактовать непокрытую
строку как автоматически неисправную: она показывает отсутствие исполнения
текущим набором.

**Интеграционная проблема CSRF:** ранее Android-логи показывали
`403 CSRF cookie not set` для JWT POST `/api/bookings` и `/api/maintenance`.
В итоговом коде добавлена условная политика: JWT-запросы проверяются без
cookie; session-auth остается под CSRF-защитой. Публичная регистрация не
использует сессию и доступна без CSRF cookie. Это проверено через
`Client(enforce_csrf_checks=True)` для регистрации, создания брони, заявки и
DELETE отмены, включая отказ в session fallback при невалидном JWT. Полный
suite (88 тестов) прошел; физический Android E2E всё еще требует устройства.

Нет подключенного Android-эмулятора/телефона; `flutter devices` показывает
только Linux и Chrome. Chrome-запуск не состоялся: проект не настроен для Web.
Поэтому ручной прогон и скриншоты физического UI отсутствуют; APK-сборка и
widget-тесты не подменяют эту проверку.

## Контрольные вопросы

1. **Arrange–Act–Assert.** Arrange подготавливает пользователя, кабинку,
   токен и время; Act выполняет один вызов API/метода; Assert сравнивает
   результат и побочный эффект, например HTTP 409 и отсутствие записи.
2. **Зачем unit-тесты.** Они быстро проверяют отдельную единицу логики,
   фиксируют контракт и локализуют регрессию без необходимости запускать весь
   пользовательский сценарий.
3. **Покрытие.** Доля исполняемых строк/ветвей, пройденных набором тестов.
   Высокий процент не доказывает правильность ожиданий и не заменяет тест
   граничных условий. Для backend поэтому указаны отдельно statement и branch.
4. **Mock и stub.** Stub возвращает подготовленный ответ; mock также позволяет
   проверить ожидаемое взаимодействие. Flutter HTTP adapter и widget fakes
   изолируют тест от реального сервера.
5. **Планирование.** От требований и риска перейти к классам эквивалентности,
   границам, сценариям ошибок и владельцу/состоянию данных; задать ожидаемый
   ответ до реализации теста.
6. **Организация.** Один проверяемый исход на тест, независимая подготовка,
   читаемые имена, Arrange–Act–Assert, явные ожидаемые значения, отсутствие
   зависимости от порядка выполнения и секретов/локальной базы.
7. **White-box и black-box.** Unit-тестирование — уровень/объем тестирования,
   не самостоятельная техника проектирования. Тест может быть black-box
   (контракт без знания реализации) или white-box (ветви/условия кода).
8. **Применение в проекте.** Черный ящик: HTTP-контракт и UI-результат.
   Белый ящик: ветви `subtract_intervals`, проверки времени и статусов,
   ветви обработки токена и admin action; branch coverage помогает найти
   непроверенные переходы.
