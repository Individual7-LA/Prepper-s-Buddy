import os
import re
import sys
import threading

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QFont, QGuiApplication, QIcon, QKeyEvent, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

import core

LIGHT = {"bg": "#faf8f3", "text": "#24211c", "gray": "#6f6a60", "line": "#e4dfd3", "field": "#f1ede4",
         "gold": "#e0a43a", "arrow": "#1a1405", "off": "#ecd9b3"}
DARK = {"bg": "#171613", "text": "#ece8df", "gray": "#a09a8e", "line": "#302d27", "field": "#221f1b",
        "gold": "#e0a43a", "arrow": "#1a1405", "off": "#5c4b2c"}
LOGO = os.path.join(core.APP_FOLDER, "art", "icon.png")


def is_dark():
    return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark


def make_style(c):
    return f"""
QMainWindow, QWidget#page {{ background: {c['bg']}; }}
QWidget {{ color: {c['text']}; font-size: 16px; }}
QLabel {{ background: transparent; }}
QFrame#top {{ background: {c['bg']}; }}
QLabel#name {{ font-size: 15px; font-weight: 700; }}
QLabel#title {{ font-size: 24px; font-weight: 600; }}
QLabel#gray {{ color: {c['gray']}; font-size: 14px; }}
QLabel#tiny {{ color: {c['gray']}; font-size: 12px; }}
QLabel#heading {{ font-size: 21px; font-weight: 700; }}
QLabel#first {{ font-size: 19px; font-weight: 600; }}
QLabel#subheading {{ font-size: 17px; font-weight: 600; }}
QLabel#bold {{ font-weight: 700; }}
QLabel#question {{ color: {c['gray']}; }}
QFrame#rule {{ background: {c['line']}; border: none; }}
QFrame#field {{ background: {c['field']}; border: 1px solid {c['line']}; border-radius: 14px; }}
QPlainTextEdit {{ background: transparent; border: none; padding: 4px 2px; font-size: 16px; }}
QPushButton#send {{ background: {c['gold']}; color: {c['arrow']}; border: none; border-radius: 10px; font-size: 18px; font-weight: 700; padding: 0; }}
QPushButton#send:disabled {{ background: {c['off']}; }}
QPushButton#line {{ background: transparent; border: none; color: {c['gray']}; font-size: 14px; padding: 2px 0; }}
QPushButton#line:hover {{ color: {c['text']}; }}
QPushButton#link {{ background: transparent; border: none; color: {c['text']}; font-size: 14px; font-weight: 600; padding: 2px 0; text-decoration: underline; }}
QScrollArea {{ border: none; background: {c['bg']}; }}
QScrollBar:vertical {{ background: {c['bg']}; width: 10px; }}
QScrollBar::handle:vertical {{ background: {c['line']}; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
"""


STEP = re.compile(r"^\d+\.\s+")
WARNING = re.compile(r"^(never|don'?t|do not)\b", re.I)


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


def split_card(text):
    steps, source, other = [], "", []
    for line in text.split("\n"):
        line = line.strip()
        if not line:
            continue
        if STEP.match(line):
            steps.append(STEP.sub("", line))
        elif line.startswith("Source:"):
            source = line
        else:
            other.append(line)
    return steps, source, other


def source_name(line):
    return line.replace("Source:", "").strip().rstrip(".")


def logo_label(size):
    label = QLabel()
    ratio = QGuiApplication.primaryScreen().devicePixelRatio() if QGuiApplication.primaryScreen() else 1
    pixmap = QPixmap(LOGO).scaled(int(size * ratio), int(size * ratio), Qt.KeepAspectRatio, Qt.SmoothTransformation)
    pixmap.setDevicePixelRatio(ratio)
    label.setPixmap(pixmap)
    label.setFixedSize(size, size)
    return label


def box(label=""):
    frame = QWidget()
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(10)
    if label:
        layout.addWidget(text_label(label, "gray"))
    return frame, layout


