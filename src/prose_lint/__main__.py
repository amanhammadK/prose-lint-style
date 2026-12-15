"""Allow invoking prose-lint via `python -m prose_lint`."""

from prose_lint.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
