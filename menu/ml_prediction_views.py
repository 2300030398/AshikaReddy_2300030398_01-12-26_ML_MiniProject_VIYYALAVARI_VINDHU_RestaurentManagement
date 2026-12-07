
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect
from django.views.decorators.http import require_POST

from .models import RecipeIngredient

from ml_models.sales_prediction import (
    train_sales_model,
    get_saved_sales_prediction,
    get_sales_history,
    build_daily_series,
    check_training_data,
    MIN_ACTIVE_DAYS,
    MIN_CALENDAR_DAYS,
)

from ml_models.dish_demand_prediction import predict_dish_demand

from ml_models.customer_segmentation import (
    run_customer_segmentation,
    run_synthetic_customer_segmentation,
)

from ml_models.food_recommendation import get_food_recommendations
from ml_models.inventory_forecasting import forecast_inventory_requirements
from ml_models.customer_churn import predict_customer_churn


def manager_or_superuser(user):
    return (
        user.is_authenticated
        and getattr(user, "role", "") in ["MANAGER", "SUPERUSER"]
    )


def safe_result(function, fallback):
    """Prevent one optional ML module from breaking the dashboard."""
    try:
        result = function()
        return result if isinstance(result, dict) else fallback

    except Exception as error:
        return {
            **fallback,
            "success": False,
            "message": f"Module error: {error}",
        }


# --------------------------------------------------
# DATABASE RECIPE MAPPING
# --------------------------------------------------

def get_database_recipe_mapping():
    """
    Automatically load verified recipe quantities
    from RecipeIngredient database records.
    """

    recipe_mapping = {}

    recipes = RecipeIngredient.objects.select_related(
        "menu_item",
        "inventory_item"
    ).all()

    for recipe in recipes:

        dish_name = recipe.menu_item.name
        ingredient_name = recipe.inventory_item.name

        recipe_mapping.setdefault(dish_name, {})

        recipe_mapping[dish_name][ingredient_name] = (
            recipe.quantity_per_serving
        )

    return recipe_mapping


# --------------------------------------------------
# MAIN ML INTELLIGENCE DASHBOARD
# --------------------------------------------------

@login_required
def ml_prediction_dashboard(request):

    if not manager_or_superuser(request.user):
        messages.error(
            request,
            "You are not authorized to access ML Intelligence."
        )
        return redirect("dashboard")

    # --------------------------------------------------
    # 01. SALES PREDICTION
    # --------------------------------------------------

    real_history = get_sales_history()

    daily_series = build_daily_series(real_history)

    readiness = check_training_data(daily_series)

    prediction = safe_result(
        get_saved_sales_prediction,
        {
            "success": False,
            "message": "No saved prediction available."
        }
    )

    model_available = prediction.get("success", False)

    metrics = {
        "training_examples": prediction.get("training_examples", 0),
        "mae": prediction.get("mae"),
        "rmse": prediction.get("rmse"),
        "r2": prediction.get("r2"),
        "trained_at": prediction.get("trained_at", ""),
    }

    # --------------------------------------------------
    # 02. DISH DEMAND PREDICTION
    # --------------------------------------------------

    demand_result = safe_result(
        predict_dish_demand,
        {
            "success": False,
            "forecasts": [],
            "message": "Dish demand unavailable."
        }
    )

    demand_forecasts = demand_result.get("forecasts", [])

    # --------------------------------------------------
    # 03. CUSTOMER SEGMENTATION
    # --------------------------------------------------

    real_segments = safe_result(
        run_customer_segmentation,
        {
            "success": False,
            "customers": [],
            "segments": [],
            "total_customers": 0
        }
    )

    synthetic_segments = safe_result(
        run_synthetic_customer_segmentation,
        {
            "success": False,
            "customers": [],
            "segments": [],
            "total_customers": 0
        }
    )

    # --------------------------------------------------
    # 04. FOOD RECOMMENDATIONS
    # --------------------------------------------------

    recommendations = safe_result(
        get_food_recommendations,
        {
            "success": False,
            "recommendations": [],
            "total_recommendations": 0
        }
    )

    # --------------------------------------------------
    # 05. INVENTORY FORECASTING
    # --------------------------------------------------

    recipe_mapping = safe_result(
        get_database_recipe_mapping,
        {}
    )

    if not isinstance(recipe_mapping, dict):
        recipe_mapping = {}

    inventory_result = safe_result(
        lambda: forecast_inventory_requirements(
            demand_forecasts,
            recipe_mapping
        ),
        {
            "success": False,
            "ingredients": [],
            "total_ingredients": 0,
            "message": "Inventory forecast unavailable.",
            "source": "estimated_demo",
        }
    )

    # --------------------------------------------------
    # 06. CUSTOMER CHURN
    # --------------------------------------------------

    churn_result = safe_result(
        predict_customer_churn,
        {
            "success": False,
            "customers": [],
            "total_customers": 0,
            "high_risk": 0,
            "medium_risk": 0,
            "active_customers": 0,
        }
    )

    # --------------------------------------------------
    # DASHBOARD CONTEXT
    # --------------------------------------------------

    context = {

        # SALES PREDICTION

        "available_records": readiness["active_days"],
        "calendar_days": readiness["calendar_days"],
        "minimum_records": MIN_ACTIVE_DAYS,
        "minimum_calendar_days": MIN_CALENDAR_DAYS,
        "enough_data": readiness["ready"],
        "sales_history": real_history,
        "model_available": model_available,
        "forecast": prediction.get("forecast", []),
        "metrics": metrics,
        "prediction_error": (
            None if model_available else prediction.get("message")
        ),
        "prediction_source": prediction.get("source", ""),
        "total_predicted_sales": prediction.get(
            "total_predicted_sales", 0
        ),
        "average_daily_sales": prediction.get(
            "average_daily_sales", 0
        ),

        # DISH DEMAND

        "demand_success": demand_result.get("success", False),
        "demand_message": demand_result.get("message", ""),
        "demand_source": demand_result.get("source", ""),
        "demand_forecasts": demand_forecasts,
        "demand_training_examples": demand_result.get(
            "training_examples", 0
        ),
        "demand_active_days": demand_result.get(
            "active_days", 0
        ),
        "demand_calendar_days": demand_result.get(
            "calendar_days", 0
        ),

        # CUSTOMER SEGMENTATION

        "real_segments": real_segments,
        "synthetic_segments": synthetic_segments,

        # FOOD RECOMMENDATIONS

        "recommendations": recommendations,

        # INVENTORY FORECASTING

        "inventory_result": inventory_result,
        "recipe_mapping_count": sum(
            len(ingredients)
            for ingredients in recipe_mapping.values()
        ),

        # CUSTOMER CHURN

        "churn_result": churn_result,
    }

    return render(
        request,
        "menu/ml_prediction_dashboard.html",
        context
    )


