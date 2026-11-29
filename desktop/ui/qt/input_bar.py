"""Qt Input bar widget for typing and submitting prompts."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QPlainTextEdit, QPushButton


class PromptTextEdit(QPlainTextEdit):
    submitted = Signal()

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and not (event.modifiers() & Qt.ShiftModifier):
            event.accept()
            self.submitted.emit()
            return
        super().keyPressEvent(event)


class InputBarWidget(QFrame):
    message_submitted = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("InputBar")
        self.setFixedHeight(92)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(10)

        self.editor = PromptTextEdit()
        self.editor.setObjectName("PromptInput")
        self.editor.setPlaceholderText("Digite sua mensagem... (Enter para enviar, Shift+Enter para quebrar linha)")
        self.editor.submitted.connect(self._submit)
        layout.addWidget(self.editor, 1)

        self.send_btn = QPushButton("Enviar")
        self.send_btn.setObjectName("PrimaryButton")
        self.send_btn.setFixedHeight(44)
        self.send_btn.clicked.connect(self._submit)
        layout.addWidget(self.send_btn)

    def _submit(self) -> None:
        text = self.editor.toPlainText().strip()
        if not text:
            return
        self.editor.clear()
        self.message_submitted.emit(text)

    def set_busy(self, busy: bool) -> None:
        self.send_btn.setEnabled(not busy)
        self.editor.setReadOnly(busy)
