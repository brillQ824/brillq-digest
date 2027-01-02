# Security of brillQ Digest

brillQ Digest turns a table into text that goes into a prompt. A security problem here is a table that does more than being described.

## Report a vulnerability

Please do not open a public issue for it. Write to [hello@brillq.today](mailto:hello@brillq.today?subject=Security%20of%20brillq-digest), or use **Report a vulnerability** on the [security page](https://github.com/brillQ-today/brillq-digest/security) where GitHub shows that button.

A good report names the commit or version you used, the smallest input that shows the problem (made-up data, please), what happens, and what an attacker gains by it.

We aim to answer within five working days, to say whether we can repeat the problem and what happens next. The correction comes with a test that fails without it, and with your name in the changelog if you want it there. The date of publication is agreed with you.

## Versions we look after

The `main` branch and the latest release.

## What counts as a vulnerability

- a file that makes the tool run code, read another file or connect to anything;
- text in a cell or a column name that is active in a report or in the terminal;
- a table or series of moderate size that takes minutes instead of seconds.

In every brillQ library also: a report page that runs a script or loads something, a report written over a file that is not an earlier report, input that reaches the terminal as a control sequence, and a small input that keeps the tool busy without end or fills the memory.

## What it touches

| | |
|---|---|
| Network | none. With `--tokens` and the name of an encoding or a model, the package `tiktoken` downloads the table of the encoding once from OpenAI; it sends no text |
| Files | reads the file you name, and the `tokenizer.json` if you name one; writes the report you ask for (never over a file that is not an earlier report) |
| Programs | none |
| Environment | `NO_COLOR`, `FORCE_COLOR`, `CLICOLOR_FORCE` and `TERM` for the colours, `BRILLQ_DEBUG` to show full errors |
| Data run as code | never: no `eval`, `exec` or `pickle` |
| Other packages | none, unless you ask for a tokenizer with `--tokens`: then `tiktoken` or `tokenizers` |

## Known limits

These follow from how the library works. They are not vulnerabilities, and the [README](README.md) has more of them; ideas for narrowing them are welcome as ordinary [issues](https://github.com/brillQ-today/brillq-digest/issues).

- **A digest quotes the data**: column names, frequent values, extremes and example rows. Names, addresses and keys in the table end up in it, and so in the prompt. Leave such columns out before.
- **A table that is nearly empty is refused**, in one line: more than 5 million cells, of which fewer than one in 200 holds a value. Records that each have fields of their own would fill the memory with empty cells.
- **Text in cells comes from whoever wrote the table.** An instruction hidden in a cell can be among the values that are quoted, so give the digest no more trust than the table.

## Where the code comes from

Install brillQ Digest from [this repository](https://github.com/brillQ-today/brillq-digest). Releases on PyPI are built here, by the [release workflow](.github/workflows/release.yml), and PyPI names this repository as the publisher of each file. A package called `brillq-digest` that does not show this, or that lies in another place, is not ours.
