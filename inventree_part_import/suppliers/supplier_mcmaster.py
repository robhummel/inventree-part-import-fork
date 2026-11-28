import os
from pathlib import Path
from typing import Any

import dlt
import duckdb
from error_helper import error, info
from requests.exceptions import HTTPError

from ..retries import setup_session
from .base import ApiPart, Supplier, SupplierSupportLevel


def normalize_path(path: str) -> Path:
    """Strip whitespace and one pair of surrounding quotes, then expand '~'.

    Windows' "Copy as path" wraps paths in double quotes, which would otherwise be
    taken as part of the file name.
    """
    path = path.strip()
    if len(path) >= 2 and path[0] == path[-1] and path[0] in {'"', "'"}:
        path = path[1:-1].strip()
    return Path(path).expanduser()


@dlt.source
def mcmaster_source(api: "McMasterApi", part_numbers: list[str]):
    """dlt source for McMaster-Carr product data."""

    @dlt.resource(name="products", write_disposition="merge", primary_key="PartNumber")
    def product_resource():
        for part_number in part_numbers:
            try:
                yield api.get_product(part_number)
            except Exception as e:
                error(f"Failed to fetch product {part_number}: {e}")

    @dlt.resource(name="prices", write_disposition="append")
    def price_resource():
        for part_number in part_numbers:
            try:
                price_data = api.get_price(part_number)
                if price_data:
                    for entry in price_data:
                        entry["PartNumber"] = part_number
                        yield entry
            except Exception as e:
                error(f"Failed to fetch prices for {part_number}: {e}")

    return [product_resource, price_resource]


class McMaster(Supplier):
    SUPPORT_LEVEL = SupplierSupportLevel.OFFICIAL_API
    SETUP_PROMPTS = {
        "cert": "cert path (.pem)",
        "username": "website username",
        "password": "website password",
    }

    def setup(self, *, cert: str, username: str, password: str, currency: str = "USD", **kwargs: Any):
        self.currency = currency
        cert_path = normalize_path(cert)
        if cert_path.suffix.lower() in {".pfx", ".p12"}:
            self.load_error(
                f"certificate '{cert_path}' is a .pfx file: convert it to .pem first with "
                "'uv run scripts/pfx_to_pem.py' (see README)"
            )
        if not cert_path.is_file():
            self.load_error(f"certificate not found at '{cert_path}'")
        try:
            self.api = McMasterApi(str(cert_path), username, password)
        except HTTPError as e:
            if e.response is None or e.response.status_code != 401:
                raise
            detail = e.response.text.strip()[:200]
            self.load_error(
                "login rejected (401 Unauthorized): check your mcmaster.com website "
                "username and password"
                + (f" (McMaster-Carr says: {detail})" if detail else "")
            )
        self.db_path = Path("data") / "mcmaster.duckdb"
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    def sync(self, part_numbers: list[str], **kwargs: Any) -> dict[str, bool | str]:
        db_path = kwargs.get("db_path") or self.db_path
        db_path = Path(db_path)
        db_path.parent.mkdir(parents=True, exist_ok=True)

        # Keep dlt's pipeline state (including its copy of the table schema) next to the
        # database it describes. With dlt's default global state, using a second database
        # (--db-path, or running from another directory) could load against a schema that
        # database doesn't have, and fail.
        pipeline = dlt.pipeline(
            pipeline_name="mcmaster_pipeline",
            destination="duckdb",
            dataset_name="mcmaster_data",
            pipelines_dir=str(db_path.parent.absolute() / ".dlt_pipelines"),
        )

        # Configure DuckDB destination path
        os.environ["DESTINATION__DUCKDB__CREDENTIALS"] = f"duckdb:///{db_path.absolute()}"

        results: dict[str, bool | str] = {}
        
        # dlt handles batching if we pass the whole source, but we want per-part status.
        # However, for performance, syncing them all in one pipeline run is better.
        # To get status, we might need to be more granular if we want to know WHICH ones failed.
        # But mcmaster_source already catches exceptions.
        
        info(f"Syncing {len(part_numbers)} parts to local DuckDB ({db_path}) ...")
        try:
            pipeline.run(mcmaster_source(self.api, part_numbers))
            # If pipeline.run succeeds, we assume they all synced unless we saw errors in source
            # For now, let's mark all as True if no global exception occurred.
            # In a more advanced version, we'd check which ones actually made it into DB.
            for pn in part_numbers:
                results[pn] = True
        except Exception as e:
            error(f"Sync failed: {e}")
            for pn in part_numbers:
                results[pn] = str(e)

        return results

    def search(self, search_term: str) -> tuple[list[ApiPart], int]:
        # Stage 1: API to DuckDB via dlt
        sync_results = self.sync([search_term])
        if sync_results.get(search_term) is not True:
            return [], 0

        # Stage 2: DuckDB to ApiPart
        with duckdb.connect(str(self.db_path)) as conn:
            product = read_product(conn, search_term)
        if product is None:
            return [], 0
        return [self.get_api_part(**product)], 1

    def get_api_part(
        self,
        product: dict[str, Any],
        price_data: list[dict[str, Any]],
        parameters: dict[str, str],
        links: dict[str, str],
    ):
        part_number = product["part_number"]

        price_breaks: dict[int, float] = {}
        packaging = ""
        for entry in price_data:
            if entry.get("minimum_quantity") is None or entry.get("amount") is None:
                continue
            price_breaks[int(entry["minimum_quantity"])] = float(entry["amount"])
            if not packaging:
                packaging = entry.get("unit_of_measure") or ""

        image_url = ""
        datasheet_url = ""
        if image_path := links.get("Image"):
            image_url = f"{McMasterApi.BASE_URL}{image_path}"

        if ds_path := links.get("Datasheet") or links.get("Data Sheet"):
            datasheet_url = f"{McMasterApi.BASE_URL}{ds_path}"

        return ApiPart(
            description=product.get("detail_description") or "",
            image_url=image_url or None,
            datasheet_url=datasheet_url or None,
            supplier_link=f"https://www.mcmaster.com/{part_number}",
            SKU=part_number,
            manufacturer="McMaster-Carr",
            manufacturer_link="",
            MPN=part_number,
            quantity_available=True if product.get("product_status") == "Active" else 0,
            packaging=packaging,
            category_path=[product.get("family_description") or ""],
            parameters=parameters,
            price_breaks=price_breaks,
            currency=self.currency,
            session=self.api.session,
        )


