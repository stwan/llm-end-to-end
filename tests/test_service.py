"""Автопроверки с локальным HTTP-имитатором, без ключа и платных запросов."""
import json
import socket
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from fastapi.testclient import TestClient
from cache.ttl_cache import TTLCache, cache_key
from config.settings import load_settings
from config.logging_config import LOGGER
from llm.prompt import build_prompt
from main import create_app


class FakeProvider(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        self.server.calls += 1
        self.rfile.read(int(self.headers['Content-Length']))
        mode = self.path
        if mode == '/timeout':
            time.sleep(1.0)
        status = 503 if mode == '/unavailable' else 401 if mode == '/unauthorized' else 200
        if mode == '/invalid-json':
            body = b'not JSON'
        else:
            content = '   Тестовое резюме.   ' if mode != '/empty' else '   '
            data = {} if mode == '/invalid-structure' else {'choices': [{'message': {'content': content}}]}
            body = json.dumps(data, ensure_ascii=False).encode('utf-8')
        try:
            self.send_response(status)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except OSError:
            pass


class ServiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), FakeProvider)
        cls.server.calls = 0
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.log = Path(self.temp.name) / 'service.log'
        self.server.calls = 0

    def tearDown(self):
        for handler in LOGGER.handlers[:]:
            LOGGER.removeHandler(handler)
            handler.close()
        self.temp.cleanup()

    def client(self, path='/ok', **overrides):
        s = load_settings()
        s.update(log_level='INFO', log_content=True, api_key='test-key-not-real', folder_id='test-folder', model='gpt://test-folder/test-model',
                 api_url=f'http://127.0.0.1:{self.server.server_port}{path}',
                 timeout_seconds=0.5, backoff_seconds=0.01)
        s.update(overrides)
        return TestClient(create_app(s, self.log))

    def events(self):
        return [json.loads(line) for line in self.log.read_text(encoding='utf-8').splitlines()]

    def test_success_cache_and_logs(self):
        with self.client() as c:
            first = c.post('/chat', json={'message': 'Первый запрос'})
            second = c.post('/chat', json={'message': 'Первый запрос'})
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.json(), {'status':'ok', 'answer':'Тестовое резюме.', 'cached':False})
        self.assertEqual(second.json()['answer'], first.json()['answer'])
        self.assertTrue(second.json()['cached'])
        self.assertEqual(self.server.calls, 1)
        events = self.events()
        names = {e['event'] for e in events}
        self.assertTrue({'request_received','validation_ok','scenario_selected','prompt_built',
                         'cache_miss','cache_hit','llm_attempt','llm_response','response_cleaned',
                         'cache_store','response_sent'} <= names)
        self.assertIn('total_duration_ms', events[-1])
        self.assertNotIn('test-key-not-real', self.log.read_text(encoding='utf-8'))

    def test_invalid_input(self):
        with self.client() as c:
            for payload in ({}, {'message': ''}, {'message':'   '}, {'message':123}, {'message':'x'*1001}):
                with self.subTest(payload=str(payload)[:40]):
                    r = c.post('/chat', json=payload)
                    self.assertEqual(r.status_code,400)
                    self.assertTrue(r.json()['answer'])
            self.assertEqual(c.post('/chat', content='{', headers={'Content-Type':'application/json'}).status_code,400)
        self.assertEqual(self.server.calls,0)

    def check_fallback(self, path, expected_calls):
        with self.client(path) as c:
            response = c.post('/chat', json={'message':'Проверка сбоя'})
        self.assertEqual(response.status_code,503)
        self.assertFalse(response.json()['cached'])
        self.assertIn('временно недоступен', response.json()['answer'])
        self.assertEqual(self.server.calls, expected_calls)
        self.assertIn('fallback', [e['event'] for e in self.events()])

    def test_5xx_retry_and_fallback(self):
        self.check_fallback('/unavailable',3)
        self.assertEqual([e['delay_seconds'] for e in self.events() if e['event']=='llm_retry'],[0.01,0.02])

    def test_timeout_retry_and_fallback(self):
        self.check_fallback('/timeout',3)
        self.assertEqual(len([e for e in self.events() if e.get('reason')=='ReadTimeout' and e['event']=='llm_error']),3)

    def test_network_failure(self):
        # Сокет занимает порт, но не слушает его: локальный отказ соединения.
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0))
            port = sock.getsockname()[1]
            with self.client(api_url=f'http://127.0.0.1:{port}/chat', timeout_seconds=0.5) as c:
                response = c.post('/chat',json={'message':'Сбой соединения'})
        self.assertEqual(response.status_code,503)
        self.assertEqual(len([e for e in self.events() if e['event']=='llm_attempt']),3)

    def test_permanent_error_no_retry(self):
        self.check_fallback('/unauthorized',1)
        self.assertNotIn('llm_retry',[e['event'] for e in self.events()])

    def test_invalid_json(self):
        self.check_fallback('/invalid-json',1)

    def test_invalid_structure(self):
        self.check_fallback('/invalid-structure',1)

    def test_empty_model_answer(self):
        self.check_fallback('/empty',1)

    def test_fallback_not_cached(self):
        with self.client('/unavailable') as c:
            for _ in range(2):
                self.assertEqual(c.post('/chat',json={'message':'Одинаковый запрос'}).status_code,503)
        self.assertEqual(self.server.calls,6)
        self.assertEqual(len([e for e in self.events() if e['event']=='cache_miss']),2)

    def test_ttl_and_cache_key(self):
        from unittest.mock import patch
        cache = TTLCache(600)
        with patch('cache.ttl_cache.time.monotonic', return_value=100):
            cache.set('key','answer')
        with patch('cache.ttl_cache.time.monotonic', return_value=699):
            self.assertEqual(cache.get('key'),'answer')
        with patch('cache.ttl_cache.time.monotonic', return_value=700):
            self.assertIsNone(cache.get('key'))
        s = load_settings()
        original = build_prompt('text',s)
        key = cache_key(original,s['api_url'])
        for field,value in [('model','other-model'),('temperature',0.9),('system_prompt','other prompt')]:
            modified = build_prompt('text',dict(s,**{field:value}))
            self.assertNotEqual(key,cache_key(modified,s['api_url']))
        self.assertNotEqual(key,cache_key(build_prompt('different text',s),s['api_url']))


    def test_profiles_and_env_override(self):
        from unittest.mock import patch
        with patch.dict('os.environ', {'APP_ENV': 'dev'}, clear=True), patch('config.settings.load_dotenv'):
            dev = load_settings()
        with patch.dict('os.environ', {'APP_ENV': 'prod', 'TIMEOUT_SECONDS': '7', 'PORT': '9000'}, clear=True), patch('config.settings.load_dotenv'):
            prod = load_settings()
        self.assertEqual(dev['profile'], 'dev')
        self.assertEqual(prod['profile'], 'prod')
        self.assertTrue(dev['log_content'])
        self.assertFalse(prod['log_content'])
        self.assertEqual(prod['timeout_seconds'], 7)
        self.assertEqual(prod['port'], 9000)
        self.assertNotEqual(dev['log_file'], prod['log_file'])

    def test_internal_error(self):
        from unittest.mock import patch
        with self.client() as c:
            with patch.object(c.app.state.service, 'handle', side_effect=RuntimeError('private detail')):
                r = c.post('/chat', json={'message': 'Test'})
        self.assertEqual(r.status_code, 500)
        self.assertNotIn('private detail', r.text)
        self.assertIn('internal_error', [e['event'] for e in self.events()])

    def test_missing_credentials(self):
        with self.client(api_key='') as c:
            r = c.post('/chat', json={'message': 'Test'})
        self.assertEqual(r.status_code, 503)
        self.assertEqual(self.server.calls, 0)
        self.assertIn('fallback', [e['event'] for e in self.events()])

    def test_prod_does_not_log_text(self):
        with self.client(log_content=False) as c:
            r = c.post('/chat', json={'message': 'private example'})
        self.assertEqual(r.status_code, 200)
        data = self.log.read_text(encoding='utf-8')
        self.assertNotIn('private example', data)
        self.assertIn('prompt_built', data)
        self.assertIn('llm_response', data)


if __name__ == '__main__':
    unittest.main()
