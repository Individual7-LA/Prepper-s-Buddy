import os
import sys
import threading
import time

from PySide6.QtCore import QObject, QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QGuiApplication, QIcon, QKeyEvent, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QMainWindow,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

import core

BG = "#12170f"
PANEL = "#1b2418"
LINE = "#2e3a28"
TEXT = "#e8eadf"
MUTED = "#9aa58d"
ACCENT = "#e0a43a"
OK = "#8fc16b"

QUICK_QUESTIONS = [
    "Power is out. What do I do first?",
    "How do I stay warm with no heat?",
    "How do I make water safe to drink?",
    "What do I do in a tornado?",
    "A blizzard is coming. How do we get ready?",
    "How do I stop heavy bleeding?",
    "What goes in an emergency kit?",
    "Is food in the fridge safe after an outage?",
]

STYLE = f"""
QMainWindow, QWidget#page {{ background: {BG}; }}
QWidget {{ color: {TEXT}; }}
QLabel {{ background: transparent; }}
QFrame#top {{ background: {PANEL}; border-bottom: 1px solid {LINE}; }}
QLabel#name {{ font-size: 13pt; font-weight: 600; }}
QLabel#state {{ color: {MUTED}; }}
QLabel#hello {{ font-size: 17pt; font-weight: 600; }}
QLabel#muted, QLabel#meta {{ color: {MUTED}; }}
QLabel#meta {{ font-size: 9pt; }}
QFrame#ask {{ background: #2a3624; border-radius: 14px; }}
QFrame#answer {{ background: {PANEL}; border: 1px solid {LINE}; border-radius: 14px; }}
QFrame#card {{ background: #211f14; border-left: 4px solid {ACCENT}; border-radius: 8px; }}
QFrame#urgent {{ background: #2a1712; border-left: 4px solid #e05a3a; border-radius: 8px; }}
QLabel#cardTitle {{ color: {ACCENT}; font-weight: 700; }}
QLabel#urgentTitle {{ color: #ff8a6a; font-weight: 700; }}
QFrame#setup {{ background: {PANEL}; border: 1px solid {LINE}; border-radius: 14px; }}
QFrame#bottom {{ background: {PANEL}; border-top: 1px solid {LINE}; }}
QPlainTextEdit {{ background: #10140d; border: 1px solid {LINE}; border-radius: 12px; padding: 6px; font-size: 11pt; }}
QPushButton {{ background: #232e1f; border: 1px solid {LINE}; border-radius: 10px; padding: 7px 12px; }}
QPushButton:hover {{ border-color: {ACCENT}; }}
QPushButton:disabled {{ color: {MUTED}; }}
QPushButton#chip {{ border-radius: 15px; padding: 6px 12px; }}
QPushButton#primary {{ background: {ACCENT}; color: #1a1405; border: none; font-weight: 700; padding: 9px 18px; }}
QPushButton#primary:disabled {{ background: #6b5a35; color: #2a2210; }}
QPushButton#link {{ background: transparent; border: none; color: {MUTED}; padding: 2px 0; text-align: left; }}
QPushButton#link:hover {{ color: {TEXT}; }}
QProgressBar {{ background: #10140d; border: none; border-radius: 4px; height: 8px; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 4px; }}
QScrollArea {{ border: none; background: {BG}; }}
QScrollBar:vertical {{ background: {BG}; width: 10px; }}
QScrollBar::handle:vertical {{ background: {LINE}; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
"""


class FlowLayout(QLayout):
    def __init__(self, parent=None, spacing=8):
        super().__init__(parent)
        self.items = []
        self.gap = spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self.items.append(item)

    def count(self):
        return len(self.items)

    def itemAt(self, index):
        return self.items[index] if 0 <= index < len(self.items) else None

    def takeAt(self, index):
        return self.items.pop(index) if 0 <= index < len(self.items) else None

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self.arrange(QRect(0, 0, width, 0), False)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self.arrange(rect, True)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QSize()
        for item in self.items:
            size = size.expandedTo(item.minimumSize())
        return size

    def arrange(self, rect, place):
        x, y, row_height = rect.x(), rect.y(), 0
        for item in self.items:
            hint = item.sizeHint()
            width = min(hint.width(), rect.width())
            if x + width > rect.right() + 1 and row_height:
                x = rect.x()
                y += row_height + self.gap
                row_height = 0
            if place:
                item.setGeometry(QRect(QPoint(x, y), QSize(width, hint.height())))
            x += width + self.gap
            row_height = max(row_height, hint.height())
        return y + row_height - rect.y()


