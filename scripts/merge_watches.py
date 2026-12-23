#!/usr/bin/env python3
from __future__ import annotations

import sys
try:
    from .build_watch_catalog import main as batch_main
except ImportError:
    from build_watch_catalog import main as batch_main


def main() -> int:
    print(
        "merge_watches.py jest aliasem zgodności; użyj parametrów batchowych "
        "build_watch_catalog.py. Import trafia do stagingu, nie do watches.json.",
        file=sys.stderr,
    )
    return batch_main()


if __name__ == "__main__":
    raise SystemExit(main())