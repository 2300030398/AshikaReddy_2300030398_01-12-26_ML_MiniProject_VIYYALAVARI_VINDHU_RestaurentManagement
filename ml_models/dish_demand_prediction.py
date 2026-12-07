
import csv
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

import joblib
import numpy as np

from django.conf import settings
from django.utils import timezone
from sklearn.ensemble import RandomForestRegressor

from menu.models import OrderItem, MenuItem


ARTIFACT_DIR = (
    Path(settings.BASE_DIR)
    / "ml_models"
    / "artifacts"
)

SYNTHETIC_CSV = (
    ARTIFACT_DIR
    / "synthetic_180_days"
    / "dish_demand.csv"
)

REAL_MODEL_PATH = ARTIFACT_DIR / "dish_demand_real.joblib"
DEMO_MODEL_PATH = ARTIFACT_DIR / "dish_demand_180_days_demo.joblib"

MIN_ACTIVE_DAYS = 30
MIN_CALENDAR_DAYS = 45


def _date_value(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def _date_features(day):
    return [
        day.weekday(),
        day.month,
        day.day,
        day.timetuple().tm_yday,
        int(day.weekday() >= 5),
    ]


def _available_menu_names():
    return {
        item.name.strip().casefold(): item.name
        for item in MenuItem.objects.filter(is_available=True)
    }


def _aggregate_real_demand():
    daily = defaultdict(float)

    rows = (
        OrderItem.objects
        .filter(order__status="COMPLETED")
        .values(
            "order__created_at",
            "menu_item__name",
            "item_name",
            "quantity",
        )
    )

    for row in rows:
        name = row.get("menu_item__name") or row.get("item_name")
        if not name:
            continue

        day = _date_value(row["order__created_at"])
        key = (day, name.strip())

        daily[key] += float(row.get("quantity") or 0)

    return daily


def _aggregate_synthetic_demand():
    daily = defaultdict(float)

    if not SYNTHETIC_CSV.exists():
        return daily

    available_names = _available_menu_names()

    with SYNTHETIC_CSV.open(
        "r", newline="", encoding="utf-8-sig"
    ) as file:
        reader = csv.DictReader(file)

        required = {"date", "dish_name", "quantity"}
        if not reader.fieldnames or not required.issubset(
            set(reader.fieldnames)
        ):
            raise ValueError("Dish demand CSV has unexpected columns.")

        for row in reader:
            source = str(row.get("data_source", "")).casefold()

            if source and "synthetic" not in source and "demo" not in source:
                continue

            name = str(row.get("dish_name", "")).strip()
            matched_name = available_names.get(name.casefold())

            if not matched_name:
                continue

            day = _date_value(row["date"])
            quantity = float(row.get("quantity") or 0)

            daily[(day, matched_name)] += quantity

    return daily


def _build_training_rows(daily):
    by_dish = defaultdict(list)

    for (day, dish_name), quantity in sorted(daily.items()):
        by_dish[dish_name].append({
            "date": day,
            "quantity": float(quantity),
        })

    return by_dish


def _train_dish_models(by_dish):
    models = {}
    training_examples = 0

    for dish_name, rows in by_dish.items():
        if len(rows) < 10:
            continue

        x = np.array(
            [_date_features(row["date"]) for row in rows],
            dtype=float,
        )
        y = np.array(
            [row["quantity"] for row in rows],
            dtype=float,
        )

        model = RandomForestRegressor(
            n_estimators=120,
            random_state=42,
            min_samples_leaf=2,
        )

        model.fit(x, y)

        models[dish_name] = model
        training_examples += len(rows)

    return models, training_examples


def _forecast_with_models(models, last_training_date):
    forecasts = []

    for dish_name, model in models.items():
        daily_forecast = []

        for offset in range(1, 8):
            forecast_date = last_training_date + timedelta(days=offset)

            features = np.array(
                [_date_features(forecast_date)],
                dtype=float,
            )

            prediction = max(
                0.0,
                float(model.predict(features)[0]),
            )

            daily_forecast.append({
                "date": forecast_date.isoformat(),
                "predicted_quantity": round(prediction, 2),
            })

        forecasts.append({
            "dish_name": dish_name,
            "forecast": daily_forecast,
            "total_predicted_quantity": round(
                sum(item["predicted_quantity"] for item in daily_forecast),
                2,
            ),
        })

    forecasts.sort(
        key=lambda item: item["total_predicted_quantity"],
        reverse=True,
    )

    return forecasts


def _real_data_readiness(daily):
    dates = sorted({day for day, _ in daily.keys()})

    if not dates:
        return {
            "active_days": 0,
            "calendar_days": 0,
            "ready": False,
        }

    active_days = len(dates)
    calendar_days = (dates[-1] - dates[0]).days + 1

    return {
        "active_days": active_days,
        "calendar_days": calendar_days,
        "ready": (
            active_days >= MIN_ACTIVE_DAYS
            and calendar_days >= MIN_CALENDAR_DAYS
        ),
    }


def predict_dish_demand():
    """
    Predict next 7 days of dish demand.

    Real completed orders are preferred when sufficient data exists.
    Otherwise, use the separate common 180-day synthetic demo dataset.
    No database records are created or modified.
    """

    try:
        real_daily = _aggregate_real_demand()
        readiness = _real_data_readiness(real_daily)

        if readiness["ready"]:
            source = "real_sales"
            daily = real_daily
            model_path = REAL_MODEL_PATH
            message = "Forecast generated using actual completed restaurant orders."
        else:
            daily = _aggregate_synthetic_demand()
            source = "synthetic_demo_180_days"
            model_path = DEMO_MODEL_PATH
            message = (
                "Demo forecast generated using the common 180-day synthetic "
                "dataset. These are simulated demand estimates, not actual sales."
            )

        if not daily:
            return {
                "success": False,
                "message": (
                    "No matching dish demand data found. Check the synthetic "
                    "CSV and available menu item names."
                ),
                "forecasts": [],
                "training_examples": 0,
                "active_days": readiness["active_days"],
                "calendar_days": readiness["calendar_days"],
                "source": source,
            }

        by_dish = _build_training_rows(daily)
        models, training_examples = _train_dish_models(by_dish)

        if not models:
            return {
                "success": False,
                "message": "Not enough daily records to train dish demand models.",
                "forecasts": [],
                "training_examples": training_examples,
                "active_days": readiness["active_days"],
                "calendar_days": readiness["calendar_days"],
                "source": source,
            }

        last_training_date = max(day for day, _ in daily.keys())

        forecasts = _forecast_with_models(
            models,
            last_training_date,
        )

        ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)

        joblib.dump({
            "models": models,
            "source": source,
            "trained_at": timezone.now().isoformat(),
            "training_examples": training_examples,
        }, model_path)

        return {
            "success": True,
            "message": message,
            "forecasts": forecasts,
            "training_examples": training_examples,
            "active_days": readiness["active_days"],
            "calendar_days": readiness["calendar_days"],
            "source": source,
        }

    except Exception as error:
        return {
            "success": False,
            "message": f"Dish demand prediction failed: {error}",
            "forecasts": [],
            "training_examples": 0,
            "active_days": 0,
            "calendar_days": 0,
            "source": "error",
        }
