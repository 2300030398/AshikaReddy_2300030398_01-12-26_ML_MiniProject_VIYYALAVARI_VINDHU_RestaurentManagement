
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


MENU_DATA = {
    "Starters": [
        ("Paneer Tikka", "Marinated paneer grilled with Indian spices.", 220, True),
        ("Veg Spring Rolls", "Crispy rolls filled with seasoned vegetables.", 160, True),
        ("Chicken 65", "Spicy South Indian style fried chicken.", 240, False),
        ("Gobi Manchurian", "Crispy cauliflower tossed in Indo-Chinese sauce.", 180, True),
        ("Chicken Lollipop", "Crispy chicken wings tossed in spicy sauce.", 260, False),
    ],
    "Soups": [
        ("Tomato Soup", "Classic creamy tomato soup.", 110, True),
        ("Sweet Corn Soup", "Sweet corn soup with fresh vegetables.", 120, True),
        ("Hot and Sour Veg Soup", "Spicy and tangy vegetable soup.", 130, True),
        ("Chicken Clear Soup", "Light chicken soup with herbs.", 150, False),
        ("Chicken Manchow Soup", "Indo-Chinese chicken soup with crispy noodles.", 160, False),
    ],
    "Veg": [
        ("Paneer Butter Masala", "Paneer in rich tomato and butter gravy.", 240, True),
        ("Kaju Curry", "Cashews cooked in creamy Indian gravy.", 260, True),
        ("Palak Paneer", "Paneer cubes in fresh spinach gravy.", 220, True),
        ("Veg Kolhapuri", "Mixed vegetables in spicy Kolhapuri masala.", 210, True),
        ("Dal Tadka", "Yellow lentils tempered with Indian spices.", 170, True),
    ],
    "Non-Veg": [
        ("Butter Chicken", "Chicken in a rich buttery tomato gravy.", 290, False),
        ("Chicken Curry", "Traditional chicken curry with Indian spices.", 260, False),
        ("Mutton Curry", "Slow-cooked mutton in aromatic gravy.", 360, False),
        ("Fish Curry", "Fish simmered in tangy Indian masala.", 300, False),
        ("Prawns Masala", "Prawns cooked with onion and tomato masala.", 340, False),
    ],
    "Biryani": [
        ("Chicken Dum Biryani", "Basmati rice layered with dum chicken.", 280, False),
        ("Mutton Biryani", "Fragrant basmati rice with tender mutton.", 360, False),
        ("Veg Dum Biryani", "Basmati rice cooked with vegetables and spices.", 220, True),
        ("Paneer Biryani", "Paneer and basmati rice with biryani spices.", 250, True),
        ("Egg Biryani", "Spiced basmati rice served with boiled eggs.", 240, False),
    ],
    "South Indian": [
        ("Masala Dosa", "Crispy dosa filled with potato masala.", 100, True),
        ("Idli Sambar", "Soft idlis served with sambar and chutney.", 70, True),
        ("Plain Dosa", "Golden crispy dosa served with chutneys.", 80, True),
        ("Medu Vada", "Crispy lentil fritters served with sambar.", 80, True),
        ("Pesarattu", "Andhra-style green gram dosa.", 100, True),
    ],
    "North Indian": [
        ("Butter Naan", "Soft naan brushed with butter.", 55, True),
        ("Garlic Naan", "Naan topped with garlic and coriander.", 70, True),
        ("Chole Bhature", "Spiced chickpeas with fluffy bhature.", 160, True),
        ("Paneer Lababdar", "Paneer in a rich North Indian gravy.", 250, True),
        ("Aloo Paratha", "Stuffed wheat flatbread served with curd.", 110, True),
    ],
    "Chinese": [
        ("Veg Hakka Noodles", "Stir-fried noodles with fresh vegetables.", 170, True),
        ("Chicken Hakka Noodles", "Wok-tossed noodles with chicken.", 210, False),
        ("Veg Fried Rice", "Fried rice with vegetables and sauces.", 160, True),
        ("Chicken Fried Rice", "Wok-fried rice with chicken.", 210, False),
        ("Chilli Paneer", "Paneer tossed in spicy Indo-Chinese sauce.", 220, True),
    ],
    "Tandoori": [
        ("Tandoori Chicken", "Chicken roasted with tandoori spices.", 320, False),
        ("Chicken Tikka", "Boneless chicken grilled in a tandoor.", 280, False),
        ("Paneer Tikka", "Paneer cubes grilled with tandoori marinade.", 240, True),
        ("Malai Chicken Tikka", "Creamy marinated chicken grilled in a tandoor.", 300, False),
        ("Tandoori Mushroom", "Mushrooms marinated and grilled.", 210, True),
    ],
    "Desserts": [
        ("Gulab Jamun", "Milk dumplings soaked in sugar syrup.", 90, True),
        ("Rasmalai", "Soft cheese patties in sweetened milk.", 120, True),
        ("Chocolate Brownie", "Rich chocolate brownie.", 140, True),
        ("Vanilla Ice Cream", "Classic vanilla ice cream.", 90, True),
        ("Gajar Ka Halwa", "Traditional carrot pudding with nuts.", 130, True),
    ],
    "Beverages": [
        ("Mango Lassi", "Yogurt drink blended with mango.", 100, True),
        ("Sweet Lassi", "Traditional chilled sweet yogurt drink.", 80, True),
        ("Fresh Lime Soda", "Refreshing lime soda.", 70, True),
        ("Cold Coffee", "Chilled coffee blended with milk.", 110, True),
        ("Masala Chai", "Indian tea brewed with aromatic spices.", 40, True),
    ],
    "Special Combos": [
        ("Veg Meals Combo", "Rice, dal, curry, sambar and accompaniments.", 220, True),
        ("Chicken Biryani Combo", "Chicken biryani with raita and salan.", 320, False),
        ("Paneer Combo", "Paneer curry, naan and rice.", 280, True),
        ("South Indian Tiffin Combo", "Idli, dosa, vada, sambar and chutney.", 180, True),
        ("Family Biryani Combo", "Large chicken biryani with raita and salan.", 650, False),
    ],
}


