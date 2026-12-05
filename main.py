"""Точка входа: python main.py."""
from fastapi import FastAPI
import uvicorn

from api.routes import router
from config.settings import ROOT, load_settings
from config.logging_config import configure_logging
from services.chat import ChatService


def create_app(settings=None, log_path=None):
    settings = settings if settings is not None else load_settings()
    configure_logging(log_path or ROOT / settings['log_file'], settings['log_level'],
                      settings['log_content'], settings['api_key'])
    app = FastAPI(title='End-to-end LLM Service', docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings = settings
    app.state.service = ChatService(settings)
    app.include_router(router)
    return app


if __name__ == '__main__':
    app = create_app()
    uvicorn.run(app, host=app.state.settings['host'], port=app.state.settings['port'], access_log=False)
