"""A stand-in for xdg-desktop-portal's Screenshot, for test_wayland.py (0.28.0).

    python fake_portal.py <png to write> <response code>

Registers org.freedesktop.portal.Desktop on the session bus, and answers each
Screenshot call the way the real portal does: the Request's object path at
once, then a Response(uint32, a{sv}) signal with the PNG's file:// URI.
The signal is sent with `gdbus emit`, because PySide cannot send a uint32 or
an a{sv}; so it comes from gdbus's own bus name, and the test accepts any
sender. Prints "ready" once it owns the name, or "taken" if something does.
"""

import subprocess
import sys

from PySide6.QtCore import ClassInfo, QObject, QTimer, Slot
from PySide6.QtDBus import QDBusConnection, QDBusMessage, QDBusObjectPath
from PySide6.QtGui import QColor, QGuiApplication, QImage

app = QGuiApplication(sys.argv)
bus = QDBusConnection.sessionBus()
PNG, CODE = sys.argv[1], int(sys.argv[2])


@ClassInfo({"D-Bus Interface": "org.freedesktop.portal.Screenshot"})
class Screenshot(QObject):
    @Slot(str, "QVariantMap", QDBusMessage, result="QDBusObjectPath")
    def Screenshot(self, parent, options, message):
        token = options.get("handle_token", "t")
        # 0.36.0: what was asked for, for the tests to check.
        with open(PNG + ".asked", "a", encoding="utf-8") as asked:
            asked.write(f"interactive={bool(options.get('interactive', False))}\n")
        sender = message.service().lstrip(":").replace(".", "_")
        path = f"/org/freedesktop/portal/desktop/request/{sender}/{token}"
        image = QImage(400, 200, QImage.Format.Format_RGB32)
        image.fill(QColor("#c03030"))
        image.save(PNG)

        def answer():
            subprocess.run(["gdbus", "emit", "--session", "--object-path", path, "--signal",
                            "org.freedesktop.portal.Request.Response", f"uint32 {CODE}",
                            "{'uri': <'file://%s'>}" % PNG], capture_output=True)

        QTimer.singleShot(50, answer)
        return QDBusObjectPath(path)


portal = Screenshot()
if not bus.registerService("org.freedesktop.portal.Desktop"):
    print("taken", flush=True)
    sys.exit(0)
bus.registerObject("/org/freedesktop/portal/desktop", portal, QDBusConnection.RegisterOption.ExportAllSlots)
print("ready", flush=True)
app.exec()
