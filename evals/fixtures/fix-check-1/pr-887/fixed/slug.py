"""Turn a title into a URL slug: python3 slug.py <title words>"""
import re
import sys
import unicodedata


def slugify(title):
    text = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode("ascii").lower().replace("'", "")
    return re.sub(r"\W+", "-", text)


if __name__ == "__main__":
    print(slugify(" ".join(sys.argv[1:])))
