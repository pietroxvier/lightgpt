"""Settings dialog for LightGPT Qt UI."""
from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from core.models import AppSettings


class SettingsDialog(QDialog):
    def __init__(self, settings: AppSettings, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Configurações — LightGPT")
        self.resize(480, 340)
        self._settings = settings

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.base_url_edit = QLineEdit(settings.base_url)
        form.addRow("Base URL do Proxy:", self.base_url_edit)

        self.api_key_edit = QLineEdit(settings.api_key)
        form.addRow("API Key:", self.api_key_edit)

        self.model_edit = QLineEdit(settings.default_model)
        form.addRow("Modelo Padrão:", self.model_edit)

        self.stream_check = QCheckBox("Habilitar streaming em tempo real")
        self.stream_check.setChecked(settings.stream_enabled)
        form.addRow("", self.stream_check)

        self.sys_prompt_edit = QPlainTextEdit(settings.system_prompt)
        self.sys_prompt_edit.setFixedHeight(90)
        form.addRow("System Prompt:", self.sys_prompt_edit)

        layout.addLayout(form)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        cancel_btn = QPushButton("Cancelar")
        cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(cancel_btn)

        save_btn = QPushButton("Salvar")
        save_btn.setObjectName("PrimaryButton")
        save_btn.clicked.connect(self.accept)
        btn_row.addWidget(save_btn)

        layout.addLayout(btn_row)

    def get_updated_settings(self) -> AppSettings:
        return AppSettings(
            base_url=self.base_url_edit.text().strip() or "http://127.0.0.1:4035",
            api_key=self.api_key_edit.text().strip() or "dummy-key",
            default_model=self.model_edit.text().strip() or "auto",
            stream_enabled=self.stream_check.isChecked(),
            system_prompt=self.sys_prompt_edit.toPlainText().strip(),
        )
