# Сервис международной доставки

Микросервис для регистрации посылок и расчёта стоимости их доставки в рублях. Пользователи работают без авторизации: каждая посылка доступна только в рамках сессии, в которой она была создана.

**Стек:** Python 3.14, FastAPI, Pydantic, SQLAlchemy (async), MySQL 8.4, Redis 7, Alembic, APScheduler, HTTPX, Docker Compose, Poetry. Для проверок используются pytest, Ruff, mypy и Bandit.

## Запуск

Для запуска нужен Docker с поддержкой Docker Compose. Устанавливать Python, MySQL и Redis отдельно не требуется.

1. Скопировать `.env.example` в `.env`:

   ```bash
   cp .env.example .env
   ```

   В Windows PowerShell можно использовать `Copy-Item .env.example .env`.

2. В файле `.env` задать свои `MYSQL_PASSWORD` и `MYSQL_ROOT_PASSWORD`, установить `DEBUG=false`. Остальные значения из примера подходят для локального запуска через Docker.

3. Запустить приложение:

   ```bash
   docker compose up -d --build
   ```

При первом запуске Alembic автоматически создаёт таблицы в пустой MySQL и добавляет три типа посылок. Отдельно выполнять миграции не нужно.

- API: http://localhost:8000
- Swagger: http://localhost:8000/docs
- Проверка работы: http://localhost:8000/health

Для просмотра логов:

```bash
docker compose logs -f app
```

Для остановки:

```bash
docker compose down
```

Данные MySQL сохраняются в Docker volume. Команда `docker compose down -v` удаляет этот том с данными.

## Переменные окружения

Все переменные перечислены в `.env.example`.

| Переменная | Назначение |
| --- | --- |
| `APP_NAME` | Название приложения в Swagger |
| `APP_ENV` | Режим: `development`, `testing` или `production` |
| `DEBUG` | Режим отладки; для обычного запуска — `false` |
| `LOG_LEVEL` | Уровень логирования, например `INFO` |
| `MYSQL_HOST`, `MYSQL_PORT` | Адрес и порт MySQL |
| `MYSQL_DATABASE` | Имя базы данных |
| `MYSQL_USER`, `MYSQL_PASSWORD` | Пользователь и пароль MySQL |
| `MYSQL_ROOT_PASSWORD` | Пароль root для запуска MySQL в Docker |
| `REDIS_HOST`, `REDIS_PORT`, `REDIS_DB` | Настройки Redis |
| `SESSION_COOKIE_NAME` | Имя cookie анонимной сессии |
| `SESSION_TTL_SECONDS` | Срок жизни cookie в секундах |
| `SCHEDULER_INTERVAL_MINUTES` | Интервал расчёта доставки в минутах (по умолчанию 5) |
| `CBR_API_URL` | Адрес API с курсом доллара |
| `CBR_CACHE_TTL_SECONDS` | Время хранения курса в Redis |
| `CBR_REQUEST_TIMEOUT_SECONDS` | Таймаут запроса курса валют |
| `CALCULATION_BATCH_SIZE` | Число посылок в одном пакете расчёта |

При запуске через Docker адреса MySQL и Redis внутри приложения автоматически устанавливаются как `mysql` и `redis`. Файл `.env` с реальными паролями не следует добавлять в Git.

## API

Методы работают без авторизации. Запросы, ответы и ошибки возвращаются в JSON. При обращении к `/parcels` сервис устанавливает cookie сессии. Для доступа к созданным посылкам эту cookie необходимо передавать в следующих запросах.

### 1. Получение типов посылок

`GET /parcel-types`

Возвращает три типа посылок с их ID: одежда, электроника и разное.

```bash
curl http://localhost:8000/parcel-types
```

### 2. Регистрация посылки

`POST /parcels`

Принимает название, вес в килограммах, ID типа и стоимость содержимого в долларах. Данные валидируются через Pydantic. Числовые значения можно передавать числами JSON.

```bash
curl -c session.txt -b session.txt -X POST http://localhost:8000/parcels \
  -H "Content-Type: application/json" \
  -d '{"name":"Куртка","weight":2.5,"type_id":1,"declared_value_usd":100}'
```

Ответ (`201 Created`):

```json
{"parcel_id": 1}
```

### 3. Список своих посылок

`GET /parcels`

Возвращает посылки текущей сессии, включая название типа и стоимость доставки. Поддерживаются пагинация (`limit`, `offset`) и фильтрация по типу (`type_id`) и наличию расчёта (`is_calculated`).

```bash
curl -b session.txt "http://localhost:8000/parcels?type_id=1&is_calculated=false&limit=10&offset=0"
```

Пример ответа до расчёта:

```json
{
  "items": [
    {
      "id": 1,
      "name": "Куртка",
      "weight": "2.500",
      "parcel_type": {"id": 1, "name": "Одежда"},
      "declared_value_usd": "100.00",
      "delivery_cost_rub": "Не рассчитано",
      "created_at": "2026-12-08T12:00:00",
      "calculated_at": null
    }
  ],
  "total": 1,
  "limit": 10,
  "offset": 0
}
```

### 4. Получение посылки по ID

`GET /parcels/{parcel_id}`

Возвращает данные посылки только в рамках текущей сессии. Для чужого или несуществующего ID возвращается JSON-ошибка `404`.

```bash
curl -b session.txt http://localhost:8000/parcels/1
```

### 5. Проверка доступности

`GET /health`

```bash
curl http://localhost:8000/health
```

Ответ:

```json
{"status": "ok"}
```

Ошибки API имеют единый JSON-формат. Например, для неизвестной посылки:

```json
{"error": {"code": "NOT_FOUND", "message": "Parcel not found"}}
```

## Расчёт стоимости доставки

Для необработанных посылок стоимость рассчитывается каждые 5 минут:

```text
Стоимость = (вес * 0.5 + стоимость содержимого в USD * 0.01) * курс USD/RUB
```

Курс берётся из `https://www.cbr-xml-daily.ru/daily_json.js` и кэшируется в Redis. Пока расчёт не выполнен, поле `delivery_cost_rub` содержит строку `"Не рассчитано"`.

Запустить расчёт вручную, не дожидаясь расписания:

```bash
docker compose exec app python -m commands.calculate_delivery_costs
```

## Тесты

Для полного запуска тестов с отдельной временной MySQL нужен только Docker:

```bash
docker compose --profile test run --build --rm tests
```

Для локальной проверки нужны Python, Poetry и установленные зависимости:

```bash
poetry install
make check
poetry run pre-commit run --all-files
```

`make check` запускает Ruff, mypy, Bandit и pytest. Локально интеграционные тесты без тестовой MySQL пропускаются; команда Docker выше выполняет и их.

## Принятые решения

- **Сессии без авторизации.** UUID хранится в cookie `HttpOnly`; выборка посылок ограничена идентификатором сессии. Если cookie потеряна, получить старые посылки из новой сессии нельзя.
- **Фоновый расчёт.** Стоимость не вычисляется при создании посылки, а обновляется периодической задачей. Есть отдельная команда для ручного запуска.
- **Точность и конкурентная обработка.** Для денежных расчётов используется `Decimal`, а блокировки строк MySQL предотвращают одновременную обработку одной посылки несколькими запусками задачи.
- **Автоматические миграции.** Alembic запускается перед стартом FastAPI, поэтому пустая база подготавливается автоматически.
