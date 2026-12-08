"""Matched extractive budget diagnostic; never credits the generation gate."""
from time import perf_counter

from scripts.book_selection_challenge import FRESH_TOPICS, TOPICS, fixtures, score, selection_ids
from src.books.abstractive import generate_candidates
from src.books.budgeted_lexical_selection import BudgetedLexicalSelection
from src.books.lexical_selection import LexicalSelection

# Authored before execution; no external human review. Two permutations per topic.
NEW_TOPICS = (
    ("map_storage", "Bảo quản bản đồ giấy", (
        "Bản đồ giấy cần được cất phẳng trong hộp khô.",
        "Chiếc rèm trong phòng có màu vàng.",
        "Ánh sáng trực tiếp làm phai màu bản đồ.",
        "Nhân viên dùng một chiếc cốc sứ.",
        "Bản đồ ẩm phải được tách khỏi bản đồ khô.",
        "Hành lang có hai chiếc ghế.",
    ), (1, 3, 5)),
    ("instrument_care", "Chăm sóc nhạc cụ gỗ", (
        "Buổi họp diễn ra ở tầng hai.",
        "Nhạc cụ gỗ cần tránh thay đổi độ ẩm đột ngột.",
        "Chiếc túi của người hướng dẫn màu xanh.",
        "Dây đàn cần được kiểm tra trước buổi biểu diễn.",
        "Cửa phòng có tay nắm bằng kim loại.",
        "Nhạc cụ phải được lau khô sau khi sử dụng.",
    ), (2, 4, 6)),
)
CAPS = (64, 128, 256)


DATASETS = (("known", TOPICS), ("prior_fresh", FRESH_TOPICS), ("new_authored", NEW_TOPICS))
SELECTORS = (("lexical", LexicalSelection), ("budgeted", BudgetedLexicalSelection))


def run_budget_comparison(count_units, *, datasets=DATASETS, selectors=SELECTORS):
    """Matched attempts, fixed budgets, no new neural inference."""
    rows = []
    expected = sum(len(list(fixtures(topics))) for _, topics in datasets) * len(CAPS) * len(selectors)
    for dataset, topics in datasets:
        for chapter, important in fixtures(topics):
            for cap in CAPS:
                for name, factory in selectors:
                    selector = factory(count_units)
                    row = {"dataset": dataset, "id": chapter.key, "cap": cap, "selector": name,
                           "valid": False, "hits": 0, "output_units": None}

                    def capture(request, limit):
                        raw = selector(request, limit)
                        units = count_units(raw)
                        if type(units) is not int or not 1 <= units <= cap:
                            raise ValueError("Invalid measured completion budget")
                        row["output_units"] = units
                        return raw

                    start = perf_counter()
                    try:
                        result = generate_candidates(
                            [chapter], capture, count_units, generator_id=name + "-budget-diagnostic",
                            max_source_units=512, max_sentences=16, max_input_units=2048,
                            max_output_units=cap, max_total_units=2048 + cap, max_calls=1, max_claims=3)
                        if not result["complete"] or result["semantic_verified"] or result["window_count"] != 1:
                            raise ValueError("Incomplete exact selection")
                        if selector.last_quarantined_ids or row["output_units"] is None:
                            raise ValueError("Unexpected quarantine or missing output measurement")
                        row.update(score(selection_ids(chapter, result["windows"][0]["claims"]), important))
                        row["valid"] = True
                    except (ValueError, TimeoutError) as exc:
                        row["error_type"] = type(exc).__name__
                    row["elapsed_ms"] = (perf_counter() - start) * 1000
                    rows.append(row)
    summaries = []
    for dataset, _ in datasets:
        for cap in CAPS:
            for selector, _ in selectors:
                group = [row for row in rows if (row["dataset"], row["cap"], row["selector"])
                         == (dataset, cap, selector)]
                summaries.append({"dataset": dataset, "cap": cap, "selector": selector,
                                  "attempts": len(group), "valid": sum(row["valid"] for row in group),
                                  "hits": sum(row["hits"] for row in group if row["valid"]),
                                  "possible_hits": 3 * len(group),
                                  "output_units_total": sum(row["output_units"] or 0 for row in group),
                                  "elapsed_ms_total": sum(row["elapsed_ms"] for row in group)})
    return {"scope": "authored_matched_extractive_budget_diagnostic",
            "complete": len(rows) == expected,
            "model_inference": False, "semantic_verified": False,
            "production_approved": False, "rows": rows, "summaries": summaries}