def card_frame(title, text):
    steps, source, other = split_card(text)
    label = "Emergency card" + (" \u00b7 " + source_name(source) if source else "") if steps else ""
    if not steps and ": " in title:
        label, title = title.split(": ", 1)
        title = title[:1].upper() + title[1:]
    frame, layout = box(label)
    layout.addWidget(text_label(title, "heading", True))
    if steps:
        layout.addWidget(text_label("1. " + steps[0], "first", True))
        for number, step in enumerate(steps[1:], 2):
            layout.addWidget(text_label(f"{number}. {step}", "bold" if WARNING.match(step) else None, True))
    if other:
        layout.addWidget(text_label("\n".join(other), selectable=True))
    return frame


def page_frame(title, text):
    lines = [line for line in text.split("\n") if line.strip()]
    source = [line for line in lines if line.startswith("Source:")]
    body = [line for line in lines if not line.startswith("Source:")]
    frame, layout = box("Field guide" + (" \u00b7 " + source_name(source[0]) if source else ""))
    layout.addWidget(text_label(title, "subheading", True))
    layout.addWidget(text_label("\n".join(body), selectable=True))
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
        self.layout.setSpacing(14)
        self.layout.addWidget(text_label(question, "question", True))
        row = QHBoxLayout()
        row.setSpacing(14)
        row.addWidget(logo_label(26), 0, Qt.AlignTop)
        self.body = QVBoxLayout()
        self.body.setSpacing(22)
        row.addLayout(self.body, 1)
        self.layout.addLayout(row)
        self.answer_frame = None
        self.answer_label = None
        self.answer_tag = None
        self.redirect = False
        self.card_titles = set()
        self.cards_shown = 0
        self.guide_shown = False