def text_label(text, name=None, selectable=False):
    label = QLabel(text)
    label.setWordWrap(True)
    label.setTextFormat(Qt.PlainText)
    if name:
        label.setObjectName(name)
    if selectable:
        label.setTextInteractionFlags(Qt.TextSelectableByMouse)
    label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
    return label


def card_frame(title, text, urgent=False):
    frame = QFrame()
    frame.setObjectName("urgent" if urgent else "card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(14, 10, 12, 12)
    layout.setSpacing(6)
    layout.addWidget(text_label(title, "urgentTitle" if urgent else "cardTitle", True))
    layout.addWidget(text_label(text, selectable=True))
    return frame


class QuestionBox(QPlainTextEdit):
    send = Signal()

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and not event.modifiers() & Qt.ShiftModifier:
            self.send.emit()
            return
        super().keyPressEvent(event)


class Messenger(QObject):
    event = Signal(object, str, object)
    finished = Signal(object)
    progress = Signal(int, int)
    downloaded = Signal(str)
    brain_state = Signal(str)


class Turn:
    def __init__(self, question):
        self.question = question
        self.answer = ""
        self.card = None
        self.box = QWidget()
        self.layout = QVBoxLayout(self.box)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(8)
        self.answer_frame = None
        self.answer_label = None
        self.meta = None


class Window(QMainWindow):
    def __init__(self, assistant):
        super().__init__()
        self.assistant = assistant
        self.history = []
        self.busy = False
        self.downloading = False
        self.messenger = Messenger()
        self.messenger.event.connect(self.on_event)
        self.messenger.finished.connect(self.on_finished)
        self.messenger.progress.connect(self.on_progress)
        self.messenger.downloaded.connect(self.on_downloaded)
        self.messenger.brain_state.connect(self.set_state)

        self.setWindowTitle("Prepper's Buddy")
        self.setWindowIcon(QIcon(os.path.join(core.APP_FOLDER, "art", "icon.png")))
        self.resize(540, 860)
        self.setMinimumSize(380, 520)

        page = QWidget()
        page.setObjectName("page")
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.setCentralWidget(page)

        top = QFrame()
        top.setObjectName("top")
        top_layout = QHBoxLayout(top)
        top_layout.setContentsMargins(14, 10, 14, 10)
        logo = QLabel()
        logo.setPixmap(QPixmap(os.path.join(core.APP_FOLDER, "art", "icon.png")).scaled(
            30, 30, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        top_layout.addWidget(logo)
        name = QLabel("Prepper's Buddy")
        name.setObjectName("name")
        top_layout.addWidget(name)
        top_layout.addStretch(1)
        self.state = QLabel("")
        self.state.setObjectName("state")
        top_layout.addWidget(self.state)
        outer.addWidget(top)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        holder = QWidget()
        holder.setObjectName("page")
        self.chat = QVBoxLayout(holder)
        self.chat.setContentsMargins(16, 16, 16, 16)
        self.chat.setSpacing(14)
        self.chat.addStretch(1)
        self.scroll.setWidget(holder)
        self.scroll.verticalScrollBar().rangeChanged.connect(self.follow_bottom)
        outer.addWidget(self.scroll, 1)

        bottom = QFrame()
        bottom.setObjectName("bottom")
        bottom_layout = QHBoxLayout(bottom)
        bottom_layout.setContentsMargins(12, 10, 12, 12)
        bottom_layout.setSpacing(8)
        self.new_button = QPushButton("New")
        self.new_button.setToolTip("Start a new conversation")
        self.new_button.clicked.connect(self.new_conversation)
        bottom_layout.addWidget(self.new_button, 0, Qt.AlignBottom)
        self.box = QuestionBox()
        self.box.setPlaceholderText("What's happening?")
        self.box.setFixedHeight(54)
        self.box.send.connect(self.send_typed)
        bottom_layout.addWidget(self.box, 1)
        self.ask_button = QPushButton("Ask")
        self.ask_button.setObjectName("primary")
        self.ask_button.clicked.connect(self.send_typed)
        bottom_layout.addWidget(self.ask_button, 0, Qt.AlignBottom)
        outer.addWidget(bottom)

        self.show_welcome()
        self.box.setFocus()
        if core.have_model():
            self.start_brain()
        else:
            self.set_state("Guide only")

    def follow_bottom(self, low, high):
        if self.history or self.busy:
            self.scroll.verticalScrollBar().setValue(high)

    def add(self, widget):
        self.chat.insertWidget(self.chat.count() - 1, widget)

    def clear_chat(self):
        while self.chat.count() > 1:
            item = self.chat.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    def show_welcome(self):
        welcome = QWidget()
        layout = QVBoxLayout(welcome)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addWidget(text_label("What's going on?", "hello"))
        layout.addWidget(text_label(
            "Ask about storms, power outages, cold, water, food, first aid or getting ready. "
            "Answers come from a field guide written from Ready.gov, FEMA, the National Weather Service, "
            "the CDC and the Red Cross, and work with no internet.", "muted"))
        chips = QWidget()
        flow = FlowLayout(chips)
        for question in QUICK_QUESTIONS:
            chip = QPushButton(question)
            chip.setObjectName("chip")
            chip.setCursor(Qt.PointingHandCursor)
            chip.clicked.connect(lambda checked=False, q=question: self.ask(q))
            flow.addWidget(chip)
        layout.addWidget(chips)
        if not core.have_model():
            layout.addWidget(self.setup_panel())
        layout.addWidget(text_label(
            "In an emergency call 911 if you can. Prepper's Buddy is not a doctor and can be wrong.", "meta"))
        self.add(welcome)

    def setup_panel(self):
        panel = QFrame()
        panel.setObjectName("setup")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)
        layout.addWidget(text_label("Get Buddy AI", "cardTitle"))
        layout.addWidget(text_label(
            "Buddy AI writes answers for your exact situation. It's a one-time 1.1 GB download, "
            "then it runs on this computer with no internet. Until then, answers come straight from the guide.",
            "muted"))
        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setRange(0, 1000)
        self.progress_bar.hide()
        layout.addWidget(self.progress_bar)
        self.progress_text = text_label("", "meta")
        self.progress_text.hide()
        layout.addWidget(self.progress_text)
        self.download_button = QPushButton("Download Buddy AI")
        self.download_button.setObjectName("primary")
        self.download_button.clicked.connect(self.start_download)
        layout.addWidget(self.download_button, 0, Qt.AlignLeft)
        return panel

    def start_download(self):
        if self.downloading:
            return
        self.downloading = True
        self.download_button.setEnabled(False)
        self.download_button.setText("Downloading...")
        self.progress_bar.show()
        self.progress_text.show()
        self.progress_text.setText("Starting...")

        def work():
            try:
                core.download_model(lambda done, total: self.messenger.progress.emit(done >> 20, total >> 20))
                self.messenger.downloaded.emit("")
            except Exception as error:
                self.messenger.downloaded.emit(str(error) or "The download stopped.")

        threading.Thread(target=work, daemon=True).start()

    def on_progress(self, done_mb, total_mb):
        if total_mb:
            self.progress_bar.setValue(int(1000 * done_mb / total_mb))
        self.progress_text.setText(f"{done_mb} of {total_mb} MB")

    def on_downloaded(self, error):
        self.downloading = False
        if error:
            self.progress_text.setText(error + " Check the internet connection and try again. It picks up where it stopped.")
            self.download_button.setEnabled(True)
            self.download_button.setText("Try again")
            return
        self.progress_bar.setValue(1000)
        self.progress_text.setText("Done. Buddy AI is on this computer now and works offline.")
        self.download_button.hide()
        self.start_brain()

    def start_brain(self):
        self.set_state("Starting Buddy AI...")

        def work():
            brain = self.assistant.load_brain()
            if brain and brain.ready:
                self.messenger.brain_state.emit("Buddy AI ready")
            else:
                reason = brain.error if brain else ""
                self.messenger.brain_state.emit("Guide only" + (f" ({reason})" if reason else ""))

        threading.Thread(target=work, daemon=True).start()

    def set_state(self, text):
        self.state.setText(text)
        self.state.setStyleSheet(f"color: {OK};" if text == "Buddy AI ready" else "")

    def new_conversation(self):
        if self.busy:
            return
        self.history = []
        self.clear_chat()
        self.show_welcome()
        self.box.setFocus()

    def send_typed(self):
        question = self.box.toPlainText().strip()
        if question and not self.busy:
            self.box.clear()
            self.ask(question)

    def ask(self, question):
        if self.busy:
            return
        self.busy = True
        self.ask_button.setEnabled(False)
        self.new_button.setEnabled(False)

        turn = Turn(question)
        bubble_row = QHBoxLayout()
        bubble_row.addStretch(1)
        bubble = QFrame()
        bubble.setObjectName("ask")
        bubble_layout = QVBoxLayout(bubble)
        bubble_layout.setContentsMargins(13, 9, 13, 9)
        question_label = text_label(question, selectable=True)
        question_label.setMinimumWidth(min(question_label.fontMetrics().horizontalAdvance(question) + 6, 340))
        bubble_layout.addWidget(question_label)
        bubble.setMaximumWidth(420)
        bubble_row.addWidget(bubble)
        turn.layout.addLayout(bubble_row)
        self.add(turn.box)

        use_ai = self.assistant.brain is not None and self.assistant.brain.ready
        if use_ai:
            self.answer_box(turn).setText("Thinking...")
        turn.started = time.time()
        turn.use_ai = use_ai
        history = [{"q": t["q"], "a": t["a"], "card": t["card"]} for t in self.history[-3:]]

        def work():
            try:
                for kind, data in self.assistant.ask(question, history, use_ai=use_ai):
                    self.messenger.event.emit(turn, kind, data)
            except Exception as error:
                self.messenger.event.emit(turn, "error", str(error))
            self.messenger.finished.emit(turn)

        threading.Thread(target=work, daemon=True).start()

    def answer_box(self, turn):
        if not turn.answer_frame:
            turn.answer_frame = QFrame()
            turn.answer_frame.setObjectName("answer")
            layout = QVBoxLayout(turn.answer_frame)
            layout.setContentsMargins(14, 11, 14, 11)
            turn.answer_label = text_label("", selectable=True)
            layout.addWidget(turn.answer_label)
            turn.layout.addWidget(turn.answer_frame)
        return turn.answer_label

    def on_event(self, turn, kind, data):
        if kind == "card":
            turn.card = data["title"]
            frame = card_frame(data["title"], data["text"], urgent=True)
            turn.layout.insertWidget(1, frame)
            if data["kind"] == "refuse" and turn.answer_frame:
                turn.answer_frame.hide()
        elif kind == "sources":
            turn.sources = data
        elif kind == "tok":
            turn.answer += data
            self.answer_box(turn).setText(turn.answer.replace("**", "").strip())
        elif kind == "done":
            turn.done = data
        elif kind == "error":
            turn.error = data

    def on_finished(self, turn):
        done = getattr(turn, "done", {}) or {}
        sources = getattr(turn, "sources", []) or []
        mode = done.get("mode")

        if mode == "search" and not turn.card and sources:
            if turn.answer_frame:
                turn.answer_frame.hide()
            turn.layout.addWidget(card_frame("Field guide: " + sources[0]["t"], sources[0]["x"]))
        elif turn.answer_frame and not turn.answer.strip():
            if mode == "card":
                turn.answer_frame.hide()
            else:
                turn.answer_label.setText("Buddy AI had nothing to add that the guide backs up. The guide pages are below.")

        seconds = done.get("ms", 0) / 1000
        if getattr(turn, "error", None):
            line = "Something went wrong while answering. The guide pages are below."
        elif mode == "card":
            line = "Emergency steps from the field guide. Tell me more and I'll help with what's next."
        elif mode == "search":
            line = "From the field guide" + ("" if core.have_model() else " (Buddy AI not downloaded yet)")
        else:
            line = f"Buddy AI, checked against the guide · {seconds:.1f} s"
        turn.meta = text_label(line, "meta")
        turn.layout.addWidget(turn.meta)

        if sources:
            toggle = QPushButton(f"Show sources ({len(sources)})")
            toggle.setObjectName("link")
            toggle.setCursor(Qt.PointingHandCursor)
            source_box = QWidget()
            source_layout = QVBoxLayout(source_box)
            source_layout.setContentsMargins(0, 0, 0, 0)
            source_layout.setSpacing(8)
            for source in sources:
                source_layout.addWidget(card_frame("Field guide: " + source["t"], source["x"]))
            source_box.hide()

            def flip(checked=False, box=source_box, button=toggle, count=len(sources)):
                box.setVisible(not box.isVisible())
                button.setText(("Hide" if box.isVisible() else "Show") + f" sources ({count})")

            toggle.clicked.connect(flip)
            turn.layout.addWidget(toggle, 0, Qt.AlignLeft)
            turn.layout.addWidget(source_box)

        self.history.append({"q": turn.question, "a": turn.answer, "card": done.get("card") or turn.card})
        self.busy = False
        self.ask_button.setEnabled(True)
        self.new_button.setEnabled(True)
        if self.assistant.brain and not self.assistant.brain.ready and core.have_model():
            self.start_brain()
        self.box.setFocus()

    def closeEvent(self, event):
        self.assistant.close()
        event.accept()


def main():
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PreppersBuddy.App")
        except Exception:
            pass
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName("Prepper's Buddy")
    app.setDesktopFileName("preppers-buddy")
    font = QFont("Segoe UI" if sys.platform == "win32" else app.font().family())
    font.setPointSize(11)
    app.setFont(font)
    app.setStyleSheet(STYLE)
    window = Window(core.Assistant())
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
