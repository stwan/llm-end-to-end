"""Бизнес-логика: сценарий суммаризации, кеш, LLM и fallback."""
import logging
import time
from cache.ttl_cache import TTLCache, cache_key
from config.logging_config import event
from llm.client import LLMClient, LLMError
from llm.prompt import build_prompt
from llm.postprocess import clean_response

FALLBACK = 'Сервис временно недоступен, попробуйте позже.'


def elapsed(start):
    return round((time.perf_counter() - start) * 1000, 2)


class ChatService:
    def __init__(self, settings):
        self.settings = settings
        self.cache = TTLCache(settings['cache_ttl_seconds'])
        self.client = LLMClient(settings)

    def handle(self, message, request_id):
        start = time.perf_counter()
        event('scenario_selected', request_id, 'business', scenario='summarization',
              duration_ms=elapsed(start))
        start = time.perf_counter()
        payload = build_prompt(message, self.settings)
        event('prompt_built', request_id, 'prompt', prompt=payload, duration_ms=elapsed(start))
        start = time.perf_counter()
        key = cache_key(payload, self.settings['api_url'])
        cached = self.cache.get(key)
        event('cache_hit' if cached is not None else 'cache_miss', request_id, 'cache',
              key=key, duration_ms=elapsed(start))
        if cached is not None:
            return {'status': 'ok', 'answer': cached, 'cached': True}, 200
        start = time.perf_counter()
        try:
            raw = self.client.generate(payload, request_id)
            event('llm_finished', request_id, 'llm', duration_ms=elapsed(start))
            start = time.perf_counter()
            answer = clean_response(raw)
            event('response_cleaned', request_id, 'postprocess', answer=answer,
                  duration_ms=elapsed(start))
        except LLMError as exc:
            event('fallback', request_id, 'fallback', level=logging.WARNING, reason=str(exc),
                  duration_ms=elapsed(start))
            # Ошибочные и fallback-ответы никогда не кешируются.
            return {'status': 'error', 'answer': FALLBACK, 'cached': False}, 503
        start = time.perf_counter()
        self.cache.set(key, answer)
        event('cache_store', request_id, 'cache', ttl_seconds=self.settings['cache_ttl_seconds'],
              duration_ms=elapsed(start))
        return {'status': 'ok', 'answer': answer, 'cached': False}, 200
