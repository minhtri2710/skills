import sys


def copies(raw):
    count = int(raw)
    if count < 1:
        raise ValueError("expected a positive count")
    return count


def sheets(raw):
    return (copies(raw) + 1) // 2


def quote(raw):
    return f"{copies(raw)} labels on {sheets(raw)} sheets"


def cli(raw):
    return quote(raw)


if __name__ == "__main__":
    print(cli(sys.argv[1]))
