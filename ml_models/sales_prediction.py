
import csv
import math
from datetime import datetime, timedelta
from pathlib import Path

import joblib
import numpy as np

from django.conf import settings
from django.db.models import Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from menu.models import Order


# ============================================================
# CONFIGURATION
# ============================================================

MIN_ACTIVE_DAYS = 30
MIN_CALENDAR_DAYS = 45
FORECAST_DAYS = 7
SYNTHETIC_DAYS = 90

MODEL_DIR = Path(settings.BASE_DIR) / "ml_models" / "artifacts"

# Real restaurant model
MODEL_PATH = MODEL_DIR / "sales_random_forest.joblib"

# Common 180-day synthetic demo model
COMMON_DEMO_MODEL_PATH = (
    MODEL_DIR / "sales_random_forest_180_days_demo.joblib"
)

COMMON_DEMO_CSV_PATH = (
    MODEL_DIR / "synthetic_180_days" / "daily_sales.csv"
)

# Old demo model: retained for backward compatibility
DEMO_MODEL_PATH = MODEL_DIR / "sales_random_forest_demo.joblib"

# Retain old CSV paths without overwriting existing files
CSV_PATH = MODEL_DIR / "synthetic_sales_training_data.csv"
DEMO_CSV_PATH = MODEL_DIR / "november_synthetic_sales.csv"


# ============================================================
# 1. GET REAL SALES HISTORY
# ============================================================

def get_sales_history():
    today = timezone.localdate()
    start_date = today - timedelta(days=364)

    history = (
        Order.objects.filter(
            status="COMPLETED",
            created_at__date__gte=start_date,
            created_at__date__lte=today,
        )
        .annotate(sales_date=TruncDate("created_at"))
        .values("sales_date")
        .annotate(revenue=Sum("total_amount"))
        .order_by("sales_date")
    )

    return [
        {
            "date": row["sales_date"],
            "revenue": float(row["revenue"] or 0),
        }
        for row in history
        if row["sales_date"] is not None
    ]


# ============================================================
# 2. BUILD DAILY SERIES
# ============================================================

def build_daily_series(history):
    if not history:
        return []

    sales_map = {
        row["date"]: float(row["revenue"])
        for row in history
    }

    current_date = min(sales_map.keys())
    end_date = max(timezone.localdate(), max(sales_map.keys()))

    series = []

    while current_date <= end_date:
        series.append({
            "date": current_date,
            "revenue": sales_map.get(current_date, 0.0),
        })
        current_date += timedelta(days=1)

    return series


# ============================================================
# 3. CHECK REAL DATA READINESS
# ============================================================

def check_training_data(series):
    if not series:
        return {
            "ready": False,
            "active_days": 0,
            "calendar_days": 0,
        }

    active_days = sum(
        1 for row in series if row["revenue"] > 0
    )

    calendar_days = len(series)

    return {
        "ready": (
            active_days >= MIN_ACTIVE_DAYS
            and calendar_days >= MIN_CALENDAR_DAYS
        ),
        "active_days": active_days,
        "calendar_days": calendar_days,
    }


# ============================================================
# 4. GENERATE FALLBACK SYNTHETIC DATA
# ============================================================

def generate_synthetic_history(days=SYNTHETIC_DAYS, seed=42):
    """
    Artificial fallback data for demonstration only.
    Never inserted into the actual Orders database.
    """

    rng = np.random.default_rng(seed)

    end_date = timezone.localdate()
    start_date = end_date - timedelta(days=days - 1)

    history = []
    base_sales = 12000.0

    for index in range(days):
        current_date = start_date + timedelta(days=index)

        weekday = current_date.weekday()
        day_of_year = current_date.timetuple().tm_yday

        weekend_factor = 1.25 if weekday in (5, 6) else 1.0

        seasonal_factor = (
            1.0
            + 0.15 * math.sin(
                2 * math.pi * day_of_year / 365
            )
        )

        growth_factor = 1.0 + (index / days) * 0.20
        noise = rng.normal(1.0, 0.12)

        revenue = (
            base_sales
            * weekend_factor
            * seasonal_factor
            * growth_factor
            * max(noise, 0.4)
        )

        history.append({
            "date": current_date,
            "revenue": round(max(revenue, 0), 2),
        })

    return history


# ============================================================
# 5. LOAD COMMON 180-DAY SYNTHETIC DATASET
# ============================================================

