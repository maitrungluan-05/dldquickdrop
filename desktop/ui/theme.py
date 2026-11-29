"""Dark minimal professional QSS stylesheet strictly matching DLD QuickDrop palette."""

DARK_QSS = """
QMainWindow, QDialog, QWidget {
    background-color: #0B1120;
    color: #F8FAFC;
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 13px;
}

QFrame#Sidebar {
    background-color: #111827;
    border-right: 1px solid #1F2937;
}

QPushButton.navBtn {
    background-color: transparent;
    color: #94A3B8;
    border: none;
    border-radius: 8px;
    padding: 10px 14px;
    text-align: left;
    font-size: 14px;
    font-weight: 600;
}

QPushButton.navBtn:hover {
    background-color: #172033;
    color: #F8FAFC;
}

QPushButton.navBtn[active="true"] {
    background-color: #2563EB;
    color: #FFFFFF;
}

QPushButton.donateBtn {
    background-color: rgba(37, 99, 235, 0.14);
    color: #93C5FD;
    border: 1px solid rgba(59, 130, 246, 0.35);
    border-radius: 8px;
    padding: 9px 12px;
    text-align: left;
    font-size: 13px;
    font-weight: 600;
}

QPushButton.donateBtn:hover {
    background-color: rgba(37, 99, 235, 0.25);
    border-color: #3B82F6;
    color: #FFFFFF;
}

QFrame.card {
    background-color: #111827;
    border: 1px solid #1F2937;
    border-radius: 12px;
}

QLabel.cardTitle {
    font-size: 15px;
    font-weight: 700;
    color: #F8FAFC;
    background: transparent;
}

QLabel.muted {
    color: #94A3B8;
    background: transparent;
}

QLabel.kpiValue {
    font-size: 24px;
    font-weight: 700;
    color: #F8FAFC;
    background: transparent;
}

QLabel.pillOnline {
    background-color: rgba(16, 185, 129, 0.16);
    color: #34D399;
    border: 1px solid rgba(16, 185, 129, 0.35);
    border-radius: 11px;
    padding: 4px 10px;
    font-weight: 600;
}

QLabel.pillOffline {
    background-color: rgba(239, 68, 68, 0.16);
    color: #F87171;
    border: 1px solid rgba(239, 68, 68, 0.35);
    border-radius: 11px;
    padding: 4px 10px;
    font-weight: 600;
}

QPushButton {
    background-color: #172033;
    color: #F8FAFC;
    border: 1px solid #1F2937;
    border-radius: 8px;
    padding: 8px 14px;
    font-weight: 600;
}

QPushButton:hover {
    background-color: #1E293B;
    border-color: #334155;
}

QPushButton:disabled {
    color: #64748B;
}

QPushButton.primaryBtn {
    background-color: #2563EB;
    border-color: #2563EB;
    color: #FFFFFF;
}

QPushButton.primaryBtn:hover {
    background-color: #3B82F6;
    border-color: #3B82F6;
}

QPushButton.dangerBtn {
    background-color: rgba(239, 68, 68, 0.15);
    border-color: rgba(239, 68, 68, 0.35);
    color: #FCA5A5;
}

QPushButton.dangerBtn:hover {
    background-color: rgba(239, 68, 68, 0.25);
}

QLineEdit, QSpinBox, QComboBox {
    background-color: #0B1120;
    color: #F8FAFC;
    border: 1px solid #1F2937;
    border-radius: 8px;
    padding: 7px 10px;
    min-height: 20px;
}

QLineEdit:focus, QSpinBox:focus, QComboBox:focus {
    border-color: #3B82F6;
}

QTableWidget {
    background-color: #111827;
    alternate-background-color: #0F172A;
    color: #F8FAFC;
    border: 1px solid #1F2937;
    border-radius: 10px;
    gridline-color: #1F2937;
    selection-background-color: rgba(37, 99, 235, 0.25);
}

QHeaderView::section {
    background-color: #0F172A;
    color: #94A3B8;
    border: none;
    border-bottom: 1px solid #1F2937;
    padding: 8px 10px;
    font-weight: 600;
}

QProgressBar {
    background-color: #0B1120;
    border: 1px solid #1F2937;
    border-radius: 6px;
    text-align: center;
    color: #F8FAFC;
    height: 16px;
}

QProgressBar::chunk {
    background-color: #2563EB;
    border-radius: 5px;
}

QCheckBox {
    spacing: 8px;
    background: transparent;
}

QScrollArea {
    border: none;
    background: transparent;
}

QFrame#TopHeader {
    background-color: #0D1426;
    border-bottom: 1px solid #1F2937;
}

QPushButton.langBtn {
    background-color: #111C33;
    border: 1px solid #1E3A8A;
    border-radius: 14px;
    padding: 5px 12px;
    color: #93C5FD;
    font-size: 12px;
    font-weight: 700;
}

QPushButton.langBtn:hover {
    background-color: #1E3A8A;
    border-color: #3B82F6;
    color: #FFFFFF;
}
"""
