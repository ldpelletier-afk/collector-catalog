"""Online identifier lookups — "ISBN function" and friends.

Each lookup takes an identifier (or a free-text query) and returns a dict
keyed by the *field names* used in the matching item type in
``type_defs.py``, ready to drop straight into an item.  Only fields the
service actually returns are included, so callers can choose to fill blanks
only and never clobber data the user already typed.

Services used (all reachable without a paid plan unless noted):

    • Books   — Open Library  (https://openlibrary.org)   free, no key
    •         — doi.org        (https://www.doi.org)        free, no key
    •         — Penguin API   (https://www.penguinrandomhouse.biz/webservices/rest/)  fallback
    • Vinyl   — MusicBrainz    (https://musicbrainz.org)   free, no key
    • Games   — PriceCharting  (https://www.pricecharting.com) needs API token

Everything here uses only the Python standard library so the app keeps its
single external dependency (Pillow).
"""

from __future__ import annotations

import html
import json
import re
import time
import urllib.request
import urllib.parse
import urllib.error
from typing import Dict, Any, List, Optional

USER_AGENT = "CollectorCatalog/1.0 (collector catalog desktop app)"


class LookupError(Exception):
    """Raised when a lookup fails or returns nothing usable."""

    status: Optional[int] = None      # the HTTP status, when there was one


