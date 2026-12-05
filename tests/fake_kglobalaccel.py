"""A stand-in for KDE's kglobalaccel, for test_kde_shortcuts.py (0.30.0).

    python3 fake_kglobalaccel.py <calls log> <applications folder>

Needs PyGObject (Gio), so it runs under whichever Python has it. Owns
org.kde.kglobalaccel on the session bus with the methods ShadowSnip calls,
declared with kglobalaccel's own D-Bus signatures (from
org.kde.KGlobalAccel.xml), so gdbus refuses any argument the real one would.
Each call is appended to the log as one line of JSON. Two keys are already
taken, as on a fresh Plasma desktop: Print (Spectacle) and Alt+F4 (KWin).
Prints "ready" once it owns the name, or "taken" if something does.
"""

import json
import os
import sys

from gi.repository import Gio, GLib

LOG, APPLICATIONS = sys.argv[1], sys.argv[2]
PRINT, ALT_F4 = 0x01000009, 0x08000000 | 0x01000033

XML = """
<node>
  <interface name="org.kde.KGlobalAccel">
    <method name="allMainComponents"><arg type="aas" direction="out"/></method>
    <method name="doRegister"><arg name="actionId" type="as" direction="in"/></method>
    <method name="unregister">
      <arg type="b" direction="out"/>
      <arg name="componentUnique" type="s" direction="in"/>
      <arg name="shortcutUnique" type="s" direction="in"/>
    </method>
    <method name="setForeignShortcutKeys">
      <arg name="actionId" type="as" direction="in"/>
      <arg name="keys" type="a(ai)" direction="in"/>
    </method>
    <method name="shortcutKeys">
      <arg type="a(ai)" direction="out"/>
      <arg name="actionId" type="as" direction="in"/>
    </method>
    <method name="globalShortcutsByKey">
      <arg type="a(ssssssaiai)" direction="out"/>
      <arg name="key" type="(ai)" direction="in"/>
      <arg name="matchType" type="(i)" direction="in"/>
    </method>
  </interface>
</node>
"""

# (component, action) -> [key, ...]
shortcuts = {
    ("org.kde.spectacle.desktop", "FullScreenScreenShot"): [PRINT],
    ("kwin", "Window Close"): [ALT_F4],
}
names = {
    "org.kde.spectacle.desktop": ("Spectacle", "Capture Entire Desktop"),
    "kwin": ("KWin", "Close Window"),
}


def log(method, *args):
    with open(LOG, "a") as handle:
        handle.write(json.dumps([method, *args]) + "\n")


def call(_conn, _sender, _path, _iface, method, params, invocation):
    args = params.unpack()
    log(method, *args)
    if method == "allMainComponents":
        invocation.return_value(GLib.Variant("(aas)", ([[c, names.get(c, (c, ""))[0], "", ""]
                                                         for c, _a in shortcuts],)))
    elif method == "doRegister":
        component = args[0][0]
        if component.endswith(".desktop") and not os.path.exists(os.path.join(APPLICATIONS, component)):
            invocation.return_dbus_error("org.kde.kglobalaccel.NoSuchService", f"no {component}")
            return
        invocation.return_value(None)
    elif method == "unregister":
        invocation.return_value(GLib.Variant("(b)", (True,)))
    elif method == "setForeignShortcutKeys":
        action_id, keys = args
        component, friendly, action = action_id[0], action_id[1], action_id[2]
        if keys:
            shortcuts[(component, action)] = [k[0][0] for k in keys]
            names[component] = (friendly, action_id[3])
        else:
            shortcuts.pop((component, action), None)
        invocation.return_value(None)
    elif method == "shortcutKeys":
        component, action = args[0][0], args[0][2]
        keys = shortcuts.get((component, action), [])
        invocation.return_value(GLib.Variant("(a(ai))", ([([k, 0, 0, 0],) for k in keys],)))
    elif method == "globalShortcutsByKey":
        key = args[0][0][0]
        found = []
        for (component, action), keys in shortcuts.items():
            if key in keys:
                friendly, action_name = names.get(component, (component, action))
                found.append((component, friendly, "default", "Default", action, action_name,
                              [key, 0, 0, 0], [key, 0, 0, 0]))
        invocation.return_value(GLib.Variant("(a(ssssssaiai))", (found,)))


def on_bus(conn, _name):
    node = Gio.DBusNodeInfo.new_for_xml(XML)
    conn.register_object("/kglobalaccel", node.interfaces[0], call, None, None)


def on_name(_conn, _name):
    print("ready", flush=True)


def on_lost(_conn, _name):
    print("taken", flush=True)
    loop.quit()


loop = GLib.MainLoop()
Gio.bus_own_name(Gio.BusType.SESSION, "org.kde.kglobalaccel", Gio.BusNameOwnerFlags.DO_NOT_QUEUE,
                 on_bus, on_name, on_lost)
loop.run()
