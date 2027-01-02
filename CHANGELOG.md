# Changelog

## 0.1.0 (2 January 2027)

First public release.

- Table profiles: column types, units, missing values, distributions with mean and standard deviation, outliers with the farthest of them, categories, dates, yes or no values, identifiers, text, duplicates, correlations, group effects and example rows.
- Time series profiles: level, Theil-Sen trend, seasonality by autocorrelation in which every point keeps its place in time and local time its hours, taken out as an amount or, where it grows and shrinks with the level, as a share of it, the usual day, week and year as means of each hour, day and month, lasting changes of level and of trend with three levels of sensitivity, the levels told as plain means of whole weeks, days or cycles next to the change, anomalies apart from trend and season, gaps, stretches in which a meter stood still, recent change and key points of the shape. Where most hours rest, as in a shop at night, the rhythm is a week, or something runs at the same hours from one day on, whole days are compared, and the hours that a change comes from are named.
- Figures with four significant digits, or as many as show a tenth of the spread of the values.
- Numbers as people write them: a decimal point or comma, thousands set apart by points, commas, spaces or apostrophes, currencies, percent signs, units, negative amounts in parentheses. The whole column decides how they are read, units are kept, and a scale or an order of day and month that the data leaves open is told; `decimal` and `day_first` settle it.
- Words such as ERR among numbers are counted and quoted, numbers that only name things, such as post codes with a zero in front, get no mean, and `series` names the columns that it leaves out because they hold no numbers.
- CSV with any delimiter, JSON and JSON Lines, rows, column dicts, open files and data frames of pandas, Polars and Arrow.
- Every value keeps a column of its own, also when nested fields, fields with dots in their names and repeated names would get the same one. Fields next to the rows of a JSON answer and comments and titles above the header of a CSV file are told, and so is a first line that holds values instead of names.
- Text digests within a token budget, which covers the whole text with every name in it. Overlong names are shortened, and a warning tells when not even the shortest digest fits. JSON profiles.
- Tokens: an estimate without any package, one for models that read every digit as a token, or a count with `tokens=` and `--tokens`: through `tiktoken` (the extra `tokens`), a `tokenizer.json` or, in Python, a function of your own.
- Every printed figure checked with pandas, SciPy and statsmodels on public tables and series, numbers written by the rules of 19 places of Europe, findings compared with the marks of people, and public questions about data answered by five open models that were shown a digest or the data (`validation/`).
- `brillq-digest table` and `brillq-digest series` commands.
- Agent Skill in `skills/brillq-digest`.
- `brillq-digest demo`: a tour on built-in sample data that needs no setup, and an overview when the command is run without arguments.
- Coloured output on terminals (switched off by `NO_COLOR`), one-line messages instead of tracebacks for wrong input, and `python -m brillq_digest` as a second way to start the tool.
- Visual reports: `brillq-digest table orders.csv --report orders.html` saves the result as an animated picture (`.svg`) or a self-contained page (`.html`), in light and dark.
