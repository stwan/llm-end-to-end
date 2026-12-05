"""Потокобезопасный кеш в памяти с TTL на монотонных часах."""
import hashlib
import json
import threading
import time


def cache_key(payload, api_url):
    # Включены все параметры генерации, включая системный промпт.
    serialized = json.dumps({'payload': payload, 'api_url': api_url},
                            ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(serialized.encode('utf-8')).hexdigest()


class TTLCache:
    def __init__(self, ttl):
        self.ttl = ttl
        self.data = {}
        self.lock = threading.Lock()

    def get(self, key):
        with self.lock:
            now = time.monotonic()
            # Удаляем истёкшие элементы и при обращении к другому ключу.
            for expired in [k for k, (deadline, _) in self.data.items() if deadline <= now]:
                del self.data[expired]
            item = self.data.get(key)
            return None if item is None else item[1]

    def set(self, key, value):
        with self.lock:
            self.data[key] = (time.monotonic() + self.ttl, value)
