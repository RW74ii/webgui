"""Типизированная конфигурация и разбор размера окна."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class AppConfig:
    """Проверенные пути; port=0 означает автоматический выбор порта."""

    name: str
    width: int
    height: int
    logo: Path | None
    html: Path
    css: Path | None
    js: Path | None
    port: int = 0


def parse_resolution(value: object) -> tuple[int, int]:
    """Разобрать WIDTHxHEIGHT; обе стороны должны быть положительными."""
    message = (
        "app_resolution: ожидается строка 'WIDTHxHEIGHT', например "
        "'1920x1080' или '1920X1080', с положительными размерами"
    )
    if not isinstance(value, str):
        raise ValueError(message)
    match = re.fullmatch(r"([0-9]+)[xX]([0-9]+)", value.strip())
    if match is None:
        raise ValueError(message)
    try:
        width, height = map(int, match.groups())
    except ValueError as exc:
        raise ValueError(message) from exc
    if width <= 0 or height <= 0:
        raise ValueError(message)
    return width, height
