"""HTTP-клиент Yandex AI Studio: ограниченные повторы временных ошибок."""
import logging
import time
import httpx
from config.logging_config import event


class LLMError(Exception):
    pass


class LLMClient:
    def __init__(self, settings):
        self.settings = settings

    def generate(self, payload, request_id):
        s = self.settings
        if not s['api_key'] or not s['folder_id']:
            event('llm_not_configured', request_id, 'llm', level=logging.ERROR)
            raise LLMError('not_configured')
        headers = {'Authorization': 'Api-Key ' + s['api_key'],
                   'OpenAI-Project': s['folder_id'], 'Content-Type': 'application/json'}
        for attempt in range(1, s['max_attempts'] + 1):
            start = time.perf_counter()
            event('llm_attempt', request_id, 'llm', attempt=attempt)
            retryable = False
            try:
                response = httpx.post(s['api_url'], json=payload, headers=headers,
                                      timeout=s['timeout_seconds'], follow_redirects=False)
                status = response.status_code
                if 500 <= status <= 599:
                    reason, retryable = f'http_{status}', True
                elif not 200 <= status <= 299:
                    reason = f'http_{status}'
                else:
                    try:
                        data = response.json()
                    except ValueError:
                        event('llm_parse_error', request_id, 'llm', level=logging.ERROR,
                              reason='invalid_json', attempt=attempt,
                              duration_ms=round((time.perf_counter()-start)*1000, 2))
                        raise LLMError('invalid_json') from None
                    event('llm_response', request_id, 'llm', attempt=attempt, status=status,
                          model_response=data, duration_ms=round((time.perf_counter()-start)*1000, 2))
                    return data
            except (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError) as exc:
                reason, retryable = type(exc).__name__, True
            except (httpx.HTTPError, httpx.InvalidURL) as exc:
                reason = type(exc).__name__
            event('llm_error', request_id, 'llm', level=logging.WARNING,
                  reason=reason, retryable=retryable, attempt=attempt,
                  duration_ms=round((time.perf_counter()-start)*1000, 2))
            if not retryable or attempt == s['max_attempts']:
                raise LLMError(reason)
            delay = s['backoff_seconds'] * 2 ** (attempt - 1)
            event('llm_retry', request_id, 'llm', attempt=attempt, delay_seconds=delay)
            time.sleep(delay)
        raise LLMError('attempts_exhausted')
