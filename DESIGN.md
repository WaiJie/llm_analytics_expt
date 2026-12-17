---
name: Superstore
description: AI analytics over the Superstore dataset, composed like a premium retail intelligence publication.
colors:
  ivory-canvas: "#f5f0e4"
  paper: "#fcf9f1"
  paper-muted: "#eee8d9"
  ink: "#1d1a15"
  ink-soft: "#423c31"
  muted: "#6e6555"
  rule: "#e1dac9"
  rule-strong: "#c6bda8"
  ochre: "#8d6412"
  mustard: "#d6a42d"
  mustard-bright: "#e3b23c"
  charcoal: "#181612"
  charcoal-raised: "#27241d"
  sidebar-ink: "#f4efe3"
  sidebar-muted: "#a09785"
typography:
  display:
    fontFamily: "Source Serif 4, Georgia, Times New Roman, serif"
  body:
    fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif"
  mono:
    fontFamily: "JetBrains Mono, ui-monospace, SFMono-Regular, Menlo, monospace"
  metric:
    fontFamily: "Source Serif 4, Georgia, serif"
    fontSize: "30px"
    fontWeight: 600
    lineHeight: 1
    letterSpacing: "-0.03em"
  page-title:
    fontFamily: "Source Serif 4, Georgia, serif"
    fontSize: "42px"
    fontWeight: 600
    lineHeight: 1.02
    letterSpacing: "-0.025em"
rounded:
  print: "2px"
  block: "3px"
spacing:
  tight: "8px"
  base: "16px"
  section: "32px"
components:
  sidebar:
    backgroundColor: "{colors.charcoal}"
    textColor: "{colors.sidebar-ink}"
  brand-mark:
    backgroundColor: "{colors.mustard}"
    textColor: "{colors.charcoal}"
    rounded: "{rounded.block}"
    size: "36px"
  primary-action:
    backgroundColor: "{colors.mustard-bright}"
    textColor: "{colors.charcoal}"
    rounded: "{rounded.block}"
  ask-composer:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.print}"
  kpi-ledger:
    backgroundColor: "{colors.ivory-canvas}"
    textColor: "{colors.ink}"
---

## Overview

The interface reads as a retail intelligence weekly: warm ivory stock, near-black
charcoal chrome, and a single mustard signal. Chrome recedes; figures and chart
plates carry the page. Surfaces are flat and ruled rather than carded and lifted.

## Colors

- **Ivory canvas** is the page; **paper** is reserved for content panels and inputs.
- **Charcoal** owns the sidebar and any editorial block that needs weight (user messages, selected table rows).
- **Mustard** is the brand voice: the cart mark, figure markers, send action, active data accents. **Ochre** is its text-safe sibling for small labels on light grounds.
- Hairlines (`rule`, `rule-strong`) do the structural work that borders and shadows would do elsewhere.

## Typography

- **Source Serif 4** is the display and figure voice: page titles, chart captions, KPI numbers, KPI artifact values, assistant prose.
- **Inter** stays for controls, navigation, labels, and data tables.
- **JetBrains Mono** carries uppercase micro-labels, metadata, table column names, and numerics in tables.
- Numbers are tabular wherever they align in a column or strip.

## Layout

- Sidebar 260px expanded, 64px collapsed; content maxes at 1280px with 32px gutters on desktop.
- The dashboard is a front page: masthead, KPI ledger, then a 2x2 chart grid.
- KPI strips span edge to edge inside the content column, separated by hairline gutters, closed by 2px ink rules.
- Chart plates stack to one column below `md`; the sidebar becomes a charcoal top bar plus drawer below `lg`.

## Elevation & Depth

Flat by default. Shadows only on transient layers (popovers, toasts) and the faintest ambient lift on paper panels. Depth otherwise comes from rules, tonal grounds, and type weight.

## Shapes

- Corners are print-sharp: 2px for controls and chips, 3px for panels and marks.
- Rules: 1px hairlines for structure, 2px ink rules for mastheads, KPI ledgers, and chart plates.
- No pills, no one-sided accent bars, no hard offset shadows.

## Components

- **Sidebar** charcoal with a mustard cart tile; nav items are square rows, active state is a raised charcoal block with a hairline ring and mustard icon.
- **Page header** serif title, italic serif deck, mono meta rail, drawn hairline rule.
- **KPI ledger** six ruled cells: mono label, 27-30px serif figure, italic serif hint at xl.
- **Chart plate** 2px top rule, mustard square marker, serif caption, chart on bare ivory with a bottom hairline.
- **Ask composer** flat paper field with an ink border and mustard send square; placeholder is serif italic.

## Do's and Don'ts

- Do let rules and whitespace separate sections; don't wrap everything in cards.
- Do keep mustard for signal and identity; don't flood large surfaces with it.
- Do set figures in the serif face at editorial scale.
- Don't introduce rounded pills, gradient text, glass, or colored halos.
- Don't use a third hue; chart series stay within ink, mustard, brick, slate, olive, tan.
