"""Qt Sidebar component for folders and conversations."""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
)

from core.models import Conversation


class SidebarWidget(QFrame):
    conversation_selected = Signal(str)
    new_conversation_requested = Signal()
    delete_conversation_requested = Signal(str)
    folder_changed = Signal(str)
    folder_added = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("Sidebar")
        self.setFixedWidth(260)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 14, 12, 12)
        layout.setSpacing(10)

        brand = QLabel("⚡ LightGPT")
        brand.setStyleSheet("font-size: 17px; font-weight: 700; color: #a78bfa;")
        layout.addWidget(brand)

        self.new_btn = QPushButton("+ Nova Conversa")
        self.new_btn.setObjectName("PrimaryButton")
        self.new_btn.clicked.connect(self.new_conversation_requested.emit)
        layout.addWidget(self.new_btn)

        folder_row = QHBoxLayout()
        self.folder_combo = QComboBox()
        self.folder_combo.currentTextChanged.connect(self.folder_changed.emit)
        folder_row.addWidget(self.folder_combo, 1)

        add_folder_btn = QPushButton("+")
        add_folder_btn.setFixedWidth(32)
        add_folder_btn.setToolTip("Criar pasta")
        add_folder_btn.clicked.connect(self._prompt_new_folder)
        folder_row.addWidget(add_folder_btn)
        layout.addLayout(folder_row)

        self.conv_list = QListWidget()
        self.conv_list.itemClicked.connect(self._on_item_clicked)
        layout.addWidget(self.conv_list, 1)

        self.del_btn = QPushButton("Excluir Conversa")
        self.del_btn.clicked.connect(self._on_delete_clicked)
        layout.addWidget(self.del_btn)

    def set_folders(self, folders: list[str], active: str = "Todas") -> None:
        self.folder_combo.blockSignals(True)
        self.folder_combo.clear()
        self.folder_combo.addItems(folders)
        if active in folders:
            self.folder_combo.setCurrentText(active)
        self.folder_combo.blockSignals(False)

    def set_conversations(self, conversations: list[Conversation], active_id: str | None = None) -> None:
        self.conv_list.blockSignals(True)
        self.conv_list.clear()
        for conv in conversations:
            item = QListWidgetItem(conv.title or "Nova conversa")
            item.setData(256, conv.id)
            self.conv_list.addItem(item)
            if active_id and conv.id == active_id:
                self.conv_list.setCurrentItem(item)
        self.conv_list.blockSignals(False)

    def _on_item_clicked(self, item: QListWidgetItem) -> None:
        cid = item.data(256)
        if cid:
            self.conversation_selected.emit(str(cid))

    def _on_delete_clicked(self) -> None:
        item = self.conv_list.currentItem()
        if item and item.data(256):
            self.delete_conversation_requested.emit(str(item.data(256)))

    def _prompt_new_folder(self) -> None:
        name, ok = QInputDialog.getText(self, "Nova Pasta", "Nome da pasta:")
        if ok and name.strip():
            self.folder_added.emit(name.strip())
