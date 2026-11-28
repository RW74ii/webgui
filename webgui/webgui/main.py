"""Запуск пользовательского скрипта: python -m webgui path/to/app.py."""
from __future__ import annotations

import argparse
import runpy
from pathlib import Path


def main() -> None:
    """Выполнить скрипт как __main__; рабочую директорию не менять."""
    parser = argparse.ArgumentParser(description="Запустить приложение webgui")
    parser.add_argument("script", type=Path, help="Python-скрипт с webgui.start(app)")
    args = parser.parse_args()
    script = args.script.resolve()
    if not script.is_file():
        parser.error(f"Скрипт не найден: {script}")
    runpy.run_path(str(script), run_name="__main__")


if __name__ == "__main__":
    main()
