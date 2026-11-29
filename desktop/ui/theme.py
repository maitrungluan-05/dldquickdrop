"""Classic Windows Desktop Utility (2003-2014 / Win7 / Office 2010 / WinRAR / IDM) stylesheet."""

CLASSIC_QSS = """
QMainWindow, QDialog {
    background-color: #F0F0F0;
    color: #111111;
    font-family: "Segoe UI", "Tahoma", sans-serif;
    font-size: 12px;
}

QWidget {
    color: #111111;
    font-family: "Segoe UI", "Tahoma", sans-serif;
    font-size: 12px;
}

QScrollArea {
    border: none;
    background-color: #F0F0F0;
}

QScrollArea > QWidget > QWidget {
    background-color: #F0F0F0;
}

/* Classic Win32 / Office 2010 Top Command Toolbar */
QFrame#ClassicToolbar {
    background-color: qlineargradient(
        x1: 0, y1: 0, x2: 0, y2: 1,
        stop: 0 #ECF3FC,
        stop: 0.45 #D6E4F5,
        stop: 1 #C5D8EF
    );
    border-bottom: 1px solid #8DA8C9;
}

QFrame[class="toolbarSep"] {
    background-color: #9EB5D1;
    border: none;
    max-width: 1px;
    min-width: 1px;
    margin-top: 4px;
    margin-bottom: 4px;
}

/* Genuine Win32 GroupBox with label sitting on the top border */
QGroupBox {
    background-color: #F7F7F7;
    border: 1px solid #A0A0A0;
    border-radius: 0px;
    margin-top: 9px;
    padding: 10px 10px 8px 10px;
    font-weight: 700;
    color: #1B4B8A;
}

QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 8px;
    top: 1px;
    padding: 0 5px;
    background-color: #F7F7F7;
    color: #1B4B8A;
    font-weight: 700;
}

QFrame[class="card"] {
    background-color: #FFFFFF;
    border: 1px solid #A0A0A0;
    border-radius: 0px;
}

/* Classic Horizontal QTabWidget */
QTabWidget::pane {
    border: 1px solid #898C95;
    border-radius: 0px;
    background-color: #F0F0F0;
    top: -1px;
}

QTabBar::tab {
    background-color: qlineargradient(
        x1: 0, y1: 0, x2: 0, y2: 1,
        stop: 0 #F6F6F6,
        stop: 1 #DCDCDC
    );
    border: 1px solid #898C95;
    border-bottom: none;
    border-top-left-radius: 2px;
    border-top-right-radius: 2px;
    padding: 5px 15px;
    margin-right: 2px;
    margin-top: 3px;
    color: #222222;
    font-weight: 500;
}

QTabBar::tab:hover:!selected {
    background-color: #E5F1FB;
    border-color: #3C7FB1;
}

QTabBar::tab:selected {
    background-color: #F0F0F0;
    border-top: 2px solid #2B579A;
    border-left: 1px solid #898C95;
    border-right: 1px solid #898C95;
    margin-top: 0px;
    padding-top: 6px;
    padding-bottom: 6px;
    color: #111111;
    font-weight: 700;
}

/* Labels */
QLabel[class="cardTitle"] {
    font-size: 13px;
    font-weight: 700;
    color: #1B4B8A;
    background: transparent;
}

QLabel[class="muted"] {
    font-size: 12px;
    color: #555555;
    background: transparent;
}

QLabel[class="kpiValue"] {
    font-size: 20px;
    font-weight: 700;
    color: #2B579A;
    background: transparent;
}

QLabel[class="pillOnline"] {
    background-color: #DFF6DD;
    color: #107C10;
    border: 1px solid #107C10;
    border-radius: 0px;
    padding: 2px 8px;
    font-weight: 700;
    font-size: 11px;
}

QLabel[class="pillOffline"] {
    background-color: #FDE7E9;
    color: #A4262C;
    border: 1px solid #C42B1C;
    border-radius: 0px;
    padding: 2px 8px;
    font-weight: 700;
    font-size: 11px;
}

/* Classic Raised Buttons */
QPushButton {
    background-color: qlineargradient(
        x1: 0, y1: 0, x2: 0, y2: 1,
        stop: 0 #FAFAFA,
        stop: 1 #E1E1E1
    );
    color: #111111;
    border: 1px solid #ADADAD;
    border-radius: 2px;
    padding: 4px 11px;
    min-height: 20px;
    font-weight: 500;
}

QPushButton:hover {
    background-color: qlineargradient(
        x1: 0, y1: 0, x2: 0, y2: 1,
        stop: 0 #EFF7FF,
        stop: 1 #D9ECFC
    );
    border-color: #0078D7;
}

QPushButton:pressed {
    background-color: #CCE4F7;
    border-color: #005499;
}

QPushButton:disabled {
    background-color: #ECECEC;
    color: #888888;
    border-color: #C8C8C8;
}

QPushButton[class="primaryBtn"] {
    background-color: qlineargradient(
        x1: 0, y1: 0, x2: 0, y2: 1,
        stop: 0 #3B73C4,
        stop: 1 #2B579A
    );
    border: 1px solid #1C3E73;
    color: #FFFFFF;
    font-weight: 600;
}

QPushButton[class="primaryBtn"]:hover {
    background-color: qlineargradient(
        x1: 0, y1: 0, x2: 0, y2: 1,
        stop: 0 #4B83D4,
        stop: 1 #3162AE
    );
    border-color: #132C54;
}

QPushButton[class="primaryBtn"]:pressed {
    background-color: #21457D;
}

QPushButton[class="primaryBtn"]:disabled {
    background-color: #B9C7DC;
    border-color: #9DB0CB;
    color: #F5F7FA;
}

QPushButton[class="dangerBtn"] {
    background-color: #FFF2F2;
    border: 1px solid #C53030;
    color: #9B1C1C;
    font-weight: 500;
}

QPushButton[class="dangerBtn"]:hover {
    background-color: #FDE2E2;
    border-color: #9B1C1C;
}

QPushButton[class="dangerBtn"]:pressed {
    background-color: #F8CACA;
}

QPushButton[class="langBtn"] {
    background-color: #FFFFFF;
    color: #111111;
    border: 1px solid #89A3C4;
    border-radius: 2px;
    padding: 3px 10px;
    font-weight: 700;
    font-size: 12px;
}

QPushButton[class="langBtn"]:hover {
    background-color: #E5F1FB;
    border-color: #0078D7;
}

QPushButton[class="donateBtn"] {
    background-color: qlineargradient(
        x1: 0, y1: 0, x2: 0, y2: 1,
        stop: 0 #FFFDF4,
        stop: 1 #F5E6B8
    );
    color: #6B4400;
    border: 1px solid #B8943E;
    border-radius: 2px;
    padding: 3px 10px;
    font-weight: 700;
}

QPushButton[class="donateBtn"]:hover {
    background-color: #FCEFC7;
    border-color: #8F6C1C;
}

QPushButton[class="cafeBtnOff"] {
    background-color: #F5F7FA;
    color: #333333;
    border: 1px solid #89A3C4;
    border-radius: 2px;
    padding: 3px 10px;
    font-weight: 600;
}

QPushButton[class="cafeBtnOff"]:hover {
    background-color: #E5F1FB;
    border-color: #0078D7;
}

QPushButton[class="cafeBtnOn"] {
    background-color: #FFF3CD;
    color: #854D0E;
    border: 1px solid #D97706;
    border-radius: 2px;
    padding: 3px 10px;
    font-weight: 700;
}

QPushButton[class="cafeBtnOn"]:hover {
    background-color: #FDE68A;
    border-color: #B45309;
}

/* Inputs */
QLineEdit, QComboBox, QSpinBox {
    background-color: #FFFFFF;
    border: 1px solid #7F9DB9;
    border-radius: 0px;
    padding: 3px 6px;
    color: #111111;
    min-height: 20px;
    selection-background-color: #0078D7;
    selection-color: #FFFFFF;
}

QLineEdit:focus, QComboBox:focus, QSpinBox:focus {
    border: 1px solid #0078D7;
}

QComboBox QAbstractItemView {
    background-color: #FFFFFF;
    color: #111111;
    border: 1px solid #7F9DB9;
    selection-background-color: #CCE8FF;
    selection-color: #111111;
}

QCheckBox, QRadioButton {
    spacing: 6px;
    color: #111111;
    background: transparent;
}

/* Classic Win32 DataGrid */
QTableWidget {
    background-color: #FFFFFF;
    alternate-background-color: #F7F7F7;
    gridline-color: #D0D0D0;
    border: 1px solid #828790;
    border-radius: 0px;
    color: #111111;
    selection-background-color: #CCE8FF;
    selection-color: #111111;
}

QTableWidget::item {
    padding: 2px 6px;
}

QTableWidget::item:selected {
    background-color: #CCE8FF;
    color: #111111;
}

QHeaderView::section {
    background-color: qlineargradient(
        x1: 0, y1: 0, x2: 0, y2: 1,
        stop: 0 #FFFFFF,
        stop: 1 #E5E5E5
    );
    color: #111111;
    border: none;
    border-right: 1px solid #C0C0C0;
    border-bottom: 1px solid #A0A0A0;
    padding: 4px 8px;
    font-weight: 600;
    text-align: left;
}

QHeaderView::section:hover {
    background-color: #E5F1FB;
    border-bottom: 1px solid #0078D7;
}

/* Classic ProgressBar */
QProgressBar {
    border: 1px solid #828790;
    border-radius: 0px;
    background-color: #FFFFFF;
    text-align: center;
    color: #111111;
    height: 14px;
    font-size: 11px;
}

QProgressBar::chunk {
    background-color: #06B025;
}

/* Sunken Multi-Pane Status Bar */
QStatusBar {
    background-color: #F0F0F0;
    border-top: 1px solid #A0A0A0;
    padding: 2px 4px;
    color: #111111;
}

QStatusBar::item {
    border: none;
}

QLabel[class="statusPane"] {
    background-color: #F0F0F0;
    border-top: 1px solid #A0A0A0;
    border-left: 1px solid #A0A0A0;
    border-right: 1px solid #FFFFFF;
    border-bottom: 1px solid #FFFFFF;
    padding: 2px 8px;
    color: #111111;
    font-size: 11px;
}

/* Classic Windows Scrollbar */
QScrollBar:vertical {
    background: #F0F0F0;
    width: 14px;
    border-left: 1px solid #D0D0D0;
}

QScrollBar::handle:vertical {
    background: #CDCDCD;
    min-height: 24px;
    margin: 1px;
    border: 1px solid #A6A6A6;
}

QScrollBar::handle:vertical:hover {
    background: #A6A6A6;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
"""

# Backward compatibility alias for existing imports
DARK_QSS = CLASSIC_QSS