def load_common_synthetic_history():
    """
    Reads the shared 180-day synthetic daily sales CSV.

    This function only reads the CSV.
    It does not create orders or modify the database.
    """

    if not COMMON_DEMO_CSV_PATH.exists():
        raise FileNotFoundError(
            f"180-day sales CSV not found: {COMMON_DEMO_CSV_PATH}"
        )

    date_columns = ("date", "sales_date", "order_date")
    revenue_columns = (
        "revenue",
        "total_revenue",
        "daily_revenue",
        "sales",
        "total_sales",
    )

    sales_by_date = {}

    with open(
        COMMON_DEMO_CSV_PATH,
        "r",
        newline="",
        encoding="utf-8-sig",
    ) as file:
        reader = csv.DictReader(file)

        if not reader.fieldnames:
            raise ValueError("The synthetic sales CSV has no header.")

        normalized_headers = {
            header.strip().lower(): header
            for header in reader.fieldnames
            if header
        }

        date_column = next(
            (
                normalized_headers[name]
                for name in date_columns
                if name in normalized_headers
            ),
            None,
        )

        revenue_column = next(
            (
                normalized_headers[name]
                for name in revenue_columns
                if name in normalized_headers
            ),
            None,
        )

        if not date_column or not revenue_column:
            raise ValueError(
                "Could not identify date and revenue columns. "
                f"CSV columns found: {reader.fieldnames}"
            )

        for row in reader:
            raw_date = (row.get(date_column) or "").strip()
            raw_revenue = (row.get(revenue_column) or "").strip()

            if not raw_date or not raw_revenue:
                continue

            parsed_date = None

            for date_format in (
                "%Y-%m-%d",
                "%d-%m-%Y",
                "%m/%d/%Y",
                "%d/%m/%Y",
            ):
                try:
                    parsed_date = datetime.strptime(
                        raw_date,
                        date_format,
                    ).date()
                    break
                except ValueError:
                    continue

            if parsed_date is None:
                raise ValueError(
                    f"Invalid date in synthetic CSV: {raw_date}"
                )

            cleaned_revenue = (
                raw_revenue
                .replace(",", "")
                .replace("₹", "")
                .strip()
            )

            revenue = float(cleaned_revenue)

            sales_by_date[parsed_date] = (
                sales_by_date.get(parsed_date, 0.0) + revenue
            )

    history = [
        {
            "date": sales_date,
            "revenue": round(revenue, 2),
        }
        for sales_date, revenue in sorted(sales_by_date.items())
    ]

    if len(history) < 45:
        raise ValueError(
            "The common synthetic dataset contains fewer than "
            "45 daily records."
        )

    return history


# ============================================================
# 6. CREATE FEATURES
# ============================================================

def make_features(series, index):
    if index < 28:
        raise ValueError(
            "At least 28 previous days are required for features."
        )

    current_date = series[index]["date"]

    previous_1 = series[index - 1]["revenue"]

    previous_7 = [
        row["revenue"]
        for row in series[index - 7:index]
    ]

    previous_14 = [
        row["revenue"]
        for row in series[index - 14:index]
    ]

    previous_28 = [
        row["revenue"]
        for row in series[index - 28:index]
    ]

    return [
        current_date.weekday(),
        current_date.day,
        current_date.month,
        current_date.timetuple().tm_yday,
        previous_1,
        sum(previous_7),
        float(np.mean(previous_7)),
        float(np.mean(previous_14)),
        float(np.mean(previous_28)),
        index,
    ]


# ============================================================
# 7. PREPARE TRAINING DATA
# ============================================================

def prepare_training_data(series):
    features = []
    targets = []

    for index in range(28, len(series)):
        features.append(make_features(series, index))
        targets.append(series[index]["revenue"])

    return np.asarray(features), np.asarray(targets)


# ============================================================
# 8. TRAIN AND SAVE MODEL
# ============================================================

def train_and_save(history, source):
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.metrics import (
        mean_absolute_error,
        mean_squared_error,
        r2_score,
    )

    X, y = prepare_training_data(history)

    if len(X) < 10:
        return {
            "success": False,
            "message": "Not enough training examples.",
        }

    split_index = int(len(X) * 0.80)
    split_index = max(1, min(split_index, len(X) - 1))

    X_train = X[:split_index]
    X_test = X[split_index:]

    y_train = y[:split_index]
    y_test = y[split_index:]

    evaluation_model = RandomForestRegressor(
        n_estimators=250,
        max_depth=10,
        min_samples_leaf=2,
        random_state=42,
        n_jobs=-1,
    )

    evaluation_model.fit(X_train, y_train)
    predictions = evaluation_model.predict(X_test)

    mae = float(mean_absolute_error(y_test, predictions))

    rmse = float(
        np.sqrt(mean_squared_error(y_test, predictions))
    )

    r2 = (
        float(r2_score(y_test, predictions))
        if len(y_test) > 1 else 0.0
    )

    final_model = RandomForestRegressor(
        n_estimators=250,
        max_depth=10,
        min_samples_leaf=2,
        random_state=42,
        n_jobs=-1,
    )

    final_model.fit(X, y)

    MODEL_DIR.mkdir(parents=True, exist_ok=True)

    artifact = {
        "model": final_model,
        "source": source,
        "trained_at": timezone.now().isoformat(),
        "training_examples": int(len(X)),
        "mae": mae,
        "rmse": rmse,
        "r2": r2,
        "history": history[-90:],
    }

    if source == "real_sales":
        target_path = MODEL_PATH

    elif source == "synthetic_demo_180_days":
        target_path = COMMON_DEMO_MODEL_PATH

    else:
        # Backward-compatible fallback demo model
        target_path = DEMO_MODEL_PATH

    joblib.dump(artifact, target_path)

    return {
        "success": True,
        "message": "Random Forest model trained successfully.",
        "source": source,
        "training_examples": int(len(X)),
        "mae": round(mae, 2),
        "rmse": round(rmse, 2),
        "r2": round(r2, 4),
        "model_path": str(target_path),
    }


