"""JSON-логирование в консоль и файл, без заголовков авторизации."""
import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

LOGGER = logging.getLogger('llm_service')


class JsonFormatter(logging.Formatter):
    def format(self, record):
        line = json.dumps({'timestamp': datetime.now(timezone.utc).isoformat(),
                           'level': record.levelname, 'event': record.getMessage(),
                           **getattr(record, 'fields', {})}, ensure_ascii=False)
        secret = getattr(LOGGER, 'secret', '')
        return line.replace(secret, '[REDACTED]') if secret else line


def configure_logging(path, level='INFO', log_content=True, secret=''):
    LOGGER.setLevel(level)
    LOGGER.log_content = log_content
    LOGGER.secret = secret
    LOGGER.propagate = False
    for handler in LOGGER.handlers[:]:
        LOGGER.removeHandler(handler)
        handler.close()
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    for handler in (logging.StreamHandler(sys.stdout),
                    logging.FileHandler(path, encoding='utf-8')):
        handler.setFormatter(JsonFormatter())
        LOGGER.addHandler(handler)


def event(name, request_id, stage, level=logging.INFO, **fields):
    # В prod сохраняем факт этапа и метаданные, но не пользовательский текст.
    if not getattr(LOGGER, 'log_content', True):
        for key in ('message', 'prompt', 'model_response', 'answer', 'result'):
            if key in fields:
                fields[key] = '[omitted]'
    LOGGER.log(level, name, extra={'fields': {'request_id': request_id,
                                              'stage': stage, **fields}})
