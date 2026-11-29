"""Stylesheet and visual tokens for LightGPT Qt UI."""
from __future__ import annotations

APP_STYLESHEET = """
QMainWindow, QWidget#RootWidget {
    background-color: #0e1017;
    color: #eef1f8;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}
QFrame#Sidebar {
    background-color: #141722;
    border-right: 1px solid #222638;
}
QFrame#HeaderBar {
    background-color: #131620;
    border-bottom: 1px solid #222638;
}
QFrame#InputBar {
    background-color: #141722;
    border-top: 1px solid #222638;
}
QListWidget {
    background-color: transparent;
    border: none;
    outline: none;
    color: #d7dce8;
}
QListWidget::item {
    padding: 8px 10px;
    border-radius: 8px;
    margin: 2px 4px;
}
QListWidget::item:selected {
    background-color: #272c44;
    color: #ffffff;
}
QListWidget::item:hover {
    background-color: #1e2235;
}
QTextBrowser#ChatTranscript {
    background-color: #0e1017;
    border: none;
    padding: 16px;
    color: #eef1f8;
    font-size: 14px;
}
QPlainTextEdit#PromptInput {
    background-color: #1b1f2e;
    border: 1px solid #2d334d;
    border-radius: 10px;
    padding: 8px 10px;
    color: #f3f5fb;
    font-size: 13px;
}
QPushButton {
    background-color: #252a3f;
    color: #e5e9f5;
    border: 1px solid #323956;
    border-radius: 8px;
    padding: 7px 14px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #303752;
}
QPushButton#PrimaryButton {
    background-color: #6d28d9;
    border: 1px solid #7c3aed;
    color: #ffffff;
}
QPushButton#PrimaryButton:hover {
    background-color: #7c3aed;
}
QComboBox, QLineEdit {
    background-color: #1b1f2e;
    border: 1px solid #2d334d;
    border-radius: 7px;
    padding: 5px 10px;
    color: #eef1f8;
}
"""
