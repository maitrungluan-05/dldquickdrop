"""Author support ("Buy me a coffee") card and modal popup with VietQR & 1-tap STK copy."""

from __future__ import annotations

import io
import os
import threading
import urllib.error
import urllib.request

import qrcode
from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.core.i18n import normalize_language, tr

DONATE_BANK = "Techcombank"
DONATE_BANK_BIN = "970407"
DONATE_ACCOUNT_NUMBER = "131120056688"
DONATE_ACCOUNT_NAME = "MAI TRUNG LUAN"
DONATE_TRANSFER_NOTE = "Ung ho DLD QuickDrop"
DONATE_CAPTION = (
    "Nếu DLD QuickDrop giúp ích cho công việc của bạn, mời tác giả một ly cà phê nhé ☕"
)
DONATE_VIETQR_URL = (
    "https://img.vietqr.io/image/TCB-131120056688-compact2.png"
    "?accountName=MAI%20TRUNG%20LUAN&addInfo=Ung%20ho%20DLD%20QuickDrop"
)

_CACHED_VIETQR_PNG: bytes | None = None
_VIETQR_CACHE_LOCK = threading.Lock()


def _tlv(tag: str, value: str) -> str:
    return f"{tag}{len(value):02d}{value}"


def _crc16_ccitt_false(data: bytes) -> str:
    """Compute EMVCo standard CRC-16/CCITT-FALSE checksum (poly 0x1021, init 0xFFFF)."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return f"{crc:04X}"


def build_vietqr_emvco_payload(
    bank_bin: str = DONATE_BANK_BIN,
    account_number: str = DONATE_ACCOUNT_NUMBER,
    note: str = DONATE_TRANSFER_NOTE,
) -> str:
    """Build standard NAPAS 247 / VietQR EMVCo payload for offline QR fallback."""
    bank_info = _tlv("00", bank_bin) + _tlv("01", account_number)
    merchant_acct = _tlv("00", "A000000727") + _tlv("01", bank_info) + _tlv("02", "QRIBFTTA")
    add_data = _tlv("08", note)
    core = (
        _tlv("00", "01")
        + _tlv("01", "11")
        + _tlv("38", merchant_acct)
        + _tlv("53", "704")
        + _tlv("58", "VN")
        + _tlv("62", add_data)
        + "6304"
    )
    return core + _crc16_ccitt_false(core.encode("ascii"))


def render_local_vietqr_png() -> bytes:
    """Render an offline VietQR PNG so QR always displays immediately without Internet."""
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=6,
        border=2,
    )
    qr.add_data(build_vietqr_emvco_payload())
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0B1120", back_color="#FFFFFF")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _copy_with_feedback(
    parent: QWidget,
    text: str,
    button: QPushButton | None,
    idle_label: str,
    copied_label: str,
    popup_title: str,
    popup_message: str,
    show_popup: bool = True,
) -> None:
    clipboard = QGuiApplication.clipboard()
    if clipboard is not None:
        clipboard.setText(text)
    if button is not None:
        button.setText(copied_label)

        def _restore() -> None:
            try:
                button.setText(idle_label)
            except RuntimeError:
                pass

        QTimer.singleShot(2000, _restore)
    if show_popup:
        QMessageBox.information(parent, popup_title, popup_message)


class _AccountInfoPanel(QFrame):
    """Reusable dark info box displaying Techcombank recipient details."""

    def __init__(self, lang: str = "en", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setStyleSheet(
            "QFrame { background-color: #0B1120; border: 1px solid #1F2937; border-radius: 10px; }"
        )
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(6)

        self._rows: list[tuple[str, QLabel]] = []
        rows = [
            ("donate.bank_label", DONATE_BANK, "#F8FAFC"),
            ("donate.acc_num_label", DONATE_ACCOUNT_NUMBER, "#60A5FA"),
            ("donate.acc_name_label", DONATE_ACCOUNT_NAME, "#F8FAFC"),
            ("donate.note_label", DONATE_TRANSFER_NOTE, "#E2E8F0"),
        ]
        for key, val_text, val_color in rows:
            row = QHBoxLayout()
            row.setSpacing(8)
            k_lbl = QLabel()
            k_lbl.setProperty("class", "muted")
            k_lbl.setMinimumWidth(110)
            v_lbl = QLabel(val_text)
            v_lbl.setStyleSheet(
                f"font-weight: 700; color: {val_color}; background: transparent; border: none;"
            )
            v_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            row.addWidget(k_lbl)
            row.addWidget(v_lbl, 1)
            lay.addLayout(row)
            self._rows.append((key, k_lbl))

        self.retranslate_ui(lang)

    def retranslate_ui(self, lang: str) -> None:
        for key, lbl in self._rows:
            lbl.setText(tr(lang, key))


class _QrDownloadBridge(QObject):
    loaded = Signal(bytes)


class VietQrImageWidget(QLabel):
    """Displays official VietQR compact2 image asynchronously with instant offline QR fallback."""

    def __init__(self, qr_size: int = 180, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._qr_size = qr_size
        self._alive = True
        self.setFixedSize(qr_size + 16, qr_size + 16)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet(
            "background-color: #FFFFFF; border-radius: 12px; padding: 8px; border: 1px solid #E2E8F0;"
        )
        self.destroyed.connect(self._mark_dead)

        self._bridge = _QrDownloadBridge(self)
        self._bridge.loaded.connect(self._apply_png_bytes)

        with _VIETQR_CACHE_LOCK:
            cached = _CACHED_VIETQR_PNG

        if cached:
            self._apply_png_bytes(cached)
            return

        self._apply_png_bytes(render_local_vietqr_png())
        if os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            threading.Thread(target=self._fetch_remote_qr, daemon=True).start()

    def _mark_dead(self) -> None:
        self._alive = False

    def _apply_png_bytes(self, raw_png: bytes) -> None:
        if not self._alive or not raw_png:
            return
        pix = QPixmap()
        if pix.loadFromData(raw_png, "PNG") and not pix.isNull():
            self.setPixmap(
                pix.scaled(
                    self._qr_size,
                    self._qr_size,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )

    def _fetch_remote_qr(self) -> None:
        global _CACHED_VIETQR_PNG
        req = urllib.request.Request(
            url=DONATE_VIETQR_URL,
            headers={"User-Agent": "DLD-QuickDrop/2.0"},
        )
        try:
            with urllib.request.urlopen(req, timeout=6.0) as resp:
                if getattr(resp, "status", 200) != 200:
                    return
                data = resp.read(2 * 1024 * 1024)
        except (urllib.error.URLError, OSError, ValueError):
            return

        if not data or not data.startswith(b"\x89PNG"):
            return
        with _VIETQR_CACHE_LOCK:
            _CACHED_VIETQR_PNG = data
        if self._alive:
            try:
                self._bridge.loaded.emit(data)
            except RuntimeError:
                pass


class DonateCard(QFrame):
    """Settings / About card inviting users to buy the author a coffee via VietQR."""

    def __init__(self, lang: str = "en", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._lang = normalize_language(lang)
        self.setProperty("class", "card")

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        self.title_lbl = QLabel()
        self.title_lbl.setProperty("class", "cardTitle")
        root.addWidget(self.title_lbl)

        content_row = QHBoxLayout()
        content_row.setSpacing(16)

        self.qr_widget = VietQrImageWidget(qr_size=180, parent=self)
        content_row.addWidget(self.qr_widget, 0, Qt.AlignmentFlag.AlignTop)

        right_col = QVBoxLayout()
        right_col.setSpacing(10)
        self.info_panel = _AccountInfoPanel(lang=self._lang, parent=self)
        right_col.addWidget(self.info_panel)

        self.caption_lbl = QLabel()
        self.caption_lbl.setProperty("class", "muted")
        self.caption_lbl.setWordWrap(True)
        right_col.addWidget(self.caption_lbl)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self.copy_stk_btn = QPushButton()
        self.copy_stk_btn.setProperty("class", "primaryBtn")
        self.copy_stk_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_stk_btn.clicked.connect(lambda: self.copy_account_number(show_popup=True))

        self.copy_note_btn = QPushButton()
        self.copy_note_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_note_btn.clicked.connect(lambda: self.copy_transfer_note(show_popup=False))

        btn_row.addWidget(self.copy_stk_btn)
        btn_row.addWidget(self.copy_note_btn)
        btn_row.addStretch()
        right_col.addLayout(btn_row)
        right_col.addStretch()

        content_row.addLayout(right_col, 1)
        root.addLayout(content_row)
        self.retranslate_ui(self._lang)

    def retranslate_ui(self, lang: str) -> None:
        self._lang = normalize_language(lang)
        self.title_lbl.setText(tr(self._lang, "donate.card_title"))
        self.info_panel.retranslate_ui(self._lang)
        self.caption_lbl.setText(tr(self._lang, "donate.caption"))
        self.copy_stk_btn.setText(tr(self._lang, "donate.copy_acc"))
        self.copy_note_btn.setText(tr(self._lang, "donate.copy_note"))

    def copy_account_number(self, show_popup: bool = True) -> None:
        _copy_with_feedback(
            parent=self,
            text=DONATE_ACCOUNT_NUMBER,
            button=self.copy_stk_btn,
            idle_label=tr(self._lang, "donate.copy_acc"),
            copied_label=tr(self._lang, "donate.copied_acc"),
            popup_title=tr(self._lang, "donate.title"),
            popup_message=tr(self._lang, "donate.popup_acc"),
            show_popup=show_popup,
        )

    def copy_transfer_note(self, show_popup: bool = False) -> None:
        _copy_with_feedback(
            parent=self,
            text=DONATE_TRANSFER_NOTE,
            button=self.copy_note_btn,
            idle_label=tr(self._lang, "donate.copy_note"),
            copied_label=tr(self._lang, "donate.copied_note"),
            popup_title=tr(self._lang, "donate.title"),
            popup_message=tr(self._lang, "donate.popup_note"),
            show_popup=show_popup,
        )


class DonateDialog(QDialog):
    """Compact Dark Navy modal popup launched from the sidebar Buy Me a Coffee button."""

    def __init__(self, parent: QWidget | None = None, lang: str = "en") -> None:
        super().__init__(parent)
        self._lang = normalize_language(lang)
        self.setModal(True)
        self.setFixedWidth(420)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)

        self.header_lbl = QLabel()
        self.header_lbl.setProperty("class", "cardTitle")
        self.header_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.header_lbl)

        self.qr_widget = VietQrImageWidget(qr_size=180, parent=self)
        lay.addWidget(self.qr_widget, 0, Qt.AlignmentFlag.AlignCenter)

        self.info_panel = _AccountInfoPanel(lang=self._lang, parent=self)
        lay.addWidget(self.info_panel)

        self.caption_lbl = QLabel()
        self.caption_lbl.setProperty("class", "muted")
        self.caption_lbl.setWordWrap(True)
        self.caption_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.caption_lbl)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        self.copy_stk_btn = QPushButton()
        self.copy_stk_btn.setProperty("class", "primaryBtn")
        self.copy_stk_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_stk_btn.clicked.connect(lambda: self.copy_account_number(show_popup=True))

        self.copy_note_btn = QPushButton()
        self.copy_note_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_note_btn.clicked.connect(lambda: self.copy_transfer_note(show_popup=False))

        self.close_btn = QPushButton()
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.clicked.connect(self.accept)

        btn_row.addWidget(self.copy_stk_btn, 1)
        btn_row.addWidget(self.copy_note_btn)
        btn_row.addWidget(self.close_btn)
        lay.addLayout(btn_row)
        self.retranslate_ui(self._lang)

    def retranslate_ui(self, lang: str) -> None:
        self._lang = normalize_language(lang)
        self.setWindowTitle(tr(self._lang, "donate.title"))
        self.header_lbl.setText(tr(self._lang, "donate.card_title"))
        self.info_panel.retranslate_ui(self._lang)
        self.caption_lbl.setText(tr(self._lang, "donate.caption"))
        self.copy_stk_btn.setText(tr(self._lang, "donate.copy_acc"))
        self.copy_note_btn.setText(tr(self._lang, "donate.copy_note"))
        self.close_btn.setText(tr(self._lang, "common.close"))

    def copy_account_number(self, show_popup: bool = True) -> None:
        _copy_with_feedback(
            parent=self,
            text=DONATE_ACCOUNT_NUMBER,
            button=self.copy_stk_btn,
            idle_label=tr(self._lang, "donate.copy_acc"),
            copied_label=tr(self._lang, "donate.copied_acc"),
            popup_title=tr(self._lang, "donate.title"),
            popup_message=tr(self._lang, "donate.popup_acc"),
            show_popup=show_popup,
        )

    def copy_transfer_note(self, show_popup: bool = False) -> None:
        _copy_with_feedback(
            parent=self,
            text=DONATE_TRANSFER_NOTE,
            button=self.copy_note_btn,
            idle_label=tr(self._lang, "donate.copy_note"),
            copied_label=tr(self._lang, "donate.copied_note"),
            popup_title=tr(self._lang, "donate.title"),
            popup_message=tr(self._lang, "donate.popup_note"),
            show_popup=show_popup,
        )
