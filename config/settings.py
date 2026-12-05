"""Профили dev/prod и переопределение параметров из окружения."""
import json
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]


def load_settings():
    load_dotenv(ROOT / '.env', override=False)
    profile = os.getenv('APP_ENV', 'dev').strip()
    if profile not in ('dev', 'prod'):
        raise ValueError('APP_ENV must be dev or prod')
    settings = json.loads((ROOT / 'config' / f'{profile}.json').read_text(encoding='utf-8'))
    fields = {
        'LLM_API_URL': ('api_url', str),
        'LLM_MODEL': ('model_name', str),
        'SYSTEM_PROMPT': ('system_prompt', str),
        'TEMPERATURE': ('temperature', float),
        'MAX_TOKENS': ('max_tokens', int),
        'MAX_MESSAGE_LENGTH': ('max_message_length', int),
        'CACHE_TTL_SECONDS': ('cache_ttl_seconds', int),
        'TIMEOUT_SECONDS': ('timeout_seconds', float),
        'MAX_ATTEMPTS': ('max_attempts', int),
        'BACKOFF_SECONDS': ('backoff_seconds', float),
        'HOST': ('host', str),
        'PORT': ('port', int),
        'LOG_FILE': ('log_file', str),
        'LOG_LEVEL': ('log_level', str),
    }
    for env, (field, convert) in fields.items():
        if env in os.environ:
            try:
                settings[field] = convert(os.environ[env])
            except ValueError:
                raise ValueError(f'Invalid setting: {env}') from None
    if not 1 <= settings['port'] <= 65535:
        raise ValueError('Invalid PORT')
    if not 1 <= settings['max_attempts'] <= 3:
        raise ValueError('MAX_ATTEMPTS must be 1..3')
    if not 0 <= settings['temperature'] <= 1:
        raise ValueError('TEMPERATURE must be 0..1')
    for field in ('timeout_seconds', 'cache_ttl_seconds', 'max_tokens', 'max_message_length'):
        if not settings[field] > 0:
            raise ValueError(f'Invalid setting: {field}')
    if not settings['backoff_seconds'] >= 0:
        raise ValueError('Invalid BACKOFF_SECONDS')
    if settings['log_level'] not in ('INFO', 'WARNING', 'ERROR', 'DEBUG'):
        raise ValueError('Invalid LOG_LEVEL')
    folder = os.getenv('YANDEX_FOLDER_ID', '').strip()
    settings.update(profile=profile, api_key=os.getenv('YANDEX_API_KEY', '').strip(),
                    folder_id=folder, model=f"gpt://{folder}/{settings['model_name']}")
    return settings
