from pathlib import Path

import pytest

from cartouche.extract import read_pdf
from cartouche.layout import LayoutOptions, build_objects

FIXTURES = Path(__file__).parent / "fixtures"
SAMPLE = FIXTURES / "sample.pdf"
SPLIT = LayoutOptions(split_by=r"УЧАСТОК «(.+?)»", header_start=r"РАБОЧИЙ ПРОЕКТ")


@pytest.fixture(scope="session")
def sample_items():
    return read_pdf(SAMPLE)


@pytest.fixture(scope="session")
def sample_objects(sample_items):
    items, breaks = sample_items
    return {o.title: o for o in build_objects(items, SPLIT, "sample", breaks)}
