"""CI-only reversible API image replacement on disposable synthetic data."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import tempfile
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


PROBE = r"""
import json, os, sqlite3
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import quote

def request(path, body=None):
    req = Request("http://qdrant:6333" + path,
                  headers={"api-key": os.environ["QDRANT_API_KEY"],
                           "Content-Type": "application/json"},
                  data=json.dumps(body).encode() if body is not None else None)
    with urlopen(req, timeout=30) as response:
        return json.load(response)["result"]

collections = {}
for row in request("/collections")["collections"]:
    name = row["name"]
    base = "/collections/" + quote(name, safe="")
    count = request(base + "/points/count", {"exact": True})["count"]
    assert count <= 128
    result = request(base + "/points/scroll",
                     {"limit": 128, "with_payload": True, "with_vector": True})
    assert result["next_page_offset"] is None and len(result["points"]) == count
    points = {str(point["id"]): {"payload": point["payload"], "vector": point["vector"]}
              for point in result["points"]}
    assert len(points) == count
    collections[name] = points
journal = Path("/app/data/index-journal.sqlite3")
assert journal.is_file()
with sqlite3.connect(journal.as_uri() + "?mode=ro", uri=True) as db:
    assert db.execute("PRAGMA quick_check").fetchone() == ("ok",)
    assert db.execute("SELECT COUNT(*) FROM tx").fetchone() == (0,)
    assert db.execute("SELECT COUNT(*) FROM undo").fetchone() == (0,)
print(json.dumps({"collections": collections, "journal_clean": True,
                  "uid": os.getuid()}, sort_keys=True, allow_nan=False))
