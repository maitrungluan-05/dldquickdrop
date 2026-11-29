"""Desktop and headless runtime entrypoints for DLD QuickDrop."""

from __future__ import annotations

import logging
import os
import signal
import sys
import urllib.request

from app.core.config import AppConfig
from app.core.network import is_port_available
from app.main import build_container, create_app
from desktop.server_runner import ServerRunner

logger = logging.getLogger("quickdrop.desktop")


def _load_app_icon(config: AppConfig):
    from PySide6.QtGui import QIcon

    ico_path = config.frontend_dir / "assets" / "icon.ico"
    png_path = config.frontend_dir / "assets" / "icon-192.png"
    if ico_path.is_file():
        return QIcon(str(ico_path))
    if png_path.is_file():
        return QIcon(str(png_path))
    return QIcon()


def run_headless(port_override: int | None = None) -> int:
    """Run FastAPI receiver only (CLI/server mode)."""
    import uvicorn

    cfg = AppConfig()
    container = build_container(cfg)
    if port_override is not None:
        container.config.port = port_override

    ok, err = is_port_available(container.config.bind_host, container.config.port)
    if not ok:
        print(f"ERROR: Port {container.config.port} unavailable: {err}", file=sys.stderr)
        return 1

    app = create_app(container)
    uvicorn.run(
        app,
        host=container.config.bind_host,
        port=container.config.port,
        log_config=None,
        timeout_keep_alive=300,
    )
    return 0


def run_smoke_test() -> int:
    """Verify embedded FastAPI server + PySide6 MainWindow + QR generation end-to-end."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    # Pick a guaranteed free port via ephemeral socket check
    import socket

    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtWidgets import QApplication

    from desktop.ui.main_window import MainWindow
    from desktop.ui.theme import CLASSIC_QSS

    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        free_port = s.getsockname()[1]

    cfg = AppConfig()
    cfg.port = free_port
    cfg.bind_host = "127.0.0.1"
    container = build_container(cfg)
    container.config.port = free_port
    app = create_app(container)

    runner = ServerRunner(app, container.config, container.events)
    started, err = runner.start()
    if not started:
        print(f"SMOKE TEST FAILED: Server did not start: {err}", file=sys.stderr)
        return 1

    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{free_port}/api/v1/health", timeout=3) as resp:
            body = resp.read().decode("utf-8")
            if resp.status != 200 or '"status":"ok"' not in body.replace(" ", ""):
                print(f"SMOKE TEST FAILED: Unexpected health response: {body}", file=sys.stderr)
                return 1

        qt_app = QApplication.instance() or QApplication(sys.argv[:1])
        qt_app.setStyleSheet(CLASSIC_QSS)
        icon = _load_app_icon(container.config)
        win = MainWindow(container, runner, icon, enable_tray=False)
        pixmap = win.dashboard_view.qr_image_label.pixmap()
        if pixmap is None or pixmap.isNull():
            print("SMOKE TEST FAILED: QR code pixmap was not rendered", file=sys.stderr)
            return 1

        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            geom = win.frameGeometry()
            if (
                geom.left() < avail.left()
                or geom.top() < avail.top()
                or win.width() > avail.width()
                or win.height() > avail.height()
            ):
                print(
                    f"SMOKE TEST FAILED: Window geometry {geom} exceeds available screen {avail}",
                    file=sys.stderr,
                )
                return 1

        win.close()
        win.deleteLater()
        print(f"SMOKE TEST PASSED (port={free_port})")
        return 0
    finally:
        runner.stop()


def run_gui(start_minimized_arg: bool = False, port_override: int | None = None) -> int:
    """Run the full Windows Desktop Receiver with PySide6 Dashboard and System Tray."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    from PySide6.QtWidgets import QApplication

    from desktop.ui.main_window import MainWindow
    from desktop.ui.theme import CLASSIC_QSS

    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    qt_app = QApplication(sys.argv)
    qt_app.setApplicationName("DLD QuickDrop")
    qt_app.setQuitOnLastWindowClosed(False)
    qt_app.setStyleSheet(CLASSIC_QSS)

    # Single-instance check: wake existing window if already running
    server_name = "DLDQuickDropSingleInstance"
    probe = QLocalSocket()
    probe.connectToServer(server_name)
    if probe.waitForConnected(250):
        probe.write(b"SHOW")
        probe.flush()
        probe.waitForBytesWritten(250)
        probe.disconnectFromServer()
        return 0

    QLocalServer.removeServer(server_name)
    instance_server = QLocalServer(qt_app)
    instance_server.listen(server_name)

    cfg = AppConfig()
    container = build_container(cfg)
    if port_override is not None:
        container.config.port = port_override

    fastapi_app = create_app(container)
    runner = ServerRunner(fastapi_app, container.config, container.events)
    runner.start()

    icon = _load_app_icon(container.config)
    qt_app.setWindowIcon(icon)
    window = MainWindow(container, runner, icon, enable_tray=True)

    def _on_new_instance_conn() -> None:
        sock = instance_server.nextPendingConnection()
        if sock:
            sock.waitForReadyRead(200)
            sock.close()
        window.show_and_focus()

    instance_server.newConnection.connect(_on_new_instance_conn)

    def _handle_sigint(*_args) -> None:
        window.quit_application()

    signal.signal(signal.SIGINT, _handle_sigint)

    should_minimize = start_minimized_arg or container.config.start_minimized
    if not should_minimize:
        window.show()

    exit_code = qt_app.exec()
    runner.stop()
    instance_server.close()
    return exit_code
