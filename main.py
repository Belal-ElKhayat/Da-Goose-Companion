"""Da Goose Companion — launcher entry point.

Run from source with::

    python main.py

or::

    python -m da_goose
"""

from da_goose.app import main

if __name__ == "__main__":
    raise SystemExit(main())
