"""Main PySide6 window and application runner for LightGPT."""
from __future__ import annotations

import sys
from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QMainWindow,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from app.container import ApplicationContainer
from app.gui_controller import GUIController
from ui.qt.chat_view import ChatViewWidget
from ui.qt.dialogs import SettingsDialog
from ui.qt.header import HeaderWidget
from ui.qt.input_bar import InputBarWidget
from ui.qt.sidebar import SidebarWidget
from ui.qt.styles import APP_STYLESHEET


class ChatWorkerThread(QThread):
    delta_received = Signal(str)
    finished_ok = Signal()
    failed = Signal(str)

    def __init__(self, controller: GUIController, text: str) -> None:
        super().__init__()
        self.controller = controller
        self.text = text
        self._accumulated = ""

    def run(self) -> None:
        def _on_delta(chunk: str) -> None:
            self._accumulated += chunk
            self.delta_received.emit(self._accumulated)

        try:
            self.controller.send_user_message(self.text, on_delta=_on_delta)
            self.finished_ok.emit()
        except Exception as e:
            self.failed.emit(str(e))


class LightGPTMainWindow(QMainWindow):
    def __init__(self, controller: GUIController) -> None:
        super().__init__()
        self.controller = controller
        self._worker: ChatWorkerThread | None = None

        self.setWindowTitle("LightGPT Desktop")
        self.resize(1120, 740)

        root = QWidget()
        root.setObjectName("RootWidget")
        self.setCentralWidget(root)

        main_layout = QHBoxLayout(root)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        self.sidebar = SidebarWidget()
        self.sidebar.conversation_selected.connect(self._on_select_conversation)
        self.sidebar.new_conversation_requested.connect(self._on_new_conversation)
        self.sidebar.delete_conversation_requested.connect(self._on_delete_conversation)
        self.sidebar.folder_changed.connect(self._on_folder_changed)
        self.sidebar.folder_added.connect(self._on_folder_added)
        main_layout.addWidget(self.sidebar)

        right_col = QVBoxLayout()
        right_col.setContentsMargins(0, 0, 0, 0)
        right_col.setSpacing(0)

        self.header = HeaderWidget()
        self.header.model_changed.connect(self._on_model_changed)
        self.header.reasoning_changed.connect(self._on_reasoning_changed)
        self.header.voice_requested.connect(self._on_open_voice)
        self.header.settings_requested.connect(self._on_open_settings)
        self.header.refresh_health_requested.connect(self._refresh_health)
        right_col.addWidget(self.header)

        self.chat_view = ChatViewWidget()
        right_col.addWidget(self.chat_view, 1)

        self.input_bar = InputBarWidget()
        self.input_bar.message_submitted.connect(self._on_send_message)
        right_col.addWidget(self.input_bar)

        main_layout.addLayout(right_col, 1)

        self._initial_load()

    def _initial_load(self) -> None:
        self.sidebar.set_folders(self.controller.list_folders(), self.controller.current_folder)
        conv = self.controller.ensure_active_conversation()
        self._refresh_sidebar_and_chat(conv.id)
        self._refresh_health()

    def _refresh_sidebar_and_chat(self, active_id: str | None = None) -> None:
        convs = self.controller.list_conversations()
        conv = self.controller.ensure_active_conversation()
        self.sidebar.set_conversations(convs, active_id or conv.id)
        self.header.set_title(conv.title)
        self.header.set_reasoning(conv.reasoning_effort)
        self.chat_view.render_messages(conv.messages)

    def _refresh_health(self) -> None:
        health = self.controller.get_proxy_health()
        status = str(health.get("status", "offline"))
        accounts = int(health.get("accounts_available") or 0)
        self.header.set_health(status, accounts)
        models = self.controller.list_models()
        conv = self.controller.ensure_active_conversation()
        self.header.set_models(models, conv.model)

    def _on_select_conversation(self, conv_id: str) -> None:
        conv = self.controller.select_conversation(conv_id)
        if conv:
            self.header.set_title(conv.title)
            self.header.set_reasoning(conv.reasoning_effort)
            self.chat_view.render_messages(conv.messages)

    def _on_new_conversation(self) -> None:
        conv = self.controller.new_conversation(folder=self.controller.current_folder)
        self._refresh_sidebar_and_chat(conv.id)

    def _on_delete_conversation(self, conv_id: str) -> None:
        self.controller.delete_conversation(conv_id)
        self._refresh_sidebar_and_chat()

    def _on_folder_changed(self, folder: str) -> None:
        self.controller.current_folder = folder
        self._refresh_sidebar_and_chat()

    def _on_folder_added(self, name: str) -> None:
        folders = self.controller.add_folder(name)
        self.controller.current_folder = name
        self.sidebar.set_folders(folders, name)
        self._refresh_sidebar_and_chat()

    def _on_model_changed(self, model: str) -> None:
        conv = self.controller.ensure_active_conversation()
        conv.model = model
        self.controller.container.conversation_repo.save(conv)

    def _on_reasoning_changed(self, effort: str) -> None:
        conv = self.controller.ensure_active_conversation()
        conv.reasoning_effort = effort
        self.controller.container.conversation_repo.save(conv)

    def _on_open_voice(self) -> None:
        import webbrowser

        base = self.controller.get_settings().base_url.rstrip("/")
        webbrowser.open(f"{base}/voice")

    def _on_open_settings(self) -> None:
        dlg = SettingsDialog(self.controller.get_settings(), self)
        if dlg.exec():
            self.controller.save_settings(dlg.get_updated_settings())
            self._refresh_health()

    def _on_send_message(self, text: str) -> None:
        if self._worker and self._worker.isRunning():
            return
        conv = self.controller.ensure_active_conversation()
        self.input_bar.set_busy(True)
        self.chat_view.render_messages(conv.messages, streaming_text="...")

        self._worker = ChatWorkerThread(self.controller, text)
        self._worker.delta_received.connect(
            lambda partial: self.chat_view.render_messages(conv.messages, streaming_text=partial)
        )
        self._worker.finished_ok.connect(self._on_worker_done)
        self._worker.failed.connect(self._on_worker_failed)
        self._worker.start()

    def _on_worker_done(self) -> None:
        self.input_bar.set_busy(False)
        self._refresh_sidebar_and_chat()

    def _on_worker_failed(self, err: str) -> None:
        self.input_bar.set_busy(False)
        self._refresh_sidebar_and_chat()
        QMessageBox.warning(self, "Erro na resposta do proxy", f"Falha ao consultar o LightGPT (porta 4035):\n{err}")


def run_qt_app(container: ApplicationContainer) -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setStyleSheet(APP_STYLESHEET)
    controller = GUIController(container)
    win = LightGPTMainWindow(controller)
    win.show()
    return app.exec()
