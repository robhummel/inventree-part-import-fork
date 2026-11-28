"""McMaster-Carr supplier tests.

These run the real dlt pipeline into a temporary DuckDB database, with only the
McMaster-Carr API mocked, so they check the table layout dlt actually produces.
"""

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import duckdb
import pytest

from inventree_part_import.suppliers.supplier_mcmaster import McMaster, McMasterApi, normalize_path

PRODUCT: dict[str, Any] = {
    "PartNumber": "90600A134",
    "DetailDescription": "18-8 Stainless Steel Button Head Torx Screws",
    "FamilyDescription": "Button Head Screws",
    "ProductStatus": "Active",
    "Specifications": [
        {"Attribute": "Material", "Values": ["18-8 Stainless Steel"]},
        {"Attribute": "Thread Size", "Values": ['1/4"-20', "M6"]},
    ],
    "Links": [
        {"Key": "Image", "Value": "/v1/images/90600A134.png"},
        {"Key": "Datasheet", "Value": "/v1/datasheets/90600A134.pdf"},
        {"Key": "3-D STEP", "Value": "/v1/cad/90600A134.step"},
    ],
}
PRICES = [{"Amount": 10.58, "MinimumQuantity": 1, "UnitOfMeasure": "Pack of 50"}]


@pytest.fixture
def mcmaster(tmp_path: Path):
    supplier = McMaster()
    supplier.currency = "USD"
    supplier.db_path = tmp_path / "data" / "mcmaster.duckdb"
    supplier.db_path.parent.mkdir(parents=True)
    supplier.api = MagicMock()
    return supplier


def test_search_reads_back_product(mcmaster: McMaster):
    mcmaster.api.get_product.return_value = PRODUCT
    mcmaster.api.get_price.return_value = PRICES

    parts, count = mcmaster.search("90600A134")

    assert count == 1
    part = parts[0]
    assert part.SKU == part.MPN == "90600A134"
    assert part.description == "18-8 Stainless Steel Button Head Torx Screws"
    assert part.category_path == ["Button Head Screws"]
    assert part.parameters == {"Material": "18-8 Stainless Steel", "Thread Size": '1/4"-20, M6'}
    assert part.price_breaks == {1: 10.58}
    assert part.packaging == "Pack of 50"
    assert part.image_url == "https://api.mcmaster.com/v1/images/90600A134.png"
    assert part.datasheet_url == "https://api.mcmaster.com/v1/datasheets/90600A134.pdf"
    assert part.supplier_link == "https://www.mcmaster.com/90600A134"


def test_repeat_search_uses_latest_prices_only(mcmaster: McMaster):
    mcmaster.api.get_product.return_value = PRODUCT
    mcmaster.api.get_price.side_effect = [
        [{"Amount": 10.58, "MinimumQuantity": 1}],
        [{"Amount": 11.25, "MinimumQuantity": 1}, {"Amount": 9.90, "MinimumQuantity": 10}],
    ]

    mcmaster.search("90600A134")
    parts, _ = mcmaster.search("90600A134")

    assert parts[0].price_breaks == {1: 11.25, 10: 9.90}
    with duckdb.connect(str(mcmaster.db_path)) as conn:
        products = conn.execute("SELECT count(*) FROM mcmaster_data.products").fetchone()
        specs = conn.execute("SELECT count(*) FROM mcmaster_data.products__specifications")
        assert products == (1,)
        assert specs.fetchone() == (2,)


def test_product_without_specs_links_or_prices(mcmaster: McMaster):
    mcmaster.api.get_product.return_value = {"PartNumber": "1234K5", "DetailDescription": "Bare"}
    mcmaster.api.get_price.return_value = []

    parts, count = mcmaster.search("1234K5")

    assert count == 1
    assert parts[0].parameters == {}
    assert parts[0].price_breaks == {}
    assert parts[0].image_url is None


def test_single_value_specification(mcmaster: McMaster):
    mcmaster.api.get_product.return_value = {
        "PartNumber": "5555A1",
        "Specifications": [{"Attribute": "Material", "Values": "Brass"}],
    }
    mcmaster.api.get_price.return_value = []

    parts, _ = mcmaster.search("5555A1")

    assert parts[0].parameters == {"Material": "Brass"}


def test_not_found_on_fresh_database(mcmaster: McMaster):
    mcmaster.api.get_product.side_effect = Exception("404 Not Found")
    mcmaster.api.get_price.side_effect = Exception("404 Not Found")

    assert mcmaster.search("NOPE") == ([], 0)


def test_separate_databases_do_not_share_schema(tmp_path: Path):
    """dlt state is kept per database, so schema changes in one don't break another."""

    def make(name: str):
        supplier = McMaster()
        supplier.currency = "USD"
        supplier.db_path = tmp_path / name / "mcmaster.duckdb"
        supplier.db_path.parent.mkdir()
        supplier.api = MagicMock()
        supplier.api.get_price.return_value = []
        return supplier

    first = make("a")
    first.api.get_product.return_value = PRODUCT
    first.search("90600A134")

    second = make("b")
    second.api.get_product.return_value = {
        "PartNumber": "5555A1",
        "Specifications": [{"Attribute": "Material", "Values": "Brass"}],
    }
    second.search("5555A1")

    first.api.get_product.return_value = {"PartNumber": "777B7", "DetailDescription": "Other"}
    parts, count = first.search("777B7")
    assert count == 1
    assert parts[0].description == "Other"


@pytest.mark.parametrize(
    "raw",
    ['"/certs/my cert.pem"', "'/certs/my cert.pem'", "  /certs/my cert.pem  "],
)
def test_normalize_path_strips_quotes(raw: str):
    assert normalize_path(raw) == Path("/certs/my cert.pem")


def test_setup_rejects_pfx(tmp_path: Path):
    pfx = tmp_path / "cert.pfx"
    pfx.write_bytes(b"")
    with pytest.raises(Exception, match="convert it to .pem"):
        McMaster().setup(cert=str(pfx), username="u", password="p")


def test_setup_accepts_quoted_cert_path(tmp_path: Path):
    pem = tmp_path / "my cert.pem"
    pem.write_text("")
    with patch.object(McMasterApi, "_login"):
        supplier = McMaster()
        supplier.setup(cert=f'"{pem}"', username="u", password="p")
    assert supplier.api.cert == str(pem)
