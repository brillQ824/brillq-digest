---
name: brillq-digest
description: Summarize large tables (CSV or JSON) and time series exactly and compactly with the brillq-digest command before reasoning about them. Use when a data file is too large to read, when asked about trends, outliers, seasonality or distributions in data, or before putting data into a prompt.
license: Apache-2.0
compatibility: Requires Python 3.10+ and the brillq-digest package (pip install git+https://github.com/brillQ-today/brillq-digest).
---

# Reading data through a digest

Do not read thousands of raw rows. Compute a digest and reason from it. A table of a few dozen rows can be read as it is: a digest leaves single cells out.

## Steps

1. For a table: `brillq-digest table data.csv --budget 600`. It also reads JSON and JSON Lines, and `-` reads from a pipe.
2. For time series (a time column and numeric columns): `brillq-digest series data.csv --time <time column> --budget 800`
   Add `--value <column>` to focus on specific columns. `Not numeric: ...` at the end names the columns that are not described.
   The budget covers the whole text. Exit code 1 means that not even the shortest digest fits: raise `--budget`.
3. Read the digest. Quote its numbers as they are, with the unit that stands next to the column; they are computed from the full data.
   - `Scale unclear in ...` or `Order of day and month unclear in ...` means that the file can be read in two ways. Look for the answer (the country, a total that you know, the documentation of the file) or ask, then repeat the command with `--decimal ,` or `--decimal .`, and with `--day-first` or `--month-first`.
   - `Usual day`, `Usual week` and `Usual year` are means: they say at which hours, on which days and in which months a series is high and low, and name what they leave out. An hour between two key points lies near the line between them.
   - `Level shifts (mean of whole weeks)` gives plain means of the values right before and after a change. Behind a level that is the mean of something else stands of what: `(of 5 days)`.
   - `Decimal comma: ...` says that the example rows show numbers as the file writes them: `1.234,5` is 1234.5.
   - `71 not numbers, e.g. "ERR"` means that these cells are left out of the figures of the column. Mention them when they matter.
   - `The first line holds values, not names` means that the file has no header: ask what the columns are, or say that you do not know. After `could be values`, look at the first line yourself.
   - `all different` behind a column of whole numbers is a hint that they may be names, such as customer numbers: then their mean says nothing.
4. When a question needs more than the digest (a specific row, a filter, a group total), compute it with code on the file instead of estimating.
5. `--sensitivity high` also tells lasting changes of a series that are easy to pass over, `--sensitivity low` only the plainest.
6. The budget is estimated. Add `--tokens digits` for a model that reads every digit as a token (Gemma, Qwen, Mistral), or the name of a model such as `--tokens gpt-4o`, which needs the package `tiktoken`.
7. Use `--json` when a program needs the full profile.

## What to tell the user

- Mention the data size and any missing values or duplicates that affect the answer.
- Name anomalies, level shifts and changes of trend with their timestamps.
- Say how you read a number or a date when the digest called it unclear.
- Say that relationships are correlations, not proof of cause.

## Show the result to a person

Save it as a page with a picture on top, one file that works offline, and give the person its path:

```bash
brillq-digest table orders.csv --report orders.html
```

A name ending in `.svg` saves the picture alone.
