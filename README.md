<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/result-dark.svg">
    <img src="docs/result-light.svg" alt="Three months of hourly traffic with its spike, its step up and its daily rhythm written on the curve" width="100%">
  </picture>
</p>

<h1 align="center">brillQ Digest</h1>

<p align="center"><b>A 120,000-token table in under 500 tokens, with every number computed, not guessed.</b></p>

<p align="center">
  <a href="https://pypi.org/project/brillq-digest/"><img alt="Version on PyPI" src="https://img.shields.io/pypi/v/brillq-digest?style=flat-square&label=PyPI&labelColor=2A2F35&color=C9971C&logo=pypi&logoColor=white"></a>
  <a href="https://github.com/brillQ-today/brillq-digest/actions/workflows/ci.yml"><img alt="Status of the tests on Linux, macOS and Windows" src="https://img.shields.io/github/actions/workflow/status/brillQ-today/brillq-digest/ci.yml?branch=main&style=flat-square&labelColor=2A2F35&logo=github&logoColor=white&label=tests%20on%20Linux%20%C2%B7%20macOS%20%C2%B7%20Windows"></a>
  <a href="https://github.com/brillQ-today/brillq-digest/tree/coverage"><img alt="Share of the code that the tests run" src="https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2FbrillQ-today%2Fbrillq-digest%2Fcoverage%2Fbadge.json&style=flat-square&labelColor=2A2F35"></a>
  <a href="validation/README.md"><img alt="Status of the measurement on data made by others" src="https://img.shields.io/github/actions/workflow/status/brillQ-today/brillq-digest/validation.yml?branch=main&style=flat-square&labelColor=2A2F35&logo=github&logoColor=white&label=measured%20on%20data%20of%20others"></a>
  <br>
  <img alt="Python 3.10 or newer" src="https://img.shields.io/badge/python-3.10%2B-C9971C?style=flat-square&labelColor=2A2F35&logo=python&logoColor=white">
  <img alt="No dependencies" src="https://img.shields.io/badge/dependencies-none-C9971C?style=flat-square&labelColor=2A2F35">
  <img alt="numbers: computed, not guessed" src="https://img.shields.io/badge/numbers-computed%2C%20not%20guessed-C9971C?style=flat-square&labelColor=2A2F35">
  <a href="LICENSE"><img alt="Licence: Apache 2.0" src="https://img.shields.io/badge/licence-Apache%202.0-C9971C?style=flat-square&labelColor=2A2F35"></a>
</p>

<p align="center">
  <a href="https://brillq.today"><b>brillq.today</b></a> ·
  <a href="#-quick-start">Quick start</a> ·
  <a href="#-every-result-is-a-picture">Pictures and reports</a> ·
  <a href="#-side-by-side">Side by side</a> ·
  <a href="#-measured-on-data-made-by-others">Measured</a> ·
  <a href="#-usage">Usage</a> ·
  <a href="#-the-brillq-family">The brillQ family</a>
</p>

<table>
  <tr>
    <td width="50%" valign="top"><b>🧮 Computed, not guessed</b><br>Ranges, quantiles, categories, correlations and outliers, worked out in code.</td>
    <td width="50%" valign="top"><b>📈 Reads time series</b><br>Trend, rhythm with its high and low hours, anomalies and lasting changes, each with its moment. Also where rows are missing, a meter stood still or nothing happens at night.</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><b>🌍 Numbers from anywhere</b><br><code>1.234,56 €</code>, <code>12,5 %</code>, <code>(1 200)</code>: the whole column tells how to read them, and units are kept.</td>
    <td width="50%" valign="top"><b>🚩 Says what is open</b><br>A scale, or an order of day and month, that the data does not settle is told, not guessed in silence.</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><b>📏 Fits your token budget</b><br>You set the size, names included; the least important facts go first. Estimated, or counted with the tokenizer of your model.</td>
    <td width="50%" valign="top"><b>🔌 Takes what you have</b><br>CSV, JSON, rows, columns or a data frame of pandas, Polars or Arrow. Nothing to configure, and no value gets lost.</td>
  </tr>
</table>

## 🚀 Quick start

```bash
pip install brillq-digest
brillq-digest demo
```

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/demo-dark.svg">
    <img src="docs/demo-light.svg" alt="brillq-digest demo: the command is typed, then its real output appears" width="100%">
  </picture>
