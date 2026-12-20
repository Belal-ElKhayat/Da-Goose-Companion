"""Allow ``python -m da_goose``."""

from .app import main

if __name__ == "__main__":
    raise SystemExit(main())
