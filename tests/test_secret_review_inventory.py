import json

import pytest

from scripts.secret_review_inventory import inventory, review_status, review_template


def finding(**updates):
    return {"RuleID": "generic-api-key", "File": "docs/example.md", "StartLine": 3,
            "Commit": "a" * 40, "Secret": "SYNTHETIC_DO_NOT_EXPORT",
            "Match": "SYNTHETIC_MATCH", **updates}


def test_locator_only_and_stable_order():
    first = finding()
    second = finding(StartLine=4)
    a = inventory([first, second], [])
    b = inventory([second, first], [])
    assert a == b
    assert "SYNTHETIC" not in json.dumps(a)
    assert a["history_count"] == 2 and a["current_count"] == 0
    assert a["review_required"] and not a["production_approved"]


def test_duplicates_are_counted_but_not_repeated():
    report = inventory([finding(), finding()], [finding()])
    assert report["history_count"] == 2
    assert report["current_count"] == 1
    assert report["unique_locators"] == 2


@pytest.mark.parametrize("change", [{"File": "../outside"}, {"Commit": "invalid"}, {"StartLine": True}])
def test_invalid_locators_fail_closed(change):
    with pytest.raises(ValueError):
        inventory([finding(**change)], [])


def test_review_cannot_approve_production():
    report = inventory([finding()], [])
    review = review_template(report)
    assert not review_status(report, review)["review_complete"]
    for item in review["decisions"].values():
        item["status"] = "revocation_declared"
    status = review_status(report, review)
    assert status["review_complete"]
    assert not status["revocation_verified"]
    assert not status["scanner_gate_overridden"]
    assert not status["production_approved"]


def test_stale_or_missing_review_rejected():
    report = inventory([finding()], [])
    review = review_template(report)
    with pytest.raises(ValueError, match="Stale"):
        review_status(inventory([finding(StartLine=5)], []), review)
    review["decisions"].clear()
    with pytest.raises(ValueError, match="Incomplete"):
        review_status(report, review)


def test_current_container_mount_normalizes_to_relative_locator():
    relative = inventory([], [finding(File="docs/example.md", Commit="")])
    mounted = inventory([], [finding(File="/repo/docs/example.md", Commit="")])
    assert mounted == relative
    assert mounted["findings"][0]["file"] == "docs/example.md"
    assert mounted["review_required"] and not mounted["production_approved"]


@pytest.mark.parametrize("path", ["/outside/example.md", "/repo/../outside",
                                  "/repo//absolute", "/repo/"])
def test_current_mount_rejects_unsafe_paths(path):
    with pytest.raises(ValueError, match="Unsafe finding path"):
        inventory([], [finding(File=path, Commit="")])


def test_historical_mount_is_not_normalized():
    with pytest.raises(ValueError, match="Unsafe finding path"):
        inventory([finding(File="/repo/docs/example.md")], [])