# --------------------------------------------------
# TRAIN SALES PREDICTION MODEL
# --------------------------------------------------

@login_required
@require_POST
def train_ml_prediction(request):

    if not manager_or_superuser(request.user):
        messages.error(
            request,
            "You are not authorized to train the sales model."
        )
        return redirect("dashboard")

    real_history = get_sales_history()

    daily_series = build_daily_series(real_history)

    readiness = check_training_data(daily_series)

    if not readiness["ready"]:

        messages.warning(
            request,
            (
                f"Real sales data is not sufficient. "
                f"Available: {readiness['active_days']} active days and "
                f"{readiness['calendar_days']} calendar days. "
                f"Required: {MIN_ACTIVE_DAYS} active days and "
                f"{MIN_CALENDAR_DAYS} calendar days."
            )
        )

        return redirect("ml_prediction")

    result = train_sales_model()

    if (
        result.get("success")
        and result.get("source") == "real_sales"
    ):

        messages.success(
            request,
            result.get(
                "message",
                "Real sales model trained successfully."
            )
        )

    else:

        messages.error(
            request,
            result.get(
                "message",
                "Real sales model training failed."
            )
        )

    return redirect("ml_prediction")


# --------------------------------------------------
# SEPARATE DISH DEMAND DASHBOARD
# --------------------------------------------------

@login_required
def dish_demand_dashboard(request):

    if not manager_or_superuser(request.user):
        messages.error(
            request,
            "You are not authorized to access Dish Demand Prediction."
        )
        return redirect("dashboard")

    result = safe_result(
        predict_dish_demand,
        {
            "success": False,
            "forecasts": [],
            "message": "Dish demand unavailable."
        }
    )

    context = {

        "demand_success": result.get("success", False),

        "demand_message": result.get("message", ""),

        "demand_source": result.get("source", ""),

        "demand_forecasts": result.get("forecasts", []),

        "demand_training_examples": result.get(
            "training_examples", 0
        ),

        "demand_active_days": result.get(
            "active_days", 0
        ),

        "demand_calendar_days": result.get(
            "calendar_days", 0
        ),
    }

    return render(
        request,
        "menu/dish_demand_dashboard.html",
        context
    )
