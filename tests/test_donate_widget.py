"""Unit tests for VietQR payload generation and Buy Me a Coffee desktop widgets."""

from __future__ import annotations

import os
import subprocess
import sys

from desktop.ui.donate_widget import (
    DONATE_ACCOUNT_NUMBER,
    DONATE_BANK_BIN,
    DONATE_TRANSFER_NOTE,
    DONATE_VIETQR_URL,
    _crc16_ccitt_false,
    build_vietqr_emvco_payload,
    render_local_vietqr_png,
)


def test_vietqr_emvco_payload_and_png_rendering() -> None:
    payload = build_vietqr_emvco_payload()
    assert payload.startswith("000201")
    assert DONATE_BANK_BIN in payload
    assert DONATE_ACCOUNT_NUMBER in payload
    assert DONATE_TRANSFER_NOTE in payload
    assert payload[-4:] == _crc16_ccitt_false(payload[:-4].encode("ascii"))

    png_bytes = render_local_vietqr_png()
    assert png_bytes.startswith(b"\x89PNG")
    assert "TCB-131120056688-compact2.png" in DONATE_VIETQR_URL


def test_donate_card_and_dialog_widgets() -> None:
    script = """
import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication
from desktop.ui.donate_widget import (
    DONATE_ACCOUNT_NUMBER,
    DONATE_TRANSFER_NOTE,
    DonateCard,
    DonateDialog,
)

qt_app = QApplication.instance() or QApplication([])
card = DonateCard()
pix_card = card.qr_widget.pixmap()
assert pix_card is not None and not pix_card.isNull()

card.copy_account_number(show_popup=False)
assert QGuiApplication.clipboard().text() == DONATE_ACCOUNT_NUMBER

dlg = DonateDialog()
pix_dlg = dlg.qr_widget.pixmap()
assert pix_dlg is not None and not pix_dlg.isNull()
dlg.copy_transfer_note(show_popup=False)
assert QGuiApplication.clipboard().text() == DONATE_TRANSFER_NOTE

dlg.close()
card.close()
qt_app.processEvents()
"""
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}
    res = subprocess.run([sys.executable, "-c", script], env=env, check=False)
    assert res.returncode == 0
