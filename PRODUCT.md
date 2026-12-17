# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Business analysts exploring sales data. They want quick, trustworthy answers about Superstore sales, profit, customers and regions without writing SQL by hand, and they browse the underlying tables when they need to check the details.

## Product Purpose

An AI analytics platform for the Superstore dataset with three surfaces: a Dashboard overview, an Ask AI chat, and a Data viewer. Success means an analyst can ask a question in plain language, see the chart and table behind the answer, and verify the numbers in the data viewer.

## Positioning

Natural-language analytics over real SQL. The model uses native tool calling to inspect the schema and run read-only SQL; there is no RAG, no embeddings, no keyword routing, and no hardcoded question-to-SQL mappings.

## Operating Context

Runs against a SQLite copy of the Superstore orders data seeded from `data/Sample - Superstore.csv.zip`. The LLM is provider-agnostic through an OpenAI-compatible endpoint (defaults to a local LFM3 model with llama.cpp). Used in a browser: dashboard for the overview, chat for questions, data viewer for row-level inspection.

## Capabilities and Constraints

- Dashboard KPIs and up to four charts, all computed from live SQL.
- Ask AI chat streamed over SSE, showing collapsible reasoning and grouped tool steps; chart and table artifacts render below the answer.
- Data viewer lists SQLite tables with sortable, server-paginated rows.
- SQL is read-only, with a 1s timeout, no row cap, and support for multi-statement scripts.
- Never use synthetic demo data; always the real Superstore dataset.
- Deployment target is a single Vercel-ready repo: `api/index.py`, `data/database.db`, `src/` plus root frontend files, `requirements.txt`, `vercel.json`.

## Brand Commitments

Light mode, a unified left sidebar, a minimal chatbar with an always-visible send button. The interface stays light and minimal.

## Evidence on Hand

- Real dataset: `data/Sample - Superstore.csv.zip`
- Seeded SQLite database: `data/database.db`
- Setup and deployment notes: `README.md`

## Product Principles

1. Answers must be grounded in real data, reached through SQL rather than guessed.
2. Show the work: the chart, table and tool steps make each answer verifiable.
3. Read-only by default; the database is never mutated from the UI.
4. Keep the interface minimal so the data and the answer stay central.
5. Stay portable: any OpenAI-compatible model endpoint, one deployable repo.
