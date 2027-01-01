"""Check a finished build from the inside: ``CollectorCatalog --self-test FILE``.

Run by the release workflow on the installed app, on each system it ships
for.  It covers what only goes wrong once packaged or on another platform —
modules the packager missed, certificates, window and keyboard behaviour.
Uses a temporary catalog, never the real one.  Results go to FILE because a
windowed app has no console.
"""

import ssl
import sys
import tempfile
import time
import traceback
import urllib.request
from pathlib import Path


def run(result_path):
    lines, failed = [], []

    def check(label, ok, detail=""):
        lines.append(f"{'PASS' if ok else 'FAIL'}  {label}"
                     + (f"  [{detail}]" if detail else ""))
        if not ok:
            failed.append(label)

    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            _checks(Path(tmp), check)
    except BaseException:                                # noqa: BLE001
        check("ran to the end", False, traceback.format_exc())
    Path(result_path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 1 if failed else 0


def _checks(tmp, check):
    import database as db
    db.DATA_DIR = tmp
    db.DB_PATH = tmp / "catalog.db"
    db.IMAGES_DIR = tmp / "images"
    db.SETTINGS_PATH = tmp / "settings.json"

    import tkinter as tk
    import app as A
    import catalogs
    import lookups

    missing = [k for k in catalogs.REGISTRY if catalogs.get_module(k) is None]
    check("every reference catalog is included", not missing, ", ".join(missing))
    check("image support is included", A.PIL_AVAILABLE)

    # ── Online lookups ───────────────────────────────────────────────────────
    cas = ssl.create_default_context().cert_store_stats()["x509_ca"]
    check("certificates are found", cas > 0,
          f"{cas}, {ssl.get_default_verify_paths().cafile}")
    try:
        title = lookups.lookup_doi("10.1017/CBO9780511804649")["title"]
        check("an online lookup works", "Pure Reason" in title, title)
    except lookups.LookupError as e:
        # The service being busy or down says nothing about this build.
        check("an online lookup works", "CERT" not in str(e).upper(), str(e))

    # ── Window ───────────────────────────────────────────────────────────────
    root = tk.Tk()
    app = A.CollectorCatalogApp(root)
    errors = []
    root.report_callback_exception = lambda *a: errors.append(
        "".join(traceback.format_exception(*a)))

    def settle(seconds):
        end = time.time() + seconds
        while time.time() < end:
            root.update()
            time.sleep(0.01)

    settle(2)
    check("the window opens", root.winfo_width() > 800,
          f"{root.winfo_width()}x{root.winfo_height()}, "
          f"screen {root.winfo_screenwidth()}x{root.winfo_screenheight()}, "
          f"Tk {root.tk.call('info', 'patchlevel')}")
    check("it can be resized", all(root.resizable()))

    menubar = root.nametowidget(root.cget("menu"))
    view = next(root.nametowidget(menubar.entrycget(i, "menu"))
                for i in range(menubar.index("end") + 1)
                if menubar.type(i) == "cascade"
                and menubar.entrycget(i, "label") == "View")
    before = (root.winfo_width(), root.winfo_height())
    view.invoke(0)
    settle(4)
    full = (root.winfo_width(), root.winfo_height())
    check("View > Full Screen fills the screen",
          full[0] >= root.winfo_screenwidth() * 0.98
          and full[1] >= root.winfo_screenheight() * 0.85,
          f"{before} -> {full}, by hand: {app._fs_by_hand}")
    view.invoke(0)
    settle(4)
    after = (root.winfo_width(), root.winfo_height())
    check("and comes back", after == before, str(after))

    # ── Keyboard ─────────────────────────────────────────────────────────────
    book = db.get_type_by_bib_key("book")
    item = db.create_item(book["id"], {"title": "Test"})
    app._refresh()
    app.item_list.select_item(item)
    settle(1)
    count = lambda: len(db.get_items(type_id=book["id"]))
    root.focus_force()
    settle(0.3)
    if sys.platform != "darwin":
        root.event_generate("<Mod1-n>")      # Num Lock + N, on Windows
        settle(0.3)
        check("typing N with Num Lock on is just typing", count() == 1)
    mac = sys.platform == "darwin"
    root.event_generate("<Command-n>" if mac else "<Control-n>")
    settle(0.5)
    check("the New Item shortcut works", count() == 2)

    # ── Phone page ───────────────────────────────────────────────────────────
    try:
        app.phone.start()
        for path, want in (("/", b"Collector Catalog"),
                           ("/scanner.js", b"ISBNScanner")):
            url = f"http://127.0.0.1:{app.phone.port}{path}"
            opener = urllib.request.build_opener(
                urllib.request.ProxyHandler({}))
            with opener.open(url, timeout=10) as r:
                check(f"the phone server answers {path}", want in r.read())
    finally:
        app.phone.stop()

    check("no errors along the way", not errors, "\n".join(errors[:2]))
    app.on_quit()
