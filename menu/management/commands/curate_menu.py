
import json
import re
import time
from difflib import SequenceMatcher
from urllib.request import Request, urlopen
from urllib.parse import quote

from django.core.management.base import BaseCommand
from django.core.files.base import ContentFile

from menu.models import FoodCategory, MenuItem


CATEGORY_PHOTOS = {
    "Starters": "https://images.unsplash.com/photo-1601050690597-df0568f70950?w=900",
    "Soups": "https://images.unsplash.com/photo-1547592166-23ac45744acd?w=900",
    "Veg": "https://images.unsplash.com/photo-1546069901-ba9599a7e63c?w=900",
    "Non-Veg": "https://images.unsplash.com/photo-1544025162-d76694265947?w=900",
    "Biryani": "https://images.unsplash.com/photo-1563379091339-03246963d96c?w=900",
    "South Indian": "https://images.unsplash.com/photo-1589301760014-d929f3979da4?w=900",
    "North Indian": "https://images.unsplash.com/photo-1585937421612-70a008356fbe?w=900",
    "Chinese": "https://images.unsplash.com/photo-1563245372-f21724e3856d?w=900",
    "Tandoori": "https://images.unsplash.com/photo-1599487488170-d11ec9c172f0?w=900",
    "Desserts": "https://images.unsplash.com/photo-1551024506-0cc4a4a3b5e4?w=900",
    "Beverages": "https://images.unsplash.com/photo-1544145945-f90425340c7e?w=900",
    "Special Combos": "https://images.unsplash.com/photo-1547592180-85f173990554?w=900",
}


# Exactly five selected dishes in every category.
SELECTED_MENU = {
    "Starters": [
        "Veg Spring Rolls",
        "Chicken 65",
        "Chicken Lollipop",
        "Paneer Tikka",
        "Gobi Manchurian",
    ],
    "Soups": [
        "Chicken Soup",
        "Tomato Soup",
        "Sweet Corn Soup",
        "Hot and Sour Veg Soup",
        "Chicken Clear Soup",
    ],
    "Veg": [
        "Paneer Butter Masala",
        "Dal Tadka",
        "Kaju Curry",
        "Palak Paneer",
        "Veg Kolhapuri",
    ],
    "Non-Veg": [
        "Andhra Chicken Fry",
        "Butter Chicken",
        "Chicken Curry",
        "Mutton Curry",
        "Fish Curry",
    ],
    "Biryani": [
        "Chicken Dum Biryani",
        "Mutton Biryani",
        "Veg Dum Biryani",
        "Paneer Biryani",
        "Egg Biryani",
    ],
    "South Indian": [
        "Masala Dosa",
        "Idli Sambar",
        "Plain Dosa",
        "Pesarattu",
        "Medu Vada",
    ],
    "North Indian": [
        "Butter Naan",
        "Garlic Naan",
        "Aloo Paratha",
        "Chole Bhature",
        "Paneer Lababdar",
    ],
    "Chinese": [
        "Veg Fried Rice",
        "Veg Hakka Noodles",
        "Chicken Fried Rice",
        "Chicken Hakka Noodles",
        "Chilli Paneer",
    ],
    "Tandoori": [
        "Tandoori Chicken",
        "Chicken Tikka",
        "Paneer Tikka",
        "Malai Chicken Tikka",
        "Tandoori Mushroom",
    ],
    "Desserts": [
        "Gulab Jamun",
        "Vanilla Ice Cream",
        "Rasmalai",
        "Chocolate Brownie",
        "Gajar Ka Halwa",
    ],
    "Beverages": [
        "Fresh Lime Soda",
        "Mango Lassi",
        "Sweet Lassi",
        "Cold Coffee",
        "Masala Chai",
    ],
    "Special Combos": [
        "Veg Meals Combo",
        "Chicken Biryani Combo",
        "Paneer Combo",
        "South Indian Tiffin Combo",
        "Family Biryani Combo",
    ],
}


