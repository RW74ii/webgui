"""Создание окна и запуск блокирующего GUI-цикла pywebview."""
from __future__ import annotations

from .config import AppConfig


class BackendAPI:
    """Пустая заглушка для будущих вызовов window.pywebview.api."""


def run_window(config: AppConfig, url: str) -> None:
    """Создать окно; вернуться после завершения GUI-цикла."""
    import webview

    webview.create_window(
        title=config.name,
        url=url,
        width=config.width,
        height=config.height,
        min_size=(1, 1),
        js_api=BackendAPI(),
    )
    # В API pywebview иконка относится к start, а не create_window.
    if config.logo is None:
        webview.start()
    else:
        webview.start(icon=str(config.logo))
