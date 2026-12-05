"""What every downloader here shares: the fetch, the cache write, the cache places.

A loader takes an ``opener``, a function from URL to response bytes. Left
as ``None`` it is ``fetch_url``; a test passes one that reads a fixture, so
no test touches the network.
"""

import urllib.request
from collections.abc import Callable
from pathlib import Path

Opener = Callable[[str], bytes]

AGILE_CACHE_DIR = Path(".cache") / "agile"
"""Agile prices for ``run-home``, ``run-fleet`` and an independent scenario."""

PRICE_CACHE_DIR = Path(".cache") / "prices"
"""The national series the price curves are fitted to, and past Agile rates."""

LCL_CACHE_DIR = Path(".cache") / "lcl"
"""The Low Carbon London household file and its partitions."""

FETCH_TIMEOUT_S = 60
"""urllib sets no timeout, so a stalled connection would wait forever."""


def fetch_url(url: str) -> bytes:
    """The body of a GET to ``url``."""
    with urllib.request.urlopen(url, timeout=FETCH_TIMEOUT_S) as response:
        body = response.read()
    if not isinstance(body, bytes):
        raise TypeError(f"{url} returned {type(body).__name__}, expected bytes")
    return body


def write_atomically(path: Path, data: bytes) -> None:
    """Write ``data`` to ``path`` so a reader never sees half a file.

    It goes to a hidden temporary file beside ``path`` first, which then
    replaces ``path`` in one step.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_bytes(data)
    temporary.replace(path)