</p>

The demo runs in about a second on built-in sample data, with no API key, no network and no configuration, and the animation shows its real output. The data is made up and generated on the spot; every number in the digests is computed from it. If the command is not found, `python -m brillq_digest demo` does the same.

## 🎨 Every result is a picture

`--report FILE` saves the result as a page you can send to anyone: the animated picture first, then the details in tables. It is one file that works offline, runs no scripts, loads nothing and follows the light or dark setting of the reader. A name ending in `.svg` saves the picture alone, ready for a README or a pull request.

```bash
brillq-digest table orders.csv --report orders.html
brillq-digest demo --report demo.html
```

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/more-dark.svg">
    <img src="docs/more-light.svg" alt="5,000 orders, column by column, and what the model has to read before and after." width="100%">
  </picture>
</p>

<p align="center"><sub>5,000 orders, column by column, and what the model has to read before and after. Both pictures on this page are drawn by the tool from a real result.</sub></p>

## 🆚 Side by side

| | Pasting the rows | `describe()` of a data frame | brillQ Digest |
|---|:---:|:---:|:---:|
| Fits any table into the prompt | — | ✅ | ✅ |
| Numbers are computed | — | ✅ | ✅ |
| Shares of categories, dates, identifiers | the model counts | in part | ✅ |
| Correlations and which group explains what | — | — | ✅ |
| Trend, season, anomalies and lasting changes | — | — | ✅ |
| Numbers such as `1.234,56 €`, and a word when the scale is open | the model guesses | — | ✅ |
| Fits a token budget you choose | — | — | ✅ |
| Written for a language model | — | — | ✅ |

## 📏 Measured on data made by others

<p align="center">
  <picture>
    <source media="(max-width: 700px) and (prefers-color-scheme: dark)" srcset="docs/measured-phone-dark.svg">
    <source media="(max-width: 700px)" srcset="docs/measured-phone-light.svg">
    <source media="(prefers-color-scheme: dark)" srcset="docs/measured-dark.svg">
    <img src="docs/measured-light.svg" alt="67,211 of 67,249 figures about public tables are right. Figures that are right (checked with pandas, SciPy and statsmodels, for 486 public tables): brillQ Digest 99.9%. Right answers of AI models (133 questions about 27 tables, put to five open models): with the digest, 800 tokens 37.7%, with describe() of pandas, 800 tokens 29.9%, with the first rows, 800 tokens 15.2%, with the first rows, 8,000 tokens 14.6%. Numbers as 19 places of Europe write them (1,174 columns of 248 tables): read as the same numbers 99.1%, misread without a word 0.0%. Right rhythm named (225 hourly series that repeat every day or week): brillQ Digest 95.6%, highest autocorrelation peak 92.9%. Rhythm named where there is none (261 yearly series): brillQ Digest 1.9%, highest autocorrelation peak 27.2%. Lasting changes as people mark them (F1 score on 10 series, five people each): brillQ Digest 74.2%, bocpd, the best of 13 algorithms 66.4%, no change named at all 53.2%. Unusual stretches told (61 that people marked in 34 series): brillQ Digest 63.9%, 3 standard deviations 63.9%. Mostly missed: single cells, which need the table itself, and steps no larger than the usual spread of the values (1 in 5 is told)." width="100%">
  </picture>
</p>

