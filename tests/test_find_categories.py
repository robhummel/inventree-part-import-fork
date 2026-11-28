from unittest.mock import MagicMock

import pytest

from inventree_part_import.categories import Category
from inventree_part_import.part_importer import PartImporter


def make_category(*path: str):
    return Category(
        name=path[-1],
        path=list(path),
        description="",
        ignore=False,
        structural=False,
        aliases=[],
        parameters=[],
        part_category=MagicMock(),
    )


@pytest.fixture
def importer():
    importer = PartImporter.__new__(PartImporter)
    importer.categories = {
        make_category("Mechanical", "Hardware"),
        make_category("Mechanical", "Hardware", "Screws"),
        make_category("Electrical", "Hardware"),
        make_category("Electronics", "Resistors"),
    }
    return importer


def paths(categories: list[Category]):
    return sorted("/".join(category.path) for category in categories)


@pytest.mark.parametrize(
    ("entry", "expected"),
    [
        ("Mechanical/Hardware", ["Mechanical/Hardware"]),
        ("mechanical / hardware", ["Mechanical/Hardware"]),
        ("Mechanical\\Hardware", ["Mechanical/Hardware"]),
        ("Hardware/Screws", ["Mechanical/Hardware/Screws"]),
        ("screws", ["Mechanical/Hardware/Screws"]),
        ("Resistors", ["Electronics/Resistors"]),
        ("Hardware", ["Electrical/Hardware", "Mechanical/Hardware"]),
        ("Nope", []),
        (" / ", []),
    ],
)
def test_find_categories(importer: PartImporter, entry: str, expected: list[str]):
    assert paths(importer.find_categories(entry)) == expected


def test_exact_full_path_wins(importer: PartImporter):
    importer.categories.add(make_category("Hardware"))
    assert paths(importer.find_categories("Hardware")) == ["Hardware"]
