# Contributing to FreqResponse-Screen

Thank you for your interest. Questions, bug reports, ideas and pull requests are welcome.

## Asking a question or reporting a bug

- Questions and ideas: [Discussions](https://github.com/ishaibu/freqresponse-screen/discussions).
- Bugs: open an [issue](https://github.com/ishaibu/freqresponse-screen/issues/new/choose)
  and pick a template. Please include the exact command, the full error text, and the
  output of `freqresponse-screen --version` and `python --version`.

**Never attach confidential data.** Describe the problem, or reproduce it on the
built-in IEEE 39-bus case.

## Working on the code

```
git clone https://github.com/ishaibu/freqresponse-screen
cd freqresponse-screen
python -m venv .venv
.venv\Scripts\activate             # Windows (macOS/Linux: source .venv/bin/activate)
pip install -e ".[dev]"
pytest
```

- Every new model option or formula needs a test against a hand calculation or the
  independent low-order model (`src/freqresponse_screen/sfr.py`).
- Keep results honest: a run that cannot be solved is never reported as OK.
- New options are off by default unless the change is announced in the CHANGELOG,
  so earlier results stay reproducible.
- By contributing you agree that your contribution is licensed under GPL-3.0-or-later.
