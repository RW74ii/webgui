"""Loopback HTTP-сервер с проверкой путей и инъекцией стартового HTML."""
from __future__ import annotations

import logging
import mimetypes
import os
import shutil
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath
from threading import Thread
from types import TracebackType
from urllib.parse import quote, unquote, urlsplit

from .config import AppConfig
from .injector import inject_resources


def _resource_url(path: Path, root: Path) -> str:
    """Получить URL относительно корня HTTP-сервера."""
    return "/" + quote(path.relative_to(root).as_posix(), safe="/")


def _handler_class(config: AppConfig, root: Path) -> type[BaseHTTPRequestHandler]:
    """Создать обработчик, замыкающий конфигурацию конкретного сервера."""
    html_url = _resource_url(config.html, root)
    css_url = _resource_url(config.css, root) if config.css is not None else None
    js_url = _resource_url(config.js, root) if config.js is not None else None
    logger = logging.getLogger(__name__)

    class ResourceHandler(BaseHTTPRequestHandler):
        """Отдавать файлы проекта; не публиковать листинги директорий."""

        def do_GET(self) -> None:
            """Отдать заголовки и тело ресурса."""
            self._serve(head_only=False)

        def do_HEAD(self) -> None:
            """Отдать те же заголовки без тела."""
            self._serve(head_only=True)

        def _path(self) -> Path:
            """Нормализовать URL и запретить выход из root, включая симлинки."""
            parsed = urlsplit(self.path)
            if parsed.scheme or parsed.netloc:
                raise ValueError("Ожидается локальный путь URL")
            path = unquote(parsed.path, errors="strict").replace("\\", "/")
            if not path.startswith("/") or "\x00" in path:
                raise ValueError("Недопустимый путь")
            if ".." in PurePosixPath(path).parts:
                raise ValueError("Выход за пределы проекта запрещён")
            candidate = config.html if path == "/" else root / path.lstrip("/")
            resolved = candidate.resolve()
            resolved.relative_to(root)
            return resolved

        def _headers(self, mime: str, length: int) -> None:
            """Отправить успешный ответ без кэширования ресурсов."""
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(length))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()

        def _serve(self, head_only: bool) -> None:
            """Безопасно открыть ресурс и преобразовать только стартовый HTML."""
            try:
                path = self._path()
            except (ValueError, OSError, RuntimeError):
                self.send_error(HTTPStatus.FORBIDDEN, "Path outside project or invalid URL")
                return
            try:
                if not path.is_file():
                    self.send_error(HTTPStatus.NOT_FOUND, "File not found")
                    return
                if path == config.html:
                    document = path.read_text(encoding="utf-8-sig")
                    # Для / используем URL фактического документа при проверке дубликатов.
                    data = inject_resources(document, html_url, css_url, js_url).encode("utf-8")
                    self._headers("text/html; charset=utf-8", len(data))
                    if not head_only:
                        self.wfile.write(data)
                    return
                mime = {
                    ".js": "text/javascript",
                    ".mjs": "text/javascript",
                    ".css": "text/css",
                    ".html": "text/html",
                }.get(path.suffix.lower()) or mimetypes.guess_type(path.name)[0] or "application/octet-stream"
                with path.open("rb") as resource:
                    self._headers(mime, os.fstat(resource.fileno()).st_size)
                    if not head_only:
                        shutil.copyfileobj(resource, self.wfile)
            except FileNotFoundError:
                self.send_error(HTTPStatus.NOT_FOUND, "File not found")
            except PermissionError:
                self.send_error(HTTPStatus.FORBIDDEN, "Access denied")
            except UnicodeError:
                logger.exception("HTML должен быть сохранён в UTF-8: %s", path)
                self.send_error(HTTPStatus.INTERNAL_SERVER_ERROR, "HTML must be UTF-8")
            except (BrokenPipeError, ConnectionResetError):
                logger.debug("Клиент закрыл соединение")

        def log_message(self, format: str, *args: object) -> None:
            """Направлять стандартные HTTP-сообщения в logging."""
            logger.info("%s - %s", self.client_address[0], format % args)

    return ResourceHandler


class LocalServer:
    """Контекстный менеджер, владеющий сокетом и демон-потоком сервера."""

    def __init__(self, config: AppConfig, root: Path) -> None:
        """Привязать порт без предварительного поиска/закрытия пробного сокета."""
        root = root.resolve()
        try:
            self._httpd = ThreadingHTTPServer(
                ("127.0.0.1", config.port), _handler_class(config, root)
            )
        except OSError as exc:
            raise OSError(f"Не удалось открыть HTTP-сервер на 127.0.0.1:{config.port}: {exc}") from exc
        self._httpd.daemon_threads = True
        self.port = self._httpd.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}{_resource_url(config.html, root)}"
        self._thread = Thread(
            target=self._httpd.serve_forever,
            kwargs={"poll_interval": 0.1},
            name="webgui-http",
            daemon=True,
        )

    def __enter__(self) -> LocalServer:
        """Запустить сервер до создания окна."""
        try:
            self._thread.start()
        except BaseException:
            self._httpd.server_close()
            raise
        logging.getLogger(__name__).info("HTTP-сервер запущен: %s", self.url)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Остановить цикл, дождаться потока и освободить сокет даже при ошибке GUI."""
        try:
            self._httpd.shutdown()
            self._thread.join()
        finally:
            self._httpd.server_close()
        logging.getLogger(__name__).info("HTTP-сервер остановлен")
