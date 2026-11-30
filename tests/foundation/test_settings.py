

def test_parse_dotenv_reads_lines_without_a_file():
    from fact_extractor.settings import parse_dotenv

    assert parse_dotenv("# c\nexport A='x y'\nB=2\nbad\n") == {"A": "x y", "B": "2"}
