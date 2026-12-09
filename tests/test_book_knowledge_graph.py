from dataclasses import asdict
import json

import pytest

from scripts.book_knowledge_graph import main
from src.books.abstractive import generate_candidates
from src.books.book_knowledge_graph import build_book_graph, prepare_book_graph
from src.core.book_intelligence import BookChapter


def fixture():
    entries = []
    for i in (1, 2):
        sentences = [f"Nhóm {i} bảo vệ nguồn nước.", f"Khảo sát khu vực {i} có kết quả."]
        chapters = [BookChapter("a", "Nguồn nước", " ".join(sentences))]
        def fake(request, cap):
            return json.dumps({"claims": [{"text": s, "evidence": [j]}
                                         for j, s in enumerate(sentences, 1)]}, ensure_ascii=False)
        report = generate_candidates(chapters, fake, len, generator_id="synthetic")
        work = {"work_id": f"fixture-{i}", "title": f"Sách {i}", "edition": "v1",
                "source_url": f"local:fixture-{i}", "rights_basis": "authored synthetic fixture"}
        entries.append({"chapters": chapters, "report": report, "work": work,
                        "pairs": [{"source": "C1.K2", "target": "C1.K1"}]})
    concepts = ["nguồn nước", "khu vực", "vắng mặt"]
    bundle = prepare_book_graph(entries, concepts)
    reviews = {}
    for entry, frozen in zip(entries, bundle["works"], strict=True):
        graph = frozen["bundle"]
        critical = graph["critical_bundle"]
        def declarations(digest, labels):
            return [{"reviewer_id": n, "bundle_digest": digest, "labels": dict(labels)}
                    for n in ("a", "b")]
        reviews[entry["work"]["work_id"]] = {
            "claims": declarations(critical["claim_bundle"]["digest"],
                                   {"C1.K1": "supported", "C1.K2": "supported"}),
            "roles": declarations(critical["digest"], {"C1.K1": "thesis", "C1.K2": "evidence"}),
            "relations": declarations(graph["digest"], {"R1": "supports"})}
    return entries, concepts, {"suite_digest": bundle["digest"], "reviews": reviews}


def test_namespaced_nodes_edges_and_exact_concepts():
    entries, concepts, envelope = fixture()
    result = build_book_graph(entries, concepts, envelope)
    assert result["counts"]["nodes"] == 4 and result["counts"]["edges"] == 2
    assert {n["id"] for n in result["nodes"]} == {
        "W1.C1.K1", "W1.C1.K2", "W2.C1.K1", "W2.C1.K2"}
    assert all(e["source"].split(".")[0] == e["target"].split(".")[0] for e in result["edges"])
    assert [c["shared_literal_phrase"] for c in result["concept_index"]] == [True, True, False]
    for n in result["nodes"]:
        original = entries[int(n["namespace"][1:])-1]["chapters"][0].text
        for e in n["evidence"]:
            assert original[e["start"]:e["end"]] == e["text"]
    assert not result["cross_work_semantic_relations_inferred"]
    assert not result["production_approved"] and not result["semantic_verified"]
    assert result == build_book_graph(entries, concepts, envelope)


def test_excluded_work_nodes_never_reintroduced():
    entries, concepts, envelope = fixture()
    envelope["reviews"]["fixture-2"]["claims"][1]["labels"] = {
        "C1.K1": "uncertain", "C1.K2": "uncertain"}
    result = build_book_graph(entries, concepts, envelope)
    assert result["counts"]["nodes"] == 2 and result["counts"]["edges"] == 1
    assert not any(c["shared_literal_phrase"] for c in result["concept_index"])
    assert result["works"][1]["omissions"]["risk_or_review_excluded_ids"] == [
        "W2.C1.K1", "W2.C1.K2"]
    assert result["pair_ledger"][1]["status"] == "endpoint_not_in_outline"


@pytest.mark.parametrize("damage", ["duplicate_work", "duplicate_source", "profile", "no_concepts"])
def test_invalid_suite_rejected(damage):
    entries, concepts, _ = fixture()
    profile = "standard"
    if damage == "duplicate_work":
        entries[1]["work"]["work_id"] = "FIXTURE-1"
    elif damage == "duplicate_source":
        entries[1]["chapters"] = entries[0]["chapters"]
        entries[1]["report"] = entries[0]["report"]
    elif damage == "profile":
        profile = "comprehensive"
    else:
        concepts = []
    with pytest.raises(ValueError):
        prepare_book_graph(entries, concepts, profile=profile)


@pytest.mark.parametrize("damage", ["stale", "missing_work", "missing_role", "missing_relation"])
def test_preflight_all_reviews_before_assembly(monkeypatch, damage):
    entries, concepts, envelope = fixture()
    if damage == "stale":
        envelope["suite_digest"] = "old"
    elif damage == "missing_work":
        envelope["reviews"].pop("fixture-2")
    elif damage == "missing_role":
        envelope["reviews"]["fixture-2"]["roles"][1]["labels"].pop("C1.K1")
    else:
        envelope["reviews"]["fixture-2"]["relations"][1]["labels"].pop("R1")
    monkeypatch.setattr("src.books.book_knowledge_graph.build_argument_map",
                        lambda *a, **kw: pytest.fail("assembly before preflight"))
    with pytest.raises(ValueError):
        build_book_graph(entries, concepts, envelope)


def test_private_cli(monkeypatch, tmp_path):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    entries, concepts, envelope = fixture()
    works = []
    for entry in entries:
        report = dict(entry["report"])
        report["windows"] = [{**w, "claims": [asdict(c) for c in w["claims"]]} for w in report["windows"]]
        works.append({**entry, "chapters": [asdict(c) for c in entry["chapters"]], "report": report})
    source = tmp_path / "source.json"
    source.write_text(json.dumps({"works": works, "concepts": concepts}), encoding="utf-8")
    labels = tmp_path / "reviews.json"
    labels.write_text(json.dumps(envelope), encoding="utf-8")
    frozen, out = tmp_path / "bundle.json", tmp_path / "graph.json"
    main(["prepare", "--input", str(source), "--out", str(frozen)])
    assert json.loads(frozen.read_text())["digest"] == envelope["suite_digest"]
    args = ["build", "--input", str(source), "--reviews", str(labels), "--out", str(out)]
    main(args)
    assert json.loads(out.read_text())["counts"]["nodes"] == 4
    with pytest.raises(FileExistsError):
        main(args)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    with pytest.raises(RuntimeError, match="disabled"):
        main(args)
