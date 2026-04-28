# Contributing

Thanks for your interest in contributing to pytest-openfeature!

## Development setup

```sh
git clone https://github.com/jirikuncar/pytest-openfeature.git
cd pytest-openfeature
uv sync
```

## Running tests

```sh
uv run pytest
```

Tests are run against pytest 8 and 9 on Python 3.12-3.14.

## Code style

This project uses [ruff](https://docs.astral.sh/ruff/) for linting and formatting:

```sh
uvx ruff check src tests
uvx ruff format src tests
```

## Submitting changes

1. Fork the repository and create a feature branch from `main`.
2. Add tests for any new functionality.
3. Ensure all tests pass and linting is clean.
4. Open a pull request against `main`.

## Reporting issues

Use [GitHub Issues](https://github.com/jirikuncar/pytest-openfeature/issues) for bug reports and feature requests. For security issues, see [SECURITY.md](SECURITY.md).
