
from collections import defaultdict
import csv
from datetime import date
from pathlib import Path

import numpy as np
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db.models import Sum, Count, Avg
from django.utils import timezone
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler


User = get_user_model()

SEGMENT_NAMES = [
    "Premium Customers",
    "Regular Customers",
    "Occasional Customers",
    "At-Risk Customers",
]


def _segment_records(records, source):
    """Group customers using KMeans without pandas."""

    if len(records) < 4:
        return {
            "success": False,
            "message": "At least 4 customers are required.",
            "customers": records,
            "segments": [],
            "total_customers": len(records),
            "source": source,
        }

    feature_columns = [
        "order_count",
        "total_spend",
        "average_order",
        "visit_count",
        "recency_days",
    ]

    features = np.array([
        [
            float(record.get(column, 0) or 0)
            for column in feature_columns
        ]
        for record in records
    ], dtype=float)

    features = np.nan_to_num(
        features, nan=0.0, posinf=0.0, neginf=0.0
    )

    scaler = StandardScaler()
    scaled_features = scaler.fit_transform(features)

    unique_count = len(np.unique(scaled_features, axis=0))
    cluster_count = min(4, unique_count)

    if cluster_count < 2:
        return {
            "success": False,
            "message": "Customers do not have enough distinct patterns.",
            "customers": records,
            "segments": [],
            "total_customers": len(records),
            "source": source,
        }

    model = KMeans(
        n_clusters=cluster_count,
        random_state=42,
        n_init=10,
    )

    cluster_ids = model.fit_predict(scaled_features)

    cluster_stats = defaultdict(
        lambda: {"spending": [], "frequency": []}
    )

    for record, cluster_id in zip(records, cluster_ids):
        cluster_id = int(cluster_id)
        cluster_stats[cluster_id]["spending"].append(
            record["total_spend"]
        )
        cluster_stats[cluster_id]["frequency"].append(
            record["order_count"]
        )

    ranked_clusters = sorted(
        cluster_stats,
        key=lambda cluster_id: (
            np.mean(cluster_stats[cluster_id]["spending"]),
            np.mean(cluster_stats[cluster_id]["frequency"]),
        ),
        reverse=True,
    )

    labels = {
        cluster_id: SEGMENT_NAMES[index]
        for index, cluster_id in enumerate(ranked_clusters)
    }

    for record, cluster_id in zip(records, cluster_ids):
        record["cluster"] = int(cluster_id)
        record["segment"] = labels[int(cluster_id)]

    segments = []

    for segment_name in SEGMENT_NAMES:
        group = [
            record for record in records
            if record["segment"] == segment_name
        ]

        if not group:
            continue

        segments.append({
            "name": segment_name,
            "customer_count": len(group),
            "average_spending": round(
                sum(item["total_spend"] for item in group)
                / len(group), 2
            ),
            "average_orders": round(
                sum(item["order_count"] for item in group)
                / len(group), 2
            ),
        })

    return {
        "success": True,
        "message": "Customer segmentation completed successfully.",
        "customers": records,
        "segments": segments,
        "total_customers": len(records),
        "source": source,
    }


def get_customer_features():
    """Get features from actual completed restaurant orders."""

    today = timezone.localdate()
    customers = User.objects.filter(role="CUSTOMER")
    records = []

    for customer in customers:
        orders = customer.restaurant_orders.filter(
            status="COMPLETED"
        )

        stats = orders.aggregate(
            order_count=Count("id"),
            total_spend=Sum("total_amount"),
            average_order=Avg("total_amount"),
        )

        visits = customer.restaurant_visits.count()
        last_order = orders.order_by("-created_at").first()

        recency = (
            (today - last_order.created_at.date()).days
            if last_order else 365
        )

        records.append({
            "customer_id": customer.id,
            "customer_name": customer.username,
            "order_count": stats["order_count"] or 0,
            "total_spend": float(stats["total_spend"] or 0),
            "average_order": float(stats["average_order"] or 0),
            "visit_count": visits,
            "recency_days": max(0, recency),
        })

    return records


def run_customer_segmentation():
    """Segment actual customers without modifying database records."""

    return _segment_records(
        get_customer_features(),
        "real_database",
    )


def run_synthetic_customer_segmentation():
    """Segment demo customers using the common 180-day CSV."""

    csv_path = (
        Path(settings.BASE_DIR)
        / "ml_models"
        / "artifacts"
        / "synthetic_180_days"
        / "synthetic_orders.csv"
    )

    if not csv_path.exists():
        return {
            "success": False,
            "message": "Synthetic orders CSV was not found.",
            "customers": [],
            "segments": [],
            "total_customers": 0,
            "source": "synthetic_demo_180_days",
        }

    order_totals = defaultdict(float)
    order_customers = {}
    customer_orders = defaultdict(set)
    customer_spending = defaultdict(float)
    customer_last_order = {}

    try:
        with csv_path.open(
            "r", newline="", encoding="utf-8-sig"
        ) as file:

            reader = csv.DictReader(file)

            required = {
                "order_id", "order_date",
                "customer_id", "line_total",
            }

            if not reader.fieldnames or not required.issubset(
                set(reader.fieldnames)
            ):
                raise ValueError("Unexpected synthetic CSV columns.")

            for row in reader:
                customer_id = str(row["customer_id"]).strip()
                order_id = str(row["order_id"]).strip()

                if not customer_id or not order_id:
                    continue

                order_date = date.fromisoformat(
                    row["order_date"][:10]
                )
                line_total = float(row["line_total"] or 0)

                order_totals[order_id] += line_total
                order_customers[order_id] = customer_id

                previous = customer_last_order.get(customer_id)

                if previous is None or order_date > previous:
                    customer_last_order[customer_id] = order_date

        for order_id, total in order_totals.items():
            customer_id = order_customers[order_id]
            customer_orders[customer_id].add(order_id)
            customer_spending[customer_id] += total

    except (OSError, ValueError, KeyError, TypeError) as error:
        return {
            "success": False,
            "message": f"Unable to read synthetic data: {error}",
            "customers": [],
            "segments": [],
            "total_customers": 0,
            "source": "synthetic_demo_180_days",
        }

    today = timezone.localdate()
    records = []

    for customer_id in sorted(
        customer_spending,
        key=lambda value: int(value),
    ):
        order_count = len(customer_orders[customer_id])
        total_spend = customer_spending[customer_id]

        records.append({
            "customer_id": f"DEMO-{customer_id}",
            "customer_name": f"Demo Customer {customer_id}",
            "order_count": order_count,
            "total_spend": round(total_spend, 2),
            "average_order": round(
                total_spend / order_count, 2
            ) if order_count else 0,
            "visit_count": order_count,
            "recency_days": max(
                0,
                (today - customer_last_order[customer_id]).days,
            ),
        })

    result = _segment_records(
        records,
        "synthetic_demo_180_days",
    )

    if result["success"]:
        result["message"] = (
            "Demo customer segments generated using the common "
            "180-day synthetic dataset. These are simulated customers."
        )

    return result
