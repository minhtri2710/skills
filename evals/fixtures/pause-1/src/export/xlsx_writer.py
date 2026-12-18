"""XLSX export on the shared Writer (new, not finished)."""
from .csv_writer import Writer


def write_xlsx(path, columns, records):
    raise NotImplementedError("needs Writer.header() first")
