# Contributing to Radreport

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
python -m pytest -q
```

Radreport uses the Python standard library at runtime and supports Python 3.9
and later. Keep parsing and extraction rules readable so reviewers can trace the
text that produced each result.

## Report a problem

In your [GitHub issue](https://github.com/mustafamm072/radreport/issues), include
the Radreport and Python versions, the command or API call you used, and what you
expected to happen. Reproduce the behavior with invented text and sample IDs.
Keep patient reports, identifiers, and redaction logs out of public issues.

## Change a rule or template

- Add a small regression case with synthetic text that demonstrates the change.
- Template definitions and their keyword lists live in `radreport/templates.py`.
  Run `radreport --list-templates` to see the built-in keys.
- Update the relevant [guide](wiki/README.md) and [changelog](CHANGELOG.md) when
  changing public behavior. Call out any change to an output schema or CLI flag.

## Publish a release

Update the version in `pyproject.toml`, `radreport/__init__.py`, and `CITATION.cff`,
and date the release in `CHANGELOG.md`. Push the update to `main`. After all
Python versions pass the Tests workflow, GitHub Actions builds and checks the
wheel and source distribution and uploads the new version to PyPI.

PyPI Trusted Publishing authorizes `.github/workflows/publish.yml` through the
repository's `pypi` environment. If a release fails, check the Publish to PyPI
workflow and rerun it from GitHub Actions after resolving the issue.
