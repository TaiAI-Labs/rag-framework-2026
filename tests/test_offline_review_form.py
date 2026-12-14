"""Only synthetic authored fixtures enter the offline form tests."""
import base64
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess

import pytest

from scripts.book_real_suite import main
from scripts.book_review_form import render_review_form
from src.books.review_handoff import assemble_reviewer_files, reviewer_template
from tests.test_book_real_suite import fixture
from tests.test_private_output import assert_private


@pytest.fixture
def prepared(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    entries, _, _ = fixture()
    source = tmp_path / "source.json"
    source.write_text(json.dumps({"works": entries}, default=asdict), encoding="utf-8")
    bundle = tmp_path / "bundle.json"
    main(["prepare", "--input", str(source), "--out", str(bundle)])
    args = ["form", "--input", str(source), "--bundle", str(bundle)]
    return entries, bundle, args


def test_forms_are_bound_and_private_without_embedding_source(prepared, tmp_path):
    entries, bundle, args = prepared
    for reader, other in [("a", "b"), ("b", "a")]:
        out = tmp_path / f"{reader}.html"
        cli = [*args, "--reader", reader, "--out", str(out)]
        main(cli)
        assert_private(out)
        page = out.read_text(encoding="utf-8")
        assert page == render_review_form(entries, bundle, reader).decode("utf-8")
        assert f"reader-{reader}" in page and f"reader-{other}" not in page
        assert hashlib.sha256(bundle.read_bytes()).hexdigest() in page
        assert not re.search(r"__[A-Z_]+__", page)
        for entry in entries:
            for field in ("work_id", "source_url", "title", "rights_basis"):
                assert entry["work"][field] not in page
            for chapter in entry["chapters"]:
                assert chapter.text not in page
        assert "default-src 'none'" in page and "connect-src 'none'" in page
        scripts = re.findall(r"<script>(.*?)</script>", page, re.DOTALL)
        assert len(scripts) == 1
        token = base64.b64encode(hashlib.sha256(scripts[0].encode()).digest()).decode()
        assert f"script-src 'sha256-{token}'" in page
        assert not re.search(r"https?:|innerHTML|localStorage|sessionStorage|fetch\(|sendBeacon", page)
        with pytest.raises(FileExistsError):
            main(cli)
        assert out.read_text(encoding="utf-8") == page


def test_form_rejects_mismatches_before_output(prepared, tmp_path):
    entries, bundle, args = prepared
    out = tmp_path / "form.html"
    with pytest.raises(ValueError, match="reader"):
        render_review_form(entries, bundle, "unauthorized")
    original = bundle.read_bytes()
    for wrong in (original[:-1], original + b" ", original.replace(b"fixture-1", b"fixture-X")):
        bundle.write_bytes(wrong)
        with pytest.raises(ValueError, match="exact bundle"):
            main([*args, "--reader", "a", "--out", str(out)])
        assert not out.exists()


def test_form_cli_rejects_actions_before_opening_input(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    missing = str(tmp_path / "missing.json")
    with pytest.raises(RuntimeError, match="disabled"):
        main(["form", "--input", missing, "--bundle", missing, "--reader", "a", "--out", missing])


@pytest.mark.skipif(not shutil.which("node"), reason="Node.js is required to exercise form event handlers")
def test_generated_forms_navigate_and_export_compatible_reviews(prepared):
    entries, bundle, _ = prepared
    _, _, reference = fixture()
    submissions = []
    for index, slot in enumerate(("a", "b")):
        reader = f"reader-{slot}"
        other = reviewer_template(entries, "reader-b" if slot == "a" else "reader-a")
        answers = reviewer_template(entries, reader)
        for row, expected in zip(answers["reviews"], reference["reviews"], strict=True):
            expected["reviews"][index]["reviewer_id"] = reader
            row["review"] = expected["reviews"][index]
        job = {"page": render_review_form(entries, bundle, slot).decode("utf-8"),
               "reader": reader, "bundle": bundle.read_bytes().decode("utf-8"),
               "answers": answers, "other": other}
        proc = subprocess.run([shutil.which("node"), str(Path(__file__).with_name("offline_form.cjs"))],
                              input=json.dumps(job).encode(), stdout=subprocess.PIPE,
                              timeout=20, check=True)
        submissions.append(json.loads(proc.stdout))
    assert assemble_reviewer_files(entries, *submissions) == reference