def _get_json(url: str, timeout: int = 20, extra_headers: Optional[Dict[str, str]] = None) -> Any:
    hdrs = {"User-Agent": USER_AGENT}
    if extra_headers:
        hdrs.update(extra_headers)
    req = urllib.request.Request(url, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        err = LookupError(f"HTTP {e.code}: {e.reason}")
        err.status = e.code
        raise err from e
    except urllib.error.URLError as e:
        raise LookupError(f"Network error: {e.reason}") from e
    except Exception as e:  # noqa: BLE001 - surface anything as a LookupError
        raise LookupError(str(e)) from e
    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        raise LookupError(f"Bad JSON from server: {e}") from e


# ── Books: ISBN → fields via Open Library ─────────────────────────────────────

def _clean_isbn(isbn: str) -> str:
    return re.sub(r"[^0-9Xx]", "", isbn or "").upper()


def lookup_isbn(isbn: str, try_penguin: bool = True) -> Dict[str, str]:
    """Look up a book by ISBN-10/13 via Open Library's Books API.

    Optionally tries Penguin Random House API as a fallback if Open Library
    doesn't return a result, to provide better Penguin catalog coverage.

    Returns a dict of ``book`` item fields. Raises LookupError if not found.
    """
    isbn = _clean_isbn(isbn)
    if len(isbn) not in (10, 13):
        raise LookupError("Enter a valid 10- or 13-digit ISBN first.")

    url = (
        "https://openlibrary.org/api/books?"
        + urllib.parse.urlencode({
            "bibkeys": f"ISBN:{isbn}",
            "format": "json",
            "jscmd": "data",
        })
    )
    data = _get_json(url)
    key = f"ISBN:{isbn}"

    # If Open Library has the book, use it as primary source
    if data and key in data:
        rec = data[key]
        out: Dict[str, str] = {}

        if rec.get("title"):
            title = rec["title"]
            if rec.get("subtitle"):
                title = f"{title}: {rec['subtitle']}"
            out["title"] = title

        authors = rec.get("authors") or []
        if authors:
            out["author"] = " and ".join(a.get("name", "") for a in authors if a.get("name"))

        # Open Library keeps translators and editors (and illustrators…) in a
        # separate contributors list — worth picking up for a shelf of
        # classics and anthologies, where which translation or edition you
        # own is half the point.
        for field, role_match in (("translator", "translat"), ("editor", "editor")):
            names = [
                c.get("name", "").strip()
                for c in (rec.get("contributors") or [])
                if role_match in str(c.get("role") or "").lower() and c.get("name")
            ]
            if names:
                out[field] = " and ".join(names)

        publishers = rec.get("publishers") or []
        if publishers:
            out["publisher"] = ", ".join(p.get("name", "") for p in publishers if p.get("name"))

        if rec.get("publish_date"):
            m = re.search(r"\d{4}", rec["publish_date"])
            out["year"] = m.group(0) if m else rec["publish_date"]

        places = rec.get("publish_places") or []
        if places:
            out["address"] = places[0].get("name", "")

        if rec.get("number_of_pages"):
            out["pages"] = str(rec["number_of_pages"])

        out["isbn"] = isbn

        if rec.get("url"):
            out["url"] = rec["url"]

        # Subjects → genre (first one) so the field isn't left blank.
        subjects = rec.get("subjects") or []
        if subjects:
            out["genre"] = subjects[0].get("name", "")

        excerpts = rec.get("excerpts") or []
        if excerpts and excerpts[0].get("text"):
            out["abstract"] = excerpts[0]["text"]

        return {k: v for k, v in out.items() if v}

    # Fallback to Penguin if enabled and Open Library fails
    if try_penguin:
        try:
            return lookup_penguin_isbn(isbn)
        except LookupError:
            pass

    # Neither source found it
    raise LookupError(f"No book found for ISBN {isbn}.")


# ── Books: ISBN → enrichment via Penguin Random House API ────────────────────

def lookup_penguin_isbn(isbn: str) -> Dict[str, str]:
    """Look up a book by ISBN via Penguin Random House API as a fallback source.

    Returns a dict of ``book`` item fields. Raises LookupError if not found.
    Can be used to fill gaps left by Open Library or verify information.
    """
    isbn = _clean_isbn(isbn)
    if len(isbn) not in (10, 13):
        raise LookupError("Enter a valid 10- or 13-digit ISBN first.")

    # Try multiple API endpoint patterns since the exact endpoint is not fully
    # documented. Penguin's public API structure may vary.
    endpoints = [
        f"https://www.penguinrandomhouse.biz/webservices/rest/v2/search?q={urllib.parse.quote(f'isbn:{isbn}')}",
        f"https://www.penguinrandomhouse.biz/webservices/rest/search?isbn={isbn}",
        f"https://www.penguinrandomhouse.biz/webservices/rest/findByIsbn?isbn={isbn}",
    ]

    data = None
    for url in endpoints:
        try:
            data = _get_json(url, timeout=10)
            if data and ("results" in data or "result" in data or "book" in data):
                break
        except (LookupError, ValueError):
            continue

    if not data:
        raise LookupError(f"No results from Penguin API for ISBN {isbn}.")

    # Handle different response structures
    result = None
    if isinstance(data, dict):
        if "results" in data and data["results"]:
            result = data["results"][0] if isinstance(data["results"], list) else data["results"]
        elif "result" in data and data["result"]:
            result = data["result"][0] if isinstance(data["result"], list) else data["result"]
        elif "book" in data:
            result = data["book"]
        else:
            # Try direct object
            result = data

    if not result or not isinstance(result, dict):
        raise LookupError("Penguin API returned unexpected format.")

    out: Dict[str, str] = {}

    # Map Penguin API fields to our book fields
    # (actual field names depend on the API version)
    if result.get("title"):
        out["title"] = result["title"]
    if result.get("author"):
        out["author"] = result["author"]
    if result.get("publisher"):
        out["publisher"] = result["publisher"]
    if result.get("isbn"):
        out["isbn"] = result["isbn"]
    if result.get("pages") or result.get("pageCount"):
        pages = result.get("pages") or result.get("pageCount")
        out["pages"] = str(pages)
    if result.get("publicationDate") or result.get("publishDate"):
        pub_date = result.get("publicationDate") or result.get("publishDate")
        if pub_date:
            m = re.search(r"\d{4}", str(pub_date))
            if m:
                out["year"] = m.group(0)
    if result.get("description"):
        out["abstract"] = result["description"]
    if result.get("language"):
        out["language"] = result["language"]
    if result.get("series"):
        out["series"] = result["series"]

    return {k: v for k, v in out.items() if v}


# ── Books: DOI → fields via doi.org ───────────────────────────────────────────

# What a DOI can point at that belongs on a bookshelf.  Most DOIs are journal
# articles or single chapters, and those must not be filed as books.
_DOI_BOOK_TYPES = {
    "book", "monograph", "edited-book", "reference-book", "book-set",
    "book-series", "report", "thesis", "dissertation", "proceedings",
}


def clean_doi(raw: str) -> str:
    """Pull the DOI out of whatever was pasted — a bare DOI, ``doi:10…`` or a
    doi.org link.  Returns "" if there isn't one.  DOIs ignore case, so they
    are lower-cased to compare equal."""
    text = urllib.parse.unquote((raw or "").strip())
    m = re.search(r"10\.\d{4,9}/\S+", text)
    return m.group(0).rstrip(".,;\"'>").lower() if m else ""


def _plain(value: Any) -> str:
    """Publisher text without its markup.  Titles arrive with HTML tags that
    are sometimes escaped twice; abstracts are wrapped in JATS XML."""
    if isinstance(value, list):
        value = value[0] if value else ""
    text = html.unescape(html.unescape(str(value or "")))
    return " ".join(re.sub(r"</?[A-Za-z][^<>]*>", " ", text).split())


def _names(people: Any) -> str:
    out = []
    for p in people or []:
        name = " ".join(x for x in (p.get("given"), p.get("family")) if x)
        name = name or p.get("literal") or p.get("name") or ""
        if name:
            out.append(_plain(name))
    return " and ".join(out)


def _get_doi_record(doi: str) -> Dict[str, Any]:
    url = "https://doi.org/" + urllib.parse.quote(doi, safe="/")
    headers = {"Accept": "application/vnd.citationstyles.csl+json"}
    for wait in (1, 2, 4, None):
        try:
            rec = _get_json(url, extra_headers=headers)
            break
        except LookupError as e:
            if e.status == 404:
                raise LookupError(f"No record found for DOI {doi}.") from e
            if e.status not in (429, 503):
                raise
            if wait is None:
                raise LookupError(
                    "The DOI service is busy. Try again in a minute.") from e
            time.sleep(wait)        # adding books quickly hits its rate limit
    if not isinstance(rec, dict) or not rec.get("title"):
        raise LookupError(f"The record for DOI {doi} has no details in it.")
    return rec


def lookup_doi(doi: str, isbn: str = "") -> Dict[str, str]:
    """Look up a book by DOI.  Returns a dict of ``book`` item fields.

    doi.org passes the request to whichever agency registered the DOI and
    they all answer in the same format, so there is one service to ask.

    One DOI covers every binding of a book, so if the ISBN of the copy in hand
    is known, pass it as *isbn* and it is kept.
    """
    doi = clean_doi(doi)
    if not doi:
        raise LookupError("Enter a DOI first — it starts with “10.”")
    rec = _get_doi_record(doi)
    title = _plain(rec["title"])
    container = _plain(rec.get("container-title"))

    kind = str(rec.get("type") or "book")
    if kind not in _DOI_BOOK_TYPES:
        if "chapter" in kind or kind in ("book-section", "book-part"):
            raise LookupError(
                f"That DOI is for one chapter of “{container or title}”. "
                "Use the DOI of the whole book.")
        raise LookupError(f"That DOI is not a book: it is “{title}” "
                          f"({kind.replace('-', ' ')}).")

    out: Dict[str, str] = {}
    subtitle = _plain(rec.get("subtitle"))
    if subtitle and subtitle.lower() not in title.lower():
        title = f"{title}: {subtitle}"
    out["title"] = title
    for field in ("author", "editor", "translator"):
        out[field] = _names(rec.get(field))
    out["publisher"] = _plain(rec.get("publisher"))
    out["address"] = _plain(rec.get("publisher-location")
                            or rec.get("publisher-place"))
    # Oxford's records run the two together: "Oxford University PressNew York".
    m = re.fullmatch(r"(Oxford University Press)([A-Z].*)", out["publisher"])
    if m:
        out["publisher"], out["address"] = m.group(1), out["address"] or m.group(2)
    out["series"] = _plain(rec.get("collection-title")) or container
    out["volume"] = _plain(rec.get("volume"))
    out["language"] = _plain(rec.get("language"))
    out["abstract"] = re.sub(r"^Abstract\s+", "", _plain(rec.get("abstract")))

    # Registrars put "1" when they don't know better, and a wrong claim of a
    # first edition is worse than a blank in a collector's catalog.
    edition = _plain(rec.get("edition-number") or rec.get("edition"))
    out["edition"] = "" if edition == "1" else edition

    # The year on the printed book, not the day it went online.
    for key in ("published-print", "issued"):
        parts = (rec.get(key) or {}).get("date-parts") or [[]]
        if parts[0] and parts[0][0]:
            out["year"] = str(parts[0][0])
            break

    # Print before e-book: this is a catalog of things on shelves.
    typed = rec.get("isbn-type") or []
    listed = rec.get("ISBN") or []
    isbns = ([i.get("value") for i in typed if i.get("type") == "print"]
             + (listed if isinstance(listed, list) else [listed]))
    isbns = [c for c in (_clean_isbn(i) for i in isbns) if len(c) in (10, 13)]
    if len(_clean_isbn(isbn)) in (10, 13):
        out["isbn"] = _clean_isbn(isbn)
    elif isbns:
        out["isbn"] = next((i for i in isbns if len(i) == 13), isbns[0])

    out["doi"] = doi
    out["url"] = "https://doi.org/" + doi
    return {k: v for k, v in out.items() if v}


def book_ids(fields: Dict[str, Any]) -> set:
    """The identifiers in a book's fields, in a form that can be compared:
    without hyphens, and with a 10-digit ISBN turned into its 13-digit twin."""
    ids = {clean_doi(str(fields.get("doi") or ""))}
    isbn = _clean_isbn(str(fields.get("isbn") or ""))
    if len(isbn) == 10:
        isbn = "978" + isbn[:9]
        total = sum(int(d) * (3 if i % 2 else 1)
                    for i, d in enumerate(isbn) if d.isdigit())
        isbn += str(-total % 10)
    if len(isbn) == 13:
        ids.add(isbn)
    return ids - {""}


def lookup_book(isbn: str = "", doi: str = "") -> Dict[str, str]:
    """Look a book up by whichever of ISBN and DOI is given.

    With both, the ISBN wins where they differ, since it identifies the actual
    printing, and the DOI fills in what is left.
    """
    out: Dict[str, str] = {}
    errors: List[LookupError] = []
    for value, work in ((isbn, lambda: lookup_isbn(isbn)),
                        (doi, lambda: lookup_doi(doi, isbn=isbn))):
        if not (value or "").strip():
            continue
        try:
            for k, v in work().items():
                out.setdefault(k, v)
        except LookupError as e:
            errors.append(e)
    if not out:
        raise LookupError("\n".join(str(e) for e in errors)
                          or "Enter an ISBN or a DOI first.")
    return out


# ── Vinyl: artist / title / barcode → fields via MusicBrainz ──────────────────

def lookup_vinyl(*, artist: str = "", title: str = "",
                 catalog_number: str = "", barcode: str = "") -> Dict[str, str]:
    """Look up a vinyl release via MusicBrainz.

    Provide any combination of artist, album title, catalog number or
    barcode.  The most specific available query is used.  Returns a dict of
    ``vinyl`` item fields for the best-matching release.
    """
    clauses: List[str] = []
    if barcode.strip():
        clauses.append(f'barcode:{_lucene_escape(barcode.strip())}')
    if catalog_number.strip():
        clauses.append(f'catno:{_lucene_escape(catalog_number.strip())}')
    if artist.strip():
        clauses.append(f'artist:"{_lucene_escape(artist.strip())}"')
    if title.strip():
        clauses.append(f'release:"{_lucene_escape(title.strip())}"')

    if not clauses:
        raise LookupError("Enter an artist, album, catalog # or barcode first.")

    query = " AND ".join(clauses)
    url = (
        "https://musicbrainz.org/ws/2/release/?"
        + urllib.parse.urlencode({"query": query, "fmt": "json", "limit": "5"})
    )
    data = _get_json(url)
    releases = data.get("releases") or []
    if not releases:
        raise LookupError("No matching release found on MusicBrainz.")

    rel = releases[0]  # already ranked by score
    out: Dict[str, str] = {}

    if rel.get("title"):
        out["title"] = rel["title"]

    credits = rel.get("artist-credit") or []
    if credits:
        out["artist"] = "".join(
            (c.get("name") or c.get("artist", {}).get("name", "")) + (c.get("joinphrase", ""))
            for c in credits
        ).strip()

    if rel.get("date"):
        m = re.search(r"\d{4}", rel["date"])
        if m:
            out["year"] = m.group(0)

    if rel.get("country"):
        out["country"] = rel["country"]

    labels = rel.get("label-info") or []
    if labels:
        li = labels[0]
        if li.get("label", {}).get("name"):
            out["label"] = li["label"]["name"]
        if li.get("catalog-number"):
            out["catalog_number"] = li["catalog-number"]

    if rel.get("barcode"):
        out["upc"] = rel["barcode"]

    # Format (e.g. "Vinyl") from the media list.
    media = rel.get("media") or []
    if media and media[0].get("format"):
        out["format"] = media[0]["format"]

    return {k: v for k, v in out.items() if v}


def _lucene_escape(s: str) -> str:
    return re.sub(r'([+\-&|!(){}\[\]^"~*?:\\/])', r"\\\1", s)


# ── Games: UPC → fields via PriceCharting product API ─────────────────────────

def lookup_game_upc(upc: str, token: str) -> Dict[str, str]:
    """Look up a single game/console by UPC via PriceCharting's product API.

    Requires a PriceCharting API token (paid tier).  Returns a dict of
    ``videogame`` item fields, reusing the normalizer in ``pricecharting``.
    """
    upc = re.sub(r"[^0-9]", "", upc or "")
    if not upc:
        raise LookupError("Enter a UPC / barcode first.")
    if not token or not token.strip():
        raise LookupError("A PriceCharting API token is required for UPC lookup.")

    url = (
        "https://www.pricecharting.com/api/product?"
        + urllib.parse.urlencode({"t": token.strip(), "upc": upc})
    )
    data = _get_json(url)

    if isinstance(data, dict):
        status = data.get("status") or data.get("Status")
        if status and str(status).lower() not in ("success", "ok"):
            msg = data.get("error-message") or data.get("error") or status
            raise LookupError(f"PriceCharting: {msg}")
    else:
        raise LookupError("Unexpected response from PriceCharting.")

    # Reuse the row→item normalizer so prices / completeness map identically
    # to the CSV/offers importer.
    import pricecharting as pc
    item = pc._row_to_item(data)            # noqa: SLF001 - internal but stable
    fields = pc.to_catalog_fields(item)
    return {k: v for k, v in fields.items() if v}


# ── Dispatch helper ───────────────────────────────────────────────────────────

# Item types that support an auto-fill lookup, and a short button label.
# ── Music: artist / title → fields via Discogs ────────────────────────────────

def lookup_discogs(*, artist: str = "", title: str = "", token: str) -> Dict[str, str]:
    """Look up a release via the Discogs database search API.

    Requires a free Discogs Personal Access Token (create one at
    discogs.com → Settings → Developers → Generate new token).
    Returns a dict of ``music`` item fields for the best-matching release.
    If the release page is reachable a second call fetches the full tracklist.
    """
    if not token or not token.strip():
        raise LookupError("A Discogs Personal Access Token is required.")
    if not artist.strip() and not title.strip():
        raise LookupError("Enter an artist and/or album title first.")

    auth = {"Authorization": f"Discogs token={token.strip()}"}

    params: Dict[str, str] = {"type": "release", "per_page": "5"}
    if artist.strip():
        params["artist"] = artist.strip()
    if title.strip():
        params["release_title"] = title.strip()

    search_url = ("https://api.discogs.com/database/search?"
                  + urllib.parse.urlencode(params))
    data = _get_json(search_url, extra_headers=auth)
    results = data.get("results") or []
    if not results:
        raise LookupError("No matching release found on Discogs.")

    hit = results[0]
    out: Dict[str, str] = {}

    # Search result title comes as "Artist - Album Title"
    raw_title = hit.get("title", "")
    if " - " in raw_title:
        art_part, alb_part = raw_title.split(" - ", 1)
        out["title"] = alb_part.strip()
        if not artist.strip():
            out["artist"] = art_part.strip()
    elif raw_title:
        out["title"] = raw_title

    if hit.get("year"):
        out["year"] = str(hit["year"])

    genres = hit.get("genre") or []
    styles = hit.get("style") or []
    genre_val = ", ".join((genres + styles)[:3])
    if genre_val:
        out["genre"] = genre_val

    labels = hit.get("label") or []
    if labels:
        out["label"] = labels[0]

    catno = (hit.get("catno") or "").strip()
    if catno and catno.lower() != "none":
        out["catalog_number"] = catno

    if hit.get("country"):
        out["country"] = hit["country"]

    formats = hit.get("format") or []
    if formats:
        out["format"] = formats[0]

    # Second call: fetch full release page for tracklist
    resource_url = hit.get("resource_url", "")
    if resource_url:
        try:
            rel = _get_json(resource_url, extra_headers=auth)
            tracks = rel.get("tracklist") or []
            if tracks:
                lines = []
                for t in tracks:
                    pos = t.get("position", "").strip()
                    name = t.get("title", "").strip()
                    dur = t.get("duration", "").strip()
                    line = f"{pos}. {name}" if pos else name
                    if dur:
                        line += f"  ({dur})"
                    if name:
                        lines.append(line)
                if lines:
                    out["tracklist"] = "\n".join(lines)
        except LookupError:
            pass  # tracklist is a bonus; don't fail the whole lookup

    return {k: v for k, v in out.items() if v}


LOOKUP_CAPABLE = {
    "book":      "ISBN / DOI Lookup",
    "vinyl":     "MusicBrainz Lookup",
    "music":     "Discogs Lookup",
    "cd":        "Discogs Lookup",
    "cassette":  "Discogs Lookup",
    "videogame": "UPC Lookup",
}
