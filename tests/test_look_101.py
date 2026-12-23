"""1.0.1: Lab tools is drawn like the buttons beside it."""

from PySide6.QtWidgets import QApplication

import preview


def test_lab_tools_is_dark_like_its_neighbours():
    app = QApplication.instance() or QApplication([])
    window = preview.PreviewWindow()
    window.resize(1200, 800)
    window.show()
    app.processEvents()
    window.btn_tools.setVisible(True)
    app.processEvents()

    def shade(button):
        image = button.grab().toImage()
        return image.pixelColor(6, image.height() // 2).lightness()
    assert abs(shade(window.btn_tools) - shade(window.btn_phases)) < 12
    window.hide()