def download_image(url):
    request = Request(
        url,
        headers={"User-Agent": "Mozilla/5.0"}
    )

    with urlopen(request, timeout=20) as response:
        content_type = response.headers.get("Content-Type", "")

        if not content_type.startswith("image/"):
            raise ValueError("URL did not return an image")

        return response.read()


def find_exact_meal_photo(dish_name):
    api_url = (
        "https://www.themealdb.com/api/json/v1/1/search.php?s="
        + quote(dish_name)
    )

    request = Request(
        api_url,
        headers={"User-Agent": "Mozilla/5.0"}
    )

    with urlopen(request, timeout=12) as response:
        data = json.loads(response.read().decode("utf-8"))

    meals = data.get("meals") or []
    target = dish_name.lower().strip()

    for meal in meals:
        result_name = (meal.get("strMeal") or "").lower().strip()

        similarity = SequenceMatcher(
            None,
            target,
            result_name
        ).ratio()

        if similarity >= 0.75 and meal.get("strMealThumb"):
            return meal["strMealThumb"]

    return None


class Command(BaseCommand):
    help = "Keep exactly five active dishes per category and fill missing photos."

    def handle(self, *args, **options):
        active_count = 0
        photo_count = 0
        photo_failures = 0
        missing_dishes = []

        for category_name, dish_names in SELECTED_MENU.items():

            try:
                category = FoodCategory.objects.get(
                    name=category_name
                )
            except FoodCategory.DoesNotExist:
                self.stdout.write(self.style.ERROR(
                    f"Category not found: {category_name}"
                ))
                continue

            # Hide all other dishes without deleting database records.
            MenuItem.objects.filter(
                category=category
            ).update(is_available=False)

            for dish_name in dish_names:

                dish = MenuItem.objects.filter(
                    category=category,
                    name=dish_name
                ).first()

                if not dish:
                    missing_dishes.append(
                        f"{category_name}: {dish_name}"
                    )
                    self.stdout.write(self.style.ERROR(
                        f"Dish not found: {dish_name}"
                    ))
                    continue

                dish.is_available = True
                dish.save(update_fields=["is_available"])
                active_count += 1

                # Keep an existing photo; fill only missing photos.
                if not dish.image:
                    image_url = None

                    try:
                        image_url = find_exact_meal_photo(dish_name)
                    except Exception:
                        pass

                    # Category photo is the fallback.
                    if not image_url:
                        image_url = CATEGORY_PHOTOS[category_name]

                    try:
                        image_bytes = download_image(image_url)

                        safe_name = re.sub(
                            r"[^a-zA-Z0-9_-]+",
                            "_",
                            dish_name.lower()
                        )

                        dish.image.save(
                            f"{safe_name}.jpg",
                            ContentFile(image_bytes),
                            save=True
                        )

                        photo_count += 1

                        self.stdout.write(self.style.SUCCESS(
                            f"Photo added: {dish_name}"
                        ))

                    except Exception as error:
                        photo_failures += 1

                        self.stdout.write(self.style.WARNING(
                            f"Photo failed: {dish_name} - {error}"
                        ))

                time.sleep(0.15)

        self.stdout.write("\n" + "=" * 45)
        self.stdout.write(self.style.SUCCESS(
            f"Selected active dishes: {active_count}"
        ))
        self.stdout.write(self.style.SUCCESS(
            f"New photos downloaded: {photo_count}"
        ))
        self.stdout.write(self.style.WARNING(
            f"Photo failures: {photo_failures}"
        ))

        if missing_dishes:
            self.stdout.write(self.style.ERROR(
                "Dishes not found: " + ", ".join(missing_dishes)
            ))

        self.stdout.write("\nCATEGORY-WISE FINAL REPORT")

        for category in FoodCategory.objects.all():
            active = category.items.filter(
                is_available=True
            ).count()

            missing = category.items.filter(
                is_available=True,
                image=""
            ).count()

            self.stdout.write(
                f"{category.name}: {active} active, "
                f"{missing} without photos"
            )
