
from django.contrib.auth import get_user_model
from django.utils import timezone


User = get_user_model()


def get_customer_churn_features():
    """
    Extract customer activity from completed orders.
    Does not create or modify database records.
    """

    today = timezone.localdate()
    customers = User.objects.filter(role="CUSTOMER")

    records = []

    for customer in customers:
        orders = customer.restaurant_orders.filter(
            status="COMPLETED"
        ).order_by("created_at")

        order_count = orders.count()

        total_spend = sum(
            float(order.total_amount)
            for order in orders
        )

        last_order = orders.last()

        if last_order:
            recency_days = (
                today - last_order.created_at.date()
            ).days
        else:
            recency_days = 365

        records.append({
            "customer_id": customer.id,
            "customer_name": customer.username,
            "order_count": order_count,
            "total_spend": round(total_spend, 2),
            "recency_days": max(0, recency_days),
            "last_order_date": (
                last_order.created_at.date().isoformat()
                if last_order else None
            ),
        })

    return records


def predict_customer_churn():
    """
    Rule-based customer inactivity analysis.

    HIGH: 90 or more days since last completed order.
    MEDIUM: 60-89 days.
    LOW: Less than 60 days.
    UNKNOWN: No completed orders.

    This is not a trained ML probability model.
    """

    records = get_customer_churn_features()

    if not records:
        return {
            "success": False,
            "message": "No customer records found.",
            "customers": [],
            "total_customers": 0,
            "high_risk": 0,
            "medium_risk": 0,
            "active_customers": 0,
            "source": "real_database",
            "method": "rule_based_inactivity_analysis",
        }

    results = []

    for customer in records:
        recency = customer["recency_days"]

        if customer["order_count"] == 0:
            status = "NO_COMPLETED_ORDERS"
            risk = "UNKNOWN"
            inactive = False

        elif recency >= 90:
            status = "CHURN_RISK"
            risk = "HIGH"
            inactive = True

        elif recency >= 60:
            status = "NEEDS_ATTENTION"
            risk = "MEDIUM"
            inactive = True

        else:
            status = "ACTIVE"
            risk = "LOW"
            inactive = False

        results.append({
            **customer,
            "churn_risk": risk,
            "status": status,
            "inactive": inactive,
        })

    high_risk = sum(
        item["churn_risk"] == "HIGH"
        for item in results
    )

    medium_risk = sum(
        item["churn_risk"] == "MEDIUM"
        for item in results
    )

    active = sum(
        item["churn_risk"] == "LOW"
        for item in results
    )

    return {
        "success": True,
        "message": "Customer inactivity analysis completed.",
        "customers": sorted(
            results,
            key=lambda item: item["recency_days"],
            reverse=True,
        ),
        "total_customers": len(results),
        "high_risk": high_risk,
        "medium_risk": medium_risk,
        "active_customers": active,
        "source": "real_database",
        "method": "rule_based_inactivity_analysis",
    }
