
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth import get_user_model
from django.utils import timezone

from .models import CustomerVisit

User = get_user_model()


@login_required
def manager_visits(request):

    if request.user.role not in ["MANAGER", "SUPERUSER"]:
        messages.error(request, "Access denied.")
        return redirect("dashboard")

    customers = User.objects.filter(
        role="CUSTOMER",
        is_active=True
    ).order_by("username")

    if request.method == "POST":
        customer_id = request.POST.get("customer")

        customer = get_object_or_404(
            customers,
            id=customer_id
        )

        CustomerVisit.objects.create(
            customer=customer,
            recorded_by=request.user
        )

        messages.success(
            request,
            f"Visit recorded for {customer.username}!"
        )

        return redirect("manager_visits")

    recent_visits = CustomerVisit.objects.select_related(
        "customer",
        "recorded_by"
    )[:30]

    return render(
        request,
        "menu/manager_visits.html",
        {
            "customers": customers,
            "recent_visits": recent_visits,
        }
    )


@login_required
def my_rewards(request):

    if request.user.role != "CUSTOMER":
        messages.error(request, "Customer access only.")
        return redirect("dashboard")

    today = timezone.localdate()

    visits = CustomerVisit.objects.filter(
        customer=request.user,
        visit_date__year=today.year,
        visit_date__month=today.month
    )

    visit_count = visits.count()

    eligible = visit_count >= 10

    remaining = max(0, 10 - visit_count)

    progress_percent = min(visit_count * 10, 100)

    return render(
        request,
        "menu/my_rewards.html",
        {
            "visit_count": visit_count,
            "eligible": eligible,
            "remaining": remaining,
            "discount": 20 if eligible else 0,
            "month_name": today.strftime("%B %Y"),
            "progress_percent": progress_percent,
        }
    )
