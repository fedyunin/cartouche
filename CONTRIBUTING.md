# Contributing

Issues and pull requests are welcome, in English or Russian.

## Setup

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

## Before opening a PR

```bash
ruff format .
ruff check .
pytest
```

CI runs the same checks on Windows, macOS and Linux.

## Test documents

Real project documents are often confidential, so please **do not attach them** to issues
or commit them. Reproduce a problem with a small synthetic document instead: a few tables
with the same structure (page breaks, merged cells, "table continued", etc.).

## Conventions

- Code, identifiers, commit messages: English.
- Source layout: `src/cartouche/` (`extract/`, `layout/`, `writers/mapinfo/`, `writers/qgis/`, …).
- MapInfo output: MIF `Version 300`, `Charset "WindowsCyrillic"`, cp1251 with CRLF.
