"""SQLite data store for Collector Catalog."""

import sqlite3
import json
import re
import shutil
from datetime import datetime
from pathlib import Path

DATA_DIR = Path.home() / ".collector_catalog"
DB_PATH = DATA_DIR / "catalog.db"
IMAGES_DIR = DATA_DIR / "images"
SETTINGS_PATH = DATA_DIR / "settings.json"
BACKUPS_DIR = DATA_DIR / "backups"
BACKUP_KEEP = 10  # rotated daily snapshots to retain


def _ensure_dirs():
    DATA_DIR.mkdir(exist_ok=True)
    IMAGES_DIR.mkdir(exist_ok=True)


def backup_db():
    """Snapshot the catalog to backups/catalog-YYYYMMDD.db (once per day),
    pruning to the newest BACKUP_KEEP copies.  Returns the snapshot path,
    or None when there is nothing to back up / today's snapshot exists.

    Uses SQLite's online backup API rather than a file copy so the snapshot
    is consistent even if another connection is mid-write.
    """
    if not DB_PATH.exists():
        return None
    BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
    dest = BACKUPS_DIR / f"catalog-{datetime.now():%Y%m%d}.db"
    if dest.exists():
        return None
    src = sqlite3.connect(DB_PATH)
    dst = sqlite3.connect(dest)
    try:
        with dst:
            src.backup(dst)
    finally:
        src.close()
        dst.close()
    for old in sorted(BACKUPS_DIR.glob("catalog-*.db"))[:-BACKUP_KEEP]:
        try:
            old.unlink()
        except OSError:
            pass
    return dest


# ── Lightweight key/value settings (API tokens, prefs) ────────────────────────

def get_setting(key, default=None):
    """Read a value from the JSON settings file. Returns *default* if absent."""
    try:
        with open(SETTINGS_PATH, "r", encoding="utf-8") as fh:
            return json.load(fh).get(key, default)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return default


