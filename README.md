# End-to-end LLM-сервис с CI, конфигурацией и PR

Учебный production-like сервис суммаризации текста: FastAPI, Python 3.9+, YandexGPT. Проверяемая версия Python — 3.12. Интерфейс — POST `/chat`: текст до 1000 символов, ответ на русском в 1–3 предложениях. Сервис не требует Docker, Redis или внешнего сервера.

## Архитектура

`HTTP API → валидация → бизнес-сценарий → prompt builder → TTL-кеш → LLM (timeout/retry) → постобработка → JSON-ответ`.

- `api/routes.py`: JSON, валидация, HTTP 200/400/503/500, идентификатор запроса.
- `services/chat.py`: координация сценария, кеш, fallback.
- `llm/`: системный и пользовательский промпты, HTTP-клиент, проверка структуры и очистка результата.
- `cache/`: потокобезопасный кеш в памяти, TTL; ключ SHA-256 учитывает полный запрос, модель, температуру, системный промпт и адрес API. Fallback не кешируется.
- `config/`: отдельные профили dev/prod и переопределение через переменные окружения, JSON-логи.
- `tests/`: автоматические тесты, локальный HTTP-имитатор, без реального ключа и платных запросов.
- `.github/workflows/ci.yml`: CI на push в main и pull_request.

## Установка и запуск

Требуются Python 3.9+, Git, curl. Для реальных запросов необходим API-ключ Yandex AI Studio с правом генерации текста и ID каталога. Вызовы могут тарифицироваться.

```bash
python -m venv venv
# Windows Git Bash:
source venv/Scripts/activate
# Linux/macOS вместо предыдущей строки: source venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

В `.env` укажите `YANDEX_API_KEY` и `YANDEX_FOLDER_ID`. Ключ не передавайте в запросах и не публикуйте. Документация: [API-ключ](https://aistudio.yandex.ru/ru/docs/ai-studio/operations/get-api-key), [Chat Completions](https://aistudio.yandex.ru/ru/docs/ai-studio/operations/generation/completions-basic).

```bash
python main.py
```

Сервис dev доступен на `http://127.0.0.1:8003/chat`. Остановка — Ctrl+C.

## Конфигурации dev и prod

`APP_ENV=dev` (по умолчанию) или `APP_ENV=prod`. Профили хранятся в `config/dev.json` и `config/prod.json`. Переменные окружения имеют приоритет над `.env`, а затем над профилем. В `.env.example` перечислены все переопределения. URL, модель, температура, лимиты, таймаут, число попыток, задержка, TTL, системная инструкция, host, port, файл и уровень логов вынесены в конфигурацию.

| Параметр | dev | prod |
|---|---|---|
| Порт | 8003 | 8004 |
| Файл журнала | logs/dev.log | logs/prod.log |
| Содержимое запросов/промптов/ответов | Логируется | Скрыто, события сохраняются |
| Таймаут сетевой операции | 10 с | 10 с |
| Попытки | 3 | 3 |
| TTL | 600 с | 600 с |

Запуск prod в Git Bash или Linux: `APP_ENV=prod python main.py`. На Windows PowerShell: `$env:APP_ENV='prod'; python main.py`. Это профиль локального запуска, не развёртывание в публичной сети. В dev используйте только учебный текст без персональных данных. API-ключ маскируется в логах, заголовки авторизации не логируются.

## API и примеры

POST `/chat`, Content-Type: application/json, поле `message` — непустая строка не длиннее 1000 символов. Запросы ниже выполняются во втором терминале из папки проекта с активированным venv.

```bash
python -c 'import json; print(json.dumps({"message":"CI automates code checks and tests. CD automates application delivery."}))' | curl -sS -i -X POST http://127.0.0.1:8003/chat -H 'Content-Type: application/json' --data-binary @-
```

HTTP 200, пример (фактический текст может отличаться):

```json
{"status":"ok","answer":"CI автоматизирует проверку кода, а CD — доставку приложений.","cached":false}
```

Повторите идентичный запрос в течение TTL: HTTP 200, тот же ответ, `cached:true`; в логах `cache_hit`, без нового `llm_attempt`.

```bash
printf '{}' | curl -sS -i -X POST http://127.0.0.1:8003/chat -H 'Content-Type: application/json' --data-binary @-
```

HTTP 400: `{"status":"error","answer":"Обязательное поле message отсутствует.","cached":false}`.

Сетевой сбой: временно отключите интернет, не останавливая сервер, и отправьте новый некешированный запрос. Или запустите отдельный экземпляр с тестовыми данными и недоступным локальным портом:

```bash
YANDEX_API_KEY=test-only YANDEX_FOLDER_ID=test-folder LLM_API_URL=http://127.0.0.1:1/chat PORT=8005 LOG_FILE=logs/failure.log python main.py
```

Отправьте валидный запрос на порт 8005. HTTP 503: `{"status":"error","answer":"Сервис временно недоступен, попробуйте позже.","cached":false}`. Временные сетевые ошибки, таймауты и 5xx повторяются до трёх попыток с задержками 1 и 2 с. Постоянные ошибки и ошибки парсинга не повторяются. Непредвиденная внутренняя ошибка — HTTP 500 без деталей исключения.

## Логирование

Приложение пишет JSON-строки в консоль и файл профиля: request_id, stage, event, level, timestamp, время этапов. События включают request_received, validation_ok/error, prompt_built, llm_attempt/response/error/retry, fallback, cache_hit/miss/store, response_sent. Не публикуйте сырые логи.

## CI и автоматические тесты

```bash
python -m pip install -r requirements-dev.txt
python -m pip check
python -m ruff check .
python -m unittest discover -s tests -v
python -m compileall -q main.py api services llm cache config tests
```

GitHub Actions выполняет те же проверки на Python 3.12 при PR и push в main. Секреты в CI не требуются: тесты используют локальный имитатор. Проверяются валидный запрос, кеш, TTL, ключ кеша, валидация, сеть, таймаут, 5xx, 4xx без ретраев, битый JSON, пустой ответ, отсутствие ключа, внутренняя ошибка, профили и безопасное логирование.

Результаты фактических проверок будут зафиксированы в [TESTING.md](TESTING.md) после локального запуска и CI. Демонстрационные материалы добавляются после реального тестирования.


## Verification results

- GitHub Actions CI: SUCCESS.
- Local automated tests: 15/15 PASS.
- Manual DEV tests: 5/5 PASS.
- PROD API and logging protection: PASS.
- Network failure and fallback: PASS.
- Observed cache speedup: 100.55x.
- Detailed test results: [TESTING.md](TESTING.md).
- Demonstration screenshots: [screenshots](screenshots/).
- [Successful CI run](https://github.com/stwan/llm-end-to-end/actions/runs/47539505146).
- [Pull Request #1](https://github.com/stwan/llm-end-to-end/pull/1).