class Window(QMainWindow):
    def __init__(self, assistant):
        super().__init__()
        self.assistant = assistant
        self.history = []
        self.busy = False
        self.downloading = False
        self.brain_text = ""
        self.download_text = ""
        self.status = None
        self.get_button = None
        self.current = None
        self.messenger = Messenger()
        self.messenger.event.connect(self.on_event)
        self.messenger.finished.connect(self.on_finished)
        self.messenger.progress.connect(self.on_progress)
        self.messenger.downloaded.connect(self.on_downloaded)
        self.messenger.brain_state.connect(self.set_state)

        self.setWindowTitle("Prepper's Buddy")
        self.setWindowIcon(QIcon(LOGO))
        self.resize(560, 880)
        self.setMinimumSize(400, 560)

        page = QWidget()
        page.setObjectName("page")
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.setCentralWidget(page)

        top = QFrame()
        top.setObjectName("top")
        top.setFixedHeight(44)
        top_layout = QHBoxLayout(top)
        top_layout.setContentsMargins(24, 0, 24, 0)
        top_layout.addWidget(logo_label(20))
        top_layout.addSpacing(6)
        name = QLabel("Prepper's Buddy")
        name.setObjectName("name")
        top_layout.addWidget(name)
        top_layout.addStretch(1)
        self.new_link = QPushButton("Start over")
        self.new_link.setObjectName("line")
        self.new_link.setCursor(Qt.PointingHandCursor)
        self.new_link.clicked.connect(self.new_conversation)
        self.new_link.hide()
        top_layout.addWidget(self.new_link)
        outer.addWidget(top)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        holder = QWidget()
        holder.setObjectName("page")
        self.chat = QVBoxLayout(holder)
        self.chat.setContentsMargins(24, 16, 24, 12)
        self.chat.setSpacing(28)
        self.chat.addStretch(1)
        self.scroll.setWidget(holder)
        self.scroll.verticalScrollBar().rangeChanged.connect(self.show_current)
        outer.addWidget(self.scroll, 1)

        bottom = QWidget()
        bottom.setObjectName("page")
        bottom_layout = QVBoxLayout(bottom)
        bottom_layout.setContentsMargins(24, 4, 24, 10)
        bottom_layout.setSpacing(8)
        pill = QFrame()
        pill.setObjectName("field")
        pill_layout = QHBoxLayout(pill)
        pill_layout.setContentsMargins(14, 6, 6, 6)
        pill_layout.setSpacing(8)
        self.box = QuestionBox()
        self.box.setPlaceholderText("Describe what's happening")
        self.box.setFixedHeight(36)
        self.box.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.box.send.connect(self.send_typed)
        pill_layout.addWidget(self.box, 1)
        self.ask_button = QPushButton("\u2191")
        self.ask_button.setObjectName("send")
        self.ask_button.setToolTip("Ask")
        self.ask_button.setAccessibleName("Ask")
        self.ask_button.setFixedSize(36, 36)
        self.ask_button.setCursor(Qt.PointingHandCursor)
        self.ask_button.clicked.connect(self.send_typed)
        pill_layout.addWidget(self.ask_button, 0, Qt.AlignVCenter)
        bottom_layout.addWidget(pill)
        note = text_label("Covers disasters only. If someone is hurt or sick, call 911.", "tiny")
        note.setAlignment(Qt.AlignHCenter)
        bottom_layout.addWidget(note)
        outer.addWidget(bottom)
        QShortcut(QKeySequence("Ctrl+N"), self, self.new_conversation)

        self.show_welcome()
        self.box.setFocus()
        if core.have_model():
            self.start_brain()

    def show_current(self, low=0, high=0):
        if self.current is not None:
            bar = self.scroll.verticalScrollBar()
            bar.setValue(min(bar.maximum(), max(0, self.current.box.y() - 12)))

    def add(self, widget):
        self.chat.insertWidget(self.chat.count() - 1, widget)

    def clear_chat(self):
        self.status = None
        self.get_button = None
        while self.chat.count() > 1:
            item = self.chat.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()

    def status_text(self):
        if self.brain_text:
            return self.brain_text
        if self.downloading or self.download_text:
            return self.download_text or "Downloading Buddy AI..."
        if core.have_model():
            return "Works offline"
        return "Works offline. Buddy AI (1.1 GB) can write answers for your situation."

    def show_welcome(self):
        self.chat.insertStretch(0, 1)
        welcome = QWidget()
        layout = QVBoxLayout(welcome)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addWidget(logo_label(72), 0, Qt.AlignHCenter)
        layout.addSpacing(8)
        title = text_label("What's happening?", "title")
        title.setAlignment(Qt.AlignHCenter)
        layout.addWidget(title)
        self.status = text_label(self.status_text(), "gray")
        self.status.setAlignment(Qt.AlignHCenter)
        layout.addWidget(self.status)
        if not core.have_model():
            self.get_button = QPushButton("Get Buddy AI")
            self.get_button.setObjectName("link")
            self.get_button.setCursor(Qt.PointingHandCursor)
            self.get_button.setEnabled(not self.downloading)
            self.get_button.clicked.connect(self.start_download)
            layout.addWidget(self.get_button, 0, Qt.AlignHCenter)
        self.add(welcome)

    def refresh_status(self):
        if self.status:
            self.status.setText(self.status_text())
        if self.get_button:
            self.get_button.setVisible(not core.have_model() and not self.downloading)

    def start_download(self):
        if self.downloading:
            return
        self.downloading = True
        self.download_text = "Downloading Buddy AI..."
        self.refresh_status()

        def work():
            try:
                core.download_model(lambda done, total: self.messenger.progress.emit(done >> 20, total >> 20))
                self.messenger.downloaded.emit("")
            except Exception as error:
                self.messenger.downloaded.emit(str(error) or "The download stopped.")

        threading.Thread(target=work, daemon=True).start()

    def on_progress(self, done_mb, total_mb):
        self.download_text = f"Downloading Buddy AI: {done_mb} of {total_mb} MB"
        self.refresh_status()

    def on_downloaded(self, error):
        self.downloading = False
        if error:
            self.download_text = error + " Check the internet connection and tap Get Buddy AI again. It picks up where it stopped."
            self.refresh_status()
            return
        self.download_text = ""
        self.refresh_status()
        self.start_brain()

    def start_brain(self):
        self.set_state("Starting Buddy AI...")

        def work():
            brain = self.assistant.load_brain()
            if brain and brain.ready:
                self.messenger.brain_state.emit("Buddy AI ready")
            else:
                reason = brain.error if brain else ""
                self.messenger.brain_state.emit("Buddy AI couldn't start" + (f" ({reason})" if reason else ""))

        threading.Thread(target=work, daemon=True).start()

    def set_state(self, text):
        self.brain_text = text
        self.refresh_status()

    def new_conversation(self):
        if self.busy:
            return
        self.history = []
        self.current = None
        self.clear_chat()
        self.new_link.hide()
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
        if not self.history:
            self.clear_chat()
        self.new_link.show()

        turn = Turn(question)
        self.add(turn.box)
        self.current = turn

        use_ai = self.assistant.brain is not None and self.assistant.brain.ready
        if use_ai:
            self.answer_box(turn).setText("Thinking...")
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
            turn.answer_frame, layout = box()
            turn.answer_tag = text_label("Buddy AI \u00b7 checked against the field guide", "gray")
            turn.answer_tag.hide()
            layout.addWidget(turn.answer_tag)
            turn.answer_label = text_label("", selectable=True)
            layout.addWidget(turn.answer_label)
            turn.body.addWidget(turn.answer_frame)
        return turn.answer_label

    def on_event(self, turn, kind, data):
        if kind == "card":
            turn.card = turn.card or data["title"]
            turn.card_titles.add(data["title"])
            turn.redirect = turn.redirect or data["kind"] in ("redirect", "refuse")
            turn.body.insertWidget(turn.cards_shown, card_frame(data["title"], data["text"]))
            turn.cards_shown += 1
            if data["kind"] == "refuse" and turn.answer_frame:
                turn.answer_frame.hide()
        elif kind == "math":
            turn.body.insertWidget(turn.cards_shown, card_frame(data["label"] + ": " + data["title"], data["text"]))
            turn.cards_shown += 1
        elif kind == "sources":
            turn.sources = data
        elif kind == "status":
            self.answer_box(turn).setText(data)
        elif kind == "answer":
            turn.answer = data
            self.answer_box(turn).setText(data)
            turn.answer_tag.show()
        elif kind == "notice":
            if turn.answer_frame:
                turn.answer_frame.hide()
            frame, layout = box()
            layout.addWidget(text_label(data.get("title") or "Not in the guide", "heading"))
            layout.addWidget(text_label(data["text"], selectable=True))
            turn.body.addWidget(frame)
        elif kind == "guide":
            if turn.answer_frame and not turn.answer:
                turn.answer_frame.hide()
            if data["title"] in turn.card_titles or turn.guide_shown:
                return
            if data["label"] != core.GUIDE_LABEL:
                turn.body.addWidget(text_label(data["label"], "gray"))
            turn.body.addWidget(page_frame(data["title"], data["text"]))
            turn.guide_shown = True
        elif kind == "done":
            turn.done = data
        elif kind == "error":
            turn.error = data

    def on_finished(self, turn):
        done = getattr(turn, "done", {}) or {}
        sources = getattr(turn, "sources", []) or []

        if turn.answer_frame and not turn.answer.strip():
            turn.answer_frame.hide()
        if getattr(turn, "error", None):
            turn.body.addWidget(text_label("Something went wrong while answering.", "gray"))

        if sources:
            count = len(sources)
            toggle = QPushButton(f"From {count} field guide page{'s' if count != 1 else ''}. Show them")
            toggle.setObjectName("line")
            toggle.setCursor(Qt.PointingHandCursor)
            source_box = QWidget()
            source_layout = QVBoxLayout(source_box)
            source_layout.setContentsMargins(0, 0, 0, 0)
            source_layout.setSpacing(22)
            for source in sources:
                source_layout.addWidget(page_frame(source["t"], source["x"]))
            source_box.hide()

            def flip(checked=False, frame=source_box, button=toggle):
                frame.setVisible(not frame.isVisible())
                button.setText(button.text().replace("Show them", "Hide them") if frame.isVisible()
                               else button.text().replace("Hide them", "Show them"))

            toggle.clicked.connect(flip)
            turn.body.addWidget(toggle, 0, Qt.AlignLeft)
            turn.body.addWidget(source_box)

        self.history.append({"q": turn.question, "a": turn.answer, "card": done.get("card") or turn.card})
        self.busy = False
        self.ask_button.setEnabled(True)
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
    font.setPixelSize(16)
    app.setFont(font)
    app.setStyleSheet(make_style(DARK if is_dark() else LIGHT))
    app.styleHints().colorSchemeChanged.connect(lambda scheme: app.setStyleSheet(make_style(DARK if is_dark() else LIGHT)))
    window = Window(core.Assistant())
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
