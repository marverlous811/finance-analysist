# REPORT

## Purpose

The `reports` folder contains the system's reports on performance tests and real evidence.

## Structure

```text
reports/
├── README.md             Table of contents of the folder
└── YYYYMMDD-title/       One subfolder per report
    ├── *.md              Report in Markdown format
    └── *.html            Report in HTML format
```

- Every subfolder name uses the format `YYYYMMDD-title`.
- Each subfolder contains the report in both formats: Markdown and HTML.

## Standalone reports

Every report is standalone: it can be sent to anyone without depending on links. Images, CSS, JS, and all required figures must be embedded in the report itself, including the HTML format.

Charts in Markdown must be Mermaid code blocks, because GitHub and most viewers block `data:` images there. Charts in HTML must be inline SVG. Draw one chart per run with at most 4 series; `scripts/bench/reporting/charts.py` renders both formats.

## Data

Data used for reporting or verification lives in the git-ignored `data` folder.

Reports may extract data from `data`, but must not link to it. Present the extracted data with charts or tables.
