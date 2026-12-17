"""Final answers must be a brief interpretation, not a duplicate data dump."""
from __future__ import annotations

from backend.agent import (
    _fallback_takeaway,
    _format_data,
    _looks_incomplete,
    sanitize_final_answer,
)
from backend.tools.query import result_facts


def test_strips_markdown_tables_and_internal_ids() -> None:
    text = (
        "Sales by category:\n"
        "| Category | Total Sales |\n"
        "|---|---|\n"
        "| Furniture | 741,999.7953 |\n"
        "| Technology | 836,154.033 |\n"
        "The bar chart (ID: `8edf3d2942`) visualizes these values."
    )
    cleaned = sanitize_final_answer(text, structured_data_shown=True)
    assert "|" not in cleaned
    assert "741,999" not in cleaned
    assert "8edf3d2942" not in cleaned
    assert "visualizes these values" in cleaned


def test_fallback_takeaway_uses_labels_only() -> None:
    assert (
        _fallback_takeaway("By revenue: highest Technology, second Furniture, lowest Office Supplies.")
        == "Technology and Furniture lead, while Office Supplies trails."
    )
    assert _fallback_takeaway("") == "The results are shown above."


def test_fallback_takeaway_mentions_loss_making_entries() -> None:
    facts = "- highest total_profit: California (lowest Texas)\n- negative total_profit: Texas, Pennsylvania"
    assert "Texas, Pennsylvania" in _fallback_takeaway("", facts)
    assert "negative total profit" in _fallback_takeaway("", facts)


def test_data_context_is_capped() -> None:
    rows = [{"n": index, "label": f"row-{index}"} for index in range(60)]
    text = _format_data(["n", "label"], rows)
    assert len(text.splitlines()) == 1 + 40 + 1  # header + capped rows + omission note
    assert "more rows omitted" in text


def test_keeps_plain_takeaway_and_single_kpi_number() -> None:
    takeaway = "Technology leads sales, with Office Supplies trailing the other categories."
    assert sanitize_final_answer(takeaway, True) == takeaway
    kpi = "Total sales are 2,297,200.86."
    assert sanitize_final_answer(kpi, False) == kpi


def test_incomplete_answer_is_detected() -> None:
    # A table dump stripped from the answer can leave a dangling lead-in.
    assert _looks_incomplete("Sub-categories that show at least")
    assert _looks_incomplete("Losses are concentrated in a few product lines, and")
    assert not _looks_incomplete("Losses come from a few product lines.")
    assert not _looks_incomplete("Which regions lead?")


def test_result_facts_lists_rankings_and_negative_rows() -> None:
    rows = [
        {"state": "California", "total_sales": 457687.6, "total_profit": 76381.4},
        {"state": "New York", "total_sales": 310876.3, "total_profit": 74038.5},
        {"state": "Texas", "total_sales": 170188.0, "total_profit": -25729.4},
    ]
    facts = result_facts(rows, ["state", "total_sales", "total_profit"])
    assert "highest total_sales: California (lowest Texas)" in facts
    assert "negative total_sales: none" in facts
    assert "highest total_profit: California (lowest Texas)" in facts
    assert "negative total_profit: Texas" in facts


def test_result_facts_prefers_names_over_ids() -> None:
    rows = [
        {"product_id": "TEC-CO-1", "product_name": "Copier", "total_profit": 10.0},
        {"product_id": "OFF-BI-2", "product_name": "Binder", "total_profit": -2.0},
    ]
    facts = result_facts(rows, ["product_id", "product_name", "total_profit"])
    assert "Copier" in facts
    assert "TEC-CO-1" not in facts
    assert "negative total_profit: Binder" in facts


def test_data_context_hides_internal_ids() -> None:
    rows = [{"product_id": "TEC-CO-1", "product_name": "Copier", "total_profit": 10.0}]
    text = _format_data(["product_id", "product_name", "total_profit"], rows)
    assert "product_id" not in text
    assert "TEC-CO-1" not in text
    assert "product_name" in text
