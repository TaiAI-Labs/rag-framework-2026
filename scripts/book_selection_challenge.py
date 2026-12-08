"""Authored compression challenge for constrained selection, not human validation."""
from src.books.abstractive import generate_candidates
from src.core.book_intelligence import BookChapter, _spans, digest, analyze_book


# Two topics, two permutations each. Labels are fixed before running F.
TOPICS = (
    ("water", "Quản lý nước tưới", (
        "Cuộc họp diễn ra vào thứ hai.",
        "Nước mưa được thu vào bể kín để tưới rau.",
        "Phòng họp có cửa sổ màu xanh.",
        "Bộ lọc phải được kiểm tra mỗi tuần.",
        "Người ghi biên bản mang áo trắng.",
        "Không sử dụng nước tưới làm nước uống.",
    ), (2, 4, 6)),
    ("library", "Bảo quản sách", (
        "Sách phải được đặt ở nơi khô ráo.",
        "Sân trước có một cây lớn.",
        "Độ ẩm cao làm tăng nguy cơ nấm mốc.",
        "Người quản lý đến bằng xe đạp.",
        "Sách bị ẩm cần được tách khỏi kệ.",
        "Chiếc bàn có bốn chân.",
    ), (1, 3, 5)),
)
ORDERS = ((1, 2, 3, 4, 5, 6), (6, 3, 2, 5, 4, 1))
CAP = 3

# New authored topics, declared before executing the lexical candidate.
FRESH_TOPICS = (
    ("bridge", "An toàn cầu gỗ", (
        "Các thanh gỗ mục phải được thay trước khi mở cầu.",
        "Người thợ dùng một chiếc túi màu đỏ.",
        "Cầu cần được kiểm tra sau mỗi trận lũ.",
        "Buổi họp có trà và bánh.",
        "Giới hạn tải trọng phải được ghi ở đầu cầu.",
        "Chiếc ghế đặt cạnh cửa sổ.",
    ), (1, 3, 5)),
    ("seed", "Bảo quản hạt giống", (
        "Bìa sổ có màu tím.",
        "Hạt giống cần được làm khô trước khi đóng gói.",
        "Nhân viên đi bộ đến kho.",
        "Nhiệt độ kho phải ổn định để giữ sức nảy mầm.",
        "Một bức tranh treo trên tường.",
        "Hạt giống bị ẩm phải được cách riêng.",
    ), (2, 4, 6)),
)


def fixtures(topics=TOPICS):
    for key, title, sentences, important in topics:
        for n, order in enumerate(ORDERS, 1):
            chapter = BookChapter(f"{key}-{n}", title, " ".join(sentences[i-1] for i in order))
            yield chapter, tuple(i for i, old in enumerate(order, 1) if old in important)


def selection_ids(chapter, claims):
    spans = _spans(chapter, digest(chapter.text))
    lookup = {span: i for i, span in enumerate(spans, 1)}
    selected = []
    for claim in claims:
        if (claim.status != "unverified_semantics" or len(claim.evidence) != 1
                or claim.evidence[0] not in lookup or claim.text != claim.evidence[0].text):
            raise ValueError("Invalid exact selection evidence")
        selected.append(lookup[claim.evidence[0]])
    if not 1 <= len(selected) <= CAP or selected != sorted(set(selected)):
        raise ValueError("Invalid selection size or order")
    return selected


def score(ids, important):
    if (not 1 <= len(ids) <= CAP or any(type(i) is not int or not 1 <= i <= 6 for i in ids)
            or len(set(ids)) != len(ids)):
        raise ValueError("Invalid challenge selection")
    return {"selected_ids": list(ids), "hits": len(set(ids) & set(important)),
            "precision": len(set(ids) & set(important))/len(ids),
            "recall": len(set(ids) & set(important))/len(important)}


def aggregate(rows, *, topics=TOPICS, candidate_key="model"):
    if candidate_key in {"first_k", "lexical"}:
        raise ValueError("Candidate key collides with baseline")
    expected = {c.key for c, _ in fixtures(topics)}
    complete = len(rows) == len(expected) and {r["id"] for r in rows} == expected
    valid = complete and all(r.get("valid") is True for r in rows)
    totals = {name: sum(r.get(name, {}).get("hits", 0) for r in rows)
              for name in (candidate_key, "first_k", "lexical")}
    passed = (valid and all(r[candidate_key]["hits"] >= 2 for r in rows)
              and totals[candidate_key] >= max(totals["first_k"], totals["lexical"]))
    return {"scope": "authored_compression_challenge", "complete": complete,
            "passed": bool(passed), "total_hits": totals, "possible_hits": 3 * len(expected),
            "semantic_verified": False, "cases": rows}


def run_challenge(model, generator_id, *, topics=TOPICS, candidate_key="model"):
    if candidate_key in {"first_k", "lexical"}:
        raise ValueError("Candidate key collides with baseline")
    rows = []
    for chapter, important in fixtures(topics):
        spans = _spans(chapter, digest(chapter.text))
        if len(spans) != 6:
            raise RuntimeError("Challenge source boundary mismatch")
        lookup = {span: i for i, span in enumerate(spans, 1)}
        lexical = analyze_book([chapter], sections_per_chapter=CAP)["chapters"][0]["outline"]
        row = {"id": chapter.key, "important_ids": list(important), "valid": False,
               "first_k": score([1, 2, 3], important),
               "lexical": score([lookup[e] for e in lexical], important)}
        try:
            result = generate_candidates([chapter], model, model.count_units,
                                         generator_id=generator_id,
                                         max_source_units=512, max_sentences=16,
                                         max_input_units=2048, max_output_units=256,
                                         max_total_units=2304, max_calls=1, max_claims=CAP)
            if not result["complete"] or result["semantic_verified"] or result["window_count"] != 1:
                raise ValueError("Incomplete selection")
            if model.last_quarantined_ids:
                raise ValueError("Unexpected quarantine in clean challenge")
            row[candidate_key] = score(selection_ids(chapter, result["windows"][0]["claims"]), important)
            row["valid"] = True
        except (ValueError, TimeoutError) as exc:
            row["error_type"] = type(exc).__name__
        rows.append(row)
    return aggregate(rows, topics=topics, candidate_key=candidate_key)
