# Чек-лист итоговой работы

Фактические проверки новой версии проекта (не результаты предыдущего задания).

- [x] Установка зависимостей, запуск одной командой.
- [x] Ruff, автоматические тесты и проверка компиляции.
- [x] Реальный YandexGPT: HTTP 200, cache miss.
- [x] Идентичный запрос: HTTP 200, cache hit без вызова LLM, сравнение времени.
- [x] Ошибка ввода: HTTP 400.
- [x] Real network connection failure: HTTP 503, three attempts, fallback not cached.
- [x] Восстановление сети: HTTP 200.
- [x] Профили dev/prod и переопределение настроек.
- [x] Секреты отсутствуют в Git.
- [x] CI в Pull Request: Success.
- [x] PR с описанием архитектуры и чек-листом.
- [x] Скриншоты или видео фактического запуска и сценариев.

## Actual test results

Date: 2026-12-05.

Environment: Windows, Python 3.12.10, FastAPI 0.165.2.
LLM provider: YandexGPT, model yandexgpt/latest.

### Local automated checks

| Check | Result |
|---|---|
| Dependency installation | PASS |
| pip check | PASS |
| Ruff | PASS |
| Automated tests | 15/15 PASS |
| Python compilation | PASS |
| DEV and PROD configuration | PASS |

### Manual API tests

| Scenario | HTTP | Time, seconds | Result |
|---|---:|---:|---|
| valid | 200 | 1.125450 | PASS |
| cached | 200 | 0.011193 | PASS |
| missing | 400 | 0.007883 | PASS |
| empty | 400 | 0.007270 | PASS |
| too_long | 400 | 0.004147 | PASS |


### Cache performance

- Initial request: 1.125450 seconds.
- Cached request: 0.011193 seconds.
- Observed speedup: 100.55x.
- Identical response content: PASS.
- No repeated LLM call: PASS.
- Cache TTL: 600 seconds.

### Real network failure

- Cause observed: ConnectTimeout through VPN.
- HTTP response: 503.
- Attempts: 3.
- Retry delays: [1, 2] seconds.
- Fallback response: PASS.
- Fallback excluded from cache: PASS.
- Connection restored after VPN disconnection.
- Successful response after recovery: HTTP 200.

### PROD verification

- HTTP status: 200.
- Response time: 1.385939 seconds.
- Structured pipeline logging: PASS.
- Request content protection: PASS.
- Prompt content protection: PASS.
- Response content protection: PASS.
- Protected fields replaced with [omitted].

### Publication

GitHub Actions CI: SUCCESS.

- Workflow run: 47539505146.
- CI duration: 16 seconds.
- Dependency installation: PASS.
- Dependency consistency check: PASS.
- Ruff: PASS.
- Automated tests: PASS.
- Python compilation: PASS.
- Pull Request #1: created and verified.
- [Successful CI run](https://github.com/stwan/llm-end-to-end/actions/runs/47539505146).
- [Pull Request #1](https://github.com/stwan/llm-end-to-end/pull/1).


Raw logs, local credentials and virtual environments
are not intended for publication.


## Demonstration screenshots

- [Service startup](screenshots/01-startup.png)
- [DEV API tests](screenshots/02-dev-tests-1.png)
- [DEV test summary](screenshots/02-dev-tests-2.png)
- [Network failure and PROD tests](screenshots/03-fallback-and-prod-tests.png)
