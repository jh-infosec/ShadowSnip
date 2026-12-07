"""A stand-in for xdg-desktop-portal's ScreenCast, for test_wayland_pointer.py (0.37.0).

    python fake_screencast.py <log file> <response code for Start> [width height]

Owns org.freedesktop.portal.Desktop on the session bus and answers the
ScreenCast conversation as the real portal does: each method returns its
Request path at once, then a Response(u, a{sv}) signal follows. Start gives
one stream (node 42) of width x height, OpenPipeWireRemote a file descriptor
(one end of a pipe). AvailableCursorModes is 7. Every call and its options
are appended to the log file as JSON lines. Prints "ready" once it owns the
name, "taken" if something else does.
"""

import json
import os
import sys

from jeepney import DBusAddress, FileDescriptor, HeaderFields, MessageType, new_error, \
    new_method_return, new_signal
from jeepney.bus_messages import message_bus
from jeepney.io.blocking import Proxy, open_dbus_connection

LOG, START_CODE = sys.argv[1], int(sys.argv[2])
WIDTH, HEIGHT = (int(sys.argv[3]), int(sys.argv[4])) if len(sys.argv) > 4 else (1280, 720)
PATH = "/org/freedesktop/portal/desktop"

conn = open_dbus_connection(bus="SESSION", enable_fds=True)
if Proxy(message_bus, conn).RequestName("org.freedesktop.portal.Desktop", 4)[0] != 1:
    print("taken", flush=True)
    sys.exit(0)
print("ready", flush=True)


def log(entry):
    with open(LOG, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry) + "\n")


def plain(options):
    return {key: value[1] for key, value in options.items()}


def respond(sender, token, code, results):
    path = f"{PATH}/request/{sender.lstrip(':').replace('.', '_')}/{token}"
    conn.send(new_signal(DBusAddress(path, interface="org.freedesktop.portal.Request"),
                         "Response", "ua{sv}", (code, results)))
    return path


read_end, write_end = os.pipe()
while True:
    msg = conn.receive()
    if msg.header.message_type != MessageType.method_call:
        continue
    fields = msg.header.fields
    member = fields.get(HeaderFields.member)
    sender = fields.get(HeaderFields.sender)
    interface = fields.get(HeaderFields.interface)
    if interface == "org.freedesktop.DBus.Properties":
        log({"call": "Get", "args": list(msg.body)})
        conn.send(new_method_return(msg, "v", (("u", 7),)))
        continue
    body = list(msg.body)
    options = plain(body[-1]) if body and isinstance(body[-1], dict) else {}
    log({"call": member, "options": options})
    token = options.get("handle_token", "t")
    if member == "CreateSession":
        path = respond(sender, token, 0, {"session_handle": ("s", f"{PATH}/session/x/s1")})
        conn.send(new_method_return(msg, "o", (path,)))
    elif member == "SelectSources":
        conn.send(new_method_return(msg, "o", (respond(sender, token, 0, {}),)))
    elif member == "Start":
        streams = [(42, {"size": ("(ii)", (WIDTH, HEIGHT)), "position": ("(ii)", (0, 0))})]
        results = {"streams": ("a(ua{sv})", streams)} if START_CODE == 0 else {}
        conn.send(new_method_return(msg, "o", (respond(sender, token, START_CODE, results),)))
    elif member == "OpenPipeWireRemote":
        conn.send(new_method_return(msg, "h", (FileDescriptor(read_end),)))
    elif member == "Close":
        conn.send(new_method_return(msg))
    else:
        conn.send(new_error(msg, "org.freedesktop.DBus.Error.UnknownMethod"))
