"""Qt Chat transcript view rendering conversation messages."""
from __future__ import annotations

import html

from PySide6.QtWidgets import QTextBrowser, QVBoxLayout, QWidget

from core.models import Message


class ChatViewWidget(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.browser = QTextBrowser()
        self.browser.setObjectName("ChatTranscript")
        self.browser.setOpenExternalLinks(True)
        layout.addWidget(self.browser)

    def render_messages(self, messages: list[Message], streaming_text: str | None = None) -> None:
        blocks: list[str] = []
        for msg in messages:
            is_user = msg.role == "user"
            role_label = "Você" if is_user else "LightGPT"
            bg = "#1e2235" if is_user else "#151926"
            accent = "#a78bfa" if is_user else "#34d399"
            safe_body = html.escape(msg.content).replace("\n", "<br>")
            blocks.append(
                f'<div style="background:{bg}; padding:12px 14px; border-radius:10px; margin-bottom:10px;">'
                f'<div style="color:{accent}; font-weight:700; margin-bottom:4px;">{role_label}</div>'
                f'<div style="color:#eef1f8; line-height:1.45;">{safe_body}</div>'
                f"</div>"
            )
        if streaming_text is not None:
            safe_stream = html.escape(streaming_text).replace("\n", "<br>")
            blocks.append(
                '<div style="background:#151926; padding:12px 14px; border-radius:10px; margin-bottom:10px;">'
                '<div style="color:#34d399; font-weight:700; margin-bottom:4px;">LightGPT (respondendo...)</div>'
                f'<div style="color:#eef1f8; line-height:1.45;">{safe_stream}</div>'
                "</div>"
            )
        if not blocks:
            blocks.append(
                '<div style="color:#6b7280; text-align:center; margin-top:60px;">'
                "Envie uma mensagem para começar a conversar pelo proxy local LightGPT (porta 4035)."
                "</div>"
            )
        self.browser.setHtml("".join(blocks))
        sb = self.browser.verticalScrollBar()
        sb.setValue(sb.maximum())