# ============================================================
# 9. MAIN TRAINING FUNCTION
# ============================================================

def train_sales_model():
    try:
        real_history = get_sales_history()
        real_series = build_daily_series(real_history)

        readiness = check_training_data(real_series)

        if readiness["ready"]:
            result = train_and_save(
                real_series,
                "real_sales",
            )

        else:
            try:
                demo_history = load_common_synthetic_history()

                result = train_and_save(
                    demo_history,
                    "synthetic_demo_180_days",
                )

            except (FileNotFoundError, ValueError, KeyError) as csv_error:
                # Use generated fallback only if common CSV is unavailable
                demo_history = generate_synthetic_history()

                result = train_and_save(
                    demo_history,
                    "synthetic_demo",
                )

                result["fallback_reason"] = str(csv_error)

        if result.get("success"):
            if result["source"] == "real_sales":
                result["message"] = (
                    "Model trained using actual completed restaurant orders."
                )

            elif result["source"] == "synthetic_demo_180_days":
                result["message"] = (
                    "Demo model trained using the common 180-day "
                    "synthetic dataset. Actual restaurant sales data "
                    "is not yet sufficient."
                )

            else:
                result["message"] = (
                    "Demo model trained using generated fallback data. "
                    "The common 180-day dataset could not be loaded."
                )

            result["real_active_days"] = readiness["active_days"]
            result["real_calendar_days"] = readiness["calendar_days"]

        return result

    except Exception as error:
        return {
            "success": False,
            "message": f"Model training failed: {error}",
        }


# ============================================================
# 10. LOAD THE CORRECT MODEL
# ============================================================

def load_available_model(readiness):
    """
    Prefer real model when real data is ready.
    Otherwise prefer the common 180-day synthetic model.
    Retain support for the older demo model.
    """

    if readiness["ready"] and MODEL_PATH.exists():
        candidate = joblib.load(MODEL_PATH)

        if candidate.get("source") == "real_sales":
            return candidate

    if COMMON_DEMO_MODEL_PATH.exists():
        candidate = joblib.load(COMMON_DEMO_MODEL_PATH)

        if candidate.get("source") == "synthetic_demo_180_days":
            return candidate

    if DEMO_MODEL_PATH.exists():
        candidate = joblib.load(DEMO_MODEL_PATH)

        if candidate.get("source") == "synthetic_demo":
            return candidate

    return None


# ============================================================
# 11. GENERATE NEXT 7 DAYS FORECAST
# ============================================================

def get_saved_sales_prediction():
    try:
        real_history = get_sales_history()
        real_series = build_daily_series(real_history)

        readiness = check_training_data(real_series)

        artifact = load_available_model(readiness)

        if artifact is None:
            return {
                "success": False,
                "model_available": False,
                "message": "No trained model found. Train the model first.",
                "forecast": [],
                "predictions": [],
            }

        model = artifact["model"]
        source = artifact["source"]

        if source.startswith("synthetic_demo"):
            history = artifact.get("history", [])
        else:
            history = real_series

        if len(history) < 28:
            return {
                "success": False,
                "model_available": False,
                "message": "At least 28 days of history is required.",
                "forecast": [],
                "predictions": [],
            }

        working_history = list(history)
        forecast = []

        for _ in range(FORECAST_DAYS):
            next_date = (
                working_history[-1]["date"]
                + timedelta(days=1)
            )

            working_history.append({
                "date": next_date,
                "revenue": 0.0,
            })

            index = len(working_history) - 1
            features = make_features(working_history, index)

            predicted_revenue = float(
                model.predict([features])[0]
            )

            predicted_revenue = round(
                max(0.0, predicted_revenue),
                2,
            )

            working_history[index]["revenue"] = predicted_revenue

            forecast.append({
                "date": next_date.isoformat(),
                "predicted_sales": predicted_revenue,
                "revenue": predicted_revenue,
            })

        total_forecast = sum(
            row["predicted_sales"]
            for row in forecast
        )

        return {
            "success": True,
            "model_available": True,
            "message": "Seven-day sales forecast generated.",
            "source": source,
            "forecast": forecast,
            "predictions": forecast,
            "total_predicted_sales": round(total_forecast, 2),
            "average_daily_sales": round(
                total_forecast / FORECAST_DAYS,
                2,
            ),
            "trained_at": artifact.get("trained_at"),
            "training_examples": artifact.get("training_examples", 0),
            "mae": artifact.get("mae"),
            "rmse": artifact.get("rmse"),
            "r2": artifact.get("r2"),
            "real_active_days": readiness["active_days"],
            "real_calendar_days": readiness["calendar_days"],
        }

    except Exception as error:
        return {
            "success": False,
            "model_available": False,
            "message": f"Prediction failed: {error}",
            "forecast": [],
            "predictions": [],
        }
