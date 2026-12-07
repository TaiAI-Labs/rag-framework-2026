"""Bounded source-backed synthetic graph scale acceptance, RAM versus disk."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
import tracemalloc

from src.books.abstractive import generate_candidates
from src.books.claim_review_protocol import _digest
from src.books.book_graph_disk_query import DiskGraphSession
from src.books.book_graph_persistent_index import PersistentGraphStore
from src.books.book_knowledge_graph import prepare_book_graph
from src.core.book_intelligence import BookChapter


def fixture_scale(work_count, chapter_count):
    entries = []
    concepts = ["nguồn nước", "khu vực", "vắng mặt"]
    for w in range(1, work_count + 1):
        chapters, pairs = [], []
        for c in range(1, chapter_count + 1):
            sentences = [f"Nhóm {w} bảo vệ nguồn nước tại khu vực {c}.",
                         f"Khảo sát khu vực {c} của nhóm {w} có kết quả."]
            chapters.append(BookChapter(f"c{c}", f"Chương {c}", " ".join(sentences)))
            pairs.append({"source": f"C{c}.K2", "target": f"C{c}.K1"})
        def fake(request, cap):
            data = json.loads(request)["source_data"]
            return json.dumps({"claims": [
                {"text": data["text"][s["start"]:s["end"]], "evidence": [s["id"]]}
                for s in data["sentences"]]}, ensure_ascii=False)
        report = generate_candidates(chapters, fake, len, generator_id="synthetic-scale")
        work = {"work_id": f"scale-{w}", "title": f"Sách {w}", "edition": "v1",
                "source_url": f"local:scale-{w}", "rights_basis": "authored synthetic fixture"}
        entries.append({"chapters": chapters, "report": report, "work": work, "pairs": pairs})
    bundle = prepare_book_graph(entries, concepts)
    reviews = {}
    for entry, frozen in zip(entries, bundle["works"], strict=True):
        graph = frozen["bundle"]
        critical = graph["critical_bundle"]
        ids = [row["id"] for c in critical["claim_bundle"]["chapters"] for row in c["claims"]]
        def declarations(digest, labels):
            return [{"reviewer_id": name, "bundle_digest": digest, "labels": dict(labels)}
                    for name in ("synthetic-a", "synthetic-b")]
        reviews[entry["work"]["work_id"]] = {
            "claims": declarations(critical["claim_bundle"]["digest"], {k: "supported" for k in ids}),
            "roles": declarations(critical["digest"],
                                  {k: "thesis" if k.endswith(".K1") else "evidence" for k in ids}),
            "relations": declarations(graph["digest"], {p["id"]: "supports" for p in graph["pairs"]})}
    return entries, concepts, {"suite_digest": bundle["digest"], "reviews": reviews}


def run_case(works, chapters, count):
    args = fixture_scale(works, chapters)
    queries = [{"phrase": args[1][i % 3], "depth": i % 4,
                "limit": (1, 32, 128)[(i // 3) % 3],
                "work_id": None if i % 2 else f"scale-{1 + i % works}",
                "edition": "v1" if i % 5 else "missing"} for i in range(count)]
    with TemporaryDirectory() as root:
        store = PersistentGraphStore(Path(root) / "graph.db")
        start = perf_counter()
        digest = store.save("suite", *args)
        build = perf_counter() - start
        graph = store.load("suite", *args)
        assert graph["counts"]["nodes"] == works * chapters * 2
        assert graph["counts"]["edges"] == works * chapters
        timings, outputs = {}, []
        for name, open_session in (
            ("ram", lambda: store.open_session("suite", *args)),
            ("disk", lambda: DiskGraphSession(store, "suite", *args)),
        ):
            tracemalloc.start()
            try:
                start = perf_counter()
                with open_session() as session:
                    setup = perf_counter() - start
                    start = perf_counter()
                    # Compare full result digests without retaining all graph payloads.
                    outputs.append([_digest(session.retrieve(**q)) for q in queries])
                    elapsed = perf_counter() - start
                    _, peak = tracemalloc.get_traced_memory()
                timings[name] = {"setup_seconds": setup, "query_seconds": elapsed,
                                 "python_peak_bytes": peak}
            finally:
                tracemalloc.stop()
        mismatches = sum(a != b for a, b in zip(*outputs, strict=True))
        changed = fixture_scale(works, chapters)
        labels = changed[2]["reviews"]["scale-1"]["claims"][1]["labels"]
        labels.update({k: "uncertain" for k in labels})
        start = perf_counter()
        revision = store.save("suite", *changed, expected_digest=digest)
        update = perf_counter() - start
        assert revision != digest
        reopened = PersistentGraphStore(store.path)
        with reopened.open_session("suite", *changed) as ram, DiskGraphSession(
                reopened, "suite", *changed) as disk:
            q = dict(phrase="nguồn nước", depth=1, work_id="scale-1")
            assert ram.retrieve(**q) == disk.retrieve(**q)
            assert not disk.retrieve(**q)["nodes"]
        if mismatches:
            raise RuntimeError("Scale graph parity failed")
        return {"works": works, "chapters_per_work": chapters, "nodes": graph["counts"]["nodes"],
                "edges": graph["counts"]["edges"], "queries": count, "mismatches": mismatches,
                "build_seconds": build, "update_seconds": update, "timings": timings,
                "scope": "authored_synthetic_sources_and_labels"}


def main():
    for case in ((4, 8, 240), (8, 16, 1000)):
        print(json.dumps(run_case(*case)), flush=True)


if __name__ == "__main__":
    main()
