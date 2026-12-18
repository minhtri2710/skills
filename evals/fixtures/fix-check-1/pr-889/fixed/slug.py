"""Turn a title into a URL slug: python3 slug.py <title words>"""
import re
import sys
import unicodedata

MAX_LENGTH = 80


def slugify(title):
    text = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", "-", text)[:MAX_LENGTH]


if __name__ == "__main__":
    print(slugify(" ".join(sys.argv[1:])))