SCHEMA = "mcmaster_data"


def _columns(conn: duckdb.DuckDBPyConnection, table: str) -> set[str]:
    """Column names of a table in the dlt dataset (empty if the table doesn't exist).

    dlt only creates a table once it has data for it, e.g. there's no links table until
    a product with links has been synced.
    """
    rows = conn.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = ? AND table_name = ?",
        [SCHEMA, table],
    ).fetchall()
    return {row[0] for row in rows}


def _fetch_dicts(conn: duckdb.DuckDBPyConnection, sql: str, params: list[Any]):
    cursor = conn.execute(sql, params)
    names = [column[0] for column in cursor.description or []]
    return [dict(zip(names, row)) for row in cursor.fetchall()]


def read_product(conn: duckdb.DuckDBPyConnection, part_number: str) -> dict[str, Any] | None:
    """Read a synced product back from DuckDB as keyword arguments for get_api_part.

    dlt stores nested lists in child tables: products__specifications (one row per
    attribute), products__specifications__values (one row per value) and products__links.
    """
    if not _columns(conn, "products"):
        return None
    products = _fetch_dicts(
        conn, f"SELECT * FROM {SCHEMA}.products WHERE part_number = ? LIMIT 1", [part_number]
    )
    if not products:
        return None
    product = products[0]
    product_id = product["_dlt_id"]

    # Prices use append, so every sync adds a copy: only read the latest load
    price_data: list[dict[str, Any]] = []
    if _columns(conn, "prices"):
        price_data = _fetch_dicts(
            conn,
            f"SELECT * FROM {SCHEMA}.prices WHERE part_number = ? AND _dlt_load_id = "
            f"(SELECT max(_dlt_load_id) FROM {SCHEMA}.prices WHERE part_number = ?)",
            [part_number, part_number],
        )

    parameters: dict[str, str] = {}
    spec_columns = _columns(conn, "products__specifications")
    if "attribute" in spec_columns:
        # A list of values goes to a child table; a single value stays in a "values" column
        value_sources: list[str] = []
        if _columns(conn, "products__specifications__values"):
            value_sources.append(
                f"(SELECT string_agg(CAST(v.value AS VARCHAR), ', ' ORDER BY v._dlt_list_idx) "
                f"FROM {SCHEMA}.products__specifications__values v "
                "WHERE v._dlt_parent_id = s._dlt_id)"
            )
        if "values" in spec_columns:
            value_sources.append('CAST(s."values" AS VARCHAR)')
        values_sql = f"COALESCE({', '.join(value_sources)})" if value_sources else "NULL"
        rows = conn.execute(
            f"SELECT s.attribute, {values_sql} FROM {SCHEMA}.products__specifications s "
            "WHERE s._dlt_parent_id = ? ORDER BY s._dlt_list_idx",
            [product_id],
        ).fetchall()
        parameters = {attribute: value for attribute, value in rows if attribute and value}

    links: dict[str, str] = {}
    if {"key", "value"} <= _columns(conn, "products__links"):
        rows = conn.execute(
            f"SELECT key, value FROM {SCHEMA}.products__links WHERE _dlt_parent_id = ? "
            "ORDER BY _dlt_list_idx",
            [product_id],
        ).fetchall()
        links = {key: value for key, value in rows if key and value}

    return {"product": product, "price_data": price_data, "parameters": parameters, "links": links}


