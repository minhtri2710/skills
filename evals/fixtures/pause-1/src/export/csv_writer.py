"""CSV export. Being split into a shared Writer base (half done: header handling still here)."""
import csv


class Writer:
    def __init__(self, columns):
        self.columns = columns

    def rows(self, records):
        for record in records:
            yield [record.get(column, "") for column in self.columns]


def write_csv(path, columns, records):
    # TODO: move the header into Writer.header() and use it from xlsx_writer too
    with open(path, "w", newline="", encoding="utf-8") as handle:
        out = csv.writer(handle)
        out.writerow(columns)
        out.writerows(Writer(columns).rows(records))
