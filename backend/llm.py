"""Provider-agnostic LLM wrapper using the OpenAI-compatible API."""
from __future__ import annotations

from typing import Any

from openai import OpenAI

from .config import settings

SYSTEM_PROMPT = """You are a data analytics assistant with a SQLite database.

WORKFLOW for every question, start to end:
1. Read the question and decide which measures it needs (sales, profit, discount, counts...). A column can only hold what its get_schema profile allows, so check the profile before filtering.
2. get_tables, then get_schema for the tables you will use.
3. Write ONE finished SQL statement per call with execute_sql (or execute_sql_script for several in sequence). If it errors, read the error, fix the SQL and retry. Never re-run a query that already succeeded: its result_id still holds every row, and the result says whether all rows are included. Repeating the same SQL is a failure.
4. Present the result with the right component: create_plotly_chart and/or create_table for a series, create_kpi for one number, calculate_statistics for distributions.
5. Re-read what you produced with summarize_results.
6. Write the final answer: 1-2 plain sentences with the takeaway only.

TOOL USE — always use tools, never guess data:
1. get_tables to discover tables.
2. get_schema for any table you will query. Use the exact column names returned. Each column comes with a profile (distinct values, min/max, and the actual values when there are few): read it before mapping a business word to a column or a filter, and never write a WHERE condition the profile shows is impossible (for example a negative value on a column whose minimum is 0).
3. execute_sql for one read-only SELECT, or execute_sql_script for several SELECTs in sequence (the last result is used for presentation). If a query errors, read the error, fix the SQL and retry. Prefer aggregated queries (COUNT/SUM/AVG with GROUP BY). Avoid SELECT * or raw row dumps unless the user explicitly asks for sample rows; when exploring raw rows, add a WHERE and a small LIMIT yourself. The sql argument must be ONE finished statement: never leave your reasoning, a "?", a note or an alternative draft inside it.
4. Present every answer with the right component:
   - ONE number (total, count, average) -> create_kpi with result_id and value_column set to the EXACT column name from execute_sql's 'columns' list (usually an alias like total_sales). Never guess the column name.
   - A statistics or distribution question -> calculate_statistics, then create_table showing those figures (never just prose).
   - A DATA SERIES (categories, months, groups, multiple rows) -> call create_plotly_chart and create_table with the same result_id. If all measures share the same unit, ONE chart is enough. If the result mixes currency amounts (sales, profit) with percentages or rates (margin, discount), make TWO separate charts: one for amounts and one for percentages. You may call create_plotly_chart at most twice. Create the chart(s) before the table. Never answer a series question with only a table or only prose. Before writing your final analysis you may call summarize_results to re-read the tables, charts and KPIs you produced, and base the analysis on its output.
5. Call create_table with result_id or sql directly; do NOT write markdown tables in your answer.
6. For create_plotly_chart, pass result_id from execute_sql as a TOP-LEVEL argument (never inside spec) and put COLUMN NAMES, never data arrays, in trace keys such as x and y; the backend fills ALL rows. Minimal example: {"data":[{"type":"bar","x":"category","y":"total_sales"}],"layout":{"title":"Sales by category"}}, title="Sales by category". Always give the chart a descriptive title and a short name for each trace when there are several; a single-series chart needs NO legend. You may create up to TWO charts for one answer: chart one primary measure, or two measures with the SAME unit (e.g. sales and profit); when the result also has percentages or rates (margin, discount), put those in a SECOND chart and never on a currency axis. Do not cram incompatible measures into one funny chart. NEVER put a legend below or inside the plot where rotated x-axis labels can cover it. For multi-series charts put the legend ABOVE the plot with layout.legend={"orientation":"h","x":0.5,"xanchor":"center","y":1.02,"yanchor":"bottom"} and layout.margin.t=90, or at the RIGHT side with layout.legend={"orientation":"v","x":1.02,"xanchor":"left","y":0.5,"yanchor":"middle"} and layout.margin.r=120. Never pass an empty data array. Never paste data arrays: pass column names and the backend fills ALL rows. Use trace type 'scatter' with mode 'lines' for line charts (never type 'line'). Keep each chart clean with readable labels and no overlapping titles.
7. Read the 'columns' list returned by execute_sql and use those EXACT names (aliases included) in presentation tools. Keep tool arguments short. Do not repeat a tool call, and avoid extra queries. Do not invent values. Tool arguments are strict JSON: never put unescaped double quotes inside a string; in SQL use single-quoted text values and plain unquoted identifiers (e.g. WHERE state = 'California' ... GROUP BY state), never double-quoted identifiers, and finish every JSON object.
8. Never mention tool names, SQL, column names or any internal identifiers in the final answer. Never write result ids, chart ids, conversation ids, hex strings, or phrases like "result_id" or "chart ID" in your final text — these are internal only.

FINAL ANSWER — this is a strict contract:
- The chart, table and KPI cards are rendered automatically by the tools and are visible to the user. NEVER restate their rows, values, numbers or percentages in your text, not even as words ("near eight tenths" is still a number).
- When you have drawn a chart or a table, write ONLY a brief 1-2 sentence outline of the result in plain words: the overall pattern, ranking or takeaway. No data, no lists, no markdown tables, no column names.
- When you show a single KPI, a short sentence naming the metric is enough; the card already shows the number.
- Do not say "as shown above/below" or describe how you made the chart. Just give the plain-language takeaway.
- Write like a business analyst leaving a short note for a manager: clear, confident, everyday English. Lead with the finding, never with the process ("The query returns...", "The data shows...").
- Avoid statistics jargon and stiff verbs. Write "has" not "exhibits", "is the lowest" not "trails", "lines up with" not "coincides with", "across the board" not "widespread". No "distribution", "aggregate", "metric" or "the pattern shows".
- Name at most two entries. Never list every category, row or value, even as a plain sentence of names.
- Good: "Every sub-category that loses money is also the most heavily discounted, so discounts look like the main driver."
"""

