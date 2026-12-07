
from datetime import timedelta

from django.shortcuts import render, redirect
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Sum, Count
from django.db.models.functions import TruncDate
from django.utils import timezone

from .models import Order


@login_required
def daily_sales_analytics(request):

    if request.user.role not in ["MANAGER", "SUPERUSER"]:
        messages.error(request, "You are not authorized to view sales analytics.")
        return redirect("dashboard")

    today = timezone.localdate()
    start_date = today - timedelta(days=6)

    completed_orders = Order.objects.filter(
        status="COMPLETED",
        created_at__date__gte=start_date,
        created_at__date__lte=today
    )

    # Overall sales summary for the last 7 days
    summary = completed_orders.aggregate(
        total_revenue=Sum("total_amount"),
        total_orders=Count("id")
    )

    total_revenue = summary["total_revenue"] or 0
    total_orders = summary["total_orders"] or 0

    # Daily revenue grouped by date
    daily_data = (
        completed_orders
        .annotate(sale_date=TruncDate("created_at"))
        .values("sale_date")
        .annotate(
            revenue=Sum("total_amount"),
            orders=Count("id")
        )
        .order_by("sale_date")
    )

    sales_by_date = {
        row["sale_date"]: row
        for row in daily_data
    }

    chart_labels = []
    chart_revenue = []
    chart_orders = []

    for day in range(7):
        current_date = start_date + timedelta(days=day)
        record = sales_by_date.get(current_date)

        chart_labels.append(current_date.strftime("%d %b"))
        chart_revenue.append(
            float(record["revenue"] or 0) if record else 0
        )
        chart_orders.append(
            record["orders"] if record else 0
        )

    context = {
        "total_revenue": total_revenue,
        "total_orders": total_orders,
        "chart_labels": chart_labels,
        "chart_revenue": chart_revenue,
        "chart_orders": chart_orders,
        "start_date": start_date,
        "today": today,
    }

    return render(
        request,
        "menu/daily_sales_analytics.html",
        context
    )
