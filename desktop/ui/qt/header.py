"""Qt Header component showing active conversation title, model selector, health status, and settings."""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QComboBox, QFrame, QHBoxLayout, QLabel, QPushButton


class HeaderWidget(QFrame):
    model_changed = Signal(str)
    reasoning_changed = Signal(str)
    voice_requested = Signal()
    settings_requested = Signal()
    refresh_health_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("HeaderBar")
        self.setFixedHeight(54)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 8, 16, 8)
        layout.setSpacing(12)

        self.title_label = QLabel("Nova conversa")
        self.title_label.setStyleSheet("font-size: 15px; font-weight: 600;")
        layout.addWidget(self.title_label, 1)

        self.status_badge = QLabel("● Verificando proxy...")
        self.status_badge.setStyleSheet("color: #9ca3af; font-size: 12px;")
        layout.addWidget(self.status_badge)

        self.model_combo = QComboBox()
        self.model_combo.addItems(
            [
                "auto",
                "gpt-5-6",
                "gpt-5-6-instant",
                "gpt-5-6-thinking",
                "gpt-6",
                "gpt-6-instant",
                "gpt-6-thinking",
            ]
        )
        self.model_combo.currentTextChanged.connect(self.model_changed.emit)
        layout.addWidget(self.model_combo)

        self.reasoning_combo = QComboBox()
        self.reasoning_combo.setToolTip("Nível de raciocínio (thinking_effort)")
        self.reasoning_combo.addItem("Padrão", "")
        self.reasoning_combo.addItem("Standard", "standard")
        self.reasoning_combo.addItem("Extended (High)", "extended")
        self.reasoning_combo.currentIndexChanged.connect(self._on_reasoning_index_changed)
        layout.addWidget(self.reasoning_combo)

        self.health_btn = QPushButton("↻")
        self.health_btn.setFixedWidth(34)
        self.health_btn.setToolTip("Atualizar status do proxy")
        self.health_btn.clicked.connect(self.refresh_health_requested.emit)
        layout.addWidget(self.health_btn)

        self.voice_btn = QPushButton("🎙 Voz")
        self.voice_btn.setToolTip("Abrir modo voz em tempo real (WebRTC)")
        self.voice_btn.clicked.connect(self.voice_requested.emit)
        layout.addWidget(self.voice_btn)

        self.settings_btn = QPushButton("⚙ Configurações")
        self.settings_btn.clicked.connect(self.settings_requested.emit)
        layout.addWidget(self.settings_btn)

    def set_title(self, title: str) -> None:
        self.title_label.setText(title or "Nova conversa")

    def set_models(self, models: list[str], current: str = "auto") -> None:
        self.model_combo.blockSignals(True)
        self.model_combo.clear()
        self.model_combo.addItems(models or ["auto"])
        if current in models:
            self.model_combo.setCurrentText(current)
        self.model_combo.blockSignals(False)

    def _on_reasoning_index_changed(self, index: int) -> None:
        effort = self.reasoning_combo.itemData(index)
        self.reasoning_changed.emit(str(effort or ""))

    def set_reasoning(self, effort: str = "") -> None:
        self.reasoning_combo.blockSignals(True)
        idx = self.reasoning_combo.findData(effort or "")
        if idx >= 0:
            self.reasoning_combo.setCurrentIndex(idx)
        else:
            self.reasoning_combo.setCurrentIndex(0)
        self.reasoning_combo.blockSignals(False)

    def set_health(self, status: str, accounts: int = 0) -> None:
        if status == "ok":
            self.status_badge.setText(f"● Online ({accounts} conta(s))")
            self.status_badge.setStyleSheet("color: #34d399; font-size: 12px; font-weight: 600;")
        elif status == "degraded":
            self.status_badge.setText("● Sem contas em accounts.txt (porta 4035 ativa)")
            self.status_badge.setStyleSheet("color: #fbbf24; font-size: 12px; font-weight: 600;")
        else:
            self.status_badge.setText("● Proxy Offline (4035)")
            self.status_badge.setStyleSheet("color: #f87171; font-size: 12px; font-weight: 600;")
