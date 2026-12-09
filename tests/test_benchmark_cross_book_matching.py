from scripts.benchmark_cross_book_matching import CORPUS, evaluate, fixture
from src.books.cross_book_semantic_matching import propose_semantic_pairs


def test_authored_fixture_and_perfect_candidate_metrics():
    entries, topics, claims, reviews, keys = fixture()
    lookup = {text: key for rows in CORPUS
              for key, text in rows}
    vocabulary = sorted(set(keys.values()))

    def encoder(text):
        return [float(key == lookup[text]) for key in vocabulary]

    result = propose_semantic_pairs(entries, topics, claims, reviews, encoder,
                                    model_id="synthetic")
    metrics = evaluate(result, keys)
    assert metrics["expected"] == metrics["hits"] == 12
    assert metrics["passed"]


def test_empty_candidates_fail_quality_gate():
    *_, keys = fixture()
    result = {"pairs": [], "eligible_pair_count": 48,
              "semantic_verified": False, "production_approved": False}
    assert not evaluate(result, keys)["passed"]
