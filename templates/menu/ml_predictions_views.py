
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from django.shortcuts import render, redirect
from django.utils import timezone

from menu.models import Order
from ml_models.sales_prediction import (
    train_sales_model,
    get_saved_sales_prediction,
)


@login_required
def ml_prediction_dashboard(request):

    # Check user permission
    if request.user.role not in ["MANAGER", "SUPERUSER"]:
        messages.error(
            request,
            "You are not authorized to access ML Sales Prediction."
        )
        return redirect("dashboard")

    # Train model when the manager submits the form
    if request.method == "POST":

        result = train_sales_model()

        if result.get("success"):
            messages.success(
                request,
                result.get("message", "Model trained successfully.")
            )
        else:
            messages.warning(
                request,
                result.get("message", "Model training failed.")
            )

        return redirect("ml_prediction")

    # Current date
    today = timezone.localdate()
    start_date = today - timedelta(days=365)

    # Fetch actual completed restaurant orders
    daily_sales = (
        Order.objects.filter(
            status="COMPLETED",
            created_at__date__gte=start_date,
            created_at__date__lte=today,
        )
        .values("created_at__date")
        .annotate(revenue=Sum("total_amount"))
        .order_by("created_at__date")
    )

    # Prepare actual sales history
    sales_history = [
        {
            "date": row["created_at__date"],
            "revenue": float(row["revenue"] or 0),
        }
        for row in daily_sales
    ]

    # Count active sales days
    available_records = len(sales_history)

    # Calculate calendar history
    if sales_history:
        first_sales_date = sales_history[0]["date"]

        calendar_days = (
            today - first_sales_date
        ).days + 1
    else:
        calendar_days = 0

    # Check actual sales data readiness
    enough_data = (
        available_records >= 30
        and calendar_days >= 45
    )

    # Load saved model predictions
    prediction = get_saved_sales_prediction()

    # Model evaluation metrics
    metrics = {
        "training_examples": prediction.get(
            "training_examples", 0
        ),
        "mae": prediction.get("mae"),
        "rmse": prediction.get("rmse"),
        "r2": prediction.get("r2"),
        "trained_at": prediction.get("trained_at"),
    }

    # Dashboard context
    context = {
        "available_records": available_records,
        "calendar_days": calendar_days,

        "minimum_records": 30,
        "minimum_calendar_days": 45,

        "enough_data": enough_data,

        # Actual completed sales only
        "sales_history": sales_history,

        # Saved ML model
        "model_available": prediction.get(
            "success", False
        ),

        # Seven-day forecast
        "forecast": prediction.get("forecast", []),

        # Model metrics
        "metrics": metrics,

        "prediction_error": prediction.get("error"),

        # Identify synthetic or actual model
        "prediction_source": prediction.get(
            "source", "unknown"
        ),

        "total_predicted_sales": prediction.get(
            "total_predicted_sales", 0
        ),

        "average_daily_sales": prediction.get(
            "average_daily_sales", 0
        ),
    }

    return render(
        request,
        "menu/ml_prediction_dashboard.html",
        context
    )

from django.views.decorators.http import require_POST


@login_required
@require_POST
def train_ml_prediction(request):

    if request.user.role not in ["MANAGER", "SUPERUSER"]:
        messages.error(
            request,
            "You are not authorized to train the sales model."
        )
        return redirect("dashboard")

    result = train_sales_model()

    if result.get("success"):
        messages.success(
            request,
            result.get("message", "Model trained successfully.")
        )
    else:
        messages.warning(
            request,
            result.get("message", "Model training failed.")
        )

    return redirect("ml_prediction")
