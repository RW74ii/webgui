"""Чтение локальных переменных app() в момент завершения её кадра."""
from __future__ import annotations

import inspect
import sys
import warnings
from collections.abc import Callable
from pathlib import Path
from types import FrameType

from .config import AppConfig, parse_resolution


def _capture_locals(app: Callable[[], None]) -> dict[str, object]:
    """Вызвать обычную Python-функцию один раз и скопировать её locals."""
    if not inspect.isfunction(app):
        raise TypeError("app должна быть обычной Python-функцией")
    if (
        inspect.iscoroutinefunction(app)
        or inspect.isgeneratorfunction(app)
        or inspect.isasyncgenfunction(app)
    ):
        raise TypeError("app должна быть синхронной функцией без yield")
    try:
        inspect.signature(app).bind()
    except TypeError as exc:
        raise TypeError("app должна вызываться без аргументов") from exc

    captured: dict[str, object] | None = None
    target: FrameType | None = None
    caller = inspect.currentframe()
    previous_profile = sys.getprofile()

    def profile(frame: FrameType, event: str, arg: object) -> None:
        """Выбрать прямой вызов app и прочитать его кадр на return."""
        nonlocal captured, target
        if (
            event == "call"
            and frame.f_code is app.__code__
            and frame.f_back is caller
        ):
            target = frame
        elif event == "return" and frame is target:
            captured = dict(inspect.getargvalues(frame).locals)
            target = None

    try:
        sys.setprofile(profile)
        result = app()
    finally:
        sys.setprofile(previous_profile)
        target = None
        del caller

    if result is not None:
        raise ValueError("app() — блок конфигурации и не должна возвращать значение")
    if captured is None:
        raise RuntimeError("Не удалось получить локальные переменные кадра app()")
    return captured


def _resource(value: object, name: str, root: Path) -> Path:
    """Проверить путь, существование файла и принадлежность корню проекта."""
    if not isinstance(value, (str, Path)) or not str(value).strip():
        raise ValueError(f"{name}: ожидается непустой путь к файлу")
    path = (root / value).resolve()
    try:
        path.relative_to(root)
    except ValueError as exc:
        raise ValueError(f"{name}: путь должен находиться внутри проекта: {root}") from exc
    if not path.is_file():
        raise FileNotFoundError(f"{name}: файл не найден или не является файлом: {path}")
    return path


def _parse_port(value: object) -> int:
    """Разрешить целое число или строку цифр в диапазоне 0..65535."""
    message = "app_port/port: ожидается целое число 0..65535; 0 — свободный порт"
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise ValueError(message)
    if isinstance(value, str) and not (value.strip().isascii() and value.strip().isdigit()):
        raise ValueError(message)
    try:
        port = int(value)
    except ValueError as exc:
        raise ValueError(message) from exc
    if not 0 <= port <= 65535:
        raise ValueError(message)
    return port


def read_config(app: Callable[[], None], root: Path) -> AppConfig:
    """Собрать AppConfig из locals, разрешая пути относительно root."""
    root = root.resolve()
    values = _capture_locals(app)
    for name in ("app_name", "app_resolution", "html"):
        if name not in values:
            raise ValueError(f"В app() отсутствует обязательная переменная '{name}'")

    name = values["app_name"]
    if not isinstance(name, str) or not name.strip():
        raise ValueError("app_name: ожидается непустая строка")
    width, height = parse_resolution(values["app_resolution"])
    html = _resource(values["html"], "html", root)
    css = _resource(values["css"], "css", root) if values.get("css") is not None else None
    js = _resource(values["js"], "js", root) if values.get("js") is not None else None

    logo = None
    if values.get("app_logo") is not None:
        try:
            logo = _resource(values["app_logo"], "app_logo", root)
        except FileNotFoundError as exc:
            warnings.warn(str(exc), UserWarning, stacklevel=2)

    ports = [_parse_port(values[key]) for key in ("app_port", "port") if key in values]
    if len(ports) == 2 and ports[0] != ports[1]:
        raise ValueError("app_port и port заданы одновременно с разными значениями")
    return AppConfig(name, width, height, logo, html, css, js, ports[0] if ports else 0)
