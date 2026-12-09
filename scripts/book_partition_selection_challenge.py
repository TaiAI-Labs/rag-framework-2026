"""Matched section-aware comparison, separate from generation acceptance."""
from scripts.book_budget_selection_challenge import DATASETS, run_budget_comparison
from src.books.budgeted_lexical_selection import BudgetedLexicalSelection
from src.books.partitioned_budget_selection import PartitionedBudgetSelection

SECTION_TOPICS = (
    ("manuscript_care", "Bảo quản bản thảo", (
        "Bản thảo cần được đặt trong bìa không chứa axit.",
        "Hành lang có một chiếc đèn màu trắng.",
        "Người đọc phải dùng tay sạch khi mở bản thảo.",
        "Chiếc đồng hồ treo cạnh cửa ra vào.",
        "Bản thảo bị rách cần được chuyển cho chuyên viên.",
        "Buổi họp bắt đầu vào thứ ba.",
    ), (1, 3, 5)),
    ("workshop_tools", "Bảo dưỡng dụng cụ", (
        "Chiếc ghế của người thợ có màu nâu.",
        "Dụng cụ cần được lau sạch sau khi sử dụng.",
        "Cửa sổ hướng về phía sân.",
        "Lưỡi cắt bị mẻ phải được thay trước khi dùng.",
        "Nhân viên đem theo một bình nước.",
        "Dụng cụ kim loại phải được giữ ở nơi khô ráo.",
    ), (2, 4, 6)),
)


def run_partition_comparison(count_units):
    return run_budget_comparison(
        count_units, datasets=DATASETS + (("section_authored", SECTION_TOPICS),),
        selectors=(("budgeted", BudgetedLexicalSelection),
                   ("partitioned", PartitionedBudgetSelection)))
