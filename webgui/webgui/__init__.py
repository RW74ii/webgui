"""Публичный API webgui."""
from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path
from threading import current_thread, main_thread

from .config_reader import read_config
from .server import LocalServer
from .window import run_window

__all__ = ["start"]


def start(app: Callable[[], None]) -> None:
    """Вызвать конфигурацию и запустить одно окно в главном потоке."""
    if current_thread() is not main_thread():
        raise RuntimeError("webgui.start(app) нужно вызывать в главном потоке")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    root = Path.cwd().resolve()
    config = read_config(app, root)
    with LocalServer(config, root) as server:
        run_window(config, server.url)
