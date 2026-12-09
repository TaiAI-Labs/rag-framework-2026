"""Independent scan reference for synthetic structural acceptance."""
from hashlib import sha256
import json


def fixture(n):
    nodes = [{"id": f"n{i:04d}", "work": "w" + str(i % 3),
              "edition": "v" + str(i % 2), "text": f"Node {i}"} for i in range(n)]
    links = [(i, (i+1) % n) for i in range(n)] + [(i, (i+6) % n) for i in range(n)]
    edges = [{"id": f"e{i}", "source": nodes[a]["id"], "target": nodes[b]["id"],
              "relation": "link"} for i, (a, b) in enumerate(links)]
    hits = [{"phrase": "common", "id": node["id"]} for node in nodes]
    hits += [{"phrase": "rare", "id": nodes[i]["id"]} for i in range(0, n, 97)]
    return {"nodes": nodes[::-1], "edges": edges[::-1], "hits": hits[::-1]}


def cases():
    return [dict(phrase=p, work=w, edition=e, depth=d, limit=k)
            for d in range(4) for k in (1, 32, 128)
            for p, w, e in (("rare", None, None), ("common", "w1", "v0"),
                            ("rare", "w0", None), ("common", None, "v1"),
                            ("missing", None, None))]


def reference(graph, *, phrase, work=None, edition=None, depth=1, limit=32):
    by_id = {n["id"]: n for n in graph["nodes"]
             if (work is None or n["work"] == work)
             and (edition is None or n["edition"] == edition)}
    levels = {h["id"]: 0 for h in graph["hits"]
              if h["phrase"] == phrase and h["id"] in by_id}
    for distance in range(1, depth + 1):
        discovered = set()
        for edge in graph["edges"]:
            a, b = edge["source"], edge["target"]
            if a in by_id and b in by_id:
                if levels.get(a) == distance - 1 and b not in levels:
                    discovered.add(b)
                if levels.get(b) == distance - 1 and a not in levels:
                    discovered.add(a)
        levels.update({key: distance for key in discovered})
    ids = sorted(levels, key=lambda key: (levels[key], key))[:limit]
    keep = set(ids)
    canonical = json.dumps(graph, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                           allow_nan=False)
    return {"digest": sha256(canonical.encode("utf-8")).hexdigest(),
            "nodes": [by_id[key] for key in ids],
            "edges": [e for e in graph["edges"] if e["source"] in keep and e["target"] in keep],
            "omitted_node_count": len(levels) - len(ids),
            "scope": "literal_structural_navigation_only",
            "semantic_verified": False, "production_approved": False}
