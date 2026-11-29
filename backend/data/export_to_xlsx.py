"""Export backend/data/*.json datasets to formatted .xlsx spreadsheets for human review.

Usage (from repo root, inside the activated venv):
    python backend/data/export_to_xlsx.py
"""
import json
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

DATA_DIR = Path(__file__).parent

HEADER_FILL = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
HEADER_FONT = Font(name="Arial", size=11, bold=True, color="FFFFFF")
BODY_FONT = Font(name="Arial", size=10)
WRAP = Alignment(wrap_text=True, vertical="top")

# column key -> (header label, width)
FAQ_COLUMNS = [
    ("faq_id", "FAQ ID", 10),
    ("category", "Category", 20),
    ("canonical_question", "Canonical Question", 45),
    ("answer", "Answer", 70),
    ("language", "Language", 10),
    ("cache_eligible", "Cache Eligible", 14),
]


def write_sheet(wb: Workbook, title: str, rows: list[dict], columns: list[tuple[str, str, int]]) -> None:
    ws = wb.create_sheet(title=title)
    for col_idx, (_, label, width) in enumerate(columns, start=1):
        cell = ws.cell(row=1, column=col_idx, value=label)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(vertical="center")
        ws.column_dimensions[get_column_letter(col_idx)].width = width
    ws.freeze_panes = "A2"

    for row_idx, record in enumerate(rows, start=2):
        for col_idx, (key, _, _) in enumerate(columns, start=1):
            cell = ws.cell(row=row_idx, column=col_idx, value=record.get(key))
            cell.font = BODY_FONT
            cell.alignment = WRAP
        ws.row_dimensions[row_idx].height = 45


EVAL_COLUMNS = [
    ("query_id", "Query ID", 10),
    ("query_text", "Query Text", 45),
    ("expected_faq_id", "Expected FAQ ID", 14),
    ("expected_match", "Expected Match", 14),
    ("category", "Category", 20),
    ("language", "Language", 10),
]


def main() -> None:
    wb = Workbook()
    wb.remove(wb.active)  # drop the default blank sheet

    faqs_path = DATA_DIR / "faqs.json"
    if faqs_path.exists():
        faqs = json.loads(faqs_path.read_text(encoding="utf-8"))
        write_sheet(wb, "FAQs", faqs, FAQ_COLUMNS)
        print(f"FAQs sheet: {len(faqs)} rows")

    eval_path = DATA_DIR / "evaluation_queries.json"
    if eval_path.exists():
        queries = json.loads(eval_path.read_text(encoding="utf-8"))
        write_sheet(wb, "Evaluation Queries", queries, EVAL_COLUMNS)
        print(f"Evaluation Queries sheet: {len(queries)} rows")

    out_path = DATA_DIR / "dataset_review.xlsx"
    wb.save(out_path)
    print(f"Saved: {out_path}")


if __name__ == "__main__":
    main()
