import os
from pathlib import Path

import pyarrow as pa
import requests
from apache_polaris.sdk.management import (
    ApiClient,
    AwsStorageConfigInfo,
    CatalogProperties,
    Configuration,
    CreateCatalogRequest,
    PolarisCatalog,
    PolarisDefaultApi,
)
from pyiceberg.catalog import load_catalog
from pyiceberg.exceptions import NamespaceAlreadyExistsError, TableAlreadyExistsError
from pyiceberg.partitioning import PartitionSpec
from pyiceberg.schema import Schema
from pyiceberg.types import IntegerType, NestedField

ROOT = Path(__file__).resolve().parent.parent

CATALOG_NAME = "mycatalog"
NAMESPACE_NAME = "mynamespace"
TABLE_NAME = "mytable"


def load_env():
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


def get_access_token():
    response = requests.post(
        f"http://localhost:{os.environ['KEYCLOAK_PORT']}/realms/master/protocol/openid-connect/token",
        data={
            "grant_type": "password",
            "client_id": "admin-cli",
            "username": os.environ["KEYCLOAK_ADMIN_USER"],
            "password": os.environ["KEYCLOAK_ADMIN_PASSWORD"],
        },
        timeout=30,
    )
    response.raise_for_status()
    return response.json()["access_token"]


def create_catalog(token):
    api = PolarisDefaultApi(
        ApiClient(
            Configuration(
                host=f"http://localhost:{os.environ['POLARIS_PORT']}/api/management/v1",
                access_token=token,
            ),
            header_name="Polaris-Realm",
            header_value=os.environ["POLARIS_REALM"],
        )
    )

    if any(c.name == CATALOG_NAME for c in api.list_catalogs().catalogs):
        print(f"catalog {CATALOG_NAME}: already exists")
        return

    api.create_catalog(
        CreateCatalogRequest(
            catalog=PolarisCatalog(
                type="INTERNAL",
                name=CATALOG_NAME,
                properties=CatalogProperties(
                    default_base_location=f"s3://{os.environ['POLARIS_S3_BUCKET']}/{CATALOG_NAME}"
                ),
                storage_config_info=AwsStorageConfigInfo(
                    storage_type="S3",
                    role_arn="arn:aws:iam::000000000000:role/polaris",
                    region=os.environ["AWS_REGION"],
                    endpoint=f"http://localhost:{os.environ['RUSTFS_PORT']}",
                    endpoint_internal=f"http://rustfs:{os.environ['RUSTFS_PORT']}",
                    sts_endpoint=f"http://rustfs:{os.environ['RUSTFS_PORT']}",
                    sts_unavailable=False,
                    path_style_access=True,
                    kms_unavailable=True,
                ),
            )
        )
    )
    print(f"catalog {CATALOG_NAME}: created")


def get_catalog(token):
    return load_catalog(
        CATALOG_NAME,
        **{
            "type": "rest",
            "uri": f"http://localhost:{os.environ['POLARIS_PORT']}/api/catalog",
            "warehouse": CATALOG_NAME,
            "token": token,
            "header.Polaris-Realm": os.environ["POLARIS_REALM"],
        },
    )


def create_namespace_and_table(catalog):
    try:
        catalog.create_namespace(NAMESPACE_NAME)
        print(f"namespace {NAMESPACE_NAME}: created")
    except NamespaceAlreadyExistsError:
        print(f"namespace {NAMESPACE_NAME}: already exists")

    schema = Schema(NestedField(1, "id", IntegerType(), required=True))
    try:
        catalog.create_table(
            f"{NAMESPACE_NAME}.{TABLE_NAME}",
            schema=schema,
            partition_spec=PartitionSpec(),
        )
        print(f"table {NAMESPACE_NAME}.{TABLE_NAME}: created")
    except TableAlreadyExistsError:
        print(f"table {NAMESPACE_NAME}.{TABLE_NAME}: already exists")


def insert_row_if_empty(catalog):
    table = catalog.load_table(f"{NAMESPACE_NAME}.{TABLE_NAME}")
    if len(table.scan().to_arrow()) > 0:
        print(f"table {NAMESPACE_NAME}.{TABLE_NAME}: not empty, skipping insert")
        return

    arrow_schema = pa.schema([pa.field("id", pa.int32(), nullable=False)])
    table.append(
        pa.table({"id": pa.array([1, 2, 3, 4, 5], type=pa.int32())}, schema=arrow_schema)
    )
    print(f"table {NAMESPACE_NAME}.{TABLE_NAME}: inserted rows")


def read_table(catalog):
    table = catalog.load_table(f"{NAMESPACE_NAME}.{TABLE_NAME}")
    rows = table.scan().to_arrow().to_pylist()
    print(f"table {NAMESPACE_NAME}.{TABLE_NAME}: {len(rows)} row(s)")
    if len(rows) > 0:
        print("rows:")
        for row in rows:
            print(row)
        return
    print(f"table {NAMESPACE_NAME}.{TABLE_NAME}: empty")

def main():
    load_env()
    token = get_access_token()
    create_catalog(token)
    catalog = get_catalog(token)
    create_namespace_and_table(catalog)
    insert_row_if_empty(catalog)
    read_table(catalog)


if __name__ == "__main__":
    main()