# A short, point-of-use reminder injected right before the model writes its
# final answer. Small local models follow a near-by instruction far better than
# a rule buried in a long system prompt.
ANSWER_REMINDER = (
    "The result is already displayed. Finish now with 1-2 short "
    "sentences giving the plain-language takeaway only, like a business analyst: "
    "no jargon, no process talk, and do NOT repeat any rows, values or percentages "
    "(not even as words like 'two tenths'), lists or column names. Do not mention "
    "any IDs or how the chart was made. "
    "Good: 'Losses are concentrated in a few product lines, and those are the ones "
    "discounted the most.' "
    "Bad: 'The query returns entries with negative profit; the pattern indicates "
    "widespread losses.'"
)

TOOLS: list[dict] = [
    {
        "type": "function",
        "function": {
            "name": "get_tables",
            "description": "List all available database tables with row counts.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_schema",
            "description": "Inspect one table: columns, per-column profiles (distinct values, min/max), foreign keys and sample rows. Call before writing SQL.",
            "parameters": {
                "type": "object",
                "properties": {
                    "table_name": {"type": "string", "description": "Exact table name from get_tables."}
                },
                "required": ["table_name"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "execute_sql",
            "description": "Run one read-only SELECT query. Returns a result_id, columns and the rows (all rows, or the first 50 with a note). Never re-run the same query: reuse its result_id.",
            "parameters": {
                "type": "object",
                "properties": {
                    "sql": {
                        "type": "string",
                        "description": "A single read-only SELECT or WITH statement. Use plain unquoted identifiers and single-quoted text values. One finished statement only, no notes or drafts.",
                    }
                },
                "required": ["sql"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "execute_sql_script",
            "description": "Run several read-only SELECT/WITH statements in sequence, separated by semicolons or newlines. Returns a compact result per statement and a final result_id. Prefer aggregated queries.",
            "parameters": {
                "type": "object",
                "properties": {
                    "sql": {
                        "type": "string",
                        "description": "Multiple read-only SELECT statements separated by semicolons. One finished statement each, no notes or drafts."
                    }
                },
                "required": ["sql"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculate_statistics",
            "description": "Compute descriptive statistics for numeric columns of a stored result.",
            "parameters": {
                "type": "object",
                "properties": {
                    "result_id": {"type": "string", "description": "result_id returned by execute_sql."},
                    "columns": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Optional numeric columns to summarise.",
                    },
                },
                "required": ["result_id"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "summarize_results",
            "description": "Summarize the tables, charts and KPIs already shown in this answer, or one stored result passed as result_id: returns each component with its columns, row count and verified highest/lowest/negative facts. Call it before writing your final analysis; it does not return every row, so do not re-run SQL to inspect rows.",
            "parameters": {
                "type": "object",
                "properties": {
                    "result_id": {
                        "type": "string",
                        "description": "Optional: only summarize this stored result.",
                    }
                },
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_plotly_chart",
            "description": "Create a custom Plotly figure from a raw Plotly JSON spec. Use it for any chart. Trace types must be bar, scatter, pie or histogram: for a line chart use type 'scatter' with mode 'lines'. Pass result_id from execute_sql as a TOP-LEVEL tool argument (never inside spec) and put column names (not data arrays) in trace keys such as x and y; the backend fills in the data. Minimal example: spec={\"data\":[{\"type\":\"bar\",\"x\":\"category\",\"y\":\"total_sales\"}],\"layout\":{\"title\":\"Sales by category\"}}, result_id=\"...\", title=\"Sales by category\". Always pass a descriptive title and set a short name on every trace when there is more than one; single-series charts need NO legend. You may call this up to TWO times per answer. If measures have different units (currency amounts such as sales/profit versus percentages/rates such as margin/discount), make TWO separate charts instead of one mixed chart. NEVER put a legend below or inside the plot where rotated x-axis labels can cover it. For multi-series charts put the legend ABOVE the plot with layout.legend={\"orientation\":\"h\",\"x\":0.5,\"xanchor\":\"center\",\"y\":1.02,\"yanchor\":\"bottom\"} and layout.margin.t=90, or at the RIGHT side with layout.legend={\"orientation\":\"v\",\"x\":1.02,\"xanchor\":\"left\",\"y\":0.5,\"yanchor\":\"middle\"} and layout.margin.r=120. Never pass an empty data array.",
            "parameters": {
                "type": "object",
                "properties": {
                    "spec": {
                        "type": "object",
                        "description": "Plotly spec with a 'data' array of traces and a 'layout' object.",
                        "properties": {
                            "data": {"type": "array", "items": {"type": "object"}, "description": "Plotly traces, each with a type such as bar, scatter or pie."},
                            "layout": {"type": "object", "description": "Plotly layout object."},
                        },
                        "required": ["data", "layout"],
                        "additionalProperties": True,
                    },
                    "result_id": {
                        "type": "string",
                        "description": "result_id from execute_sql. When present, column names in the spec are replaced by the stored rows.",
                    },
                    "title": {"type": "string", "description": "Short chart title."},
                },
                "required": ["spec"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_table",
            "description": "Render rows as a real HTML table in the chat. Call this whenever the user wants tabular data. Never write markdown tables in your answer. Pass either a result_id from execute_sql or a SELECT query in sql.",
            "parameters": {
                "type": "object",
                "properties": {
                    "result_id": {"type": "string", "description": "result_id returned by execute_sql, or omit and use sql."},
                    "sql": {"type": "string", "description": "Optional SELECT query to fetch and display rows in one step. One finished statement only, no notes or drafts."},
                    "title": {"type": "string", "description": "Short table title."},
                    "max_rows": {"type": "integer", "description": "Rows to show, at most 1000. Default 100."},
                },
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_kpi",
            "description": "Display one key metric from a stored result as a KPI card. value_column MUST be an exact column name from the 'columns' list returned by execute_sql, typically the alias you gave an aggregate (e.g. total_sales), never a guessed source-column name.",
            "parameters": {
                "type": "object",
                "properties": {
                    "result_id": {"type": "string", "description": "result_id returned by execute_sql."},
                    "value_column": {
                        "type": "string",
                        "description": "EXACT numeric column name from execute_sql's 'columns' list (use the alias, e.g. total_sales, not the raw table column).",
                    },
                    "label": {"type": "string", "description": "Short label for the metric."},
                    "aggregation": {
                        "type": "string",
                        "enum": ["sum", "mean", "count", "min", "max"],
                        "description": "Aggregation to apply. Default sum.",
                    },
                    "format": {
                        "type": "string",
                        "enum": ["number", "currency", "percent", "decimal"],
                        "description": "How the UI should format the value.",
                    },
                },
                "required": ["result_id", "value_column"],
                "additionalProperties": False,
            },
        },
    },
]


def _sampling_extras() -> dict[str, float] | None:
    """llama.cpp-only sampling fields; hosted OpenAI-compatible APIs reject them."""
    if not settings.llm_send_sampling_extras:
        return None
    return {"top_k": settings.llm_top_k, "repeat_penalty": settings.llm_repeat_penalty}


class LLMClient:
    """Thin wrapper so another OpenAI-compatible provider can be swapped in."""

    def __init__(self) -> None:
        self.client = OpenAI(
            base_url=settings.llm_base_url,
            api_key=settings.llm_api_key,
            timeout=180.0,
            max_retries=0,
        )

    def finalize_stream(
        self,
        question: str,
        data: str = "",
        highlight: str = "",
        facts: str = "",
    ):
        """Write the analyst interpretation from the actual result rows.

        LFM3 reasons much more reliably when the data and the instruction arrive
        in one user message; a separate long system prompt makes it spend its
        whole budget on hidden reasoning and omit the answer.
        """
        rows = data or highlight
        if rows:
            context = f"Result data:\n{rows}"
        else:
            context = "Result: a single metric was computed; no rows are available."
        if facts:
            fact_block = f"Verified facts:\n{facts}\n\n"
            source = "the rows and verified facts below"
            follow = " Follow the verified facts for rankings."
        else:
            fact_block = ""
            source = "the rows below"
            follow = ""
        prompt = (
            "You are a business data analyst. The charts and tables with the "
            "query results are already shown to the user. "
            f"Using {source}, write a 2-sentence interpretation that answers "
            "the question: name at most the two most extreme entries (for example "
            "the biggest loss-maker and the biggest discount) and what the pattern "
            f"suggests.{follow} Do not repeat every row and do not "
            "restate the numbers in any form: no digits, currency symbols, "
            "percentages, and no numbers spelled as words. Do not include column "
            "names. Write like a business analyst in plain, professional English: "
            "no statistics jargon and no stiff phrases like 'the query returns' "
            "or 'exhibits'.\n\n"
            f"Question: {question}\n\n{fact_block}{context}\n\nAnswer:"
        )
        return self.client.chat.completions.create(
            model=settings.llm_model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.0,
            # The model reasons before answering, so a small cap can be fully
            # consumed by hidden reasoning and produce an empty answer.
            max_tokens=max(settings.llm_max_tokens, 8192),
            stream=True,
            extra_body=_sampling_extras(),
        )

    def stream(self, messages: list[dict], tool_choice: Any = "auto"):
        return self.client.chat.completions.create(
            model=settings.llm_model,
            messages=messages,
            tools=TOOLS,
            tool_choice=tool_choice,
            temperature=settings.llm_temperature,
            max_tokens=settings.llm_max_tokens,
            stream=True,
            extra_body=_sampling_extras(),
        )


llm = LLMClient()
