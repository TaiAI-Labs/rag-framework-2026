from dataclasses import asdict
import json

import pytest

from scripts.book_argument_map import main
from src.books.abstractive import generate_candidates
from src.books.argument_map import build_argument_map, prepare_argument_map
from src.books.claim_review_protocol import prepare_claim_review
from src.books.critical_review import prepare_critical_review
from src.core.book_intelligence import BookChapter


WORK = {"work_id": "fixture", "title": "Sách", "edition": "v1",
        "source_url": "local:fixture", "rights_basis": "authored fixture"}


def fixture():
    sentences = ["Cần bảo vệ nguồn nước.", "Khảo sát nguồn nước ghi nhận kết quả.",
                 "Dữ liệu chỉ gồm một mùa.", "Có thể mở rộng khảo sát."]
    chapters = [BookChapter("a", "Nước", " ".join(sentences))]
    def fake(request, cap):
        return json.dumps({"claims": [{"text": text, "evidence": [i]}
                                     for i, text in enumerate(sentences, 1)]}, ensure_ascii=False)
    report = generate_candidates(chapters, fake, len, generator_id="synthetic")
    ids = [f"C1.K{i}" for i in range(1, 5)]
    def reviews(bundle, values, names):
        return [{"reviewer_id": n, "bundle_digest": bundle["digest"],
                 "labels": dict(zip(ids, values, strict=True))} for n in names]
    claim = reviews(prepare_claim_review(chapters, report, WORK),
                    ("supported", "supported", "supported", "uncertain"), ("a", "b"))
    roles = reviews(prepare_critical_review(chapters, report, WORK),
                    ("thesis", "evidence", "source_stated_limitation", "argument"), ("c", "d"))
    pairs = [{"source": ids[i], "target": ids[j]} for i, j in ((1, 0), (2, 0), (3, 0), (0, 1), (1, 2))]
    concepts = ["nguồn nước", "nước", "mở rộng", "nguồn"]
    bundle = prepare_argument_map(chapters, report, WORK, pairs, concepts)
    labels = dict(zip((f"R{i}" for i in range(1, 6)),
                      ("supports", "qualifies", "elaborates", "none", "challenges"), strict=True))
    rel = [{"reviewer_id": n, "bundle_digest": bundle["digest"], "labels": dict(labels)}
           for n in ("e", "f")]
    rel[1]["labels"]["R5"] = "uncertain"
    return chapters, report, WORK, claim, roles, pairs, concepts, rel


def test_reviewed_edges_and_exact_concept_offsets():
    args = fixture()
    result = build_argument_map(*args)
    assert result["node_count"] == 3 and result["edge_count"] == 2
    assert result["pair_status_counts"] == {"included": 2, "endpoint_not_in_outline": 1,
                                           "unresolved_relation": 1, "no_relation_declared": 1}
    assert [edge["relation"] for edge in result["edges"]] == ["supports", "qualifies"]
    nodes = {row["id"]: row for row in result["nodes"]}
    for concept in result["concept_index"]:
        for hit in concept["hits"]:
            assert nodes[hit["claim_id"]]["text"][hit["start"]:hit["end"]] == concept["phrase"]
    assert [row["claim_count"] for row in result["concept_index"]] == [2, 2, 0, 2]
    for row in nodes.values():
        for e in row["evidence"]:
            assert args[0][0].text[e["start"]:e["end"]] == e["text"]
    assert not result["all_possible_pairs_reviewed"]
    assert not result["semantic_verified"] and not result["production_approved"]
    assert result == build_argument_map(*args)


def test_role_disagreement_removes_incident_edges():
    args = fixture()
    args[4][1]["labels"]["C1.K2"] = "other"
    result = build_argument_map(*args)
    assert result["node_count"] == 2 and result["edge_count"] == 1
    assert all("C1.K2" not in (e["source"], e["target"]) for e in result["edges"])


def test_all_claims_excluded_preserves_pair_ledger():
    args = fixture()
    args[3][1]["labels"] = dict.fromkeys(args[3][1]["labels"], "uncertain")
    result = build_argument_map(*args)
    assert result["node_count"] == result["edge_count"] == 0
    assert result["pair_status_counts"]["endpoint_not_in_outline"] == 5
    assert all(not c["hits"] for c in result["concept_index"])


@pytest.mark.parametrize("damage", ["self", "unknown", "duplicate", "too_many", "duplicate_concept"])
def test_invalid_proposals(damage):
    chapters, report, work, _, _, pairs, concepts, _ = fixture()
    if damage == "self":
        pairs[0]["target"] = pairs[0]["source"]
    elif damage == "unknown":
        pairs[0]["source"] = "C9.K9"
    elif damage == "duplicate":
        pairs.append(dict(pairs[0]))
    elif damage == "too_many":
        pairs.extend([dict(pairs[0])] * 256)
    else:
        concepts.append("NGUỒN NƯỚC")
    with pytest.raises(ValueError):
        prepare_argument_map(chapters, report, work, pairs, concepts)


@pytest.mark.parametrize("damage", ["stale", "missing", "unknown", "same_reader", "changed_proposals"])
def test_invalid_relation_review(damage):
    args = fixture()
    if damage == "stale":
        args[-1][0]["bundle_digest"] = "old"
    elif damage == "missing":
        args[-1][0]["labels"].pop("R1")
    elif damage == "unknown":
        args[-1][0]["labels"]["R1"] = "proves"
    elif damage == "same_reader":
        args[-1][1]["reviewer_id"] = "Ｅ"
    else:
        args[6].append("khảo sát")
    with pytest.raises(ValueError):
        build_argument_map(*args)


def test_private_cli_roundtrip(monkeypatch, tmp_path):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    chapters, report, work, claims, roles, pairs, concepts, relations = fixture()
    def save(name, value):
        path = tmp_path / (name + ".json")
        path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        return str(path)
    payload = dict(report)
    payload["windows"] = [{**w, "claims": [asdict(c) for c in w["claims"]]} for w in report["windows"]]
    source = save("source", {"work": work, "chapters": [asdict(c) for c in chapters], "report": payload})
    proposals = save("proposals", {"pairs": pairs, "concepts": concepts})
    args = ["--input", source, "--proposals", proposals]
    bundle = tmp_path / "bundle.json"
    main(["prepare", *args, "--out", str(bundle)])
    assert json.loads(bundle.read_text())["digest"] == relations[0]["bundle_digest"]
    cmd = ["assemble", *args]
    for name, row in zip(("review-a", "review-b", "role-a", "role-b", "relation-a", "relation-b"),
                         claims + roles + relations, strict=True):
        cmd += ["--" + name, save(name, row)]
    out = tmp_path / "graph.json"
    cmd += ["--out", str(out)]
    main(cmd)
    assert json.loads(out.read_text())["edge_count"] == 2
    with pytest.raises(FileExistsError):
        main(cmd)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    with pytest.raises(RuntimeError, match="disabled"):
        main(cmd)
