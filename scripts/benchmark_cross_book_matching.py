"""Authored cross-book matching pilot: real embeddings, synthetic source and labels."""
import argparse
import json
import time
from pathlib import Path

from src.books.abstractive import generate_candidates
from src.books.claim_review_protocol import prepare_claim_review
from src.books.cross_book_review import prepare_cross_book_review
from src.books.cross_book_semantic_matching import propose_semantic_pairs
from src.core.book_intelligence import BookChapter

# Each row is a separate authored chapter. Matching keys are frozen before
# inference. Opposite claims may be relevant candidates, not agreement.
CORPUS = (
    (("storage", "Kho hàng cần được giữ khô ráo."),
     ("learning", "Ôn tập cách quãng giúp củng cố trí nhớ."),
     ("water", "Cây non cần được tưới nước đều đặn."),
     ("finance", "Đa dạng hóa danh mục giúp phân tán rủi ro.")),
    (("storage", "Độ ẩm thấp giúp bảo quản hàng hóa trong kho."),
     ("learning", "Việc nhắc lại kiến thức theo từng khoảng thời gian hỗ trợ ghi nhớ."),
     ("water", "Tưới nước thường xuyên là cần thiết đối với cây mới trồng."),
     ("finance", "Tập trung toàn bộ vốn vào một tài sản làm tăng rủi ro.")),
    (("storage", "Hàng hóa nên được lưu trữ trong môi trường khô."),
     ("learning", "Học lặp lại theo lịch giúp ghi nhớ lâu hơn."),
     ("water", "Cây giống cần nguồn nước được cung cấp định kỳ."),
     ("finance", "Phân bổ vốn vào nhiều tài sản có thể giảm rủi ro danh mục.")),
)


def fixture():
    entries, reviews, keys = [], {}, {}
    for i, rows in enumerate(CORPUS, 1):
        work = {"work_id": f"pilot-{i}", "title": f"Authored pilot {i}",
                "edition": "v1", "source_url": f"local:pilot-{i}",
                "rights_basis": "authored synthetic fixture"}
        chapters = [BookChapter(str(j), f"Chapter {j}", text)
                    for j, (_, text) in enumerate(rows, 1)]

        def generator(request, _cap):
            source = json.loads(request)["source_data"]["text"]
            return json.dumps({"claims": [{"text": source.strip(), "evidence": [1]}]},
                              ensure_ascii=False)

        report = generate_candidates(chapters, generator, len, generator_id="exact-pilot")
        frozen = prepare_claim_review(chapters, report, work)
        labels = {}
        for j, chapter in enumerate(frozen["chapters"], 1):
            if len(chapter["claims"]) != 1:
                raise ValueError("Fixture claim count changed")
            key = chapter["claims"][0]["id"]
            labels[key] = "supported"
            keys[f"W{i}.{key}"] = rows[j - 1][0]
        reviews[work["work_id"]] = [
            {"reviewer_id": n, "bundle_digest": frozen["digest"], "labels": labels}
            for n in ("synthetic-a", "synthetic-b")]
        entries.append({"chapters": chapters, "report": report, "work": work})
    topics = ["General authored knowledge"]
    frozen = prepare_cross_book_review(entries, topics)
    topic_reviews = [{"reviewer_id": n, "bundle_digest": frozen["digest"],
                      "labels": {k: "T1" for k in keys}}
                     for n in ("synthetic-c", "synthetic-d")]
    return entries, topics, reviews, topic_reviews, keys


def evaluate(result, keys):
    expected = {tuple(sorted((a, b))) for a in keys for b in keys
                if a.split(".")[0] != b.split(".")[0] and keys[a] == keys[b]}
    actual = [(p["left"], p["right"]) for p in result["pairs"]]
    if len(actual) != len(set(actual)) or not expected:
        raise ValueError("Invalid benchmark pair accounting")
    hits = len(set(actual) & expected)
    precision = hits / len(actual) if actual else 0.0
    recall = hits / len(expected)
    return {"expected": len(expected), "selected": len(actual), "hits": hits,
            "precision": precision, "recall": recall,
            "passed": precision >= 0.75 and recall >= 0.75
            and result["eligible_pair_count"] == 48
            and not result["semantic_verified"] and not result["production_approved"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    from src.core.embeddings import EmbeddingsManager

    entries, topics, reviews, topic_reviews, keys = fixture()
    model_id = "BAAI/bge-m3"
    start = time.perf_counter()
    encoder = EmbeddingsManager(provider="huggingface", model_name=model_id, device="cpu").embeddings
    result = propose_semantic_pairs(entries, topics, reviews, topic_reviews,
                                    lambda text: encoder.embed_documents([text])[0],
                                    model_id=model_id, min_similarity=0.65)
    metrics = evaluate(result, keys)
    report = {"schema": "cross-book-real-embedding-pilot-v1", "model": model_id,
              "scope": "authored_synthetic_sources_and_labels",
              "threshold": 0.65, "elapsed_seconds": time.perf_counter() - start,
              "candidate_audit_digest": result["audit_digest"], **metrics}
    args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return int(not report["passed"])


if __name__ == "__main__":
    raise SystemExit(main())
