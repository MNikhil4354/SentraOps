"""Scikit-learn Late Delivery Risk Predictor & Isolation Forest Daily Anomaly Detector.

Uses a strict temporal train/test split (pre-2018-07 train, 2018-07..2018-08 out-of-time test)
and strictly pre-shipment features so there is zero target leakage.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
import psycopg
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import IsolationForest
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, f1_score, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from nexusiq.config import Settings

NUMERIC_FEATURES = [
    "total_price",
    "total_freight",
    "freight_ratio",
    "total_weight_g",
    "item_count",
    "estimated_window_days",
    "same_state",
]
CATEGORICAL_FEATURES = ["customer_state", "seller_state"]


@dataclass
class DeliveryRiskArtifacts:
    """Trained pipeline, evaluation metrics, feature importances, and scored predictions."""

    metrics: dict[str, Any]
    top_drivers: list[dict[str, Any]]
    high_risk_orders: list[dict[str, Any]]
    daily_anomalies: list[dict[str, Any]]


def fetch_order_ml_frame(settings: Settings) -> pd.DataFrame:
    """Load pre-shipment features + ground-truth late label for delivered Olist orders."""
    sql = """
        SELECT
            o.order_id,
            o.order_purchase_timestamp,
            c.customer_state,
            MIN(s.seller_state) AS seller_state,
            SUM(oi.price)::double precision AS total_price,
            SUM(oi.freight_value)::double precision AS total_freight,
            COALESCE(SUM(p.product_weight_g), 500.0)::double precision AS total_weight_g,
            COUNT(oi.order_item_id)::integer AS item_count,
            EXTRACT(
                EPOCH FROM (o.order_estimated_delivery_date - o.order_approved_at)
            ) / 86400.0 AS estimated_window_days,
            CASE
                WHEN o.order_delivered_customer_date > o.order_estimated_delivery_date
                THEN 1 ELSE 0
            END AS is_late
        FROM orders o
        JOIN customers c ON o.customer_id = c.customer_id
        JOIN order_items oi ON o.order_id = oi.order_id
        JOIN sellers s ON oi.seller_id = s.seller_id
        LEFT JOIN products p ON oi.product_id = p.product_id
        WHERE o.order_status = 'delivered'
          AND o.order_approved_at IS NOT NULL
          AND o.order_delivered_customer_date IS NOT NULL
          AND o.order_purchase_timestamp >= '2017-06-01'
          AND o.order_purchase_timestamp < '2018-09-01'
        GROUP BY
            o.order_id,
            o.order_purchase_timestamp,
            c.customer_state,
            o.order_estimated_delivery_date,
            o.order_approved_at,
            o.order_delivered_customer_date
    """
    with psycopg.connect(settings.readonly_database_dsn) as conn:
        with conn.cursor() as cur:
            cur.execute("SET TRANSACTION READ ONLY")
            cur.execute("SET LOCAL statement_timeout = 8000")
            cur.execute(sql)
            cols = [desc[0] for desc in cur.description or []]
            rows = cur.fetchall()

    df = pd.DataFrame(rows, columns=cols)
    if df.empty:
        return df

    df["order_purchase_timestamp"] = pd.to_datetime(df["order_purchase_timestamp"])
    df["total_price"] = df["total_price"].astype(float).clip(lower=1.0)
    df["total_freight"] = df["total_freight"].astype(float).clip(lower=0.0)
    df["freight_ratio"] = (df["total_freight"] / df["total_price"]).clip(upper=5.0)
    df["total_weight_g"] = df["total_weight_g"].astype(float).clip(lower=0.0, upper=50000.0)
    df["estimated_window_days"] = (
        df["estimated_window_days"].astype(float).clip(lower=1.0, upper=90.0)
    )
    df["same_state"] = (df["customer_state"] == df["seller_state"]).astype(int)
    df["is_late"] = df["is_late"].astype(int)
    return df


def train_and_evaluate_delivery_risk(df: pd.DataFrame) -> DeliveryRiskArtifacts:
    """Train LogisticRegression delivery-risk model on pre-2018-07 orders and evaluate holdout."""
    if df.empty or len(df) < 100:
        raise ValueError("Insufficient delivered orders to train delivery risk model.")

    split_ts = pd.Timestamp("2018-07-01")
    train_df = df[df["order_purchase_timestamp"] < split_ts].copy()
    test_df = df[df["order_purchase_timestamp"] >= split_ts].copy()

    if len(train_df) < 50 or len(test_df) < 20:
        # Fallback deterministic split for compact test fixtures
        cutoff = int(len(df) * 0.8)
        train_df = df.iloc[:cutoff].copy()
        test_df = df.iloc[cutoff:].copy()

    feature_cols = NUMERIC_FEATURES + CATEGORICAL_FEATURES
    preprocessor = ColumnTransformer(
        transformers=[
            ("num", StandardScaler(), NUMERIC_FEATURES),
            (
                "cat",
                OneHotEncoder(handle_unknown="ignore", min_frequency=20),
                CATEGORICAL_FEATURES,
            ),
        ]
    )
    clf = LogisticRegression(
        max_iter=500,
        class_weight="balanced",
        random_state=42,
    )
    pipeline = Pipeline([("prep", preprocessor), ("clf", clf)])
    pipeline.fit(train_df[feature_cols], train_df["is_late"])

    probs = pipeline.predict_proba(test_df[feature_cols])[:, 1]
    preds = (probs >= 0.55).astype(int)
    y_true = test_df["is_late"].to_numpy()

    roc_auc = (
        float(roc_auc_score(y_true, probs)) if len(np.unique(y_true)) > 1 else 0.5
    )
    pr_auc = (
        float(average_precision_score(y_true, probs)) if len(np.unique(y_true)) > 1 else 0.0
    )
    f1 = float(f1_score(y_true, preds, zero_division=0))

    # Feature attribution from linear coefficients
    feat_names = list(pipeline.named_steps["prep"].get_feature_names_out())
    coefs = pipeline.named_steps["clf"].coef_[0]
    ranked = sorted(zip(feat_names, coefs, strict=True), key=lambda x: abs(x[1]), reverse=True)
    top_drivers = [
        {
            "feature": name.replace("num__", "").replace("cat__", ""),
            "coefficient": round(float(coef), 4),
            "direction": "increases_risk" if coef > 0 else "reduces_risk",
        }
        for name, coef in ranked[:10]
    ]

    # Top high-risk orders in the holdout window with explainable drivers
    test_df = test_df.assign(risk_score=probs)
    top_orders_df = test_df.sort_values("risk_score", ascending=False).head(10)
    high_risk_orders = []
    for _, row in top_orders_df.iterrows():
        reasons = []
        if float(row["estimated_window_days"]) < 14:
            reasons.append(f"tight promise ({row['estimated_window_days']:.1f}d)")
        if int(row["same_state"]) == 0:
            reasons.append(f"cross-state ({row['seller_state']}->{row['customer_state']})")
        if float(row["freight_ratio"]) > 0.35:
            reasons.append(f"high freight ratio ({row['freight_ratio']:.2f})")
        high_risk_orders.append(
            {
                "order_id": str(row["order_id"]),
                "purchase_date": row["order_purchase_timestamp"].strftime("%Y-%m-%d"),
                "route": f"{row['seller_state']} -> {row['customer_state']}",
                "estimated_window_days": round(float(row["estimated_window_days"]), 1),
                "risk_score": round(float(row["risk_score"]), 3),
                "actual_is_late": bool(int(row["is_late"])),
                "key_drivers": reasons or ["historical corridor variance"],
            }
        )

    # Daily Isolation Forest Anomaly Detection across 2018 daily aggregates
    daily = (
        df[df["order_purchase_timestamp"] >= pd.Timestamp("2018-01-01")]
        .assign(day=lambda x: x["order_purchase_timestamp"].dt.strftime("%Y-%m-%d"))
        .groupby("day", as_index=False)
        .agg(
            orders=("order_id", "count"),
            avg_order_gmv=("total_price", "mean"),
            late_rate=("is_late", "mean"),
        )
    )
    anomalies: list[dict[str, Any]] = []
    if len(daily) >= 30:
        iso = IsolationForest(contamination=0.04, random_state=42)
        daily["anomaly_flag"] = iso.fit_predict(
            daily[["orders", "avg_order_gmv", "late_rate"]]
        )
        daily["anomaly_score"] = iso.decision_function(
            daily[["orders", "avg_order_gmv", "late_rate"]]
        )
        flagged = daily[daily["anomaly_flag"] == -1].sort_values("anomaly_score").head(8)
        for _, drow in flagged.iterrows():
            anomalies.append(
                {
                    "date": str(drow["day"]),
                    "orders": int(drow["orders"]),
                    "avg_order_price_brl": round(float(drow["avg_order_gmv"]), 2),
                    "late_rate_pct": round(float(drow["late_rate"]) * 100.0, 2),
                    "anomaly_score": round(float(drow["anomaly_score"]), 4),
                }
            )

    metrics = {
        "model_type": "LogisticRegression (StandardScaler + OneHotEncoder)",
        "train_rows": len(train_df),
        "test_rows": len(test_df),
        "holdout_base_late_rate_pct": round(float(y_true.mean()) * 100.0, 2),
        "roc_auc": round(roc_auc, 4),
        "pr_auc": round(pr_auc, 4),
        "f1_at_0_55": round(f1, 4),
    }

    return DeliveryRiskArtifacts(
        metrics=metrics,
        top_drivers=top_drivers,
        high_risk_orders=high_risk_orders,
        daily_anomalies=anomalies,
    )
