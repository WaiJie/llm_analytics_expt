"""Report-level dashboard filters narrow KPIs and charts through bound SQL."""
from __future__ import annotations

import pytest
from fastapi import HTTPException

from backend.main import dataset_summary


def test_filter_options_and_kpis_narrow_with_filters() -> None:
    full = dataset_summary()
    assert full["filters"] == {}
    options = full["filter_options"]
    assert options["years"]
    assert options["regions"]
    assert options["segments"]
    assert options["categories"]
    assert [month["value"] for month in options["months"]][:2] == ["01", "02"]

    year = options["years"][0]
    filtered = dataset_summary(year=year)
    assert filtered["filters"] == {"year": year}
    full_sales = full["kpis"][0]["value"]
    filtered_sales = filtered["kpis"][0]["value"]
    assert 0 < filtered_sales < full_sales
    assert filtered["charts"][0]["chart_id"] != full["charts"][0]["chart_id"]
    # The chart itself is narrowed too, not just the KPI cards.
    assert len(filtered["charts"][0]["spec"]["data"][0]["x"]) < len(
        full["charts"][0]["spec"]["data"][0]["x"]
    )

    region = options["regions"][0]
    combined = dataset_summary(year=year, region=region)
    assert combined["filters"] == {"year": year, "region": region}
    assert combined["kpis"][0]["value"] <= filtered_sales

    # Enough filters to overflow the chart id limit: the digest keeps ids valid.
    heavy = dataset_summary(
        year=year,
        month="07",
        region=region,
        segment=options["segments"][0],
        category=options["categories"][0],
    )
    assert set(heavy["filters"]) == {"year", "month", "region", "segment", "category"}
    for chart in heavy["charts"]:
        assert len(chart["chart_id"]) <= 64


def test_unknown_filter_is_rejected() -> None:
    with pytest.raises(HTTPException) as excinfo:
        dataset_summary(year="1999")
    assert excinfo.value.status_code == 400
