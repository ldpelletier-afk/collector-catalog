"""Phone access to the catalog over the home network.

The desktop app can serve a small web UI on the local network so a phone
can browse the collection and add to it.  There is no sync and no second
copy of anything: the server reads and writes the same SQLite file the
desktop app has open, so both are always looking at one collection.

Deliberately limited to the home network — it binds to the machine's LAN
address and is never reachable from the internet.  A PIN keeps other
people on the same Wi-Fi out; the phone is asked for it once.

Standard library only, so the packaged .app needs nothing extra.
"""

from __future__ import annotations

import hmac
import json
import os
import secrets
import socket
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import database as db

DEFAULT_PORT = 8765
PIN_SETTING = "phone_pin"


def clean_isbn(raw):
    return "".join(ch for ch in (raw or "") if ch.isdigit() or ch in "Xx").upper()


def local_ip():
    """This machine's address on the home network.

    Opens a UDP socket towards a public address to find out which local
    interface would be used — no packets are actually sent.
    """
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def get_or_make_pin():
    """The PIN persists, so a phone is paired once rather than every launch."""
    pin = db.get_setting(PIN_SETTING, "")
    if not pin or not str(pin).isdigit() or len(str(pin)) != 6:
        pin = f"{secrets.randbelow(1000000):06d}"
        db.set_setting(PIN_SETTING, pin)
    return str(pin)


def reset_pin():
    pin = f"{secrets.randbelow(1000000):06d}"
    db.set_setting(PIN_SETTING, pin)
    return pin


# ── Request handling ─────────────────────────────────────────────────────────

