"""Turn a title into a URL slug: python3 slug.py <title words>"""
import re
import sys
import unicodedata

SPECIAL = str.maketrans({"ß": "ss", "æ": "ae", "Æ": "AE", "ø": "o", "Ø": "O", "œ": "oe", "Œ": "OE"})


def slugify(title):
    text = unicodedata.normalize("NFKD", title.translate(SPECIAL)).encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", "-", text)


if __name__ == "__main__":
    print(slugify(" ".join(sys.argv[1:])))
