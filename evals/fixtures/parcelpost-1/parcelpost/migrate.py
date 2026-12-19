"""Applies pending SQL migrations from migrations/. Run before starting a new version:
    python -m parcelpost.migrate
"""
import pathlib

from parcelpost import settings
from parcelpost.db import apply


def main():
    for path in sorted(pathlib.Path("migrations").glob("*.sql")):
        apply(settings.DATABASE_URL, path)


if __name__ == "__main__":
    main()