Every figure that brillQ Digest prints about 486 public tables, from [seaborn](https://github.com/mwaskom/seaborn-data), [Vega](https://github.com/vega/vega-datasets) and [R packages](https://github.com/vincentarelbundock/Rdatasets), was computed a second time with pandas, SciPy and statsmodels. The same tables were then written by the rules that the [Unicode CLDR](https://cldr.unicode.org/) gives for 19 places of Europe. The series come from the [M4 competition](https://github.com/Mcompetitions/M4-methods), [Numenta](https://github.com/numenta/NAB) and the [Alan Turing Institute](https://github.com/alan-turing-institute/TCPD), with marks that people made.

- **The figures are right, and they fit.** 67,211 of 67,249 agree in every printed digit. The 38 others come from three files in which `-` or `?` stands in a cell: a gap for Digest, a word for pandas. Every text keeps to a budget of 200, 400 or 800 tokens, counted with the tokenizer of GPT-4o. With names of 300 characters for the table and every column, 484 of 486 still do.
- **Models answer better with it.** Five open models got 133 public questions about 27 tables. With a digest of at most 800 tokens 37.7% of their answers are right, with `describe()` of pandas in as many tokens 29.9%, with the first rows 15.2%, and with ten times as many tokens of rows 14.6%. Most of the other questions need a calculation with all rows, which no short text replaces.
- **Numbers keep their meaning.** From `1.234,50 €` to `1’234.5`, 99.1% of the columns are read as the same numbers. For the others Digest says that the scale is open. None is misread without a word.
- **A rhythm is found, and rarely made up.** The day or the week is named in 95.6% of the hourly series, and in as many of them when four stretches of rows are missing. Yearly series have no rhythm, and 1.9% get one by mistake. The highest peak of the autocorrelation gives one to 27.2%.
- **Lasting changes are told, with their moment.** Against the marks of five people on ten series kept aside, Digest scores 0.74 for F1 and 0.66 for covering. The best of the 13 algorithms that the authors of the data compared reach 0.66 in each. Ten series are few, so chance can have a part in this order. In made-up readings of houses, a car that is charged at night from one day on is told at its day in 94%, and its hours are named in 96%.
- **What it misses.** Single cells: questions about one cell of a small table are answered right in 38.9% with a digest, and in 59.5% with the whole table. Of the unusual stretches that people marked it tells 63.9%, as many as a simple rule. A step no larger than the usual spread of the values is told in one case of five, a shop that sells a quarter more from one day on in two of five, and a short series that wanders gets changes that are none. So look at the curve too. More in [validation/README.md](validation/README.md).

brillQ ran the measurement; the data, the labels and the reference tools are the work of others. [GitHub repeats it](https://github.com/brillQ-today/brillq-digest/actions/workflows/validation.yml) after every change of the code, and so can you: `python validation/run.py --check`. If you try the library on data of your own, [tell us what came out](https://github.com/brillQ-today/brillq-digest/issues/new?template=2-measurement.yml), good or bad.

## 💡 In plain words

Pasting data into a prompt fails twice. Large data does not fit, or costs a fortune in tokens, and data that fits is read badly: models miscount, average in their head, overlook the one outlier and cannot see a weekly pattern in thousands of numbers.

brillQ Digest does the reading in code. It computes what an analyst would look at first (types, ranges, distributions, categories, correlations, trends, seasonality, lasting changes and outliers) and writes it as short, plain text that fits a token budget you choose. A table of about 120,000 tokens becomes a description of a few hundred, and every number in it is calculated from the data, not guessed by the model.

Use it whenever an agent has to reason about a CSV file, a data frame or a time series. A table that fits into the prompt is better shown as it is when the question is about single cells: a digest leaves them out.

## ✨ What it does

What a digest contains:

- 📋 **tables:** type and unit of every column, missing values, distribution (quantiles, mean, standard deviation, outliers, skew, zeros), categories and their shares, date ranges and their regularity, correlations with the strong ones first, which category explains a numeric column, duplicate rows, and typical and extreme example rows;
- 📈 **time series:** level, robust trend, seasonality, the hours, days or months in which the values are usually high and low, lasting changes of level and of pace with the hours they come from, anomalies, gaps, stretches in which a meter stood still, recent change and the shape of the curve as a dozen key points;
- 🔎 **how the data was read:** the decimal mark, values converted from another unit, numbers and dates that can mean two things, and what stands next to the rows.

Every number in the digest is calculated from the data. The text fits a token budget you set, dropping the least important parts first. The budget covers the whole text, with its first line and every name in it. Names of tables and columns that are too long keep their beginning and their end. If not even the shortest digest fits, you hear about it: a `BudgetWarning` in Python, exit code 1 on the command line.

## 🧪 Example

A 5,000-row CSV of orders (199 KB, about 120,000 tokens) becomes about 400 tokens:

```text
orders.csv: 5,000 rows x 7 columns.
Columns:
- order_id (identifier, 5000 unique)
- date (date/time): 2025-01-01 to 2025-03-25, 84 distinct values, about 60 rows each
- region (category, 4 values): East 25%, West 25%, North 25%, South 25%
- units (integer): min 1, p25 10, median 20, p75 30, max 40, mean 20.24, std 11.51
- unit_price (numeric): only 3 values: 19.9 (33%), 24.9 (33%), 29.9 (33%), mean 24.9, std 4.08
- discount_pct (integer): only 3 values: 0 (60%), 5 (20%), 10 (20%), mean 2.963, std 3.981; 60% zeros, right-skewed
- revenue (numeric): min 17.91, p25 239.2, median 473.1, p75 710.1, max 1196, mean 489.5, std 294.9
Relationships:
- units and revenue: r = 0.95 (strong positive)
- other correlations: unit_price with revenue 0.28, discount_pct 0.00; discount_pct with revenue -0.07; units with unit_price 0.01, discount_pct 0.00
Example (first row): order_id=A100000, date=2025-01-01, region=North, units=21, unit_price=19.9, discount_pct=5, revenue=397.0
Example (highest discount_pct): order_id=A104999, date=2025-03-25, region=North, units=17, unit_price=29.9, discount_pct=10, revenue=457.47
```

Three months of hourly traffic (2,160 points, about 28,000 tokens as raw rows) in fewer than 400 tokens:

```text
Series requests_per_hour: 2,160 points, 2025-01-01 to 2025-03-31 23:00, every hour.
Level: mean 496.2, median 497.5, std 82.58; min 320 at 2025-01-03; max 1290 at 2025-01-26 11:00; first 341, last 530.
Trend: rising (robust slope 1.933 per day, last 216 points vs first 216 +36.4%).
Seasonality: repeats every 24 points (one day), autocorrelation 0.94.
Usual day (mean of each hour without anomalies, 6 key points): 00:00 413.2, 02:00 423.4, 09:00 552.9, 12:00 575.5, 14:00 567.8, 23:00 421.5.
Level shifts (mean of whole weeks): at 2025-02-24 04:00 481.1 -> 544.3.
Anomalies: 2025-01-26 11:00 1290 (z +62.1).
Recent: last 216 points mean 578.3 vs 566.8 before (+2.0%).
Shape of the mean over 4 days (5 key points): 2025-01-01 420.3, 2025-02-22 482.3, 2025-02-26 538.4, 2025-02-27 542.9, 2025-03-31 23:00 582.7.
```

Three months of hourly readings of a house (2,149 points, about 32,000 tokens as raw rows) in fewer than 500 tokens. The meter stood still for two days, eleven hours were never sent, and from 25 February on a car is charged in the first hours of every night:

```text
Series house_kwh: 2,149 points, 2026-01-01 to 2026-03-31 23:00, every hour, 1 gap (11 points missing).
Level: mean 0.6881, median 0.56, std 0.4491; min 0 at 2026-02-02; max 2.35 at 2026-03-04; first 0.47, last 0.54.
Trend: rising (robust slope 0.003929 per day, last 216 points vs first 216 +50.7%).
Seasonality: repeats every 24 points (one day), autocorrelation 0.92.
Usual day (mean of each hour without anomalies and unchanging values, 8 key points): 00:00 1.165, 03:00 1.167, 04:00 0.4583, 07:00 0.7124, 12:00 0.4426, 15:00 0.5174, 19:00 0.952, 23:00 0.5125.
Unchanging: 0 from 2026-02-02 to 2026-02-03 23:00 (48 points).
Level shifts (mean of whole weeks): at 2026-02-25 0.5829 -> 0.8781 (most of it at 00:00 to 03:00).
Anomalies: 2026-02-02 19:00 0 (z -13.4).
Recent: last 216 points mean 0.888 vs 0.8856 before (+0.3%).
Shape of the mean over 4 days (7 key points): 2026-01-01 0.5848, 2026-01-31 0.5911, 2026-02-04 0.5534, 2026-02-06 0.5851, 2026-02-23 0.581, 2026-02-27 0.8739, 2026-03-31 23:00 0.8874.
```

The car is one change of the days, told with its hours, and not an anomaly on each of 35 nights. All three examples use the made-up data of the built-in demo (`brillq_digest.demo.orders_csv()`, `traffic_series()` and `meter_series()`), so they can be reproduced exactly.

A lasting change can be a step or a turn of the trend. In the [monthly count of British drivers killed or seriously injured](https://github.com/alan-turing-institute/TCPD/tree/master/datasets/seatbelts) from 1969 to 1984, seat belts became compulsory at the end of January 1983:

```text
Level shifts (mean of whole years): at 1973-11-01 2053 -> 1799; at 1983-02-01 1625 -> 1278.
```

The first step falls into the oil crisis of 1973.

### 🌍 Numbers as people write them

| In the file | In the digest |
|---|---|
| `18.250,0 kWh` · `987,4 kWh` | `Decimal comma: "18.250,0 kWh" is 18250.` and a column in `kWh` |
| `0.8 MWh` among `750 kWh`, `640 kWh` | 800 kWh, and `1 converted from MWh` |
| `(1 200,00)` in an account | -1200, and `1 in parentheses, read as negative` |
| `1.234` · `2.500` · `9.800`, and nothing that decides | `Scale unclear in Betrag: "1.234" is read as 1234, could be 1.234.` |
| `03/04/2026`, and nothing that decides | `Order of day and month unclear in day: "03/04/2026" is read as 2026-04-03, could be 2026-03-04.` |

The last two lines go as soon as you answer them: `--decimal ,` and `--day-first`, or `decimal=","` and `day_first=True` in Python.

## 📦 Install

```bash
pip install brillq-digest
```

Python 3.10 or newer, no dependencies. Data frames of pandas, Polars and Arrow are accepted but not required. To count tokens with a real tokenizer, install `tiktoken` as well; the extra `brillq-digest[tokens]` asks for the same:

```bash
pip install brillq-digest tiktoken
```

Run `brillq-digest` without arguments for an overview and `brillq-digest --help` for every option. Output is coloured on a terminal (set `NO_COLOR=1` to switch that off). Wrong input gets a one-line message and exit code 2, not a traceback.

## 📖 Usage

```python
from brillq_digest import digest_series, digest_table, digest_table_series

prompt_part = digest_table("orders.csv", budget=600)              # path or text, CSV or JSON
prompt_part = digest_table(rows, budget=600)                       # list of dicts, dict of columns, DataFrame
prompt_part = digest_series(values, timestamps, name="requests", budget=300)
prompt_part = digest_table_series("traffic.csv", time_column="time", budget=900)

digest_table("umsatz.csv", decimal=",", day_first=True)            # when the data itself leaves it open
digest_series(values, timestamps, sensitivity="high")              # low, normal or high: which lasting changes are told
digest_table(rows, budget=600, tokens="gpt-4o")                    # counted with its tokenizer instead of estimated

from brillq_digest import profile_table, profile_series            # the same facts as a dict
from brillq_digest import count_tokens                             # the tokens of any text, estimated or counted
```

Command line:

```bash
brillq-digest table orders.csv --budget 600
brillq-digest series traffic.csv --time time --value requests --budget 300
brillq-digest table umsatz.csv --decimal , --day-first
brillq-digest series traffic.csv --time time --sensitivity high
brillq-digest table orders.csv --tokens gpt-4o
brillq-digest table orders.csv --json
curl -s https://api.example.com/orders | brillq-digest table -
```

`--time` names the column with the dates. Without it the points are numbered, and a line on standard error says which column holds dates.

A digest that is longer than its budget is printed with a warning, and the exit code is 1.

JSON may be a list of objects or of lists, JSON Lines, an object of columns, or an answer that holds one list of objects next to other fields, as APIs send it.

**No value gets lost on the way.** Fields of nested objects get names such as `customer.city`. If the data also has a field that is itself called `customer.city`, that one is written with quotation marks, `"customer.city"`, in whatever order the two come. A name that is used twice gets a number. What stands next to the rows of a JSON answer, such as a station or a unit, and the comments and title lines above the header of a CSV file are told in a line of their own. If the first line of a file or of a list of rows holds values instead of names, it is a row like the others, the columns are called `column_1`, `column_2` and so on, and the digest says so. If it could be either, such as `1,2,5`, it gives the names, and the digest says that too. Excel's `sep=;` is followed. A digest of all series of a table ends with the columns that it leaves out because they hold no numbers: `Not numeric: city, state.`

## 🧮 How the numbers are found

- **Column types** are detected per column: numbers, dates, yes or no values, categories, identifiers and free text. Values such as `NA`, `null` or `-` count as missing; in a column of words `none` is a word like any other. Comment lines (`#`) above the header of a CSV file are no rows. Infinite values are counted and left out of the statistics. Yes or no takes `true` and `false`, or both words of a pair such as `yes` and `no` or `Y` and `N`; a column that holds only `N` is a category.
- **Words among numbers**, such as `ERR` or `<0.5`, leave a column numeric when more than half of its cells are numbers and the others repeat a few words. They are counted, and the most common one is quoted: `71 not numbers, e.g. "ERR"`. Where the others are names such as `85123A`, a column is numeric only from 95% numbers on; as text it says how many of its cells are numbers, from 80% on.
- **Numbers that only name things** are identifiers, categories or text, without a mean: whole numbers that only go up, or that stand in no order, never repeat and lie close together, as shuffled order numbers do; numbers filled up with zeros, such as the post code `01056`; codes such as `12E4`; article numbers (EAN, UPC) whose check digits are all right. Other whole numbers that never repeat may be names too: when they lie close together or all have as many digits, the digest adds `all different`. Whole numbers such as `20250304` are dates when every one of them is a day, and the digest says that they are written that way.
- **Numbers** are read by the column as a whole, because one value settles the others: after `1.234,5` the comma stands before the decimals in every cell. Thousands may be set apart with points, commas, spaces or apostrophes. Currencies, percent signs and units may stand before or after the number, and the column keeps them; a line of units below the header is read as such. Values in kWh and MWh, or in K and M, are brought to one unit, and the digest says how many. When no value of a column settles it, the other columns of the table do. When they do not either, a file with semicolons is taken to come from a country that writes a comma before the decimals, an amount of money in any other file to have two decimals or none, any other number is read as a program would read it, and the digest says what else it could be.
- **Dates** are read in ISO and the common orders of day and month, a column in one order. When every date fits both, the other columns decide, then you; otherwise the day comes first and the digest says that it is open. Dates with different time zones are given in UTC.
- **Outliers** in tables lie more than three interquartile ranges beyond the quartiles. The digest gives their number, the limit and the three farthest.
- **Figures** are written with four significant digits, or with as many as it takes to show a tenth of the spread of the values: the frequency of a grid reads 50.021 Hz and an air pressure 1013.24 hPa, not the same number all day.
- **Trend** is the Theil-Sen slope, the median of the slopes between all pairs of points, which outliers do not pull. In a series with a rhythm it is the slope of whole cycles, and the two ends that are compared are whole cycles as well: the hour at which a series happens to stop says nothing about its trend. A series is rising or falling when this slope moves it by more than half a standard deviation, that of the values without their rhythm: day and night lie far apart in a series that goes nowhere as well.
- **Seasonality** is the strongest autocorrelation peak after removing the linear trend, tried at the natural periods of the time step (day and week for hourly data, week, month and year for daily data). The curve has to dip and rise again, so neighbours that are alike are not taken for a rhythm, and neither are levels that go up and down. Next to the top of a smooth curve, such as a temperature that is read every minute, noise decides which distance fits best, so the curve is compared with distances that are a twenty-fourth of the period away. Every point keeps its place in time, so rows that are missing shift nothing and a few gaps hide no rhythm. Rows with the same time share one place; when they are more than one in ten, the calendar is not used. Hours are those of the times that the digest shows, so a year of local time keeps them over its days of 23 and 25 hours.
- **Without the rhythm** means: each value without the usual distance, at its hour or day, to the level around it. Where the rhythm grows and shrinks with the level, it is the usual share of that level instead. So when a building uses a third less from one day on, that is one level shift and no row of anomalies. Shares are taken when they fit four of five points much better, in eight cycles or more of values that are not below zero.
- **Usual day, week and year** are plain means: of each hour, of whole days of the week, of each month. A rhythm of a day is told by its hours, one of a week by its days and hours, one of a year by its months. The line names what is left out, because it would mislead: anomalies, unchanging stretches, and the trend where it moves a mean by more than a twentieth of the distance between the highest and the lowest, as a strong rise lifts the last months of every year. Of a day it tells up to eight hours that keep its shape, always with the highest and the lowest.
- **Lasting changes** are the joints between straight lines. The series without its season and its extreme values is laid out in as many straight pieces as it supports, by least squares. A joint counts when one line through both pieces would leave clearly more behind than two, allowing for the length of the pieces and for how much neighbouring points resemble each other, and when the move is large enough to be seen in the whole. Where one joint does as well as two close ones, as at a sudden jump, one is told. A step between two parallel pieces is a level shift, a bend a change of trend. `sensitivity` says how plain a change has to be: `low` tells few and sure ones, `high` also those that many people would pass over. A budget that has no room for all keeps the plainest ones and gives the number of the others. What goes up or down smoothly, as the sales of a shop do before winter, is a bend and no step: a step comes from one point to the next, or a smooth curve through the points around it fits clearly better with it than without. Where a day or a week repeats, a year may hide in the values, and a step in doubt is not told. Elsewhere a single one in doubt is told as a step. A slope between readings of a day counts when it holds for two days or more, and a pause of a day and a half is two steps. A joint at which the levels are alike is a bend when one bent line does nearly as well, it stays as a turn of the trend when the other joints do not hold without it, and it is nothing otherwise.
- **The levels beside a shift** are plain means of the values in the file, so anyone can compute them again. The line says of what: of whole weeks right before and after it (one to four of them, a twentieth of the series), of whole days or whole cycles where no week fits, and elsewhere of ten points, or a twentieth of them in a longer series. A level ends at the next change, and a short one between two changes is one mean for both. Nothing is left out but a wrong reading, one that is farther from all usual values than these are from each other, and then the line adds `without outliers`. A shift that these means do not show is not told.
- **Whole days** are compared where points say little. Where the rhythm is a week, each day is compared without what is usual on its day of the week, so a holiday is an anomaly and no change. Where a third of the values rest at one value, as in a shop at night or on a solar roof, a day counts by what its hours usually bring. Where something runs at the same hours from one day on, as a car that is charged every night, it is one change of the days, told with the hours most of it comes from. All of this takes twelve whole days or more. In daily values with a rhythm of a week, whole weeks tell that something lasts, and single days tell on which of them it began.
- **Unchanging** stretches are places where one value stands still far longer than it usually does, as when a meter fails: at least six points, and three times as long as the longest of the usual ones. They are told with their first and last moment, and they make neither a trend nor a change of level.
- **Anomalies** are points at least five robust standard deviations away from the median of the points around them, a tenth of the series, without the trend and the seasonal pattern. What nine of ten points stay within counts as usual, and an hour at which the values lie farther apart, as in the evening of a house, has a standard deviation of its own. Neighbouring points are one event, told by the farthest of them. The slope that the series has in most places is taken out first, so the steps of a price that climbs are none. A level of its own at an end is none either, and neither is what runs at its usual hours.
- **Shape** keeps the points that best preserve the curve (Ramer-Douglas-Peucker): of the rolling median, and in a series with a rhythm of the mean over whole cycles.
- **Group effects** report when a category explains at least 10% of the variance of a numeric column, also after allowing for the number of categories.

## 🔢 Counting tokens

A digest has about two characters per token, prose about four, so a fixed number of characters would not do. `tokens=` in Python and `--tokens` on the command line say how to count:

| | For | Needs |
|---|---|---|
| `estimate`, the default | GPT-4o, GPT-5 and other models that read numbers in groups of three digits, such as gpt-oss and Granite | nothing |
| `digits` | models that read every digit as a token, such as Gemma, Qwen and Mistral; a digest takes about a fifth more there | nothing |
| `gpt-4o`, `o200k_base`, `cl100k_base` … | the models of OpenAI | the package `tiktoken`, which downloads the table of an encoding once from OpenAI |
| the path of a `tokenizer.json` | any open model | the package `tokenizers` |
| a function from a text to a number, in Python | any other model, for example by asking the API of its provider | |

The estimate cuts a text where the tokenizer of GPT-4o cuts it, so numbers, spaces and punctuation are exact, and only the words are guessed. On digests of public tables it is off by 2% on average. Because it can be too low, a digest is laid out with a more careful count, which leaves a tenth to a fifth of the budget unused. With a tokenizer that you name, the digest fills the budget and keeps to it exactly.

## 🤖 Agent Skill

`skills/brillq-digest/SKILL.md` teaches an agent to digest data files before reasoning about them instead of reading raw rows. Copy the folder into your agent's skills directory.

## ⚠️ Limitations

- One table at a time; joins and pivots are up to you.
- Columns with mixed types are described by their dominant type, with the number of the cells that are not of it.
- Customer numbers and post codes that repeat and have no zero in front look like quantities and are told as such.
- A first line that holds only words is taken for the names, also when the file has no header. The digest shows it: a column is then called `Berlin`.
- Dates need four digits for the year, digits for the month, and the year first when nothing stands between them. `25.01.25` and `25 Jan 2025` are words in `table`, `25012025` is a number there, and `series` refuses all three in one line.
- In a series that grows many times over, ordinary swings near its end can look unusual. Digest the logarithm of such values.
- A series that wanders, such as a price, has stretches that look like lasting changes, and short ones more so. A step as small as the usual spread of the values is mostly not told. `--sensitivity` moves the limit in either direction.
- In daily values with a rhythm of a week, the year is not taken out. Its course is told as changes of trend, and a step that comes while the year moves the values as much is mostly missed. A cold spell of some weeks in the load of a heat pump can be told as a level shift.
- The year in daily temperatures is named when it stands out from the weather. Where the days of one month differ as much as summer and winter do, it can be missed, and its course is told as changes of trend or of level.
- Whole days are compared from twelve of them on. The last points of a series at a level of their own are a level shift when they are at least a twenty-fifth of the series; fewer read as a turn of the trend with an anomaly.
- A column of numbers such as `1.234` or `1,759 €` can be thousands or decimals. Digest says so; only you can settle it.
- Seasonality without a time column is searched up to a period of 400 points, in series longer than 3,000 points on the latest 3,000.

## 🧰 The brillQ family

Ten small tools by [brillQ](https://brillq.today) for people who build with AI agents. Each works on its own, has no dependencies and shows its result as a picture.

| | |
|---|---|
| [brillQ Playbook](https://github.com/brillQ-today/brillq-playbook) | ten skills that teach coding agents to build agent systems |
| [brillQ Probe](https://github.com/brillQ-today/brillq-probe) | an MCP server seen the way an agent sees it |
| [brillQ Schema](https://github.com/brillQ-today/brillq-schema) | one JSON Schema for every model provider |
| **brillQ Digest** | tables and time series in a few hundred tokens |
| [brillQ Patch](https://github.com/brillQ-today/brillq-patch) | applies the patches models actually write |
| [brillQ Flow](https://github.com/brillQ-today/brillq-flow) | holds back tool calls that prompt injection may have caused |
| [brillQ Ledger](https://github.com/brillQ-today/brillq-ledger) | approvals, exactly-once actions and budgets |
| [brillQ Fuse](https://github.com/brillQ-today/brillq-fuse) | a circuit breaker for runs that loop or overspend |
| [brillQ Signal](https://github.com/brillQ-today/brillq-signal) | checks agent traces against the OpenTelemetry conventions |
| [brillQ Culprit](https://github.com/brillQ-today/brillq-culprit) | finds the step that broke a failed run |

## 🤝 Quality, security and contributions

| | |
|---|---|
| **Tests** | [run on GitHub](https://github.com/brillQ-today/brillq-digest/actions/workflows/ci.yml) after every change and every week: Linux with Python 3.10 to 3.15, Windows and macOS with Python 3.13, together with checks of types and style |
| **The family** | [one agent that uses all ten](https://github.com/brillQ-today/brillQ-today/tree/main/integration): after every push this library [runs together with the nine others](https://github.com/brillQ-today/brillq-digest/actions/workflows/family.yml) |
| **Coverage** | [a public page](https://github.com/brillQ-today/brillq-digest/tree/coverage) shows for every file which lines and branches the tests run |
| **Validation** | [validation/](validation/README.md): the library measured on data and labels made by others, with what it misses; [repeated on GitHub](https://github.com/brillQ-today/brillq-digest/actions/workflows/validation.yml) after every change of the code |
| **Security** | [SECURITY.md](SECURITY.md): what the library touches, its known limits, and how to report a vulnerability |
| **Contributions** | [CONTRIBUTING.md](CONTRIBUTING.md): where to start, how to set up, and what we look for |
| **Citation** | [CITATION.cff](CITATION.cff), also behind "Cite this repository" on GitHub |

## 📄 Licence

Apache License 2.0. Copyright 2026 brillQ sp. z o.o. The fonts in the reports (Poppins, Caveat, JetBrains Mono) are under the SIL Open Font License 1.1.

Contact: hello@brillq.today

## 🔗 Links

- [brillq.today](https://brillq.today)