"""


def run(args, env=None, capture=False, stdin=None):
    return subprocess.run(args, env=env, input=stdin, text=True, check=True,
                          stdout=subprocess.PIPE if capture else None,
                          timeout=900).stdout


def fingerprint(snapshot):
    raw = json.dumps(snapshot, sort_keys=True, separators=(",", ":"),
                     ensure_ascii=False, allow_nan=False).encode()
    return hashlib.sha256(raw).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", required=True)
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if (os.environ.get("GITHUB_ACTIONS") != "true"
            or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted"):
        raise RuntimeError("Disposable hosted CI only")
    env = {k: v for k, v in os.environ.items()
           if not k.endswith(("_API_KEY", "_TOKEN", "_SECRET_KEY", "_PASSWORD"))
           and k not in ("API_KEYS", "API_READ_KEYS", "API_WRITE_KEYS")}
    for key in ("API_KEYS", "API_READ_KEYS", "QDRANT_API_KEY"):
        env[key] = secrets.token_urlsafe(32)
        print("::add-mask::" + env[key], flush=True)
    env.update(DEFAULT_EMBEDDING_PROVIDER="huggingface",
               DEFAULT_EMBEDDING_MODEL="sentence-transformers/all-MiniLM-L6-v2",
               DOCKER_DEFAULT_VECTOR_STORE="qdrant", DOCKER_COLLECTION_NAME="rollback_ci",
               DOCKER_QDRANT_URL="http://qdrant:6333",
               DOCKER_REDIS_URL="redis://redis:6379/0",
               ENABLE_DOCUMENT_CARDS="false", ENABLE_RERANKING="false",
               ENABLE_GRAPH="false", ENABLE_CACHE="false", RAG_API_PORT="8000")
    images = {key: run(["docker", "image", "inspect", "--format", "{{.Id}}", value],
                       capture=True).strip()
              for key, value in (("debian", args.baseline), ("ubuntu", args.candidate))}
    assert images["debian"] != images["ubuntu"]
    report = {"schema": 1, "scope": "synthetic_api_image_switch",
              "images": images, "phases": [], "passed": False,
              "production_approved": False}
    baseline_text = "Rollback synthetic baseline: the blue heron nests beside the river."
    candidate_text = "Rollback synthetic candidate: the red fox sleeps near the orchard."
    final_text = "Rollback synthetic final: the green turtle swims in the pond."
    with tempfile.TemporaryDirectory(prefix="rag-image-switch-") as directory:
        work = Path(directory)
        shutil.copyfile("docker-compose.yml", work / "docker-compose.yml")
        for name in ("data", "logs"):
            (work / name).mkdir()
        run(["sudo", "chown", "10001:10001", str(work / "data"), str(work / "logs")])
        compose = ["docker", "compose", "--env-file", "/dev/null",
                   "--project-name", "rag-rollback-ci", "--project-directory", directory,
                   "-f", str(work / "docker-compose.yml")]

        def dc(*parts, capture=False, stdin=None):
            return run(compose + list(parts), env=env, capture=capture, stdin=stdin)

        def api(path, expected=200, method="GET", key="API_READ_KEYS", body=None):
            headers = {"Content-Type": "application/json"}
            if key:
                headers["X-API-Key"] = env[key]
            request = Request("http://127.0.0.1:8000" + path, headers=headers,
                              method=method, data=json.dumps(body).encode() if body is not None else None)
            try:
                with urlopen(request, timeout=120) as response:
                    status, result = response.status, response.read()
            except HTTPError as exc:
                status, result = exc.code, exc.read()
            assert status == expected, (path, status, expected)
            return json.loads(result)

        def auth():
            api("/ready", key=None)
            api("/documents", expected=401, key=None)
            api("/documents", expected=403, method="POST", body={"texts": ["forbidden"]})

        def write(text, source):
            result = api("/documents", method="POST", key="API_KEYS",
                         body={"texts": [text], "metadatas": [{"source": source}]})
            assert result["status"] == "success" and result["count"] == 1

        def search(text, query):
            result = api("/search?" + urlencode({"query": query, "k": 5}), method="POST")
            assert any(row["content"] == text for row in result["results"])

        def service(name):
            value = dc("ps", "-q", name, capture=True).strip()
            assert value
            return value

        def switch(name, initial=False):
            run(["docker", "tag", images[name], "ultimate-rag:local"])
            if initial:
                dc("up", "-d", "--no-build", "--wait", "--wait-timeout", "600")
            else:
                dc("up", "-d", "--no-build", "--no-deps", "--force-recreate",
                   "--wait", "--wait-timeout", "600", "rag-api")
            cid = service("rag-api")
            actual = run(["docker", "inspect", "--format", "{{.Image}}", cid], capture=True).strip()
            assert actual == images[name]
            assert run(["docker", "inspect", "--format", "{{.HostConfig.ReadonlyRootfs}}", cid],
                       capture=True).strip() == "true"
            auth()
            return cid

        def state(label):
            snapshot = json.loads(dc("exec", "-T", "rag-api", "python", "-",
                                     capture=True, stdin=PROBE))
            assert snapshot["uid"] == 10001 and snapshot["journal_clean"]
            assert "rollback_ci" in snapshot["collections"]
            report["phases"].append({"phase": label, "sha256": fingerprint(snapshot),
                                     "counts": {name: len(rows) for name, rows
                                                in snapshot["collections"].items()},
                                     "journal_clean": True})
            return snapshot

        def extend(old, new):
            assert old["collections"].keys() == new["collections"].keys()
            for name, rows in old["collections"].items():
                assert all(new["collections"][name].get(key) == value for key, value in rows.items())
            assert len(new["collections"]["rollback_ci"]) == len(old["collections"]["rollback_ci"]) + 1

        try:
            first = switch("debian", initial=True)
            dependencies = (service("qdrant"), service("redis"))
            write(baseline_text, "rollback-baseline.md")
            search(baseline_text, "blue heron river")
            old = state("debian_seed")
            assert len(old["collections"]["rollback_ci"]) == 1
            second = switch("ubuntu")
            assert second != first and dependencies == (service("qdrant"), service("redis"))
            search(baseline_text, "blue heron river")
            assert state("ubuntu_read_existing") == old
            write(candidate_text, "rollback-candidate.md")
            search(baseline_text, "blue heron river")
            search(candidate_text, "red fox orchard")
            updated = state("ubuntu_write")
            extend(old, updated)
            third = switch("debian")
            assert third not in (first, second) and dependencies == (service("qdrant"), service("redis"))
            search(baseline_text, "blue heron river")
            search(candidate_text, "red fox orchard")
            assert state("debian_rollback_read") == updated
            write(final_text, "rollback-final.md")
            for text, query in ((baseline_text, "blue heron river"),
                                (candidate_text, "red fox orchard"),
                                (final_text, "green turtle pond")):
                search(text, query)
            extend(updated, state("debian_rollback_write"))
            assert dependencies == (service("qdrant"), service("redis"))
            report.update(passed=True, dependency_containers_unchanged=True,
                          image_replacements=2, verified_documents=3)
        finally:
            try:
                dc("down", "-v", "--remove-orphans")
            except BaseException:
                report["passed"] = False
                raise
            finally:
                args.out.write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
                print(json.dumps(report, indent=2), flush=True)
                # Temp directory has container-owned files; restore host ownership for cleanup.
                run(["sudo", "chown", "-R", f"{os.getuid()}:{os.getgid()}", directory])
    return int(not report["passed"])


if __name__ == "__main__":
    raise SystemExit(main())
