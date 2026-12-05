"""Формирование запроса: системная инструкция и отдельное сообщение пользователя."""


def build_prompt(message, settings):
    return {'model': settings['model'], 'temperature': settings['temperature'],
            'max_tokens': settings['max_tokens'], 'stream': False,
            'messages': [{'role': 'system', 'content': settings['system_prompt']},
                         {'role': 'user', 'content': message}]}