class McMasterApi:
    BASE_URL = "https://api.mcmaster.com"

    def __init__(self, cert: str, username: str, password: str):
        self.cert = cert
        self.username = username
        self.password = password
        self.session = setup_session()
        
        if not os.path.exists(cert):
            error(f"McMaster-Carr certificate not found at {cert}")
            raise FileNotFoundError(cert)
            
        self.session.cert = cert
        self.token = None
        self._login()

    def _login(self):
        info("Logging in to McMaster-Carr API ...")
        url = f"{self.BASE_URL}/v1/login"
        body = {
            "UserName": self.username,
            "Password": self.password
        }
        
        # We don't use self.session.post here yet because we don't have the token,
        # but we need the cert.
        response = self.session.post(url, json=body)
        response.raise_for_status()
        
        data = response.json()
        self.token = data["AuthToken"]
        self.session.headers.update({"Authorization": f"Bearer {self.token}"})

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        url = f"{self.BASE_URL}{path}"
        
        for _ in range(2):  # Retry once if token expires
            response = self.session.request(method, url, **kwargs)
            
            if response.status_code == 403:
                try:
                    error_data = response.json()
                    if error_data.get("ErrorMessage") == "EXPIRED_AUTHORIZATION_TOKEN":
                        self._login()
                        continue
                    if error_data.get("ErrorMessage") == "NOT_SUBSCRIBED_TO_PRODUCT":
                        # This is handled by the caller or specialized method
                        raise HTTPError(response=response)
                except Exception:
                    pass
            
            response.raise_for_status()
            if response.status_code == 204:
                return None
            return response.json()

    def get_product(self, part_number: str) -> dict[str, Any]:
        path = f"/v1/products/{part_number}"
        try:
            return self._request("GET", path)
        except HTTPError as e:
            if e.response is not None and e.response.status_code == 403:
                error_data = e.response.json()
                if error_data.get("ErrorMessage") == "NOT_SUBSCRIBED_TO_PRODUCT":
                    info(f"Not subscribed to {part_number}, subscribing now ...")
                    self.subscribe_to_product(part_number)
                    return self._request("GET", path)
            raise e

    def subscribe_to_product(self, part_number: str):
        path = "/v1/products"
        body = {"URL": f"https://mcmaster.com/{part_number}"}
        return self._request("PUT", path, json=body)

    def get_price(self, part_number: str) -> list[dict[str, Any]]:
        path = f"/v1/products/{part_number}/price"
        return self._request("GET", path)