def download_image(url):
    request = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urlopen(request, timeout=15) as response:
        content_type = response.headers.get("Content-Type", "")
        if not content_type.startswith("image/"):
            raise ValueError("URL did not return an image.")
        return response.read()


def find_meal_image(dish_name):
    api_url = (
        "https://www.themealdb.com/api/json/v1/1/search.php?s="
        + quote(dish_name)
    )
    request = Request(api_url, headers={"User-Agent": "Mozilla/5.0"})

    with urlopen(request, timeout=10) as response:
        data = json.loads(response.read().decode("utf-8"))

    meals = data.get("meals") or []
    target = dish_name.lower().strip()

    for meal in meals:
        result_name = (meal.get("strMeal") or "").lower().strip()
        similarity = SequenceMatcher(None, target, result_name).ratio()

        if similarity >= 0.75 and meal.get("strMealThumb"):
            return meal["strMealThumb"]

    return None


class Command(BaseCommand):
    help = "Seed 60 dishes and download their images."

    def handle(self, *args, **options):
        created_count = 0
        photo_count = 0
        failed_count = 0

        for category_name, dishes in MENU_DATA.items():
            category, _ = FoodCategory.objects.get_or_create(
                name=category_name,
                defaults={"description": f"{category_name} dishes"}
            )

            for name, description, price, vegetarian in dishes:
                dish, created = MenuItem.objects.update_or_create(
                    category=category,
                    name=name,
                    defaults={
                        "description": description,
                        "price": price,
                        "is_vegetarian": vegetarian,
                        "is_available": True,
                    }
                )

                if created:
                    created_count += 1

                try:
                    image_url = find_meal_image(name)
                except Exception:
                    image_url = None

                if not image_url:
                    image_url = CATEGORY_PHOTOS[category_name]

                try:
                    image_bytes = download_image(image_url)
                    safe_name = re.sub(
                        r"[^a-zA-Z0-9_-]+", "_", name.lower()
                    )

                    dish.image.save(
                        f"{safe_name}.jpg",
                        ContentFile(image_bytes),
                        save=True
                    )

                    photo_count += 1
                    self.stdout.write(self.style.SUCCESS(
                        f"Photo saved: {name}"
                    ))

                except Exception as error:
                    failed_count += 1
                    self.stdout.write(self.style.WARNING(
                        f"Photo failed: {name} - {error}"
                    ))

                time.sleep(0.15)

        self.stdout.write(self.style.SUCCESS(
            f"New dishes: {created_count}"
        ))
        self.stdout.write(self.style.SUCCESS(
            f"Photos saved: {photo_count}"
        ))
        self.stdout.write(self.style.WARNING(
            f"Photos failed: {failed_count}"
        ))
        self.stdout.write(self.style.SUCCESS(
            f"Categories: {FoodCategory.objects.count()} | "
            f"Total dishes: {MenuItem.objects.count()}"
        ))
