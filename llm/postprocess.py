"""Проверка структуры ответа модели и удаление внешних пробелов."""
from llm.client import LLMError


def clean_response(data):
    try:
        text = data['choices'][0]['message']['content']
        if not isinstance(text, str) or not text.strip():
            raise ValueError('empty_content')
        return text.strip()
    except (KeyError, IndexError, TypeError, ValueError):
        raise LLMError('invalid_response_structure') from None
