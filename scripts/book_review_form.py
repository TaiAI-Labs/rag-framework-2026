"""Create an offline form bound to the exact bytes of a locally prepared suite."""
from base64 import b64encode
from hashlib import sha256
from importlib.resources import files
from pathlib import Path

from scripts.book_claim_review import MAX_INPUT_BYTES, encode_private
from src.books.real_book_suite import prepare_real_book_suite


def verify_bundle_bytes(suite, bundle: Path) -> bytes:
    """Require the same frozen bytes for form generation and later intake."""
    expected = encode_private(suite)
    with bundle.open("rb") as handle:
        if handle.read(len(expected) + 1) != expected:
            raise ValueError("Expected the exact bundle produced by prepare for this source")
    return expected


def render_review_form(entries, bundle: Path, reader: str) -> bytes:
    """Embed only digests and a fixed reader slot. Load source on the reader's device."""
    if reader not in ("a", "b"):
        raise ValueError("Invalid reader slot")
    suite = prepare_real_book_suite(entries)
    expected = verify_bundle_bytes(suite, bundle)

    templates = files("src.books").joinpath("offline_form")

    def asset(name):
        return templates.joinpath(name).read_text(encoding="utf-8")

    alias = f"reader-{reader}"
    script = (asset("reader-core.js") + "\n" + asset("reader-ui.js"))
    script = (script.replace("__READER__", alias)
              .replace("__SHA__", sha256(expected).hexdigest())
              .replace("__MAX_BYTES__", str(MAX_INPUT_BYTES)))
    token = b64encode(sha256(script.encode("utf-8")).digest()).decode("ascii")
    page = (asset("reader.html").replace("__HASH__", token).replace("__ID__", reader.upper())
            .replace("__READER__", alias).replace("__DIGEST__", suite["digest"][:16])
            .replace("__SCRIPT__", script))
    return page.encode("utf-8")
