"""HTTP-слой: JSON POST /chat, проверка поля message и ответы 200/400/503."""
import logging
import time
import uuid
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from config.logging_config import event
from services.chat import elapsed

router = APIRouter()


@router.post('/chat')
async def chat(request: Request):
    request_id = uuid.uuid4().hex
    total = time.perf_counter()
    event('request_received', request_id, 'api', method='POST', path='/chat')
    start = time.perf_counter()
    settings = request.app.state.settings
    reason = None
    try:
        data = await request.json()
    except (ValueError, UnicodeError):
        data, reason = None, 'Тело запроса должно содержать корректный JSON.'
    if reason is None:
        if not isinstance(data, dict) or 'message' not in data:
            reason = 'Обязательное поле message отсутствует.'
        elif not isinstance(data['message'], str) or not data['message'].strip():
            reason = 'Поле message должно быть непустой строкой.'
        elif len(data['message']) > settings['max_message_length']:
            reason = f"Длина message не должна превышать {settings['max_message_length']} символов."
    if reason:
        event('validation_error', request_id, 'validation', level=logging.WARNING,
              reason=reason, duration_ms=elapsed(start))
        result, status = {'status': 'error', 'answer': reason, 'cached': False}, 400
    else:
        message = data['message']
        event('validation_ok', request_id, 'validation', message=message, duration_ms=elapsed(start))
        try:
            result, status = await run_in_threadpool(request.app.state.service.handle, message, request_id)
        except Exception as exc:
            event('internal_error', request_id, 'api', level=logging.ERROR,
                  reason=type(exc).__name__, duration_ms=elapsed(start))
            result, status = {'status': 'error', 'answer': 'Внутренняя ошибка сервиса.', 'cached': False}, 500
    start = time.perf_counter()
    response = JSONResponse(result, status_code=status, headers={'X-Request-ID': request_id})
    event('response_sent', request_id, 'api', http_status=status, result=result,
          duration_ms=elapsed(start), total_duration_ms=elapsed(total))
    return response
