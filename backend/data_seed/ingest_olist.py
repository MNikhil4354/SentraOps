"""Ingest the 9 real-world Olist CSVs into PostgreSQL using psycopg COPY."""

from collections.abc import Iterable
from pathlib import Path
from typing import Any

import pandas as pd
import psycopg

from nexusiq.config import get_settings

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_OLIST_DIR = PROJECT_ROOT / "data" / "raw" / "olist"


def _to_none(val: Any) -> Any:
    """Convert pandas NA/NaN/NaT values to Python None for PostgreSQL NULLs."""
    if pd.isna(val):
        return None
    if hasattr(val, "item"):
        return val.item()
    return val


def _copy_rows(
    cur: psycopg.Cursor[Any],
    table: str,
    columns: list[str],
    rows: Iterable[tuple[Any, ...]],
) -> None:
    cols_sql = ", ".join(columns)
    with cur.copy(f"COPY {table} ({cols_sql}) FROM STDIN") as copy:
        for row in rows:
            copy.write_row(row)


def _load_dataframe_rows(df: pd.DataFrame, columns: list[str]) -> Iterable[tuple[Any, ...]]:
    for row in df[columns].itertuples(index=False, name=None):
        yield tuple(_to_none(v) for v in row)


def ingest_olist(raw_dir: Path = RAW_OLIST_DIR) -> dict[str, int]:
    """Clean and bulk-load all Olist CSVs into PostgreSQL idempotently."""
    if not raw_dir.exists():
        raise FileNotFoundError(
            f"Olist directory not found at {raw_dir}. Run download_olist.py first."
        )

    settings = get_settings()

    # 1. Category translations
    df_cat = pd.read_csv(raw_dir / "product_category_name_translation.csv")

    # 2. Geolocation: deduplicate ~1M raw rows into unique 5-digit zip centroids
    df_geo_raw = pd.read_csv(
        raw_dir / "olist_geolocation_dataset.csv",
        dtype={"geolocation_zip_code_prefix": str},
    )
    df_geo_raw["geolocation_zip_code_prefix"] = (
        df_geo_raw["geolocation_zip_code_prefix"].str.strip().str.zfill(5)
    )
    df_geo = (
        df_geo_raw.groupby("geolocation_zip_code_prefix", as_index=False)
        .agg(
            geolocation_lat=("geolocation_lat", "mean"),
            geolocation_lng=("geolocation_lng", "mean"),
            geolocation_city=("geolocation_city", "first"),
            geolocation_state=("geolocation_state", "first"),
        )
    )

    # 3. Customers & Sellers
    df_customers = pd.read_csv(
        raw_dir / "olist_customers_dataset.csv",
        dtype={"customer_zip_code_prefix": str},
    )
    df_customers["customer_zip_code_prefix"] = (
        df_customers["customer_zip_code_prefix"].str.strip().str.zfill(5)
    )

    df_sellers = pd.read_csv(
        raw_dir / "olist_sellers_dataset.csv",
        dtype={"seller_zip_code_prefix": str},
    )
    df_sellers["seller_zip_code_prefix"] = (
        df_sellers["seller_zip_code_prefix"].str.strip().str.zfill(5)
    )

    # 4. Products (fix real Olist CSV spelling typos: lenght -> length)
    df_products = pd.read_csv(raw_dir / "olist_products_dataset.csv").rename(
        columns={
            "product_name_lenght": "product_name_length",
            "product_description_lenght": "product_description_length",
        }
    )
    for int_col in ["product_name_length", "product_description_length", "product_photos_qty"]:
        df_products[int_col] = df_products[int_col].astype("Int64")

    # 5. Orders
    df_orders = pd.read_csv(raw_dir / "olist_orders_dataset.csv")

    # 6. Order items & payments
    df_items = pd.read_csv(raw_dir / "olist_order_items_dataset.csv")
    df_payments = pd.read_csv(raw_dir / "olist_order_payments_dataset.csv")

    # 7. Reviews (deduplicate composite key just in case)
    df_reviews = pd.read_csv(raw_dir / "olist_order_reviews_dataset.csv").drop_duplicates(
        subset=["review_id", "order_id"]
    )

    tables_to_load: list[tuple[str, list[str], pd.DataFrame]] = [
        (
            "product_category_translation",
            ["product_category_name", "product_category_name_english"],
            df_cat,
        ),
        (
            "geolocation",
            [
                "geolocation_zip_code_prefix",
                "geolocation_lat",
                "geolocation_lng",
                "geolocation_city",
                "geolocation_state",
            ],
            df_geo,
        ),
        (
            "customers",
            [
                "customer_id",
                "customer_unique_id",
                "customer_zip_code_prefix",
                "customer_city",
                "customer_state",
            ],
            df_customers,
        ),
        (
            "sellers",
            ["seller_id", "seller_zip_code_prefix", "seller_city", "seller_state"],
            df_sellers,
        ),
        (
            "products",
            [
                "product_id",
                "product_category_name",
                "product_name_length",
                "product_description_length",
                "product_photos_qty",
                "product_weight_g",
                "product_length_cm",
                "product_height_cm",
                "product_width_cm",
            ],
            df_products,
        ),
        (
            "orders",
            [
                "order_id",
                "customer_id",
                "order_status",
                "order_purchase_timestamp",
                "order_approved_at",
                "order_delivered_carrier_date",
                "order_delivered_customer_date",
                "order_estimated_delivery_date",
            ],
            df_orders,
        ),
        (
            "order_items",
            [
                "order_id",
                "order_item_id",
                "product_id",
                "seller_id",
                "shipping_limit_date",
                "price",
                "freight_value",
            ],
            df_items,
        ),
        (
            "order_payments",
            [
                "order_id",
                "payment_sequential",
                "payment_type",
                "payment_installments",
                "payment_value",
            ],
            df_payments,
        ),
        (
            "order_reviews",
            [
                "review_id",
                "order_id",
                "review_score",
                "review_comment_title",
                "review_comment_message",
                "review_creation_date",
                "review_answer_timestamp",
            ],
            df_reviews,
        ),
    ]

    counts: dict[str, int] = {}
    with psycopg.connect(settings.database_dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                TRUNCATE TABLE
                    order_reviews,
                    order_payments,
                    order_items,
                    orders,
                    products,
                    sellers,
                    customers,
                    geolocation,
                    product_category_translation
                CASCADE
                """
            )
            for table_name, cols, df in tables_to_load:
                _copy_rows(cur, table_name, cols, _load_dataframe_rows(df, cols))
                cur.execute(f"SELECT COUNT(*) FROM {table_name}")
                row = cur.fetchone()
                counts[table_name] = int(row[0]) if row else 0
                print(f"Loaded {table_name:30s}: {counts[table_name]:>8,} rows")
        conn.commit()

    return counts


if __name__ == "__main__":
    ingest_olist()
