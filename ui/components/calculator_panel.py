"""A small four-function calculator with immediate, left-to-right evaluation."""

from decimal import Decimal, DecimalException, localcontext
from operator import add, mul, sub, truediv

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont, QKeySequence, QShortcut
from PyQt6.QtWidgets import QGridLayout, QHBoxLayout, QLineEdit, QPushButton, QVBoxLayout, QWidget

from config.translations import TRANSLATIONS
from ui.styles import build_panel_qss, ensure_styled_background


_OPERATIONS = {'+': add, '−': sub, '×': mul, '÷': truediv}
_DIGITS = '0123456789'
_NUMBER_COLORS = ('#424242', '#555555', '#646464')
_OPERATOR_COLORS = ('#3B4D65', '#4A607D', '#566F8F')
_EQUALS_COLORS = ('#386359', '#43776B', '#4D897B')


class CalculatorPanel(QWidget):
    closed = pyqtSignal()

    def __init__(self):
        super().__init__()
        self._lang = 'en'
        self._buttons = {}
        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        ensure_styled_background(self)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)

        display_row = QHBoxLayout()
        self._clear_button = QPushButton('C')
        self._clear_button.setFixedWidth(32)
        self._clear_button.setMinimumHeight(28)
        self._clear_button.setStyleSheet("""
            QPushButton { background: #424242; color: white; border-radius: 4px; }
            QPushButton:hover { background: #555555; }
            QPushButton:focus { border: 1px solid #AAAAAA; }
            QPushButton:pressed { background: #646464; }
        """)
        self._clear_button.clicked.connect(lambda: self._press('C'))
        display_row.addWidget(self._clear_button)
        self._display = QLineEdit()
        self._display.setReadOnly(True)
        self._display.setAlignment(Qt.AlignmentFlag.AlignRight)
        self._display.setStyleSheet('QLineEdit { background: #232323; color: white; padding: 5px; }')
        display_row.addWidget(self._display, 1)
        layout.addLayout(display_row)
        self.setFocusProxy(self._display)

        keypad = QGridLayout()
        for column in range(4):
            keypad.setColumnStretch(column, 1)
        for row, keys in enumerate(('789÷', '456×', '123−', '0.=+')):
            for column, key in enumerate(keys):
                button = QPushButton(key)
                button.setMinimumSize(32, 28)
                colors = _NUMBER_COLORS
                if key in _OPERATIONS:
                    colors = _OPERATOR_COLORS
                elif key == '=':
                    colors = _EQUALS_COLORS
                background, hover, pressed = colors
                button.setStyleSheet(f"""
                    QPushButton {{ background: {background}; color: white; border-radius: 4px; }}
                    QPushButton:hover {{ background: {hover}; }}
                    QPushButton:focus {{ border: 1px solid #AAAAAA; }}
                    QPushButton:pressed {{ background: {pressed}; }}
                """)
                button.clicked.connect(lambda checked=False, value=key: self._press(value))
                keypad.addWidget(button, row, column)
                self._buttons[key] = button
        layout.addLayout(keypad)
        self.setFixedWidth(220)

        keyboard_keys = {key: key for key in _DIGITS + '.=+'}
        keyboard_keys.update({
            '-': '−', '*': '×', '/': '÷', 'Return': '=', 'Enter': '=',
            'Delete': 'C', 'Backspace': 'Backspace',
        })
        for sequence, key in keyboard_keys.items():
            shortcut = QShortcut(QKeySequence(sequence), self)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(lambda value=key: self._press(value))
        escape = QShortcut(QKeySequence('Esc'), self)
        escape.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        escape.activated.connect(self.closed.emit)

        self._clear()

    def apply_appearance(self, lang: str, theme: str) -> None:
        self._lang = lang
        labels = TRANSLATIONS[lang]
        self.setStyleSheet(build_panel_qss(theme))
        self._display.setAccessibleName(labels['calculator'])
        self._display.setFont(QFont('Vazirmatn' if lang == 'fa' else 'Segoe UI', 11))
        self._clear_button.setAccessibleName(labels['calculator_clear'])
        self._clear_button.setToolTip(labels['calculator_clear'])
        self._refresh_display()

    def _clear(self) -> None:
        self._entry = '0'
        self._total = Decimal(0)
        self._operation = None
        self._new_entry = True
        self._error = False

    def _press(self, key: str) -> None:
        if key == 'C':
            self._clear()
        elif key == 'Backspace':
            if not self._new_entry:
                self._entry = self._entry[:-1] or '0'
        elif key in _DIGITS or key == '.':
            if self._error:
                self._clear()
            if self._new_entry:
                self._entry = '0'
                self._new_entry = False
            if key == '.':
                if '.' not in self._entry:
                    self._entry += '.'
            elif len(self._entry) < 16:
                self._entry = key if self._entry == '0' else self._entry + key
        elif not self._error:
            self._apply_operation(key)
        self._refresh_display()

    def _apply_operation(self, key: str) -> None:
        if self._operation is not None and not self._new_entry:
            try:
                with localcontext() as context:
                    context.prec = 16
                    result = _OPERATIONS[self._operation](self._total, Decimal(self._entry)).normalize()
                    self._entry = format(result, 'f') if -6 <= result.adjusted() < 16 else str(result)
            except DecimalException:
                self._clear()
                self._error = True
                return

        self._total = Decimal(self._entry)
        self._operation = None if key == '=' else key
        self._new_entry = True

    def _refresh_display(self) -> None:
        if self._error:
            text = TRANSLATIONS[self._lang]['calculator_error']
        elif 'E' in self._entry:
            text = self._entry
        else:
            integer, point, fraction = self._entry.partition('.')
            text = f'{int(integer):,}{point}{fraction}'
        self._display.setText(text)
        self._display.setCursorPosition(0)