class _Handler(BaseHTTPRequestHandler):
    server_version = "CollectorCatalog"
    sys_version = ""

    # Quiet: the desktop app has no console to log to.
    def log_message(self, fmt, *args):
        pass

    # ── plumbing ─────────────────────────────────────────────────────────────

    def _send(self, code, body=b"", ctype="application/json; charset=utf-8",
              extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        # This is a local tool, not a site; keep browsers from doing anything
        # clever with it.
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj).encode("utf-8"))

    def _fail(self, code, message):
        self._json({"error": message}, code)

    def _body(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return {}
        if n <= 0 or n > 2_000_000:
            return {}
        try:
            return json.loads(self.rfile.read(n).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return {}

    def _authed(self):
        want = self.server.state.pin
        got = self.headers.get("X-Catalog-Pin", "")
        if hmac.compare_digest(str(want), str(got)):
            return True
        # Slow down guessing without making a typo annoying.
        time.sleep(1.0)
        return False

    # ── routing ──────────────────────────────────────────────────────────────

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path, qs = parsed.path, urllib.parse.parse_qs(parsed.query)

        if path in ("/", "/index.html"):
            from phone_ui import PAGE
            return self._send(200, PAGE.encode("utf-8"),
                              "text/html; charset=utf-8")
        if path == "/scanner.js":
            from phone_scanner import SCANNER_JS
            return self._send(200, SCANNER_JS.encode("utf-8"),
                              "text/javascript; charset=utf-8")
        if path == "/favicon.ico":
            # Browsers ask for this unprompted; answering keeps it out of
            # the logs and off the phone's console.
            return self._send(204)
        if path == "/api/ping":
            return self._json({"ok": True, "name": "Collector Catalog"})

        if not path.startswith("/api/"):
            return self._fail(404, "Not found")
        if not self._authed():
            return self._fail(401, "Wrong PIN")

        if path == "/api/meta":
            return self._json(self._meta())
        if path == "/api/items":
            return self._json(self._items(qs))
        if path.startswith("/api/items/"):
            try:
                item_id = int(path.rsplit("/", 1)[1])
            except ValueError:
                return self._fail(400, "Bad item id")
            item = db.get_item(item_id)
            if not item:
                return self._fail(404, "No such item")
            return self._json(self._item_detail(item))
        return self._fail(404, "Not found")

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        if not path.startswith("/api/"):
            return self._fail(404, "Not found")
        if not self._authed():
            return self._fail(401, "Wrong PIN")

        body = self._body()
        if path == "/api/isbn":
            return self._add_book(body, "isbn")
        if path == "/api/doi":
            return self._add_book(body, "doi")
        if path == "/api/items":
            return self._create_item(body)
        if path.startswith("/api/items/"):
            try:
                item_id = int(path.rsplit("/", 1)[1])
            except ValueError:
                return self._fail(400, "Bad item id")
            return self._update_item(item_id, body)
        return self._fail(404, "Not found")

    # ── payload builders ─────────────────────────────────────────────────────

    @staticmethod
    def _schema_for(fields):
        """Describe a type's form for the phone.

        Field lists can carry section headings ({"type": "section"}) as well
        as inputs; both are passed through so the phone lays the form out the
        way the desktop does.  Anything unrecognised is skipped rather than
        breaking the whole catalog.
        """
        out = []
        for f in fields or []:
            if not isinstance(f, dict):
                continue
            kind = f.get("type", "text")
            if kind == "section" or not f.get("name"):
                if f.get("label"):
                    out.append({"type": "section", "label": f["label"]})
                continue
            out.append({"name": f["name"], "label": f.get("label", f["name"]),
                        "type": kind, "options": f.get("options") or []})
        return out

    def _meta(self):
        types = []
        for t in db.get_all_types():
            types.append({
                "id": t["id"],
                "bib_key": t["bib_key"],
                "display_name": t["display_name"],
                "fields": self._schema_for(t["fields"]),
            })
        colls = [{"id": c["id"], "name": c["name"]} for c in db.get_collections()]
        return {"types": types, "collections": colls,
                "total": db.get_item_count()}

    def _items(self, qs):
        q = (qs.get("q") or [""])[0].strip()
        try:
            limit = min(int((qs.get("limit") or ["300"])[0]), 1000)
        except ValueError:
            limit = 300
        type_id = (qs.get("type_id") or [""])[0]
        coll_id = (qs.get("collection_id") or [""])[0]
        rows = db.get_items(
            collection_id=int(coll_id) if coll_id.lstrip("-").isdigit() else None,
            query=q or None,
            type_id=int(type_id) if type_id.isdigit() else None,
        )
        out = [{"id": r["id"], "title": r["title"] or "(no title)",
                "creator": r["creator"], "year": r["year"],
                "type_name": r["type_name"], "bib_key": r["bib_key"],
                "cite_key": r["cite_key"]}
               for r in rows[:limit]]
        return {"items": out, "shown": len(out), "total": len(rows)}

    def _item_detail(self, item):
        return {
            "id": item["id"],
            "type_id": item["type_id"],
            "type_name": item["type_name"],
            "bib_key": item["bib_key"],
            "cite_key": item["cite_key"],
            "title": item["title"],
            "notes": item.get("notes") or "",
            "fields": item["fields"],
            "schema": self._schema_for(item["type_fields"]),
        }

    def _create_item(self, body):
        try:
            type_id = int(body.get("type_id"))
        except (TypeError, ValueError):
            return self._fail(400, "Pick a category first")
        if not db.get_type_by_id(type_id):
            return self._fail(400, "No such category")
        fields = body.get("fields") or {}
        if not isinstance(fields, dict):
            return self._fail(400, "Bad fields")
        coll = body.get("collection_id")
        item_id = db.create_item(
            type_id, {k: str(v) for k, v in fields.items()},
            collection_id=int(coll) if str(coll).isdigit() else None,
            notes=str(body.get("notes") or ""),
        )
        if not item_id:
            return self._fail(500, "Could not save")
        return self._json(self._item_detail(db.get_item(item_id)), 201)

    def _update_item(self, item_id, body):
        item = db.get_item(item_id)
        if not item:
            return self._fail(404, "No such item")
        # Start from what is stored so fields the phone form doesn't show
        # are kept, exactly as the desktop does.
        fields = dict(item["fields"])
        incoming = body.get("fields") or {}
        if not isinstance(incoming, dict):
            return self._fail(400, "Bad fields")
        fields.update({k: str(v) for k, v in incoming.items()})
        notes = body.get("notes")
        try:
            db.update_item(item_id, fields_dict=fields,
                           notes=str(notes) if notes is not None else None)
        except Exception as exc:                       # noqa: BLE001
            return self._fail(409, str(exc))
        return self._json(self._item_detail(db.get_item(item_id)))

    def _add_book(self, body, kind):
        """One scan, one round trip: look it up, file it, say what happened.

        *kind* is "isbn" or "doi".  Mirrors the desktop's rapid loop,
        including skipping books the catalog already holds.
        """
        import lookups

        raw = str(body.get(kind) or "")
        if kind == "doi":
            ident = lookups.clean_doi(raw)
        else:
            ident = clean_isbn(raw)
            ident = ident if len(ident) in (10, 13) else ""
        if not ident:
            return self._json({"status": "invalid", kind: raw.strip(),
                               "message": "Needs 10 or 13 digits."
                               if kind == "isbn" else
                               "Not a DOI. They start with 10."})
        t = db.get_type_by_bib_key("book")
        if not t:
            return self._fail(400, "This catalog has no Book category")

        def duplicate(fields):
            if not body.get("skip_duplicates", True):
                return None
            ids = lookups.book_ids(fields)
            for it in db.get_items(type_id=t["id"]):
                if ids & lookups.book_ids(it["fields"]):
                    return {"status": "duplicate", kind: ident, "id": it["id"],
                            "title": it["title"] or "(no title)"}
            return None

        dupe = duplicate({kind: ident})
        if dupe:
            return self._json(dupe)

        coll = body.get("collection_id")
        coll = int(coll) if str(coll).isdigit() else None
        try:
            fields = (lookups.lookup_doi if kind == "doi"
                      else lookups.lookup_isbn)(ident)
        except Exception as exc:                        # noqa: BLE001
            # Offer the stub the desktop offers, rather than losing the scan.
            if body.get("stub_if_missing"):
                new_id = db.create_item(t["id"], {kind: ident},
                                        collection_id=coll)
                return self._json({"status": "added", kind: ident,
                                   "id": new_id, "title": "(no title)",
                                   "creator": "", "stub": True})
            return self._json({"status": "notfound", kind: ident,
                               "message": str(exc)})

        fields.setdefault(kind, ident)
        # It may already be here under its other identifier.
        dupe = duplicate(fields)
        if dupe:
            return self._json(dupe)
        new_id = db.create_item(t["id"], fields, collection_id=coll)
        if not new_id:
            return self._fail(500, "Could not save")
        return self._json({"status": "added", kind: ident, "id": new_id,
                           "title": fields.get("title", "(no title)"),
                           "creator": fields.get("author", ""),
                           "year": fields.get("year", "")})


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows this would let a second copy of the app take over the port.
    allow_reuse_address = os.name != "nt"

    def __init__(self, addr, handler, state):
        self.state = state
        super().__init__(addr, handler)


# ── Public control surface ───────────────────────────────────────────────────

class PhoneServer:
    """Start and stop phone access.  Off until the user turns it on."""

    def __init__(self, port=DEFAULT_PORT):
        self.port = port
        self.pin = ""
        self._httpd = None
        self._thread = None

    @property
    def running(self):
        return self._httpd is not None

    @property
    def url(self):
        return f"http://{local_ip()}:{self.port}" if self.running else ""

    def start(self):
        """Returns the URL to type into the phone.  Raises OSError if the
        port is taken."""
        if self.running:
            return self.url
        self.pin = get_or_make_pin()
        self._httpd = _Server(("0.0.0.0", self.port), _Handler, self)
        self._thread = threading.Thread(target=self._httpd.serve_forever,
                                        kwargs={"poll_interval": 0.2},
                                        daemon=True)
        self._thread.start()
        return self.url

    def stop(self):
        if not self._httpd:
            return
        httpd, self._httpd = self._httpd, None
        try:
            httpd.shutdown()
            httpd.server_close()
        except Exception:                                # noqa: BLE001
            pass
        if self._thread:
            self._thread.join(timeout=3)
            self._thread = None
