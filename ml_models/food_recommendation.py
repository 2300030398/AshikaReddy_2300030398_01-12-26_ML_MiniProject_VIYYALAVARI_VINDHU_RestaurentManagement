
from django.db.models import Sum

from menu.models import MenuItem, OrderItem


def get_food_recommendations(customer_id=None, limit=6):
    """
    Recommend dishes using completed order history.

    Uses:
    1. Customer's previously ordered food categories.
    2. Overall dish popularity.
    3. Currently available menu items.

    Does not modify database records.
    """

    try:
        limit = max(1, min(int(limit), 20))

        # Overall dish popularity from completed orders.
        popularity_rows = (
            OrderItem.objects
            .filter(
                order__status="COMPLETED",
                menu_item__isnull=False,
            )
            .values("menu_item_id")
            .annotate(total_quantity=Sum("quantity"))
        )

        popularity = {
            row["menu_item_id"]: row["total_quantity"]
            for row in popularity_rows
        }

        # Customer's category preferences.
        category_preferences = {}

        if customer_id is not None:
            category_rows = (
                OrderItem.objects
                .filter(
                    order__customer_id=customer_id,
                    order__status="COMPLETED",
                    menu_item__isnull=False,
                )
                .values("menu_item__category_id")
                .annotate(total_quantity=Sum("quantity"))
            )

            category_preferences = {
                row["menu_item__category_id"]: row["total_quantity"]
                for row in category_rows
            }

        menu_items = MenuItem.objects.filter(
            is_available=True
        ).select_related("category")

        if not menu_items.exists():
            return {
                "success": False,
                "message": "No available dishes found.",
                "recommendations": [],
                "source": "real_database",
            }

        max_popularity = max(popularity.values(), default=1)
        max_category_orders = max(
            category_preferences.values(),
            default=1,
        )

        recommendations = []

        for dish in menu_items:

            dish_popularity = popularity.get(dish.id, 0)

            category_orders = category_preferences.get(
                dish.category_id, 0
            )

            popularity_score = (
                dish_popularity / max_popularity
            ) if max_popularity else 0

            preference_score = (
                category_orders / max_category_orders
            ) if max_category_orders else 0

            # Give customer preference more importance.
            final_score = (
                0.65 * preference_score
                + 0.35 * popularity_score
            )

            if category_orders > 0:
                reason = "Matches your previous food preferences"
            elif dish_popularity > 0:
                reason = "Popular among restaurant customers"
            else:
                reason = "Try this dish from our menu"

            recommendations.append({
                "dish": dish,
                "dish_id": dish.id,
                "name": dish.name,
                "category": dish.category.name,
                "price": dish.price,
                "is_vegetarian": dish.is_vegetarian,
                "popularity": dish_popularity,
                "score": round(final_score * 100, 2),
                "reason": reason,
            })

        recommendations.sort(
            key=lambda item: (
                item["score"],
                item["popularity"],
            ),
            reverse=True,
        )

        return {
            "success": True,
            "message": "Food recommendations generated successfully.",
            "recommendations": recommendations[:limit],
            "total_recommendations": min(
                len(recommendations), limit
            ),
            "source": "real_database",
        }

    except (TypeError, ValueError):
        return {
            "success": False,
            "message": "Invalid recommendation request.",
            "recommendations": [],
            "source": "real_database",
        }

    except Exception as error:
        return {
            "success": False,
            "message": f"Recommendation error: {error}",
            "recommendations": [],
            "source": "real_database",
        }
