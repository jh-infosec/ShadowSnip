"""Which button Enter presses in a dialog (0.44.3).

Qt gives every QPushButton in a dialog `autoDefault`, and picks the first of
them in tab order when the window shows. Calling setDefault(True) on the
right button before it is in the dialog does not count: the dialog never
hears of it, and QDialogButtonBox leaves alone a button that already says it
is the default. In the Unlock box that made Enter press "Use the recovery key
instead" rather than Unlock.

So: build the dialog, then call `enter_presses(dialog, button)` last.
"""

from __future__ import annotations

from PySide6.QtWidgets import QDialog, QPushButton


def enter_presses(dialog: QDialog, button: QPushButton) -> None:
    """Make `button` the one Enter presses, and no other. Call once the layout is complete."""
    for other in dialog.findChildren(QPushButton):
        if other is not button:
            other.setDefault(False)
            other.setAutoDefault(False)
    button.setDefault(False)    # so that the next line is a change, and the dialog is told
    button.setAutoDefault(True)
    button.setDefault(True)
