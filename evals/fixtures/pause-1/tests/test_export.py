from src.export import write_csv


def test_csv_header(tmp_path):
    path = tmp_path / "out.csv"
    write_csv(path, ["id", "name"], [{"id": 1, "name": "a"}])
    assert path.read_text().splitlines()[0] == "id,name"


def test_xlsx_header(tmp_path):
    ...  # TODO once Writer.header() exists
