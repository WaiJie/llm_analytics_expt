"""The guided demo slate.

Each entry is precomputed once with the real agent loop and stored in the
internal demo table. Questions are deliberately varied so the slate exercises
simple aggregation, time series, rankings, correlations, operations and
geography rather than ten variations of the same query.
"""
from __future__ import annotations

SCENARIOS: list[dict[str, str]] = [
    {
        "slug": "category-profit",
        "title": "Category sales vs profit",
        "category": "Performance",
        "question": "How do sales and profit compare across product categories?",
        "summary": "Compares revenue and profit per category and shows which one carries the business.",
        "expect": "chart",
    },
    {
        "slug": "monthly-trend",
        "title": "Monthly sales and profit trend",
        "category": "Trends",
        "question": "How have monthly sales and profit changed over time?",
        "summary": "Tracks both measures month by month to expose seasonality and momentum.",
        "expect": "chart",
    },
    {
        "slug": "loss-subcategories",
        "title": "Sub-categories losing money",
        "category": "Profitability",
        "question": "Which sub-categories lose money, and how large is their average discount?",
        "summary": "Ranks the loss-makers and connects their discounts to the damage.",
        "expect": "chart",
    },
    {
        "slug": "discount-vs-profit",
        "title": "Discount vs profit",
        "category": "Profitability",
        "question": "How does average profit change as the discount level rises? Compare discount bands.",
        "summary": "Groups order lines by discount band to show where discounting starts destroying margin.",
        "expect": "chart",
    },
    {
        "slug": "top-customers",
        "title": "Top customers by sales",
        "category": "Customers",
        "question": "Who are the top 10 customers by total sales?",
        "summary": "Ranks the biggest buyers and shows how concentrated revenue is.",
        "expect": "chart",
    },
    {
        "slug": "region-margin",
        "title": "Regional sales and margin",
        "category": "Performance",
        "question": "Which regions combine the highest sales with the best profit margin?",
        "summary": "Compares regions on revenue and margin so growth and quality are visible together.",
        "expect": "chart",
    },
    {
        "slug": "ship-mode",
        "title": "Shipping speed vs profit",
        "category": "Operations",
        "question": "How do shipping modes compare in average delivery time and profit?",
        "summary": "Measures days from order to shipment for each mode against the profit it produces.",
        "expect": "chart",
    },
    {
        "slug": "segment-profile",
        "title": "Customer segment profile",
        "category": "Customers",
        "question": "How do customer segments compare in total sales and profit?",
        "summary": "Compares the three segments on revenue and profitability.",
        "expect": "chart",
    },
    {
        "slug": "seasonality",
        "title": "Seasonality by month",
        "category": "Trends",
        "question": "Which calendar months have the highest average sales across all years?",
        "summary": "Averages each calendar month to separate real seasonality from one-off spikes.",
        "expect": "chart",
    },
    {
        "slug": "state-losses",
        "title": "States with the largest losses",
        "category": "Geography",
        "question": "Which states generate the largest losses?",
        "summary": "Finds the states where negative profit outweighs the rest.",
        "expect": "chart",
    },
]


def scenario_by_slug(slug: str) -> dict[str, str] | None:
    return next((scenario for scenario in SCENARIOS if scenario["slug"] == slug), None)
