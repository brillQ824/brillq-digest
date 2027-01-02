# Measured on other people's data

The tables, the series, the marks in them and the questions with their right answers come from the people named below. The figures are checked with pandas, NumPy, SciPy and statsmodels, and the rules by which a country writes its numbers come from the Unicode CLDR. brillQ ran the measurement. `run.py` repeats it.

## What was asked

1. Is every figure in the printed text right, and does the text keep to its token budget?
2. Are the same numbers read when they are written as in other countries, and does Digest say so when a column can mean two things?
3. Does Digest name the right rhythm, and none where there is none?
4. Does it tell the unusual stretches and the lasting changes that people marked?
5. Do AI models answer questions about data better with a digest than with the data itself in as many tokens?

## Whose data and tools

| Source | Used here | Version | Licence |
|---|---|---|---|
| [seaborn-data](https://github.com/mwaskom/seaborn-data) | every CSV file | commit `71e2436` | none stated |
| [vega-datasets](https://github.com/vega/vega-datasets) | every CSV and TSV file | commit `a735a05` | BSD 3-Clause |
| [Rdatasets](https://github.com/vincentarelbundock/Rdatasets) | an eighth of the tables with up to 100,000 cells, drawn by a hash of the name, and the monthly and quarterly series | commit `1dcc2bf` | GPL 3 |
| [M4 competition](https://github.com/Mcompetitions/M4-methods) | 414 hourly series, and a fortieth of the yearly ones, drawn by a hash | commit `6c1067e` | none stated |
| [Numenta Anomaly Benchmark](https://github.com/numenta/NAB) ([Lavin and Ahmad, 2015](https://arxiv.org/abs/1510.03336)) | 58 series with 116 marked windows | commit `ea702d7` | MIT |
| [Turing Change Point Dataset](https://github.com/alan-turing-institute/TCPD) ([van den Burg and Williams, 2020](https://arxiv.org/abs/2003.06222)) | 25 series, each marked by five people, and the results of the authors for 13 algorithms and for naming no change at all | commit `86aa8eb` | MIT |
| [InfiAgent-DABench](https://github.com/InfiAgent/InfiAgent) ([Hu et al., 2024](https://arxiv.org/abs/2401.05507)) | 133 questions of analysis about 27 CSV files, with their answers | commit `3d6c4a7` | Apache 2.0 |
| [TimeSeriesExam](https://github.com/moment-timeseries-foundation-model/TimeSeriesExam) ([Cai et al., 2024](https://arxiv.org/abs/2410.14752)) | 141 questions about time series, each with two to four options | commit `384cf50` | MIT |
| [WikiTableQuestions](https://github.com/ppasupat/WikiTableQuestions) ([Pasupat and Liang, 2015](https://arxiv.org/abs/1508.00305)) | 75 questions about single cells of tables from Wikipedia, with their answers | commit `7d455a5` | CC BY-SA 4.0 |
| Gemma 4 E4B, gpt-oss 20B, Granite 4.2 8B, Ministral 3 8B, Qwen 3.5 9B | the models that answered, compressed to about four bits per weight, run with [llama.cpp](https://github.com/ggml-org/llama.cpp) `b13876` (MIT) | hashes in `open_models.py` | Apache 2.0 |
| pandas, NumPy, SciPy, statsmodels | every printed figure, computed a second time | 3.1.2, 2.6.0, 1.18.1, 0.15.0 | BSD 3-Clause |
| [Babel](https://github.com/python-babel/babel) with the [Unicode CLDR](https://cldr.unicode.org/) | how numbers, amounts in euros and percentages are written in 19 places of Europe | 2.19.0 | BSD 3-Clause, Unicode licence |
| [rs-bpe](https://pypi.org/project/rs-bpe/) | the tokens of a text in o200k_base, the vocabulary of GPT-4o and GPT-5 | 0.1.0 | MIT |

## How it was measured

- **Figures.** Every figure in the printed text is computed again from the file. It must agree in all printed digits. For a series that is every level, slope, moment and z-score, the means of the usual day, week and year with what they leave out, the hours that a change is said to come from, and that a told jump shows in its levels. The second computation does not look for lasting changes itself: it takes their places from the text and checks what is said about them. The levels beside a jump have to be the plain means of as many weeks, days, cycles or points next to it as the text says, and the direction of the trend has to follow from its slope.
- **Notations.** The columns of the same tables that hold only numbers are written anew by the rules of 19 places, such as `1.234,5` in Germany, `1 234,5` in Poland and `1’234.5` in Switzerland, as plain numbers, as amounts in euros or as percentages. Digest gets the whole table in this form and no hint. A column is right when its minimum, maximum, quartiles, mean and standard deviation are those of the plain numbers.
- **Rhythm.** Hourly series should repeat every day or week, monthly ones every 12 points, quarterly ones every 4. The monthly and quarterly series are those with a clear season (a strength of at least 0.64, the limit of the R package forecast). Yearly series have no calendar rhythm, so any claim is false. The simple rule for comparison takes the highest peak of the autocorrelation. For the row with missing rows, four stretches of 1 to 30 hours are taken out of every hourly series.
- **Unusual stretches.** A marked window is found when a listed anomaly lies in it. Digest lists at most six events per series, so the simple rules are held to six as well.
- **Lasting changes** are scored with F1 and covering, as the authors of the dataset define them. A change within 5 points of a mark counts as found. Made-up series, 200 of each kind, tell how often chance alone is taken for a change. Everyday series are made up as well, 100 of each kind: 90 days of what a shop takes in each hour that is closed at night, and of what a house takes from the grid, with a washing machine on three evenings of ten. In some of them the shop sells more from one day on, or a car is charged from midnight to four on nine nights of ten.
- **Answers of models.** Each of the five models read every question with every view of the data once, at temperature 0, and had 1,000 tokens to reply (`answers.py`). An answer is right when it says the same, or the same number: half a percent is allowed, because a digest shows four digits, but a whole number of up to four digits has to be exact. A question with several parts is right when all of them are. A reply without an answer is wrong. The measures, the views and this rule were fixed beforehand, and the wording of the questions to the models was chosen on the other half. The intervals come from drawing the tables 10,000 times anew. The answers are stored (`answers.csv`). A fingerprint of every text that they read stands beside their answers, so `run.py` can tell how many of the 482 digests this version writes otherwise. They are 232: 60 about tables, 138 about series and 34 about cells. A digest of a series tells what a day and a week look like and names the hours of a change, numbers that only name things get no mean, and close values are written with more digits. The answers in the tables below are those to the texts that the models read.
- **Two halves.** A hash of the name splits files and series. One half served to find mistakes in the library and to set its rules. The other was kept aside, and the tables below show it where nothing else is said. Figures have a right answer, so differences were followed up in all files.
- Digest runs with its default settings where nothing else is said. Ranges in brackets are 95% intervals: Wilson's for shares, and for notations and scores the tables or series drawn anew 4,000 times.

## Results

### Figures and budget

| | Cases | Right |
|---|---:|---:|
| Printed figures about tables | 67,249 | 67,211 = 99.9% (99.9-100.0) |
| Printed figures about series | 5,019 | 5,019 = 100.0% (99.9-100.0) |
| Tables in which every figure agrees | 486 | 483 = 99.4% (98.2-99.8) |
| Series in which every figure agrees | 88 | 88 = 100.0% (95.8-100.0) |
| Tables told within 200, 400 and 800 tokens | 486 | 486 = 100.0% (99.2-100.0) each time |
| Series told within 200 and 400 tokens | 88 | 88 = 100.0% (95.8-100.0) each time |
| The same tables with names of 300 characters or more | 486 | 486, 486 and 484 |
| The same series with names of 300 characters or more | 88 | 88 and 88 |

- All 38 figures that differ come from three files with cells that hold only `-` or `?`. Digest takes them for missing values, pandas for text.
- **Names count as well.** For the last two rows the table and each of its columns got a name of at least 300 characters. Two tables then need 802 and 817 tokens for a budget of 800.
- **A digest is denser than prose.** It has 2.3 characters per token about tables and 2.0 about series. Counting four characters as a token would spend 1.7 and 2.0 times the budget.

### Estimated tokens

| The half kept aside | Digests | The estimate is off by, on average | Real tokens for one estimated, 5% to 95% of the digests |
|---|---:|---:|---:|
| Tables | 795 | 2.0% | 0.96 to 1.05 |
| Series | 88 | 1.3% | 0.99 to 1.03 |

- An estimate can be too low, so a digest is laid out with a more careful count. What had to be shortened then fills 84%, 87% and 89% of a budget of 200, 400 and 800 tokens at the median, about tables. Told to count with the tokenizer, Digest fills 96%, 97% and 99%, and never more than all of it.
- **Other tokenizers.** Counted once with the tokenizers of five open models, outside of `run.py`, on 67 digests of the other half: gpt-oss 20B needs 1% fewer tokens than estimated and Granite 4.2 3% more, at the median. Gemma 4, Ministral 3 and Qwen 3.5 read every digit as a token and need 22% to 23% more. For them `digits` is the better way to count: they then need 1% to 2% more than estimated.

### Numbers as 19 places write them

| | The half kept aside | Both halves |
|---|---:|---:|
| Tables | 248 | 444 |
| Columns, each written in 19 ways | 1,174 x 19 = 22,306 | 2,216 x 19 = 42,104 |
| Read as the same numbers, without a word of doubt | **22,104 = 99.1%** (98.2-99.7) | 41,786 = 99.2% (98.7-99.7) |
| Told as unclear | 202 = 0.9% | 318 = 0.8% |
| Read otherwise, without a word | **0** | 0 |
| Right once the user names the decimal mark | 22,306 | 42,104 |

A column is unclear when it holds only numbers such as `1.234` and nothing in the table tells thousands from decimals. 70 of the 318 unclear columns were read right all the same.

### Rhythm

| | Series | brillQ Digest | Highest autocorrelation peak |
|---|---:|---:|---:|
| Right rhythm, hourly | 225 | **215 = 95.6%** (92.0-97.6) | 209 = 92.9% (88.8-95.6) |
| Right rhythm, hourly, four stretches of rows missing | 225 | **215 = 95.6%** (92.0-97.6) | 209 = 92.9% (88.8-95.6) |
| Right rhythm, monthly | 10 | 10 = 100.0% (72.2-100.0) | 10 = 100.0% (72.2-100.0) |
| Right rhythm, quarterly | 8 | 7 = 87.5% (52.9-97.8) | 7 = 87.5% (52.9-97.8) |
| Rhythm claimed, yearly | 261 | **5 = 1.9%** (0.8-4.4) | 71 = 27.2% (22.2-32.9) |

Digest is given the dates and tries the periods of the calendar. The peak knows no dates. Without them Digest is right in 94.7% (90.9-96.9) of the hourly series, and in 94.2% (90.4-96.6) when rows are missing.

### Unusual stretches: 61 marked windows in 34 series

| | Windows found | Alarms inside a window | False alarms per series |
|---|---:|---:|---:|
| **brillQ Digest** | 39 = 63.9% (51.4-74.8) | 53 of 131 = 40.5% (32.4-49.0) | 2.3 |
| 3 standard deviations, the six strongest events | 39 = 63.9% (51.4-74.8) | 51 of 143 = 35.7% (28.3-43.8) | 2.7 |
| robust z-score of 3.5, the six strongest events | 40 = 65.6% (53.0-76.3) | 54 of 167 = 32.3% (25.7-39.8) | 3.3 |
| 3 standard deviations, the six strongest points | 32 = 52.5% (40.2-64.5) | 62 of 157 = 39.5% (32.2-47.3) | 2.8 |
| 3 standard deviations, all points | 52 = 85.2% (74.3-92.0) | 626 of 2,505 = 25.0% (23.3-26.7) | 55.3 |
| six random points | 24.9% | 8.7% | |

On these series Digest finds as many windows as the simple rules, with somewhat fewer false alarms. The intervals overlap widely.

### Lasting changes: 25 series, each marked by five people

| The ten series kept aside | F1 | Covering |
|---|---:|---:|
| **brillQ Digest** | **0.742** (0.64-0.84) | **0.662** (0.58-0.74) |
| bocpd, the best by F1 of the authors' 13 algorithms | 0.664 (0.58-0.75) | 0.606 (0.55-0.67) |
| binseg, the best of them by covering | 0.652 (0.56-0.75) | 0.660 (0.59-0.73) |
| no change in any series | 0.532 (0.43-0.64) | 0.452 (0.36-0.55) |
| brillQ Digest, high sensitivity | 0.720 (0.62-0.82) | 0.597 (0.52-0.67) |
| brillQ Digest, low sensitivity | 0.587 (0.48-0.70) | 0.513 (0.41-0.63) |

| All 25 series | F1 | Covering |
|---|---:|---:|
| **brillQ Digest** | **0.780** (0.71-0.85) | **0.679** (0.62-0.74) |
| binseg, the best by F1 of the authors' 13 algorithms | 0.690 (0.62-0.76) | 0.655 (0.60-0.71) |
| amoc, the best of them by covering | 0.647 (0.57-0.73) | 0.657 (0.59-0.72) |
| no change in any series | 0.647 (0.57-0.72) | 0.557 (0.48-0.63) |

- **No algorithm of the comparison scores higher in either measure**, neither on the ten series nor on all 25. In covering it is level with the best of them on the ten. Ten series are few and the intervals overlap, so chance can have a part in the order of the first places.
- Most people marked a change in 20 of the 25 series, and Digest tells one in 15 of them. Most marked none in the 5 others, and there it tells one in 3. 28 of its 33 changes lie within 5 points of a mark.
- **The sensitivity is a choice between two mistakes.** `low` tells 5 changes in the 25 series, 4 of them near a mark, `high` 54, 35 of them near a mark.

| Made-up series in which a change is told (after a jump: near it) | low | normal | high |
|---|---:|---:|---:|
| No change, 300 points, each value independent | 0.0% | 1.5% | 10.5% |
| No change, 300 points that wander (correlation of neighbours 0.9) | 0.5% | 5.5% | 26.5% |
| No change, 50 points that wander as much | 8.0% | 36.0% | 61.0% |
| A jump of one standard deviation in 300 points | 5.5% | 20.5% | 48.0% |
| A jump of two in 300 points | 90.0% | 94.0% | 93.5% |
| … told as one level shift and nothing else | 87.0% | 87.5% | 80.5% |
| A jump of three in 300 points | 100.0% | 99.5% | 99.5% |
| … told as one level shift and nothing else | 98.5% | 96.0% | 89.0% |
| A jump of two in 100 points | 14.0% | 33.5% | 52.5% |
| A jump of three in 100 points | 62.0% | 86.0% | 94.0% |

| Made-up hourly series of 90 days in which a change is told (after a change: within a day of it) | low | normal | high |
|---|---:|---:|---:|
| A shop that is closed at night, no change | 0% | 0% | 2% |
| The shop sells 25% more from one day on | 16% | 39% | 50% |
| … told as one level shift and nothing else | 16% | 38% | 48% |
| The shop sells 50% more from one day on | 92% | 95% | 94% |
| … told as one level shift and nothing else | 92% | 94% | 91% |
| A house in which a washing machine runs on three evenings of ten, no change | 0% | 0% | 18% |
| In the house a car is charged at night from one day on | 94% | 94% | 96% |
| … told as one level shift and nothing else | 93% | 92% | 94% |
| … and its hours are named, 00:00 to 03:00 | 96% | 96% | 98% |

- **Whole days are compared in these series.** A shop at night and a car at its hours would be a row of anomalies point by point. The change is told at its day, and for the car with the hours that most of it comes from.
- The car is missed in 4 of 100 houses and told two days late in 2. In 4 of these 6 it was not charged on one of its first four nights.

### Answers of AI models

The share of right answers of Gemma 4 E4B, gpt-oss 20B, Granite 4.2 8B, Ministral 3 8B and Qwen 3.5 9B. They ran no code and had nothing but what they were shown.

**133 questions of analysis about 27 tables**

| Shown to the model | Tokens | Mean of the five | Gemma 4 E4B | gpt-oss 20B | Granite 4.2 8B | Ministral 3 8B | Qwen 3.5 9B |
|---|---:|---:|---:|---:|---:|---:|---:|
| **a digest, at most 800 tokens** | 696 | **37.7%** (30.4-47.6) | 35.3 | 40.6 | 35.3 | 38.4 | 39.1 |
| a digest, at most 200 | 172 | 21.8% (16.6-27.0) | 21.8 | 22.6 | 20.3 | 23.3 | 21.1 |
| `describe()` of pandas, at most 800 | 559 | 29.9% (23.9-37.8) | 28.6 | 33.8 | 30.1 | 30.1 | 27.1 |
| the first rows, at most 800 | 781 | 15.2% (10.8-19.8) | 15.0 | 14.3 | 12.8 | 18.1 | 15.8 |
| the first rows, at most 8,000 | 7,198 | 14.6% (10.4-18.9) | 12.0 | 18.8 | 14.3 | 15.8 | 12.0 |
| nothing | 6 | 12.0% (7.8-16.7) | 9.0 | 14.3 | 14.3 | 12.0 | 10.5 |

- **In as many tokens a digest is worth more than rows.** It is ahead of the first rows by 22.6 points (16.2 to 30.8), with every model by at least 20.3. Ten times as many tokens of rows do not help: the digest stays ahead by 23.2 points (16.2 to 32.3). 23 of the questions are about tables that fit into 8,000 tokens as a whole.
- **`describe()` comes closer.** The digest is ahead by 7.8 points (2.8 to 13.5). By the rule of the authors, who want every decimal that a question asks for, it is 30.8% against 27.8%, and 3.0 points (−3.3 to 8.1) are no certain lead. The first rows reach 14.3% by that rule.
- **Most questions stay open.** They ask for the result of a calculation with all rows, such as a test or a regression, and no short text holds them all. The authors sorted the questions by difficulty (this table was added when the figures were known):

| Difficulty | Questions | Digest, 800 tokens | `describe()`, 800 | First rows, 800 | First rows, 8,000 |
|---|---:|---:|---:|---:|---:|
| easy | 39 | **69.2** | 68.7 | 23.6 | 21.5 |
| medium | 47 | **33.6** | 13.6 | 17.4 | 16.6 |
| hard | 47 | **15.7** | 14.0 | 6.0 | 6.8 |

**141 questions about time series, with a choice of answers**

| Shown to the model | Tokens | Mean of the five | Gemma 4 E4B | gpt-oss 20B | Granite 4.2 8B | Ministral 3 8B | Qwen 3.5 9B |
|---|---:|---:|---:|---:|---:|---:|---:|
| **a digest, at most 400 tokens** | 284 | **50.1%** (42.6-57.4) | 48.9 | 48.2 | 48.9 | 47.5 | 56.7 |
| every value | 934 | 52.8% (46.4-59.3) | 52.5 | 60.3 | 47.5 | 47.5 | 56.0 |
| nothing | 6 | 39.7% (34.8-44.6) | 31.2 | 44.0 | 40.4 | 39.7 | 43.3 |

A digest of 400 tokens does about as well as all the values in 3.3 times as many tokens: the difference is −2.7 points (−8.2 to 2.9). Both help these models little: guessing among the options gives 40.0%.

**75 questions about single cells of 63 small tables**

| Shown to the model | Tokens | Mean of the five | Gemma 4 E4B | gpt-oss 20B | Granite 4.2 8B | Ministral 3 8B | Qwen 3.5 9B |
|---|---:|---:|---:|---:|---:|---:|---:|
| **a digest, at most 800 tokens** | 486 | **38.9%** (30.7-47.5) | 36.0 | 42.7 | 30.7 | 49.3 | 36.0 |
| the whole table | 534 | 59.5% (50.8-68.1) | 54.7 | 62.7 | 58.7 | 61.3 | 60.0 |

Here the digest has to lose, because it leaves cells out: −20.5 points (−31.4 to −9.6). A table that fits into the prompt is better shown as it is.

## What it misses

- **Single cells.** A digest tells what a table is like, not what stands in it. See the last table above.
- **Small steps.** A jump as large as the usual spread of the values is told in 20.5% of the made-up series of 300 points.
- **A quarter more.** The made-up shops that sell 25% more from one day on get their change told in 39%: each day differs by a tenth from the last anyway.
- **Series that wander.** A price or a level that drifts has stretches that look like lasting changes. In `bank`, a series of daily balances in which none of the five people marked anything, Digest tells one.
- **What is absent.** In one marked window of `ec2_disk_write_bytes_c0d644` every value is zero. A rule that looks for unusual values cannot see that nothing happened.
- **Days of 23 points.** Digest names no rhythm for 10 of the 225 hourly series. In 6 of them the values repeat every 23 points, not 24.

## Limits of the measurement

- **The marks are judgements.** The five people do not agree with each other everywhere. Numenta's own score, which rewards early alarms, is not used.
- **The ten series kept aside were not unknown.** The marks of all 25 had been open from the start, and an earlier rule for lasting changes had been scored on all of them. The rule in use was chosen on the other 15 and on made-up series, and settled before the ten were scored with it. One part was added after that: two cuts on both sides of one jump become one. A first form of it lost changes on the ten series (F1 0.60) and was dropped. With the form in use they got the same changes as without it, apart from one series at high sensitivity. More rules followed: a step in a smooth course has to jump from one point to the next, the levels beside it are means of whole weeks, days or cycles, and a rhythm that grows with the level is taken out as a share of it. They were chosen on made-up series, on the other 15 and on one public series of temperatures that is not part of this measurement. With them the scores of the ten went from 0.748 to 0.742 for F1 and from 0.677 to 0.662 for covering, and they stayed.
- **Series of the half kept aside were looked at** while the rules for whole days, for stretches in which nothing moves and for the digits of a figure were set: digests and pictures of `brent_spot`, `jfk_passengers` and `lga_passengers`, of `cpu_utilization_asg_misconfiguration`, `ec2_request_latency_system_failure` and `rogue_agent_key_updown`, and lists of what is told about series of both halves. These rules were chosen on made-up series and on the other half, and the scores of the half kept aside were measured afterwards: they are the ones shown. The everyday series are made up by us, as the other made-up series are.
- **One rule was set because of a series of the half kept aside.** In `brent_spot` a short fall stands between two rises. The levels on its two sides are alike, so it is no level shift, and without it the turns around it were too weak to stay: one change was told of the whole course, and six are told with the rule. The rule that such a joint stays as a turn of the trend when the other joints do not hold without it was then written and tried on made-up series and on the other half, where it altered what is told about one series of 229. Of the 25 series marked by people it alters `brent_spot` alone. Without this rule the ten series score 0.715 for F1 and 0.642 for covering, which is behind the best algorithm of the comparison in covering.
- **The program that writes numbers in other notations was corrected after a look at the results.** It lost some of the apostrophes in Swiss amounts of a billion and more, and Digest did not take `1272915'272.00` for a number. This had counted as 20 wrong columns in the half kept aside. Digest itself was not changed after that.
- **For the budget the half kept aside is not blind.** A first way to lay out the digests let long names pass the budget in up to 35 of the 486 tables of both halves. The way in use was then chosen on the other half. In running prose of some languages, such as Lithuanian or Croatian, a text can take up to 9% more tokens than the careful count says.
- **The first run printed the totals of both halves** before any rule was set. On the half shown here it found 55.7% of the windows, with 40.0% of the alarms inside and 3.1 false alarms per series. The hourly rhythm was right in 95.1%, and a rhythm was claimed in 3.1% of the yearly series. In tables 99.81% of the figures agreed, in series 98.96%, and 54% of the tables kept to 400 tokens.
- **Two things were changed after a look at the results.** The rules with events were added after the first run, because Digest tells neighbouring points as one event. The halves were drawn once more after a partial run, which had put all yearly series into one half.
- **The models are small,** compressed, and ran no code. A larger one may do better with rows, and an agent that can run Python computes from the file itself. What counts in these tables is the distance between the lines.
- Most tables are teaching data, small and clean.

## Repeat it

```bash
pip install -e . -r validation/requirements.txt
python validation/run.py            # measures and writes results.json
python validation/run.py --check    # fails when a figure differs from results.json
python validation/answers.py ask --model gemma-4-e4b --part 1/8    # an eighth of the questions, answered by an open model on this machine
```

Python 3.13 and git are needed. `run.py` downloads about 40 MB and takes about ten minutes. The models answer on ordinary processors, which takes hours; [the workflow "Answers of models"](https://github.com/brillQ-today/brillq-digest/actions/workflows/models.yml) spreads them over many machines. `results.json` holds every figure for both halves.
