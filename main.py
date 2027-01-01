#!/usr/bin/env python3
"""Collector Catalog — entry point."""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

if getattr(sys, "frozen", False) and sys.platform == "darwin":
    # The bundled Python looks for certificates where the Python that built
    # it was installed, which doesn't exist on anyone else's Mac.  Without
    # this every online lookup fails there.
    try:
        import certifi
        os.environ.setdefault("SSL_CERT_FILE", certifi.where())
    except ImportError:
        pass


def main():
    if "--self-test" in sys.argv:
        import selftest
        sys.exit(selftest.run(sys.argv[sys.argv.index("--self-test") + 1]))

    import tkinter as tk
    from app import CollectorCatalogApp

    root = tk.Tk()

    app = CollectorCatalogApp(root)

    try:
        root.mainloop()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
