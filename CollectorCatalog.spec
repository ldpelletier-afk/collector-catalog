# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for Collector Catalog
#
# Build:    python3 -m PyInstaller CollectorCatalog.spec --noconfirm
# Output:   dist/Collector Catalog.app  (macOS)
#           dist/CollectorCatalog/      (Windows / Linux)

import sys
from pathlib import Path

block_cipher = None
HERE = Path(SPECPATH).resolve()
VERSION = (HERE / "VERSION").read_text().strip()

# Include the project's Python sources alongside the bundle so type_defs etc.
# are reachable at runtime.
datas = []

a = Analysis(
    ["main.py"],
    pathex=[str(HERE)],
    binaries=[],
    datas=datas,
    hiddenimports=[
        "PIL._tkinter_finder",  # ensure Pillow's tk integration ships
        # Catalog modules loaded via importlib.import_module() — PyInstaller
        # can't detect these automatically, so we declare them explicitly.
        "coin_catalog",
        "stamp_catalog",
        "artwork_catalog",
        "comic_catalog",
        "vinyl_catalog",
        "music_catalog",
        "camera_catalog",
        "type_defs",
        "bib_io",
        "lookups",
        "pricecharting",
        "database",
        "catalogs",
        # Phone access: imported lazily so the app starts without it.
        "phone_server",
        "phone_ui",
        "phone_scanner",
        "selftest",
    ],
    hookspath=[],
    runtime_hooks=[],
    excludes=[
        # We don't need any of these — slims the bundle significantly.
        "matplotlib",
        "numpy",
        "scipy",
        "pandas",
        "pytest",
    ],
    cipher=block_cipher,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="CollectorCatalog",
    debug=False,
    strip=False,
    upx=False,
    console=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    name="CollectorCatalog",
)

# macOS .app bundle
if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="Collector Catalog.app",
        bundle_identifier="com.dimitripelletier.collectorcatalog",
        info_plist={
            "CFBundleName":               "Collector Catalog",
            "CFBundleDisplayName":        "Collector Catalog",
            "CFBundleShortVersionString": VERSION,
            "CFBundleVersion":            VERSION,
            "NSHighResolutionCapable":    True,
            "LSMinimumSystemVersion":     "11.0",
            "NSHumanReadableCopyright":   "© 2026 Dimitri Pelletier",
        },
    )
