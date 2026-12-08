"""Finite-language decoder for extractive sentence selection, not free prose."""
from itertools import combinations
import json


MAX_SOURCE_IDS = 16
MAX_SELECTED_IDS = 3


class SelectionLanguage:
    """Compile legal canonical token sequences, including mandatory EOS."""

    def __init__(self, tokenizer, ids, cap, output_limit, *, safe_payload=None):
        if (not isinstance(ids, (list, tuple)) or not 1 <= len(ids) <= MAX_SOURCE_IDS
                or any(type(i) is not int or not 1 <= i <= 512 for i in ids)
                or list(ids) != sorted(set(ids))
                or type(cap) is not int or not 1 <= cap <= MAX_SELECTED_IDS
                or type(output_limit) is not int or not 1 <= output_limit <= 1024):
            raise ValueError("Invalid constrained selection budget or IDs")
        eos = tokenizer.eos_token_id
        if type(eos) is not int or eos < 0:
            raise ValueError("Invalid selection EOS")
        special = set(tokenizer.all_special_ids) | {eos}
        self.eos = eos
        self._edges = {}
        self._complete = {}
        if safe_payload is not None:
            data = json.loads(safe_payload)
            if (data["max_claims"] != cap
                    or [row["id"] for row in data["source_sentences"]] != list(ids)):
                raise ValueError("Selection language source mismatch")
        self.excluded_overbudget = 0
        self.excluded_duplicate_text = 0
        texts = ({row["id"]: row["text"].strip() for row in data["source_sentences"]}
                 if safe_payload is not None else {})
        for n in range(1, min(cap, len(ids)) + 1):
            for selected in combinations(ids, n):
                if safe_payload is not None:
                    # Reject duplicate claims before inference, as the final parser does.
                    if len({texts[i] for i in selected}) != n:
                        self.excluded_duplicate_text += 1
                        continue
                    rendered = render_selected_claims(safe_payload, selected)
                    rendered_tokens = tokenizer.encode(rendered, add_special_tokens=False, truncation=False)
                    if not rendered_tokens:
                        raise ValueError("Invalid rendered selection tokenization")
                    if len(rendered_tokens) > output_limit:
                        self.excluded_overbudget += 1
                        continue
                canonical = json.dumps({"ids": selected}, separators=(",", ":"))
                tokens = tuple(tokenizer.encode(canonical, add_special_tokens=False, truncation=False))
                if (not tokens or any(type(t) is not int or t < 0 or t in special for t in tokens)
                        or len(tokens) + 1 > output_limit
                        or tokenizer.decode(list(tokens), skip_special_tokens=False,
                                            clean_up_tokenization_spaces=False) != canonical):
                    raise ValueError("Selection language cannot fit tokenizer or output budget")
                full = tokens + (eos,)
                if full in self._complete:
                    raise ValueError("Ambiguous selection tokenization")
                self._complete[full] = selected
                for index, token in enumerate(full):
                    self._edges.setdefault(full[:index], set()).add(token)
        if not self._complete:
            raise ValueError("No complete safe selection fits output budget")
        self.max_tokens = max(map(len, self._complete))

    def allowed(self, prefix):
        if any(type(t) is not int for t in prefix):
            raise ValueError("Invalid constrained prefix type")
        edges = self._edges.get(tuple(prefix))
        if not edges:
            raise ValueError("Invalid or finished constrained prefix")
        return sorted(edges)

    def finish(self, tokens):
        if any(type(t) is not int for t in tokens):
            raise ValueError("Invalid constrained token type")
        result = self._complete.get(tuple(tokens))
        if result is None:
            raise ValueError("Incomplete or illegal constrained selection")
        return result


def render_selected_claims(safe_payload, selected):
    """Serialize exact excerpts from the already quarantined payload."""
    source = json.loads(safe_payload)
    rows = {row["id"]: row["text"] for row in source["source_sentences"]}
    if (not isinstance(selected, (tuple, list)) or not selected
            or any(type(i) is not int or i not in rows for i in selected)
            or list(selected) != sorted(set(selected))
            or len(selected) > min(source["max_claims"], MAX_SELECTED_IDS)):
        raise ValueError("Invalid constrained source selection")
    return json.dumps({"claims": [{"text": rows[i], "evidence": [i]} for i in selected]},
                      ensure_ascii=False, separators=(",", ":"))
