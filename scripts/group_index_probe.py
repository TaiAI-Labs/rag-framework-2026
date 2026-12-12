"""The only schema change is an integer payload index in a fresh synthetic collection."""
import re
import time

from scripts.packed_server_state import ServerState

FIELD = "metadata.group"
SIZE = 100000
ARMS = ("absent", "integer")


def schema(client, name):
    fields = client.get_collection(name).payload_schema
    if not fields:
        return {"type": "absent", "points": 0}
    if set(fields) != {FIELD} or str(fields[FIELD].data_type) != "integer":
        raise ValueError("Unexpected payload schema")
    return {"type": "integer", "points": fields[FIELD].points}


def memory(group):
    # cgroup charges include the filesystem cache. Keep anonymous memory separate.
    stat = dict(s.split() for s in (group / "memory.stat").read_text().splitlines())
    return {"current": int((group / "memory.current").read_text()),
            "peak": int((group / "memory.peak").read_text()),
            "anon": int(stat["anon"]), "file": int(stat["file"])}


class GroupMonitor(ServerState):
    def sample(self, phase):
        super().sample(phase)
        row = self.report["samples"][-1]
        row["memory_bytes"] = memory(self.group)
        row["payload_schema"] = schema(self.client, self.name)
        self.begin()


class GroupProbe:
    def __init__(self, arm):
        if arm not in ARMS:
            raise ValueError("Unsupported payload arm")
        self.arm = arm
        self.rankings = []

    def prepare(self, client, name):
        from qdrant_client import models

        if not re.fullmatch(r"load_test_[0-9a-f]{32}", name):
            raise ValueError("Unexpected collection")
        if client.count(name, exact=True).count != 0 or schema(client, name)["type"] != "absent":
            raise ValueError("Requires an empty synthetic collection without payload indexes")
        monitor = GroupMonitor(client, name)
        self.result = {"arm": self.arm, "field": FIELD, "empty_bytes": memory(monitor.group),
                       "create_seconds": 0.0}
        if self.arm == "integer":
            start = time.perf_counter()
            result = client.create_payload_index(collection_name=name, field_name=FIELD,
                                                 field_schema=models.PayloadSchemaType.INTEGER, wait=True)
            self.result["create_seconds"] = time.perf_counter() - start
            if result.status != models.UpdateStatus.COMPLETED:
                raise ValueError("Index creation incomplete")
        if schema(client, name) != {"type": self.arm, "points": 0}:
            raise ValueError("Payload schema did not match requested arm")
        monitor.begin()
        return monitor

    def capture(self, rows):
        # Keep just the synthetic ordinals in request order, outside the request timers.
        # They travel only in the worker pipe and are never part of the report or logs.
        if len(rows) != 80:
            raise ValueError("Incomplete ranking capture")
        for sources in rows:
            if not all(re.fullmatch(r"doc-[0-9]{1,6}", item) for item in sources):
                raise ValueError("Unexpected synthetic source")
            self.rankings.append([int(item[4:]) for item in sources])

    def finish(self, store, client, name):
        if schema(client, name) != {"type": self.arm, "points": SIZE if self.arm == "integer" else 0}:
            raise ValueError("Unexpected payload coverage after reads")
        # Count after the timed workload. Check two ends, a typical group and a missing one.
        counts = [client.count(name, count_filter=store._native_filter({"group": g}), exact=True).count
                  for g in (0, 17, 99, 100)]
        if counts != [1000, 1000, 1000, 0]:
            raise ValueError("Wrong exact filtered counts")
        self.result["filtered_counts"] = counts
        return self.result


def validate_rankings(rankings):
    if len(rankings) != 7*80:
        raise ValueError("Missing ranking rows")
    for i, ids in enumerate(rankings):
        target = ((i % 80)*7919 + 17) % SIZE
        if (len(ids) != 5 or len(set(ids)) != 5 or target not in ids
                or any(type(x) is not int or not 0 <= x < SIZE or x % 100 != target % 100 for x in ids)):
            raise ValueError("Invalid top five, filter mismatch or target loss")


def ranking_comparison(left, right):
    """Measure exact order and membership separately from target recall."""
    validate_rankings(left)
    validate_rankings(right)
    pairs = list(zip(left, right, strict=True))
    return {"queries": len(pairs),
            "same_top1": sum(a[0] == b[0] for a, b in pairs),
            "same_order": sum(a == b for a, b in pairs),
            "same_set": sum(set(a) == set(b) for a, b in pairs),
            "common_slots": sum(len(set(a) & set(b)) for a, b in pairs),
            "same_target_rank": sum(a.index((i % 80 * 7919 + 17) % SIZE)
                                    == b.index((i % 80 * 7919 + 17) % SIZE)
                                    for i, (a, b) in enumerate(pairs))}
