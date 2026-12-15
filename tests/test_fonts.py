import pytest

from cartouche.fonts import parse_font


@pytest.mark.parametrize(
    ("pdf_name", "expected"),
    [
        ("AAAAAA+TimesNewRomanPSMT", ("Times New Roman", False, False)),
        ("AAAAAA+TimesNewRomanPS-BoldMT", ("Times New Roman", True, False)),
        ("Times-Roman", ("Times New Roman", False, False)),
        ("ArialMT", ("Arial", False, False)),
        ("Arial-BoldItalicMT", ("Arial", True, True)),
        ("BAAAAA+Carlito", ("Calibri", False, False)),
        ("LiberationSerif-Italic", ("Times New Roman", False, True)),
        ("SomeFancyFont-Bold", ("Some Fancy Font", True, False)),
    ],
)
def test_parse_font(pdf_name, expected):
    assert parse_font(pdf_name) == expected
