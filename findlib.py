"""A library of findings to reuse (0.43.0).

"SMB signing not required", "Default credentials", "Outdated TLS": the same
findings come up on test after test, and writing their description, impact
and remediation again each time is where report hours go. The library keeps
them once, outside any lab, and fills a new finding from one in a click:

- **Save to library** in the Finding window keeps the finding as written:
  a title (the section's last part, which you can change), the severity or
  CVSS vector, and the three texts. Not the affected host, which belongs to
  one test.
- **From library...** in the same window fills it from a saved one, and the
  host, which belongs to this test, is left as it is.
- **Manage findings library...** (in the same window's library menu) lists
  them, to rename, delete, export or import.

It lives in `findings_library.json` in ShadowSnip's settings folder, as
plain JSON, so it can be kept in git, shared with a team (Export and Import
merge by title) or edited by hand. It never holds anything from a lab but
the texts you choose to save, so it is not encrypted; keep client names out
of the texts you save.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

NAME = "findings_library.json"
MAX_ITEMS = 2000
TITLE_LIMIT = 200


class LibraryError(RuntimeError):
    pass


def path() -> Path:
    import config

    return Path(config.CONFIG_PATH).parent / NAME


def _clean(item) -> dict | None:
    import lab

    if not isinstance(item, dict):
        return None
    title = " ".join(str(item.get("title", "") or "").split())[:TITLE_LIMIT]
    finding = lab.normalise_finding({**item, "host": ""})
    if not title or finding is None:
        return None
    finding.pop("host", None)
    out = {"title": title, **finding}
    out["saved"] = str(item.get("saved", "") or datetime.now().strftime("%Y-%m-%d"))[:10]
    return out


def load(where: Path | None = None) -> list[dict]:
    """The library's findings, sorted by title ([] when there is none yet)."""
    where = Path(where) if where else path()
    try:
        raw = json.loads(where.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as exc:
        raise LibraryError(f"The findings library could not be read ({exc}).") from exc
    items = raw.get("findings", raw) if isinstance(raw, dict) else raw
    out = [clean for clean in (_clean(item) for item in (items or [])) if clean]
    return sorted(out, key=lambda item: item["title"].lower())


def save_all(items: list[dict], where: Path | None = None) -> None:
    import storage

    where = Path(where) if where else path()
    where.parent.mkdir(parents=True, exist_ok=True)
    clean = [c for c in (_clean(i) for i in items) if c][:MAX_ITEMS]
    body = json.dumps({"version": 1, "findings": clean}, indent=2, ensure_ascii=False)
    try:
        storage.write_atomic(where, body.encode("utf-8"), plain=True)
    except OSError as exc:
        raise LibraryError(f"The findings library could not be written ({exc}).") from exc


def keep(title: str, finding: dict, where: Path | None = None) -> str:
    """Add or replace (same title, any case) a finding. Returns "added" or "replaced"."""
    item = _clean({**finding, "title": title, "saved": ""})
    if item is None:
        raise LibraryError("A library finding needs a title and a severity.")
    items = load(where)
    kept = [i for i in items if i["title"].lower() != item["title"].lower()]
    outcome = "replaced" if len(kept) != len(items) else "added"
    save_all(kept + [item], where)
    return outcome


def remove(title: str, where: Path | None = None) -> bool:
    items = load(where)
    kept = [i for i in items if i["title"].lower() != str(title).lower()]
    if len(kept) == len(items):
        return False
    save_all(kept, where)
    return True


def rename(old: str, new: str, where: Path | None = None) -> bool:
    new = " ".join(str(new or "").split())[:TITLE_LIMIT]
    if not new:
        return False
    items = load(where)
    if any(i["title"].lower() == new.lower() for i in items if i["title"].lower() != old.lower()):
        raise LibraryError(f"There is a finding called '{new}' already.")
    changed = False
    for item in items:
        if item["title"].lower() == old.lower():
            item["title"] = new
            changed = True
    if changed:
        save_all(items, where)
    return changed


def merge(other: Path, where: Path | None = None) -> tuple[int, int]:
    """Import another library file: new titles added, same titles replaced. Returns (added, replaced)."""
    incoming = load(Path(other))
    items = {i["title"].lower(): i for i in load(where)}
    added = replaced = 0
    for item in incoming:
        key = item["title"].lower()
        if key in items:
            replaced += 1
        else:
            added += 1
        items[key] = item
    save_all(list(items.values()), where)
    return added, replaced


def title_for(section_path: str) -> str:
    """A library title from a finding's section: its last part."""
    import lab

    return str(section_path or "").split(lab.SECTION_SEPARATOR)[-1].strip()


# -- the windows -----------------------------------------------------------------------------------
def pick(parent=None) -> dict | None:
    """A searchable list of the library; the finding chosen, or None."""
    from PySide6.QtWidgets import (
        QDialog,
        QDialogButtonBox,
        QLabel,
        QLineEdit,
        QListWidget,
        QListWidgetItem,
        QVBoxLayout,
    )

    try:
        items = load()
    except LibraryError as exc:
        from PySide6.QtWidgets import QMessageBox

        QMessageBox.warning(parent, "ShadowSnip", str(exc))
        return None
    dialog = QDialog(parent)
    dialog.setWindowTitle("Findings library")
    dialog.resize(560, 440)
    layout = QVBoxLayout(dialog)
    search = QLineEdit()
    search.setPlaceholderText("Search titles and texts")
    listing = QListWidget()
    detail = QLabel("")
    detail.setWordWrap(True)

    def fill() -> None:
        listing.clear()
        words = search.text().lower().split()
        for item in items:
            haystack = " ".join(str(item.get(k, "")) for k in ("title", "description", "remediation")).lower()
            if all(w in haystack for w in words):
                row = QListWidgetItem(f"{item['title']}   [{item['severity']}]")
                row.setData(256, item)
                listing.addItem(row)
        if listing.count():
            listing.setCurrentRow(0)

    def show(row) -> None:
        item = row.data(256) if row is not None else None
        detail.setText((item.get("description", "")[:300] + ("..." if len(item.get("description", "")) > 300 else ""))
                       if item else ("The library is empty. Write a finding, then Save to library." if not items else ""))

    search.textChanged.connect(fill)
    listing.currentItemChanged.connect(lambda now, _before: show(now))
    listing.itemDoubleClicked.connect(lambda _row: dialog.accept())
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    for widget in (search, listing, detail, buttons):
        layout.addWidget(widget)
    fill()
    show(listing.currentItem())
    dialog.search, dialog.listing = search, listing
    if dialog.exec() != QDialog.DialogCode.Accepted or listing.currentItem() is None:
        return None
    return listing.currentItem().data(256)


def manage(parent=None) -> None:
    """Rename, delete, export or import library findings."""
    from PySide6.QtWidgets import (
        QDialog,
        QFileDialog,
        QHBoxLayout,
        QInputDialog,
        QListWidget,
        QMessageBox,
        QPushButton,
        QVBoxLayout,
    )

    dialog = QDialog(parent)
    dialog.setWindowTitle("Manage the findings library")
    dialog.resize(520, 420)
    layout = QVBoxLayout(dialog)
    listing = QListWidget()
    layout.addWidget(listing)

    def refill() -> None:
        listing.clear()
        try:
            for item in load():
                listing.addItem(item["title"])
        except LibraryError as exc:
            QMessageBox.warning(dialog, "ShadowSnip", str(exc))

    def chosen() -> str:
        row = listing.currentItem()
        return row.text() if row is not None else ""

    def do_rename() -> None:
        old = chosen()
        if not old:
            return
        new, ok = QInputDialog.getText(dialog, "Rename", "Title", text=old)
        if ok:
            try:
                rename(old, new)
            except LibraryError as exc:
                QMessageBox.warning(dialog, "ShadowSnip", str(exc))
            refill()

    def do_delete() -> None:
        title = chosen()
        if title and QMessageBox.question(dialog, "ShadowSnip", f"Delete '{title}' from the library?") \
                == QMessageBox.StandardButton.Yes:
            remove(title)
            refill()

    def do_export() -> None:
        target, _ = QFileDialog.getSaveFileName(dialog, "Export the library", str(Path.home() / NAME), "JSON (*.json)")
        if target:
            try:
                save_all(load(), Path(target))
            except LibraryError as exc:
                QMessageBox.warning(dialog, "ShadowSnip", str(exc))

    def do_import() -> None:
        source, _ = QFileDialog.getOpenFileName(dialog, "Import findings", str(Path.home()), "JSON (*.json)")
        if source:
            try:
                added, replaced = merge(Path(source))
            except LibraryError as exc:
                QMessageBox.warning(dialog, "ShadowSnip", str(exc))
                return
            QMessageBox.information(dialog, "ShadowSnip", f"{added} added, {replaced} replaced.")
            refill()

    row = QHBoxLayout()
    for label, action in (("Rename...", do_rename), ("Delete", do_delete), ("Export...", do_export),
                          ("Import...", do_import), ("Close", dialog.close)):
        button = QPushButton(label)
        button.clicked.connect(action)
        row.addWidget(button)
    layout.addLayout(row)
    refill()
    dialog.exec()
