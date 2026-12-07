
from decimal import Decimal, InvalidOperation

from menu.models import InventoryItem


def forecast_inventory_requirements(dish_forecasts, recipe_mapping):
    """
    Estimate ingredient requirements using weekly dish demand
    and saved recipe quantities.

    This is a recipe-based estimate, not a trained ML model.
    Actual inventory stock is never modified.
    """

    empty_result = {
        "success": False,
        "ingredients": [],
        "total_ingredients": 0,
        "source": "estimated_demo",
    }

    if not isinstance(dish_forecasts, (list, tuple)):
        return {
            **empty_result,
            "message": "Invalid dish forecast data.",
        }

    if not isinstance(recipe_mapping, dict) or not recipe_mapping:
        return {
            **empty_result,
            "message": (
                "No saved recipe quantities found. "
                "Add ingredients to your menu dishes first."
            ),
        }

    # Normalize dish names for case-insensitive matching.
    normalized_recipes = {
        str(dish_name).strip().casefold(): ingredients
        for dish_name, ingredients in recipe_mapping.items()
        if isinstance(ingredients, dict)
    }

    ingredient_usage = {}
    matched_dishes = []

    try:
        for forecast in dish_forecasts:
            if not isinstance(forecast, dict):
                continue

            dish_name = (
                forecast.get("dish_name")
                or forecast.get("name")
                or forecast.get("item_name")
            )

            if not dish_name:
                continue

            ingredients = normalized_recipes.get(
                str(dish_name).strip().casefold()
            )

            if not isinstance(ingredients, dict):
                continue

            # Use the complete 7-day predicted quantity.
            predicted_quantity = forecast.get(
                "total_predicted_quantity"
            )

            # Fallback: sum daily forecast quantities.
            if predicted_quantity is None:
                daily_forecast = forecast.get("forecast", [])

                if isinstance(daily_forecast, (list, tuple)):
                    predicted_quantity = sum(
                        Decimal(str(day.get("predicted_quantity", 0)))
                        for day in daily_forecast
                        if isinstance(day, dict)
                    )
                else:
                    predicted_quantity = (
                        forecast.get("predicted_quantity")
                        or forecast.get("predicted_demand")
                        or forecast.get("predicted_qty")
                        or forecast.get("quantity")
                        or 0
                    )

            predicted_quantity = Decimal(str(predicted_quantity))

            if not predicted_quantity.is_finite():
                continue

            predicted_quantity = max(
                predicted_quantity,
                Decimal("0"),
            )

            matched_dishes.append(str(dish_name))

            for ingredient_name, quantity_per_dish in ingredients.items():
                quantity_per_dish = Decimal(
                    str(quantity_per_dish)
                )

                if (
                    not quantity_per_dish.is_finite()
                    or quantity_per_dish < 0
                ):
                    continue

                required = predicted_quantity * quantity_per_dish

                key = str(ingredient_name).strip().casefold()

                if key not in ingredient_usage:
                    ingredient_usage[key] = {
                        "name": str(ingredient_name).strip(),
                        "quantity": Decimal("0"),
                    }

                ingredient_usage[key]["quantity"] += required

        if not matched_dishes:
            return {
                **empty_result,
                "message": (
                    "Saved recipes were found, but no matching dish "
                    "demand forecasts are available. Check menu names "
                    "and dish demand prediction results."
                ),
            }

        inventory_items = {
            item.name.strip().casefold(): item
            for item in InventoryItem.objects.all()
        }

        results = []

        for key, usage in ingredient_usage.items():
            ingredient_name = usage["name"]
            required_quantity = usage["quantity"]

            item = inventory_items.get(key)

            if item is None:
                results.append({
                    "ingredient": ingredient_name,
                    "required_quantity": round(
                        float(required_quantity), 2
                    ),
                    "unit": "",
                    "available_stock": None,
                    "shortage": None,
                    "status": "NOT_IN_INVENTORY",
                })
                continue

            available_stock = Decimal(str(item.quantity))

            shortage = max(
                required_quantity - available_stock,
                Decimal("0"),
            )

            results.append({
                "ingredient": item.name,
                "required_quantity": round(
                    float(required_quantity), 2
                ),
                "unit": item.unit,
                "available_stock": float(available_stock),
                "shortage": round(float(shortage), 2),
                "status": (
                    "STOCK_SHORTAGE"
                    if shortage > 0
                    else "SUFFICIENT_STOCK"
                ),
            })

        return {
            "success": True,
            "message": (
                "Inventory requirements estimated successfully "
                f"for {len(matched_dishes)} matching dishes."
            ),
            "ingredients": results,
            "total_ingredients": len(results),
            "matched_dishes": matched_dishes,
            "source": "estimated_demo",
            "warning": (
                "Estimates depend on configured recipe quantities. "
                "Actual stock has not been changed."
            ),
        }

    except (InvalidOperation, TypeError, ValueError):
        return {
            **empty_result,
            "message": "Invalid recipe or demand quantity.",
        }
