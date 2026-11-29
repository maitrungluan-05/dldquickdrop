"""Main PySide6 desktop window uniting navigation, tray, notifications, and live events."""

from __future__ import annotations

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QCloseEvent, QGuiApplication, QIcon
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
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
    """Marshals background EventBus events onto the Qt main GUI thread."""

    event_received = Signal(dict)


class MainWindow(QMainWindow):
    """DLD QuickDrop Desktop Window."""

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
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Sidebar
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(185)
        sb_lay = QVBoxLayout(sidebar)
        sb_lay.setContentsMargins(14, 18, 14, 18)
        sb_lay.setSpacing(8)

        brand_title = QLabel("DLD QuickDrop")
        brand_title.setStyleSheet("font-size: 17px; font-weight: 700; background: transparent;")
        self.brand_sub = QLabel()
        self.brand_sub.setProperty("class", "muted")
        sb_lay.addWidget(brand_title)
        sb_lay.addWidget(self.brand_sub)
        sb_lay.addSpacing(14)

        self._nav_buttons: list[QPushButton] = []
        self._nav_keys: list[str] = [
            "nav.dashboard",
            "nav.send",
            "nav.transfers",
            "nav.devices",
            "nav.settings",
        ]
        self.stack = QStackedWidget()

        self.dashboard_view = DashboardView(container)
        self.send_view = SendToIphoneView(container)
        self.transfers_view = TransfersView(container)
        self.devices_view = DevicesView(container)
        self.settings_view = SettingsView(container)

        pages = [
            self.dashboard_view,
            self.send_view,
            self.transfers_view,
            self.devices_view,
            self.settings_view,
        ]

        for idx, widget in enumerate(pages):
            btn = QPushButton()
            btn.setProperty("class", "navBtn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _checked=False, i=idx: self._switch_page(i))
            sb_lay.addWidget(btn)
            self._nav_buttons.append(btn)
            self.stack.addWidget(widget)

        sb_lay.addStretch()
        self.donate_btn = QPushButton()
        self.donate_btn.setProperty("class", "donateBtn")
        self.donate_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.donate_btn.clicked.connect(self._open_donate_dialog)
        sb_lay.addWidget(self.donate_btn)

        self.ver_lbl = QLabel()
        self.ver_lbl.setProperty("class", "muted")
        sb_lay.addWidget(self.ver_lbl)

        # Right column: top header bar (view title + language toggle) + stacked pages
        right_panel = QWidget()
        right_lay = QVBoxLayout(right_panel)
        right_lay.setContentsMargins(0, 0, 0, 0)
        right_lay.setSpacing(0)

        top_header = QFrame()
        top_header.setObjectName("TopHeader")
        top_header.setFixedHeight(42)
        hdr_lay = QHBoxLayout(top_header)
        hdr_lay.setContentsMargins(18, 4, 18, 4)
        hdr_lay.setSpacing(10)

        self.header_title_label = QLabel()
        self.header_title_label.setStyleSheet(
            "font-size: 14px; font-weight: 700; color: #F8FAFC; background: transparent;"
        )
        hdr_lay.addWidget(self.header_title_label)
        hdr_lay.addStretch()

        self.lang_btn = QPushButton()
        self.lang_btn.setProperty("class", "langBtn")
        self.lang_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.lang_btn.clicked.connect(self.toggle_language)
        hdr_lay.addWidget(self.lang_btn)

        right_lay.addWidget(top_header)
        right_lay.addWidget(self.stack, 1)

        main_layout.addWidget(sidebar)
        main_layout.addWidget(right_panel, 1)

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

        # Signals & EventBus bridge
        self.dashboard_view.toggle_server_requested.connect(self.toggle_server)
        self.dashboard_view.folder_changed.connect(self.settings_view.load_from_config)
        self.dashboard_view.quality_changed.connect(self._on_dashboard_quality_changed)
        self.settings_view.settings_applied.connect(self._on_settings_applied)

        self._event_bridge = EventBridge(self)
        self._event_bridge.event_received.connect(self._handle_event)
        container.events.subscribe_sync(self._on_bus_event)

        self.apply_language(container.config.language)
        self._switch_page(0)
        self.sync_server_status()

    def _on_bus_event(self, event: dict) -> None:
        self._event_bridge.event_received.emit(event)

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
        elif etype in ("device_paired", "device_revoked", "device_disconnected", "device_reconnected"):
            self.devices_view.refresh()
            self.send_view.refresh_devices()
            self.dashboard_view.refresh()
            if etype == "device_paired":
                self.dashboard_view.ensure_qr_present()
        elif etype == "server_status":
            self.sync_server_status()
        elif etype == "settings_updated":
            self.settings_view.load_from_config()
            self.apply_language(self.container.config.language)

    def _switch_page(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        for i, btn in enumerate(self._nav_buttons):
            btn.setProperty("active", "true" if i == index else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        if 0 <= index < len(self._nav_keys):
            self.header_title_label.setText(
                tr(self.container.config.language, self._nav_keys[index])
            )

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

    def sync_server_status(self) -> None:
        running = self.server_runner.running
        err = self.server_runner.last_error
        self.dashboard_view.set_server_state(running, err)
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
        self.brand_sub.setText(tr(code, "app.brand_sub"))
        self.ver_lbl.setText(tr(code, "app.version"))
        self.donate_btn.setText(tr(code, "nav.donate"))

        for btn, key in zip(self._nav_buttons, self._nav_keys):
            btn.setText(tr(code, key))

        cur_idx = self.stack.currentIndex()
        if 0 <= cur_idx < len(self._nav_keys):
            self.header_title_label.setText(tr(code, self._nav_keys[cur_idx]))

        if code == "vi":
            self.lang_btn.setText(tr(code, "lang.badge.vi"))
            self.lang_btn.setToolTip(tr(code, "lang.tooltip.to_en"))
        else:
            self.lang_btn.setText(tr(code, "lang.badge.en"))
            self.lang_btn.setToolTip(tr(code, "lang.tooltip.to_vi"))
        self.lang_btn.setProperty("langCode", code)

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

    def _fit_and_center_on_screen(self) -> None:
        screen = self.screen() or QGuiApplication.primaryScreen()
        if screen is None:
            self.resize(980, 660)
            return
        avail = screen.availableGeometry()
        if avail.width() < 780 or avail.height() < 540:
            self.setMinimumSize(max(480, avail.width() - 40), max(400, avail.height() - 40))

        target_w = min(1080, max(self.minimumWidth(), int(avail.width() * 0.90)))
        target_h = min(700, max(self.minimumHeight(), int(avail.height() * 0.88)))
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
            event.accept()
            return
        event.ignore()
        self.hide()

    def quit_application(self) -> None:
        self._quitting = True
        self.container.events.unsubscribe_sync(self._on_bus_event)
        self.server_runner.stop()
        if self.tray is not None:
            self.tray.hide()
        from PySide6.QtWidgets import QApplication

        app = QApplication.instance()
        if app is not None:
            app.quit()
