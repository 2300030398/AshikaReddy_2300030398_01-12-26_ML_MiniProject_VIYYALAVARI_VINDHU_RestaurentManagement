
import csv
import random
from datetime import date, timedelta
from pathlib import Path


DAYS = 180
CUSTOMER_COUNT = 50

BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "artifacts" / "synthetic_180_days"

DISHES = [
    ("Chicken Biryani", 220, "Main Course"),
    ("Veg Biryani", 170, "Main Course"),
    ("Paneer Butter Masala", 190, "Main Course"),
    ("Butter Naan", 40, "Bread"),
    ("Masala Dosa", 100, "Breakfast"),
    ("Idli", 50, "Breakfast"),
    ("Gulab Jamun", 60, "Dessert"),
    ("Fresh Lime Juice", 50, "Beverages"),
]

INGREDIENTS = {
    "Rice": {"unit": "kg", "per_dish": 0.20},
    "Chicken": {"unit": "kg", "per_dish": 0.15},
    "Vegetables": {"unit": "kg", "per_dish": 0.12},
    "Paneer": {"unit": "kg", "per_dish": 0.10},
    "Wheat Flour": {"unit": "kg", "per_dish": 0.08},
    "Milk": {"unit": "litre", "per_dish": 0.10},
}


def write_csv(filename, rows):
    if not rows:
        return

    path = OUTPUT_DIR / filename

    with path.open(
        "w",
        newline="",
        encoding="utf-8-sig",
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=list(rows[0].keys()),
        )
        writer.writeheader()
        writer.writerows(rows)


def generate_180_day_dataset(seed=42):
    """
    Generate connected synthetic restaurant data for 180 days.

    Output files:
      1. daily_sales.csv
      2. dish_demand.csv
      3. customer_activity.csv
      4. synthetic_orders.csv
      5. ingredient_consumption.csv

    These are offline demo/training files only.
    No Django database records are created or changed.
    """

    random.seed(seed)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    today = date.today()
    start_date = today - timedelta(days=DAYS - 1)

    daily_sales = []
    dish_demand = []
    customer_activity = []
    synthetic_orders = []
    ingredient_consumption = []

    customer_profiles = {}

    for customer_id in range(1, CUSTOMER_COUNT + 1):
        customer_profiles[customer_id] = {
            "order_probability": random.uniform(0.04, 0.20),
            "spending_factor": random.uniform(0.75, 1.35),
            "preferred_dish": random.choice(DISHES)[0],
        }

    dish_lookup = {
        dish[0]: dish for dish in DISHES
    }

    for day_number in range(DAYS):
        current_date = start_date + timedelta(days=day_number)

        weekend_factor = (
            1.30 if current_date.weekday() >= 5 else 1.0
        )

        seasonal_factor = (
            1.0 + 0.15 * (day_number / DAYS)
        )

        daily_order_count = 0
        daily_revenue = 0.0
        dish_totals = {
            dish[0]: 0 for dish in DISHES
        }

        daily_ingredient_usage = {
            name: 0.0 for name in INGREDIENTS
        }

        for customer_id, profile in customer_profiles.items():

            # Gradually reduce activity for some customers.
            activity_factor = max(
                0.25,
                1.0 - (day_number / DAYS) * random.uniform(0, 0.8),
            )

            probability = (
                profile["order_probability"]
                * weekend_factor
                * activity_factor
            )

            if random.random() > min(probability, 0.65):
                continue

            order_id = (
                f"SYN-{day_number + 1:03d}-{customer_id:03d}"
            )

            order_total = 0.0
            customer_dishes = random.sample(
                DISHES,
                k=random.randint(1, 3),
            )

            for dish_name, price, category in customer_dishes:

                quantity = random.randint(1, 3)

                if dish_name == profile["preferred_dish"]:
                    quantity += 1

                dish_total = quantity * price
                order_total += dish_total

                dish_totals[dish_name] += quantity

                synthetic_orders.append({
                    "order_id": order_id,
                    "order_date": current_date.isoformat(),
                    "customer_id": customer_id,
                    "dish_name": dish_name,
                    "category": category,
                    "quantity": quantity,
                    "unit_price": price,
                    "line_total": dish_total,
                })

                # Example ingredient consumption assumptions.
                if "Biryani" in dish_name:
                    daily_ingredient_usage["Rice"] += quantity * 0.20

                if dish_name == "Chicken Biryani":
                    daily_ingredient_usage["Chicken"] += quantity * 0.15

                if dish_name == "Veg Biryani":
                    daily_ingredient_usage["Vegetables"] += quantity * 0.12

                if dish_name == "Paneer Butter Masala":
                    daily_ingredient_usage["Paneer"] += quantity * 0.10

                if dish_name == "Butter Naan":
                    daily_ingredient_usage["Wheat Flour"] += quantity * 0.08

                if dish_name in ["Gulab Jamun", "Paneer Butter Masala"]:
                    daily_ingredient_usage["Milk"] += quantity * 0.10

            order_total *= profile["spending_factor"]
            order_total = round(order_total, 2)

            daily_order_count += 1
            daily_revenue += order_total

        daily_sales.append({
            "date": current_date.isoformat(),
            "orders": daily_order_count,
            "revenue": round(daily_revenue, 2),
            "day_of_week": current_date.strftime("%A"),
            "is_weekend": int(current_date.weekday() >= 5),
            "data_source": "synthetic_demo",
        })

        for dish_name, quantity in dish_totals.items():
            dish_demand.append({
                "date": current_date.isoformat(),
                "dish_name": dish_name,
                "quantity": quantity,
                "data_source": "synthetic_demo",
            })

        for ingredient_name, quantity in daily_ingredient_usage.items():
            ingredient_consumption.append({
                "date": current_date.isoformat(),
                "ingredient": ingredient_name,
                "quantity_used": round(quantity, 3),
                "unit": INGREDIENTS[ingredient_name]["unit"],
                "data_source": "synthetic_demo",
            })

        for customer_id, profile in customer_profiles.items():
            customer_activity.append({
                "date": current_date.isoformat(),
                "customer_id": customer_id,
                "preferred_dish": profile["preferred_dish"],
                "activity_probability": round(
                    profile["order_probability"], 4
                ),
                "data_source": "synthetic_demo",
            })

    write_csv("daily_sales.csv", daily_sales)
    write_csv("dish_demand.csv", dish_demand)
    write_csv("customer_activity.csv", customer_activity)
    write_csv("synthetic_orders.csv", synthetic_orders)
    write_csv("ingredient_consumption.csv", ingredient_consumption)

    return {
        "success": True,
        "days": DAYS,
        "customers": CUSTOMER_COUNT,
        "sales_days": len(daily_sales),
        "dish_records": len(dish_demand),
        "customer_activity_records": len(customer_activity),
        "order_lines": len(synthetic_orders),
        "ingredient_records": len(ingredient_consumption),
        "output_directory": str(OUTPUT_DIR),
        "source": "synthetic_demo",
        "database_modified": False,
    }


if __name__ == "__main__":
    result = generate_180_day_dataset()

    for key, value in result.items():
        print(f"{key}: {value}")