def set_setting(key, value):
    """Persist a value to the JSON settings file (merging with existing keys)."""
    _ensure_dirs()
    data = {}
    try:
        with open(SETTINGS_PATH, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        data = {}
    data[key] = value
    with open(SETTINGS_PATH, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)


def get_section_layout(bib_key: str):
    """Return a saved section layout for *bib_key*, or None if not customised.

    A layout is a list of field-name strings and ``{"section": "Name"}`` dicts
    that describes the order and grouping of fields in the Info tab.
    """
    layouts = json.loads(get_setting("section_layouts", "{}") or "{}")
    return layouts.get(bib_key)


def set_section_layout(bib_key: str, layout: list):
    """Persist a custom section layout for *bib_key*."""
    layouts = json.loads(get_setting("section_layouts", "{}") or "{}")
    layouts[bib_key] = layout
    set_setting("section_layouts", json.dumps(layouts))


def clear_section_layout(bib_key: str):
    """Remove any custom section layout for *bib_key* (reverts to type default)."""
    layouts = json.loads(get_setting("section_layouts", "{}") or "{}")
    layouts.pop(bib_key, None)
    set_setting("section_layouts", json.dumps(layouts))


def get_connection():
    _ensure_dirs()
    # timeout: with the phone server running, the desktop app and a phone can
    # both want to write.  Wait for the other writer rather than failing.
    conn = sqlite3.connect(DB_PATH, timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 10000")
    return conn


def _enable_wal():
    """Write-ahead logging, so the desktop app and the phone server can use
    the one database at the same time without blocking each other."""
    try:
        conn = sqlite3.connect(DB_PATH, timeout=10.0)
        conn.execute("PRAGMA journal_mode = WAL")
        conn.close()
    except sqlite3.Error:
        pass            # a filesystem that can't do WAL still works, just serially


def init_db():
    _ensure_dirs()
    _enable_wal()
    try:
        backup_db()   # daily safety snapshot, taken before any migration runs
    except Exception:
        pass          # a failed backup must never block the app from opening
    conn = get_connection()
    with conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS item_types (
                id           INTEGER PRIMARY KEY,
                bib_key      TEXT UNIQUE NOT NULL,
                display_name TEXT NOT NULL,
                icon         TEXT DEFAULT '',
                fields_json  TEXT NOT NULL DEFAULT '[]',
                is_builtin   INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS collections (
                id         INTEGER PRIMARY KEY,
                name       TEXT NOT NULL,
                parent_id  INTEGER REFERENCES collections(id) ON DELETE SET NULL,
                color      TEXT DEFAULT '#4A90D9',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS items (
                id            INTEGER PRIMARY KEY,
                type_id       INTEGER NOT NULL REFERENCES item_types(id),
                cite_key      TEXT UNIQUE NOT NULL,
                title         TEXT DEFAULT '',
                creator       TEXT DEFAULT '',
                year          TEXT DEFAULT '',
                fields_json   TEXT NOT NULL DEFAULT '{}',
                images_json   TEXT NOT NULL DEFAULT '[]',
                collection_id INTEGER REFERENCES collections(id) ON DELETE SET NULL,
                notes         TEXT DEFAULT '',
                date_added    TEXT DEFAULT CURRENT_TIMESTAMP,
                date_modified TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS tags (
                id    INTEGER PRIMARY KEY,
                name  TEXT UNIQUE NOT NULL,
                color TEXT DEFAULT '#e0e0e0'
            );

            CREATE TABLE IF NOT EXISTS item_tags (
                item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
                tag_id  INTEGER NOT NULL REFERENCES tags(id)  ON DELETE CASCADE,
                PRIMARY KEY (item_id, tag_id)
            );

            CREATE INDEX IF NOT EXISTS idx_items_type       ON items(type_id);
            CREATE INDEX IF NOT EXISTS idx_items_collection ON items(collection_id);
            CREATE INDEX IF NOT EXISTS idx_items_title      ON items(title COLLATE NOCASE);
        """)
    conn.close()
    _seed_builtin_types()
    _repair_cite_keys()
    try:
        cleanup_orphan_images()   # sweep folders orphaned by older versions
    except Exception:
        pass


def _repair_cite_keys():
    """Rename cite keys containing non-printable / whitespace characters.

    An old suffix scheme could generate keys with invisible control
    characters (e.g. U+0085).  Those keys collide with their stripped
    form on save and break the UNIQUE constraint, so saving the item
    silently fails.  Rewrite them with clean unique keys.
    """
    bad = re.compile(r"[^\x21-\x7e]")          # anything outside printable ASCII
    conn = get_connection()
    try:
        rows = conn.execute("SELECT id, cite_key FROM items").fetchall()
        with conn:
            for r in rows:
                key = r["cite_key"] or ""
                if not bad.search(key):
                    continue
                base = bad.sub("", key) or "item"
                new_key, n = base, 2
                while conn.execute(
                    "SELECT id FROM items WHERE cite_key=? AND id<>?",
                    (new_key, r["id"]),
                ).fetchone():
                    new_key = f"{base}{n}"
                    n += 1
                conn.execute("UPDATE items SET cite_key=? WHERE id=?",
                             (new_key, r["id"]))
    finally:
        conn.close()


def _seed_builtin_types():
    """Insert missing built-in types and keep existing ones in sync with code.

    Built-in types are authoritative from ``type_defs.BUILTIN_TYPES`` (the UI
    forbids editing them), so on every launch we refresh their field
    definitions / icons from code.  This lets shipped updates — new fields,
    new dropdown options, the universal Era field — reach databases that were
    created by an earlier version.  User-created (custom) types are never
    touched.
    """
    from type_defs import BUILTIN_TYPES
    conn = get_connection()
    with conn:
        for t in BUILTIN_TYPES:
            fields_json = json.dumps(t["fields"])
            row = conn.execute(
                "SELECT id, fields_json, display_name, icon, is_builtin "
                "FROM item_types WHERE bib_key = ?",
                (t["bib_key"],),
            ).fetchone()
            if row is None:
                conn.execute(
                    "INSERT INTO item_types (bib_key, display_name, icon, fields_json, is_builtin) "
                    "VALUES (?,?,?,?,1)",
                    (t["bib_key"], t["display_name"], t["icon"], fields_json),
                )
            elif row["is_builtin"]:
                # Refresh definition if anything drifted from the code spec.
                if (row["fields_json"] != fields_json
                        or row["display_name"] != t["display_name"]
                        or row["icon"] != t["icon"]):
                    conn.execute(
                        "UPDATE item_types SET display_name=?, icon=?, fields_json=? "
                        "WHERE id=?",
                        (t["display_name"], t["icon"], fields_json, row["id"]),
                    )
    conn.close()


# ── Item Types ────────────────────────────────────────────────────────────────

def get_all_types():
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM item_types ORDER BY is_builtin DESC, display_name"
    ).fetchall()
    conn.close()
    result = []
    for r in rows:
        d = dict(r)
        d["fields"] = json.loads(d["fields_json"])
        result.append(d)
    return result


def get_type_by_id(type_id):
    conn = get_connection()
    r = conn.execute("SELECT * FROM item_types WHERE id=?", (type_id,)).fetchone()
    conn.close()
    if r:
        d = dict(r)
        d["fields"] = json.loads(d["fields_json"])
        return d
    return None


def get_type_by_bib_key(bib_key):
    conn = get_connection()
    r = conn.execute(
        "SELECT * FROM item_types WHERE LOWER(bib_key)=LOWER(?)", (bib_key,)
    ).fetchone()
    conn.close()
    if r:
        d = dict(r)
        d["fields"] = json.loads(d["fields_json"])
        return d
    return None


def create_type(bib_key, display_name, icon, fields):
    conn = get_connection()
    with conn:
        c = conn.execute(
            "INSERT INTO item_types (bib_key, display_name, icon, fields_json, is_builtin) "
            "VALUES (?,?,?,?,0)",
            (bib_key, display_name, icon, json.dumps(fields)),
        )
        new_id = c.lastrowid
    conn.close()
    return new_id


def update_type(type_id, display_name, icon, fields):
    conn = get_connection()
    with conn:
        conn.execute(
            "UPDATE item_types SET display_name=?, icon=?, fields_json=? WHERE id=?",
            (display_name, icon, json.dumps(fields), type_id),
        )
    conn.close()


def delete_type(type_id):
    conn = get_connection()
    with conn:
        misc = conn.execute(
            "SELECT id FROM item_types WHERE bib_key='misc'"
        ).fetchone()
        if misc:
            conn.execute(
                "UPDATE items SET type_id=? WHERE type_id=?", (misc["id"], type_id)
            )
        conn.execute(
            "DELETE FROM item_types WHERE id=? AND is_builtin=0", (type_id,)
        )
    conn.close()


# ── Collections ───────────────────────────────────────────────────────────────

def get_collections():
    conn = get_connection()
    rows = conn.execute("SELECT * FROM collections ORDER BY name").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def create_collection(name, parent_id=None, color="#4A90D9"):
    conn = get_connection()
    with conn:
        c = conn.execute(
            "INSERT INTO collections (name, parent_id, color) VALUES (?,?,?)",
            (name, parent_id, color),
        )
        new_id = c.lastrowid
    conn.close()
    return new_id


def get_collection(coll_id):
    """Return one collection row as a dict, or None."""
    if not coll_id:
        return None
    conn = get_connection()
    r = conn.execute("SELECT * FROM collections WHERE id=?", (coll_id,)).fetchone()
    conn.close()
    return dict(r) if r else None


def get_or_create_collection_path(path_parts, parent_id=None):
    """Walk/create a collection hierarchy. ``path_parts`` is a list of names
    (parent-first).  Returns the id of the deepest collection.

    Existing collections at each level (matched by name + parent) are
    reused so that re-importing a .bib doesn't duplicate folders."""
    if not path_parts:
        return parent_id
    conn = get_connection()
    cur_parent = parent_id
    try:
        for name in path_parts:
            name = name.strip()
            if not name:
                continue
            if cur_parent is None:
                row = conn.execute(
                    "SELECT id FROM collections WHERE name=? AND parent_id IS NULL",
                    (name,),
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT id FROM collections WHERE name=? AND parent_id=?",
                    (name, cur_parent),
                ).fetchone()
            if row:
                cur_parent = row["id"]
            else:
                with conn:
                    c = conn.execute(
                        "INSERT INTO collections (name, parent_id) VALUES (?,?)",
                        (name, cur_parent),
                    )
                    cur_parent = c.lastrowid
    finally:
        conn.close()
    return cur_parent


def get_collection_path(coll_id):
    """Return the ancestor chain (root-first) as a list of names."""
    if not coll_id:
        return []
    conn = get_connection()
    path = []
    try:
        cur = coll_id
        seen = set()
        while cur and cur not in seen:
            seen.add(cur)
            row = conn.execute(
                "SELECT name, parent_id FROM collections WHERE id=?", (cur,),
            ).fetchone()
            if not row:
                break
            path.append(row["name"])
            cur = row["parent_id"]
    finally:
        conn.close()
    return list(reversed(path))


def move_collection(coll_id, new_parent_id):
    """Reparent a collection. ``new_parent_id`` may be ``None`` (top-level).
    Rejects moves that would create a cycle.  Returns True on success.
    """
    if coll_id == new_parent_id:
        return False
    if new_parent_id is not None:
        # Walk up from new_parent_id; if we hit coll_id, refuse.
        conn = get_connection()
        try:
            cur = new_parent_id
            seen = set()
            while cur is not None and cur not in seen:
                if cur == coll_id:
                    conn.close()
                    return False
                seen.add(cur)
                row = conn.execute(
                    "SELECT parent_id FROM collections WHERE id=?", (cur,)
                ).fetchone()
                cur = row["parent_id"] if row else None
        finally:
            conn.close()
    conn = get_connection()
    with conn:
        conn.execute(
            "UPDATE collections SET parent_id=? WHERE id=?",
            (new_parent_id, coll_id),
        )
    conn.close()
    return True


def update_collection(coll_id, name=None, color=None):
    conn = get_connection()
    with conn:
        if name is not None:
            conn.execute("UPDATE collections SET name=? WHERE id=?", (name, coll_id))
        if color is not None:
            conn.execute("UPDATE collections SET color=? WHERE id=?", (color, coll_id))
    conn.close()


def delete_collection(coll_id):
    conn = get_connection()
    with conn:
        conn.execute(
            "UPDATE items SET collection_id=NULL WHERE collection_id=?", (coll_id,)
        )
        conn.execute(
            "UPDATE collections SET parent_id=NULL WHERE parent_id=?", (coll_id,)
        )
        conn.execute("DELETE FROM collections WHERE id=?", (coll_id,))
    conn.close()


# ── Items ─────────────────────────────────────────────────────────────────────

def _make_cite_key(title, creator, year, conn):
    creator_part = ""
    if creator:
        last = creator.split(",")[0].strip().split()[-1] if creator.strip() else ""
        creator_part = re.sub(r"[^a-zA-Z]", "", last).lower()[:12]
    title_part = ""
    if title:
        words = re.findall(r"[a-zA-Z]+", title)
        title_part = "".join(w[:4].lower() for w in words[:2])
    year_part = re.sub(r"[^0-9]", "", str(year))[:4] if year else ""
    base = (creator_part + title_part + year_part) or "item"
    key = base
    n = 1
    while conn.execute("SELECT id FROM items WHERE cite_key=?", (key,)).fetchone():
        # a..z, then numeric: base2, base3, ... (never non-printable chars)
        key = f"{base}{chr(96 + n)}" if n <= 26 else f"{base}{n - 25}"
        n += 1
    return key


def get_items(collection_id=None, query=None, type_id=None, tag_id=None):
    conn = get_connection()
    sql = """
        SELECT i.*, it.display_name AS type_name, it.icon AS type_icon, it.bib_key
        FROM items i
        JOIN item_types it ON i.type_id = it.id
        WHERE 1=1
    """
    params = []
    if collection_id is not None and collection_id != -1:
        sql += " AND i.collection_id = ?"
        params.append(collection_id)
    if type_id is not None:
        sql += " AND i.type_id = ?"
        params.append(type_id)
    if tag_id is not None:
        sql += " AND i.id IN (SELECT item_id FROM item_tags WHERE tag_id=?)"
        params.append(tag_id)
    if query:
        q = f"%{query}%"
        sql += (
            " AND (i.title LIKE ? OR i.creator LIKE ? OR i.year LIKE ?"
            " OR i.cite_key LIKE ? OR i.fields_json LIKE ?)"
        )
        params.extend([q, q, q, q, q])
    sql += " ORDER BY i.title COLLATE NOCASE"
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    result = []
    for r in rows:
        d = dict(r)
        d["fields"] = json.loads(d["fields_json"])
        d["images"] = json.loads(d["images_json"])
        result.append(d)
    return result


def get_item(item_id):
    conn = get_connection()
    r = conn.execute(
        """SELECT i.*, it.display_name AS type_name, it.icon AS type_icon,
                  it.bib_key, it.fields_json AS type_fields_json
           FROM items i JOIN item_types it ON i.type_id = it.id
           WHERE i.id = ?""",
        (item_id,),
    ).fetchone()
    conn.close()
    if r:
        d = dict(r)
        d["fields"] = json.loads(d["fields_json"])
        d["images"] = json.loads(d["images_json"])
        d["type_fields"] = json.loads(d["type_fields_json"])
        return d
    return None


def create_item(type_id, fields_dict, collection_id=None, notes="", images=None):
    from type_defs import get_field_attr
    t = get_type_by_id(type_id)
    if not t:
        return None
    tf = t["fields"]
    title = fields_dict.get(get_field_attr(tf, "is_title", "title"), "")
    creator = fields_dict.get(get_field_attr(tf, "is_creator", "creator"), "")
    year = fields_dict.get(get_field_attr(tf, "is_year", "year"), "")
    conn = get_connection()
    cite_key = _make_cite_key(title, creator, year, conn)
    with conn:
        c = conn.execute(
            "INSERT INTO items "
            "(type_id, cite_key, title, creator, year, fields_json, images_json, collection_id, notes) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (
                type_id, cite_key, title, creator, year,
                json.dumps(fields_dict),
                json.dumps(images or []),
                collection_id, notes,
            ),
        )
        new_id = c.lastrowid
    conn.close()
    return new_id


def update_item(item_id, fields_dict=None, collection_id=-2, notes=None,
                images=None, cite_key=None):
    from type_defs import get_field_attr
    item = get_item(item_id)
    if not item:
        return
    sets, vals = [], []
    if fields_dict is not None:
        tf = item["type_fields"]
        sets += ["title=?", "creator=?", "year=?", "fields_json=?"]
        vals += [
            fields_dict.get(get_field_attr(tf, "is_title", "title"), ""),
            fields_dict.get(get_field_attr(tf, "is_creator", "creator"), ""),
            fields_dict.get(get_field_attr(tf, "is_year", "year"), ""),
            json.dumps(fields_dict),
        ]
    if collection_id != -2:
        sets.append("collection_id=?")
        vals.append(None if collection_id == -1 else collection_id)
    if notes is not None:
        sets.append("notes=?")
        vals.append(notes)
    if images is not None:
        sets.append("images_json=?")
        vals.append(json.dumps(images))
    if cite_key is not None:
        sets.append("cite_key=?")
        vals.append(cite_key)
    if not sets:
        return
    sets.append("date_modified=?")
    vals.append(datetime.now().isoformat())
    vals.append(item_id)
    conn = get_connection()
    with conn:
        conn.execute(
            f"UPDATE items SET {', '.join(sets)} WHERE id=?", vals
        )
    conn.close()


def delete_items(item_ids):
    if not item_ids:
        return
    conn = get_connection()
    with conn:
        placeholders = ",".join("?" * len(item_ids))
        conn.execute(f"DELETE FROM items WHERE id IN ({placeholders})", item_ids)
    conn.close()
    try:
        cleanup_orphan_images()
    except Exception:
        pass  # cleanup is best-effort; never fail a delete over it


def cleanup_orphan_images():
    """Delete images/<id>/ folders that no surviving item references.

    Reference-aware rather than id-based: items copied before image files
    were physically duplicated may still point into another item's folder,
    and those folders must survive until the last referrer is gone.
    Returns the number of folders removed.
    """
    if not IMAGES_DIR.exists():
        return 0
    conn = get_connection()
    rows = conn.execute("SELECT images_json FROM items").fetchall()
    conn.close()
    referenced = set()
    for r in rows:
        try:
            paths = json.loads(r["images_json"])
        except Exception:
            continue
        for p in paths:
            p = Path(p)
            if p.is_absolute():
                try:                       # legacy absolute path inside images/
                    referenced.add(p.relative_to(IMAGES_DIR).parts[0])
                except (ValueError, IndexError):
                    pass
            elif len(p.parts) >= 2 and p.parts[0] == "images":
                referenced.add(p.parts[1])
    removed = 0
    for d in IMAGES_DIR.iterdir():
        # Only touch the app's own numeric per-item folders, never anything else.
        if d.is_dir() and d.name.isdigit() and d.name not in referenced:
            shutil.rmtree(d, ignore_errors=True)
            removed += 1
    return removed


def _copy_item_images(images, new_id):
    """Copy an item's image files into images/<new_id>/ and return the
    rewritten path list.  A file that can't be found or copied keeps its
    original path, so the copy still displays whatever the original did."""
    new_list = []
    dest_dir = IMAGES_DIR / str(new_id)
    for rel in images:
        src = Path(rel)
        if not src.is_absolute():
            src = DATA_DIR / rel
        try:
            if src.exists():
                dest_dir.mkdir(parents=True, exist_ok=True)
                dest = dest_dir / src.name
                stem, suffix, n = src.stem, src.suffix, 1
                while dest.exists():   # two sources sharing a filename
                    dest = dest_dir / f"{stem}_{n}{suffix}"
                    n += 1
                shutil.copy2(src, dest)
                new_list.append(f"images/{new_id}/{dest.name}")
                continue
        except OSError:
            pass
        new_list.append(rel)
    return new_list


def duplicate_item(item_id, collection_id=-2):
    """Create a full copy of an item (fields, notes, images, tags).

    Image files are physically copied into the new item's folder so the
    copy owns its images — deleting the original can't orphan it.

    *collection_id* follows the update_item convention: -2 (default) keeps
    the original's collection, -1/None files the copy under no collection,
    any other value places the copy in that collection.
    """
    item = get_item(item_id)
    if not item:
        return None
    if collection_id == -2:
        target = item["collection_id"]
    elif collection_id == -1 or collection_id is None:
        target = None
    else:
        target = collection_id
    new_id = create_item(
        item["type_id"],
        dict(item["fields"]),
        target,
        item["notes"],
        [],
    )
    if new_id:
        if item["images"]:
            update_item(new_id, images=_copy_item_images(item["images"], new_id))
        tags = [t["name"] for t in get_item_tags(item_id)]
        if tags:
            set_item_tags(new_id, tags)
    return new_id


def get_field_values(type_id, field_name, limit=100):
    """Return sorted unique non-empty values already recorded for *field_name*
    across all items of *type_id*.  Used to populate autocomplete suggestions."""
    conn = get_connection()
    rows = conn.execute(
        "SELECT fields_json FROM items WHERE type_id=?", (type_id,)
    ).fetchall()
    conn.close()
    seen = set()
    values = []
    for r in rows:
        try:
            v = json.loads(r["fields_json"]).get(field_name, "")
        except Exception:
            continue
        if v and isinstance(v, str):
            stripped = v.strip()
            if stripped and stripped not in seen:
                seen.add(stripped)
                values.append(stripped)
    return sorted(values, key=str.casefold)[:limit]


def get_item_count(collection_id=None, tag_id=None):
    conn = get_connection()
    sql = "SELECT COUNT(*) FROM items WHERE 1=1"
    params = []
    if collection_id is not None and collection_id != -1:
        sql += " AND collection_id=?"
        params.append(collection_id)
    if tag_id is not None:
        sql += " AND id IN (SELECT item_id FROM item_tags WHERE tag_id=?)"
        params.append(tag_id)
    r = conn.execute(sql, params).fetchone()
    conn.close()
    return r[0] if r else 0


# ── Tags ──────────────────────────────────────────────────────────────────────

def get_all_tags():
    conn = get_connection()
    rows = conn.execute("SELECT * FROM tags ORDER BY name").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_or_create_tag(name):
    name = name.strip()
    conn = get_connection()
    r = conn.execute(
        "SELECT * FROM tags WHERE LOWER(name)=LOWER(?)", (name,)
    ).fetchone()
    if r:
        conn.close()
        return dict(r)
    with conn:
        c = conn.execute("INSERT INTO tags (name) VALUES (?)", (name,))
        tag_id = c.lastrowid
    r = conn.execute("SELECT * FROM tags WHERE id=?", (tag_id,)).fetchone()
    conn.close()
    return dict(r)


def delete_tag(tag_id):
    conn = get_connection()
    with conn:
        conn.execute("DELETE FROM tags WHERE id=?", (tag_id,))
    conn.close()


def get_item_tags(item_id):
    conn = get_connection()
    rows = conn.execute(
        """SELECT t.* FROM tags t
           JOIN item_tags it ON t.id = it.tag_id
           WHERE it.item_id=? ORDER BY t.name""",
        (item_id,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def set_item_tags(item_id, tag_names):
    conn = get_connection()
    with conn:
        conn.execute("DELETE FROM item_tags WHERE item_id=?", (item_id,))
    conn.close()
    for name in tag_names:
        if name.strip():
            add_item_tag(item_id, name.strip())


def add_item_tag(item_id, tag_name):
    tag = get_or_create_tag(tag_name)
    conn = get_connection()
    with conn:
        conn.execute(
            "INSERT OR IGNORE INTO item_tags (item_id, tag_id) VALUES (?,?)",
            (item_id, tag["id"]),
        )
    conn.close()


def remove_item_tag(item_id, tag_id):
    conn = get_connection()
    with conn:
        conn.execute(
            "DELETE FROM item_tags WHERE item_id=? AND tag_id=?", (item_id, tag_id)
        )
    conn.close()
