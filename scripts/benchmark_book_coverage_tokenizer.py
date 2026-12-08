"""Tokenizer-only matched comparison of budget repair objectives."""
import argparse
import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.book_budget_selection_challenge import DATASETS, run_budget_comparison
from scripts.book_partition_selection_challenge import SECTION_TOPICS
from src.books.budgeted_lexical_selection import BudgetedLexicalSelection
from src.books.coverage_budget_selection import CoverageBudgetSelection
from src.books.local_model_lock import QWEN_05B_MANIFEST
from src.books.partitioned_budget_selection import PartitionedBudgetSelection

# Clustered facts and varied sentence lengths, not only alternating distractors.
STRESS_TOPICS = (
    ("pump_service", "Bảo dưỡng máy bơm", (
        "Máy bơm phải được ngắt nguồn điện trước khi tháo phần vỏ để kiểm tra đường ống và các bộ phận bên trong.",
        "Kiểm tra van máy bơm.",
        "Chiếc bàn màu xám.",
        "Người ghi chép mang áo khoác.",
        "Ghi lại áp suất máy bơm sau khi lắp và chạy thử.",
        "Cửa kho màu xanh.",
    ), (1, 2, 5)),
    ("village_flood", "Lũ ở làng ven sông", (
        "Một chiếc ghế đặt ngoài hiên.",
        "Mưa kéo dài làm nước sông dâng lên và buộc gia đình An rời căn nhà thấp ở cuối làng.",
        "An đưa em đến nơi trú an toàn.",
        "Bìa cuốn sổ màu nâu.",
        "Sau khi nước rút, hàng xóm cùng sửa lại nhà cho An.",
        "Chiếc cốc đặt cạnh cửa.",
    ), (2, 3, 5)),
)


def verify_tokenizer(path):
    record = QWEN_05B_MANIFEST["tokenizer.json"]
    if path.is_symlink() or not path.is_file() or path.stat().st_size != record["size"]:
        raise ValueError("Unexpected tokenizer asset")
    with path.open("rb") as handle:
        actual = hashlib.file_digest(handle, "sha256").hexdigest()
    if actual != record["sha256"]:
        raise ValueError("Tokenizer digest mismatch")


def compare(count):
    report = run_budget_comparison(
        count, datasets=DATASETS + (("section_authored", SECTION_TOPICS),
                                    ("stress_authored", STRESS_TOPICS)),
        selectors=(("budgeted", BudgetedLexicalSelection),
                   ("partitioned", PartitionedBudgetSelection),
                   ("coverage", CoverageBudgetSelection)))
    if not report["complete"] or len(report["rows"]) != 180:
        raise ValueError("Incomplete matched diagnostic")
    groups = {}
    for row in report["rows"]:
        key = (row["dataset"], row["id"], row["cap"])
        group = groups.setdefault(key, {})
        if row["selector"] in group:
            raise ValueError("Duplicate comparator row")
        group[row["selector"]] = row
    if len(groups) != 60:
        raise ValueError("Missing comparison pairs")
    for group in groups.values():
        if set(group) != {"budgeted", "partitioned", "coverage"}:
            raise ValueError("Missing comparator")
        old, new = group["partitioned"], group["coverage"]
        if old["valid"] and not new["valid"]:
            raise ValueError("Coverage repair lost a feasible result")
        if new["valid"] and not 0 < new["output_units"] <= new["cap"]:
            raise ValueError("Coverage result exceeds budget")
    report["scope"] = "authored_tokenizer_only_coverage_repair"
    report["functional_passed"] = True
    report["quality_advisory_only"] = True
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if os.environ.get("GITHUB_ACTIONS") != "true":
        raise RuntimeError("Tokenizer benchmark is isolated CI only")
    from huggingface_hub import hf_hub_download
    from tokenizers import Tokenizer

    with TemporaryDirectory(prefix="book-tokenizer-") as tmp:
        path = Path(hf_hub_download("Qwen/Qwen2.5-0.5B-Instruct", filename="tokenizer.json",
                                    revision="eaa56b503cc0a8a4d15de1dd8bd2a7e95a716be2",
                                    local_dir=tmp, token=False))
        verify_tokenizer(path)
        tokenizer = Tokenizer.from_file(str(path))
        tokenizer.no_truncation()
        tokenizer.no_padding()
        report = compare(lambda text: len(tokenizer.encode(text, add_special_tokens=False).ids))
        report["tokenizer_sha256"] = QWEN_05B_MANIFEST["tokenizer.json"]["sha256"]
    data = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)
    args.out.write_text(data, encoding="utf-8")
    print(data)


if __name__ == "__main__":
    main()
