"""Main PySide6 desktop window in Classic Windows 2003-2014 utility layout."""

from __future__ import annotations

import subprocess
import sys

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QCloseEvent, QGuiApplication, QIcon
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStatusBar,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.api.deps import AppContainer
from app.core.i18n import normalize_language, tr
from app.core.network import resolve_advertised_ip
from desktop.notifications.notifier import NotificationManager
from desktop.server_runner import ServerRunner
from desktop.tray.system_tray import QuickDropTray
from desktop.ui.dashboard_view import DashboardView
from desktop.ui.devices_view import DevicesView
from desktop.ui.donate_widget import DonateDialog
from desktop.ui.send_view import SendToIphoneView
from desktop.ui.settings_view import SettingsView
from desktop.ui.transfers_view import TransfersView


class EventBridge(QObject):
    """Marshals background EventBus events and approval prompts onto the Qt GUI thread."""

    event_received = Signal(dict)
    approval_requested = Signal(dict)


class MainWindow(QMainWindow):
    """DLD QuickDrop Classic Desktop Utility Window."""

    def __init__(
        self,
        container: AppContainer,
        server_runner: ServerRunner,
        app_icon: QIcon,
        enable_tray: bool = True,
    ) -> None:
        super().__init__()
        self.container = container
        self.server_runner = server_runner
        self._quitting = False

        self.setWindowTitle("DLD QuickDrop — Windows Receiver")
        self.setWindowIcon(app_icon)
        self.setMinimumSize(760, 520)
        self._fit_and_center_on_screen()

        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Classic Win32 / Office 2010 Command Toolbar Strip
        toolbar = QFrame()
        toolbar.setObjectName("ClassicToolbar")
        toolbar.setFixedHeight(38)
        tb_lay = QHBoxLayout(toolbar)
        tb_lay.setContentsMargins(10, 4, 10, 4)
        tb_lay.setSpacing(6)

        icon_lbl = QLabel()
        icon_pix = app_icon.pixmap(20, 20)
        if not icon_pix.isNull():
            icon_lbl.setPixmap(icon_pix)
        icon_lbl.setStyleSheet("background: transparent;")
        tb_lay.addWidget(icon_lbl)

        brand_title = QLabel("DLD QuickDrop")
        brand_title.setStyleSheet(
            "font-size: 13px; font-weight: 700; color: #1B3B6F; background: transparent;"
        )
        tb_lay.addWidget(brand_title)

        self.ver_lbl = QLabel()
        self.ver_lbl.setStyleSheet("font-size: 11px; color: #4A5D7A; background: transparent;")
        tb_lay.addWidget(self.ver_lbl)

        sep1 = QFrame()
        sep1.setProperty("class", "toolbarSep")
        tb_lay.addWidget(sep1)

        self.tb_server_btn = QPushButton()
        self.tb_server_btn.setProperty("class", "primaryBtn")
        self.tb_server_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.tb_server_btn.clicked.connect(self.toggle_server)
        tb_lay.addWidget(self.tb_server_btn)

        self.tb_folder_btn = QPushButton()
        self.tb_folder_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.tb_folder_btn.clicked.connect(self._open_received_folder)
        tb_lay.addWidget(self.tb_folder_btn)

        self.cafe_btn = QPushButton()
        self.cafe_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cafe_btn.clicked.connect(self.toggle_cafe_mode)
        tb_lay.addWidget(self.cafe_btn)

        tb_lay.addStretch()

        self.donate_btn = QPushButton()
        self.donate_btn.setProperty("class", "donateBtn")
        self.donate_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.donate_btn.clicked.connect(self._open_donate_dialog)
        tb_lay.addWidget(self.donate_btn)

        self.lang_btn = QPushButton()
        self.lang_btn.setProperty("class", "langBtn")
        self.lang_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.lang_btn.clicked.connect(self.toggle_language)
        tb_lay.addWidget(self.lang_btn)

        main_layout.addWidget(toolbar)

        # Horizontal Classic Tab Widget Body
        tab_host = QWidget()
        tab_lay = QVBoxLayout(tab_host)
        tab_lay.setContentsMargins(6, 6, 6, 4)
        tab_lay.setSpacing(0)

        self.tabs = QTabWidget()
        self._nav_keys: list[str] = [
            "nav.dashboard",
            "nav.send",
            "nav.transfers",
            "nav.devices",
            "nav.settings",
        ]

        self.dashboard_view = DashboardView(container)
        self.send_view = SendToIphoneView(container)
        self.transfers_view = TransfersView(container)
        self.devices_view = DevicesView(container)
        self.settings_view = SettingsView(container)

        for widget in (
            self.dashboard_view,
            self.send_view,
            self.transfers_view,
            self.devices_view,
            self.settings_view,
        ):
            self.tabs.addTab(widget, "")

        self.tabs.currentChanged.connect(self._on_tab_changed)
        tab_lay.addWidget(self.tabs)
        main_layout.addWidget(tab_host, 1)

        # Classic Sunken Multi-Pane Status Bar
        self.status_bar = QStatusBar()
        self.status_bar.setSizeGripEnabled(True)
        self.setStatusBar(self.status_bar)

        self.sb_server = QLabel()
        self.sb_server.setProperty("class", "statusPane")
        self.sb_url = QLabel()
        self.sb_url.setProperty("class", "statusPane")
        self.sb_devices = QLabel()
        self.sb_devices.setProperty("class", "statusPane")
        self.sb_security = QLabel()
        self.sb_security.setProperty("class", "statusPane")

        self.status_bar.addWidget(self.sb_server, 1)
        self.status_bar.addWidget(self.sb_url, 2)
        self.status_bar.addPermanentWidget(self.sb_devices)
        self.status_bar.addPermanentWidget(self.sb_security)

        # Tray & Notifications
        self.tray: QuickDropTray | None = None
        self.notifier: NotificationManager | None = None
        if enable_tray:
            self.tray = QuickDropTray(container.config, app_icon, self)
            self.tray.open_dashboard_requested.connect(self.show_and_focus)
            self.tray.toggle_server_requested.connect(self.toggle_server)
            self.tray.toggle_language_requested.connect(self.toggle_language)
            self.tray.quit_requested.connect(self.quit_application)
            self.tray.show()
            self.notifier = NotificationManager(self.tray, container.config, self)

        # Signals, EventBus bridge, & Pairing Approval Handler
        self.dashboard_view.toggle_server_requested.connect(self.toggle_server)
        self.dashboard_view.folder_changed.connect(self.settings_view.load_from_config)
        self.dashboard_view.quality_changed.connect(self._on_dashboard_quality_changed)
        self.settings_view.settings_applied.connect(self._on_settings_applied)

        self._event_bridge = EventBridge(self)
        self._event_bridge.event_received.connect(self._handle_event)
        self._event_bridge.approval_requested.connect(self._show_pairing_approval_dialog)
        container.events.subscribe_sync(self._on_bus_event)
        container.pairing_service.register_approval_handler(self._on_approval_request)

        self.apply_language(container.config.language)
        self.tabs.setCurrentIndex(0)
        self.sync_server_status()
        self._refresh_status_bar()

    def _on_bus_event(self, event: dict) -> None:
        self._event_bridge.event_received.emit(event)

    def _on_approval_request(self, payload: dict) -> None:
        self._event_bridge.approval_requested.emit(payload)

    def _show_pairing_approval_dialog(self, payload: dict) -> None:
        request_id = payload.get("request_id", "")
        lang = normalize_language(self.container.config.language)
        self.show_and_focus()

        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Icon.Question)
        msg.setWindowTitle(tr(lang, "pair.approval.title"))
        msg.setText(
            tr(
                lang,
                "pair.approval.body",
                name=payload.get("device_name") or "iPhone",
                dtype=payload.get("device_type") or "iOS",
                ip=payload.get("client_ip") or "LAN",
            )
        )
        accept_btn = msg.addButton(tr(lang, "pair.approval.accept"), QMessageBox.ButtonRole.AcceptRole)
        reject_btn = msg.addButton(tr(lang, "pair.approval.reject"), QMessageBox.ButtonRole.RejectRole)
        msg.setDefaultButton(accept_btn)
        msg.exec()

        approved = msg.clickedButton() is accept_btn and msg.clickedButton() is not reject_btn
        self.container.pairing_service.resolve_approval(request_id, approved=approved)

    def _handle_event(self, event: dict) -> None:
        etype = event.get("type", "")
        data = event.get("data", {})

        if etype == "transfer_progress":
            self.transfers_view.on_transfer_progress(data)
        elif etype == "file_completed":
            self.transfers_view.on_transfer_finished(data)
            self.dashboard_view.refresh()
            self.settings_view.refresh_storage()
            if self.notifier is not None:
                self.notifier.notify_file_completed(data)
        elif etype in ("file_failed", "file_deleted"):
            self.transfers_view.on_transfer_finished(data)
            self.dashboard_view.refresh()
            self.settings_view.refresh_storage()
        elif etype == "outbound_progress":
            self.send_view.on_outbound_progress(data)
            self.transfers_view.on_transfer_progress(data)
        elif etype in ("outbound_file_completed", "outbound_transfer_completed"):
            self.send_view.on_outbound_finished(data)
            self.transfers_view.on_transfer_finished(data)
            self.dashboard_view.refresh()
        elif etype in (
            "outbound_transfer_created",
            "outbound_transfer_accepted",
            "outbound_transfer_declined",
            "outbound_transfer_cancelled",
        ):
            self.send_view.refresh_transfers()
            self.transfers_view.refresh_history()
            self.dashboard_view.refresh()
        elif etype in (
            "device_paired",
            "device_revoked",
            "device_disconnected",
            "device_reconnected",
            "devices_changed",
        ):
            self.devices_view.refresh()
            self.send_view.refresh_devices()
            self.dashboard_view.refresh()
            if etype == "device_paired":
                self.dashboard_view.mark_qr_used()
            self._refresh_status_bar()
        elif etype == "server_status":
            self.sync_server_status()
        elif etype == "settings_updated":
            self.settings_view.load_from_config()
            self.apply_language(self.container.config.language)

    def _on_tab_changed(self, index: int) -> None:
        if index == 0:
            self.dashboard_view.refresh()
        elif index == 1:
            self.send_view.refresh_devices()
            self.send_view.refresh_transfers()
        elif index == 2:
            self.transfers_view.refresh_history()
        elif index == 3:
            self.devices_view.refresh()
        elif index == 4:
            self.settings_view.refresh_storage()
        self._refresh_status_bar()

    def _open_received_folder(self) -> None:
        target = self.container.config.received_dir
        target.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            subprocess.Popen(["explorer", str(target)])

    def toggle_cafe_mode(self) -> None:
        new_state = not self.container.config.cafe_mode
        self.container.pairing_service.apply_cafe_mode(new_state)
        self.settings_view.load_from_config()
        self.devices_view.refresh()
        self.dashboard_view.generate_new_qr()
        self.dashboard_view.refresh()
        self._update_cafe_button()
        self._refresh_status_bar()

    def _update_cafe_button(self) -> None:
        code = normalize_language(self.container.config.language)
        is_cafe = self.container.config.cafe_mode
        self.cafe_btn.setText(tr(code, "toolbar.cafe_on" if is_cafe else "toolbar.cafe_off"))
        self.cafe_btn.setProperty("class", "cafeBtnOn" if is_cafe else "cafeBtnOff")
        self.cafe_btn.style().unpolish(self.cafe_btn)
        self.cafe_btn.style().polish(self.cafe_btn)

    def _refresh_status_bar(self) -> None:
        code = normalize_language(self.container.config.language)
        running = self.server_runner.running
        ip = resolve_advertised_ip(self.container.config.preferred_interface)
        port = self.container.config.port
        if running:
            self.sb_server.setText(tr(code, "status.server_online", ip=ip, port=port))
        else:
            self.sb_server.setText(tr(code, "status.server_offline"))
        base_url = self.container.pairing_service.get_base_url()
        self.sb_url.setText(tr(code, "status.url_pane", url=base_url))

        connected = self.container.repo.count_active_connected_devices()
        max_dev = 1 if self.container.config.cafe_mode else self.container.config.max_paired_devices
        self.sb_devices.setText(tr(code, "status.devices_ratio", connected=connected, max_dev=max_dev))
        self.sb_security.setText(
            tr(code, "status.mode_cafe" if self.container.config.cafe_mode else "status.mode_standard")
        )

    def sync_server_status(self) -> None:
        running = self.server_runner.running
        err = self.server_runner.last_error
        lang = normalize_language(self.container.config.language)
        self.tb_server_btn.setText(
            tr(lang, "toolbar.server_stop" if running else "toolbar.server_start")
        )
        self.dashboard_view.set_server_state(running, err)
        self._refresh_status_bar()
        if self.tray is not None:
            ip = resolve_advertised_ip(self.container.config.preferred_interface)
            self.tray.update_server_state(running, ip, self.container.config.port)

    def toggle_server(self) -> None:
        if self.server_runner.running:
            self.server_runner.stop()
        else:
            self.server_runner.start()
        self.sync_server_status()

    def toggle_language(self) -> None:
        current = normalize_language(self.container.config.language)
        new_lang = "en" if current == "vi" else "vi"
        self.container.config.apply_settings_dict({"language": new_lang})
        self.container.repo.set_settings(self.container.config.to_settings_dict())
        self.settings_view.load_from_config()
        self.apply_language(new_lang)
        self.container.events.publish(
            "settings_updated", {"settings": self.container.config.to_settings_dict()}
        )

    def apply_language(self, lang: str) -> None:
        code = normalize_language(lang)
        self.setWindowTitle(tr(code, "app.title"))
        self.ver_lbl.setText(tr(code, "app.version"))
        self.tb_folder_btn.setText(tr(code, "toolbar.open_folder"))
        self.donate_btn.setText(tr(code, "nav.donate"))

        for idx, key in enumerate(self._nav_keys):
            self.tabs.setTabText(idx, tr(code, key))

        if code == "vi":
            self.lang_btn.setText(tr(code, "lang.badge.vi"))
            self.lang_btn.setToolTip(tr(code, "lang.tooltip.to_en"))
        else:
            self.lang_btn.setText(tr(code, "lang.badge.en"))
            self.lang_btn.setToolTip(tr(code, "lang.tooltip.to_vi"))
        self.lang_btn.setProperty("langCode", code)

        self._update_cafe_button()
        self.dashboard_view.retranslate_ui(code)
        self.send_view.retranslate_ui(code)
        self.transfers_view.retranslate_ui(code)
        self.devices_view.retranslate_ui(code)
        self.settings_view.retranslate_ui(code)
        if self.tray is not None:
            self.tray.retranslate_ui()
        self.sync_server_status()

    def _on_dashboard_quality_changed(self) -> None:
        self.settings_view.load_from_config()
        self.send_view.sync_default_quality()

    def _on_settings_applied(self, port_changed: bool) -> None:
        if port_changed and self.server_runner.running:
            self.server_runner.restart()
        self.apply_language(self.container.config.language)
        self.dashboard_view.refresh()
        self.send_view.sync_default_quality()
        self.dashboard_view.generate_new_qr()
        self._refresh_status_bar()

    def _fit_and_center_on_screen(self) -> None:
        screen = self.screen() or QGuiApplication.primaryScreen()
        if screen is None:
            self.resize(980, 660)
            return
        avail = screen.availableGeometry()
        if avail.width() < 780 or avail.height() < 540:
            self.setMinimumSize(max(480, avail.width() - 40), max(400, avail.height() - 40))

        target_w = min(1080, max(self.minimumWidth(), int(avail.width() * 0.88)))
        target_h = min(700, max(self.minimumHeight(), int(avail.height() * 0.86)))
        target_w = min(target_w, max(480, avail.width() - 24))
        target_h = min(target_h, max(400, avail.height() - 24))
        self.resize(target_w, target_h)

        x = avail.left() + max(0, (avail.width() - target_w) // 2)
        y = avail.top() + max(0, (avail.height() - target_h) // 2)
        self.move(x, y)

    def show_and_focus(self) -> None:
        screen = self.screen() or QGuiApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            geom = self.frameGeometry()
            if not avail.intersects(geom) or geom.left() < avail.left() or geom.top() < avail.top():
                self._fit_and_center_on_screen()
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _open_donate_dialog(self) -> None:
        dlg = DonateDialog(self, lang=self.container.config.language)
        dlg.exec()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._quitting or self.tray is None or not self.tray.isVisible():
            self.container.pairing_service.unregister_approval_handler()
            event.accept()
            return
        event.ignore()
        self.hide()

    def quit_application(self) -> None:
        self._quitting = True
        self.container.pairing_service.unregister_approval_handler()
        self.container.events.unsubscribe_sync(self._on_bus_event)
        self.server_runner.stop()
        if self.tray is not None:
            self.tray.hide()
        from PySide6.QtWidgets import QApplication

        app = QApplication.instance()
        if app is not None:
            app.quit()
