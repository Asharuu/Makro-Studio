"""HIG-aligned design tokens and Qt stylesheet for Makro Studio."""

from __future__ import annotations

TOKENS = {
    "bg_window": "#0F172A",
    "bg_surface": "#1E293B",
    "bg_surface_alt": "#162032",
    "bg_input": "#0B1220",
    "border": "#334155",
    "border_focus": "#3B82F6",
    "text_primary": "#F8FAFC",
    "text_secondary": "#94A3B8",
    "text_muted": "#64748B",
    "accent_primary": "#2563EB",
    "accent_primary_hover": "#1D4ED8",
    "accent_record": "#DC2626",
    "accent_record_hover": "#B91C1C",
    "accent_play": "#059669",
    "accent_play_hover": "#047857",
    "accent_warn": "#D97706",
    "selection_bg": "#1E3A8A",
}


def build_stylesheet() -> str:
    """Return centralized QSS stylesheet following 4px/8px grid and hierarchy."""
    t = TOKENS
    return f"""
    QMainWindow, QDialog {{
        background-color: {t["bg_window"]};
        color: {t["text_primary"]};
        font-family: "Segoe UI", sans-serif;
        font-size: 13px;
    }}

    QWidget {{
        color: {t["text_primary"]};
        font-family: "Segoe UI", sans-serif;
        font-size: 13px;
    }}

    QLabel#PageTitle {{
        font-size: 17px;
        font-weight: 700;
        color: {t["text_primary"]};
    }}

    QLabel#PageSubtitle {{
        font-size: 12px;
        color: {t["text_secondary"]};
    }}

    QLabel#StatusBadge {{
        border-radius: 12px;
        padding: 4px 12px;
        font-size: 12px;
        font-weight: 700;
        background-color: {t["bg_surface"]};
        border: 1px solid {t["border"]};
        color: {t["text_secondary"]};
    }}

    QLabel#StatusBadge[state="recording"] {{
        background-color: rgba(220, 38, 38, 0.20);
        border: 1px solid #EF4444;
        color: #FCA5A5;
    }}

    QLabel#StatusBadge[state="playing"] {{
        background-color: rgba(5, 150, 105, 0.20);
        border: 1px solid #10B981;
        color: #6EE7B7;
    }}

    QLabel#StatusBadge[state="clicking"] {{
        background-color: rgba(37, 99, 235, 0.22);
        border: 1px solid #60A5FA;
        color: #93C5FD;
    }}

    QLabel#StatusBadge[state="picking"] {{
        background-color: rgba(217, 119, 6, 0.22);
        border: 1px solid #F59E0B;
        color: #FCD34D;
    }}

    QGroupBox {{
        background-color: {t["bg_surface"]};
        border: 1px solid {t["border"]};
        border-radius: 10px;
        margin-top: 12px;
        padding: 16px 14px 12px 14px;
        font-weight: 600;
        font-size: 13px;
    }}

    QGroupBox::title {{
        subcontrol-origin: margin;
        subcontrol-position: top left;
        left: 12px;
        padding: 0 6px;
        color: #CBD5E1;
        background-color: {t["bg_window"]};
        border-radius: 4px;
    }}

    QTabWidget::pane {{
        border: 1px solid {t["border"]};
        border-radius: 10px;
        background-color: {t["bg_window"]};
        padding: 8px;
        top: -1px;
    }}

    QTabBar::tab {{
        background-color: {t["bg_surface_alt"]};
        color: {t["text_secondary"]};
        border: 1px solid {t["border"]};
        border-bottom: none;
        border-top-left-radius: 8px;
        border-top-right-radius: 8px;
        padding: 8px 18px;
        margin-right: 4px;
        font-weight: 600;
    }}

    QTabBar::tab:selected {{
        background-color: {t["bg_surface"]};
        color: {t["text_primary"]};
        border-color: {t["border_focus"]};
    }}

    QTabBar::tab:hover:!selected {{
        color: {t["text_primary"]};
        background-color: {t["bg_surface"]};
    }}

    QPushButton {{
        background-color: {t["bg_surface"]};
        color: {t["text_primary"]};
        border: 1px solid {t["border"]};
        border-radius: 7px;
        padding: 7px 14px;
        font-weight: 600;
        min-height: 20px;
    }}

    QPushButton:hover {{
        background-color: #283548;
        border-color: #475569;
    }}

    QPushButton:pressed {{
        background-color: #1A2436;
    }}

    QPushButton:disabled {{
        color: {t["text_muted"]};
        background-color: {t["bg_surface_alt"]};
        border-color: #1E293B;
    }}

    QPushButton#PrimaryButton {{
        background-color: {t["accent_primary"]};
        border-color: #3B82F6;
        color: #FFFFFF;
    }}
    QPushButton#PrimaryButton:hover {{
        background-color: {t["accent_primary_hover"]};
    }}

    QPushButton#RecordButton {{
        background-color: {t["accent_record"]};
        border-color: #EF4444;
        color: #FFFFFF;
    }}
    QPushButton#RecordButton:hover {{
        background-color: {t["accent_record_hover"]};
    }}

    QPushButton#PlayButton {{
        background-color: {t["accent_play"]};
        border-color: #10B981;
        color: #FFFFFF;
    }}
    QPushButton#PlayButton:hover {{
        background-color: {t["accent_play_hover"]};
    }}

    QPushButton#DangerButton {{
        background-color: #7F1D1D;
        border-color: #DC2626;
        color: #FEE2E2;
    }}
    QPushButton#DangerButton:hover {{
        background-color: #991B1B;
    }}

    QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
        background-color: {t["bg_input"]};
        color: {t["text_primary"]};
        border: 1px solid {t["border"]};
        border-radius: 6px;
        padding: 5px 8px;
        min-height: 20px;
    }}

    QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{
        border-color: {t["border_focus"]};
    }}

    QComboBox QAbstractItemView {{
        background-color: {t["bg_surface"]};
        color: {t["text_primary"]};
        selection-background-color: {t["selection_bg"]};
        border: 1px solid {t["border"]};
    }}

    QTableWidget {{
        background-color: {t["bg_input"]};
        alternate-background-color: #0F172A;
        color: {t["text_primary"]};
        gridline-color: #1E293B;
        border: 1px solid {t["border"]};
        border-radius: 8px;
        selection-background-color: {t["selection_bg"]};
        selection-color: #FFFFFF;
    }}

    QHeaderView::section {{
        background-color: {t["bg_surface"]};
        color: #CBD5E1;
        padding: 6px 8px;
        border: none;
        border-bottom: 1px solid {t["border"]};
        border-right: 1px solid #1E293B;
        font-weight: 600;
        font-size: 12px;
    }}

    QCheckBox, QRadioButton {{
        spacing: 8px;
        color: {t["text_primary"]};
    }}

    QStatusBar {{
        background-color: {t["bg_surface_alt"]};
        color: {t["text_secondary"]};
        border-top: 1px solid {t["border"]};
    }}
    """
