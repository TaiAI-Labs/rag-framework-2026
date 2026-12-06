"""Experimental lexical subject-anchor NLI comparator, not entity parsing.

Use distinctive nonnumeric token overlap to identify one literal clause.
No label-informed routing, threshold tuning, invented logits, or production use.
"""
from collections import Counter
import re
import unicodedata

from src.core.nli_clause_diagnostic import plan_clause_views
from src.core.nli_evidence_pilot import LABELS, MIN_MARGIN, decide

# Exclude common function words, negation, modality, numeric words and units.
# Fixed generic Vietnamese/English vocabulary, not names from the fixtures.
_STOP = frozenset("""
a an the and or of in on to for from is are was were be been has have had
not no never may might must should could can only if unless more less than
one two three four five six seven eight nine ten hundred thousand million
percent kg g mg ml km cm mm m usd vnd day days hour hours minute minutes
second seconds year years week weeks month months
và hoặc của là có được bị cho từ đến tại trong trên dưới với về khi thì
đã đang sẽ vẫn cũng mọi mỗi một những các này đó ấy không chưa chẳng
chỉ nếu phải cần nên thể khả năng ít nhất tối đa thiểu quá bằng hơn
hai ba bốn tư năm sáu bảy tám chín mười mươi trăm nghìn ngàn triệu tỷ
lẻ linh mốt lăm phần kg gam gram lít ml km cm mm mét giây phút giờ
ngày tuần tháng đồng tiền độ c bar
""".split())


def anchor_terms(text):
    if not isinstance(text, str):
        raise ValueError("Invalid anchor text")
    text = unicodedata.normalize("NFC", text).casefold()
    return set(re.findall(r"[^\W\d_]+", text)) - _STOP


def select_anchor(clauses, hypothesis):
    """One uniquely best clause with >=2 distinctive shared tokens.

    Terms shared by all or multiple clauses cannot identify the subject.
    This is a lexical proxy: synonyms and predicates may still mislead it.
    """
    if not 1 <= len(clauses) <= 4:
        raise ValueError("Invalid anchor clause count")
    if len(clauses) == 1:
        return 0, (0,)
    terms = [anchor_terms(c) for c in clauses]
    h = anchor_terms(hypothesis)
    df = Counter(t for row in terms for t in row)
    scores = tuple(sum(df[t] == 1 for t in row & h) for row in terms)
    best = max(scores)
    return (scores.index(best) if best >= 2 and scores.count(best) == 1 else None), scores


def anchored_decision(clauses, hypothesis, full, local):
    full_label, full_accepted, full_margin = decide(full)
    if len(clauses) == 1:
        if local:
            raise ValueError("Single clause must reuse full score")
        return {"predicted": full_label, "accepted": full_accepted,
                "anchor_index": 1, "anchor_scores": [0], "reason": "single_clause"}
    if len(local) != len(clauses):
        raise ValueError("Incomplete anchor logits")
    # Validate every observed score even when no anchor is selected.
    decisions = [decide(row) for row in local]
    index, scores = select_anchor(clauses, hypothesis)
    if index is None:
        return {"predicted": full_label, "accepted": False, "anchor_index": None,
                "anchor_scores": list(scores), "reason": "ambiguous_anchor"}
    label, accepted, _ = decisions[index]
    veto = full_label == "contradiction" and full_margin >= MIN_MARGIN
    return {"predicted": label, "accepted": accepted and not veto,
            "anchor_index": index + 1, "anchor_scores": list(scores),
            "reason": "full_contradiction_veto" if veto else "unique_lexical_anchor"}


def evaluate_anchors(cases, full_predictions, clause_predictions, *, minimum):
    """Evaluate raw anchored classification and selective acceptance separately."""
    if (type(minimum) is not int or minimum < 1
            or not 1 <= len(cases) <= 36
            or not len(cases) == len(full_predictions) == len(clause_predictions)
            or len({c["id"] for c in cases}) != len(cases)):
        raise ValueError("Invalid anchor evaluation")
    counts = Counter(c["label"] for c in cases)
    if set(counts) != set(LABELS) or any(n < minimum for n in counts.values()):
        raise ValueError("Incomplete anchor label coverage")
    plan, extra = plan_clause_views(cases)
    correct = dict.fromkeys(LABELS, 0)
    base_true = base_false = true = false = ambiguous = 0
    rows = []
    for c, clauses, full, local in zip(cases, plan, full_predictions, clause_predictions, strict=True):
        _, full_accepted, _ = decide(full)
        row = anchored_decision(clauses, c["hypothesis"], full, local)
        gold = c["label"]
        positive = gold == "entailment"
        correct[gold] += row["predicted"] == gold
        base_true += full_accepted and positive
        base_false += full_accepted and not positive
        true += row["accepted"] and positive
        false += row["accepted"] and not positive
        ambiguous += row["anchor_index"] is None
        rows.append({"id": c["id"], "expected": gold, **row})
    checks = {"per_label_minimum": all(v >= minimum for v in correct.values()),
              "accepted_entailment_minimum": true >= minimum,
              "false_entailment_zero": false == 0}
    return {"scope": "lexical_subject_anchor_nli_diagnostic",
            "per_label_correct": correct, "correct": sum(correct.values()), "total": len(cases),
            "accepted_entailment": true, "false_entailment": false,
            "baseline_accepted_entailment": base_true, "baseline_false_entailment": base_false,
            "ambiguous_anchors": ambiguous, "extra_scored_pairs": extra,
            "checks": checks, "passed": all(checks.values()), "rows": rows,
            "semantic_verified": False, "production_approved": False}
