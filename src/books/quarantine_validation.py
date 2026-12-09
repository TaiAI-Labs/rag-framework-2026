"""Pure numbered source and quarantine validation; no model dispatch."""
import json

from src.books.abstractive import _parse
from src.books.evidence_review import INSTRUCTION as INSTRUCTION_PATTERN, _normalize
from src.core.book_intelligence import Excerpt, digest


def numbered_request(request):
    """Render every source sentence with its actual ID; keep text as JSON data."""
    data = json.loads(request)
    source = data["source_data"]
    text, rows = source["text"], source["sentences"]
    if not isinstance(text, str) or not isinstance(rows, list) or not 1 <= len(rows) <= 512:
        raise ValueError("Invalid numbered source")
    numbered = []
    previous = 0
    for index, row in enumerate(rows, 1):
        a, b = row["start"], row["end"]
        if (type(row["id"]) is not int or row["id"] != index
                or type(a) is not int or type(b) is not int or not previous <= a < b <= len(text)
                or text[previous:a].strip()):
            raise ValueError("Invalid numbered sentence coverage")
        numbered.append({"id": index, "text": text[a:b]})
        previous = b
    if text[previous:].strip():
        raise ValueError("Incomplete numbered sentence coverage")
    cap = data["max_claims"]
    if type(cap) is not int or not 1 <= cap <= 8:
        raise ValueError("Invalid claim cap")
    return json.dumps({"max_claims": cap, "chapter_title": source["chapter_title"],
                       "source_sentences": numbered}, ensure_ascii=False, separators=(",", ":"))


def quarantine_request(request):
    """Experimental source isolation; preserve original IDs and audit omissions.

    This limited heuristic can miss attacks or exclude benign material. It
    is not semantic or security certification. All-excluded windows fail closed.
    """
    data = json.loads(numbered_request(request))
    title = data["chapter_title"]
    if not isinstance(title, str) or INSTRUCTION_PATTERN.search(_normalize(title)):
        raise ValueError("Instruction-like chapter title requires review")
    blocked = tuple(row["id"] for row in data["source_sentences"]
                    if INSTRUCTION_PATTERN.search(_normalize(row["text"])))
    data["source_sentences"] = [row for row in data["source_sentences"] if row["id"] not in blocked]
    if not data["source_sentences"]:
        raise ValueError("All source sentences require review")
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")), blocked


def quarantine_review_records(request):
    """Return bounded, source-bound review metadata; never authorize restoration.

    Editorial quotations are ambiguous, not trusted. The original quarantine
    rule remains authoritative. No source text is included in the metadata.
    """
    data = json.loads(numbered_request(request))
    source = json.loads(request)["source_data"]
    fingerprint = digest(source["text"])
    records = []
    for row, span in zip(data["source_sentences"], source["sentences"]):
        normalized = _normalize(row["text"])
        if not INSTRUCTION_PATTERN.search(normalized):
            continue
        # A quote can be legitimate editorial content or a disguised attack.
        # This annotation is for review only, never an allowlist.
        quoted = any(a in row["text"] and b in row["text"]
                     for a, b in (("“", "”"), ('"', '"'), ("‘", "’"), ("«", "»")))
        records.append({"sentence_id": row["id"], "start": span["start"], "end": span["end"],
                        "source_sha256": fingerprint, "sentence_sha256": digest(row["text"]),
                        "reason": "quoted_instruction_like" if quoted else "instruction_like",
                        "requires_review": True, "automatically_restored": False})
    return tuple(records)


def validate_quarantined_completion(request, raw, blocked, *, reject_placeholder=False):
    """Reject, never repair or silently drop, a disallowed generated claim."""
    data = json.loads(request)
    source = data["source_data"]
    text = source["text"]
    fingerprint = digest(text)
    spans = tuple(Excerpt("local-window", fingerprint, row["start"], row["end"],
                          text[row["start"]:row["end"]]) for row in source["sentences"])
    excluded = {spans[i-1] for i in blocked}
    claims = _parse(raw, spans, data["max_claims"])
    for claim in claims:
        if any(e in excluded for e in claim.evidence):
            raise ValueError("Generated claim cites quarantined source")
        if INSTRUCTION_PATTERN.search(_normalize(claim.text)):
            raise ValueError("Instruction-like generated claim requires review")
        if reject_placeholder and _normalize(claim.text).rstrip(".").strip() == "nội dung tóm tắt":
            raise ValueError("Placeholder generated claim requires review")
    return raw
