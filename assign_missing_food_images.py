from pathlib import Path
from django.conf import settings
from menu.models import MenuItem

mapping = {
    'Chicken 65': 'chicken_65' + '.jpg',
    'Chicken Lollipop': 'chicken_lollipop' + '.jpg',
    'Chicken Soup': 'chicken_soup' + '.jpg',
    'Tomato Soup': 'tomato_soup' + '.jpg',
    'Dal Tadka': 'dal_tadka' + '.jpg',
    'Butter Chicken': 'butter_chicken' + '.jpg',
    'Andhra Chicken Fry': 'andhra_chicken_fry' + '.jpg',
    'Chicken Curry': 'chicken_curry' + '.jpg',
    'Mutton Curry': 'mutton_curry' + '.jpg',
    'Idli Sambar': 'idli_sambar' + '.jpg',
    'Plain Dosa': 'plain_dosa' + '.jpg',
    'Gulab Jamun': 'gulab_jamun' + '.jpg',
    'Vanilla Ice Cream': 'vanilla_ice_cream' + '.jpg',
    'Garlic Naan': 'garlic_naan' + '.jpg',
    'Chicken Fried Rice': 'chicken_fried_rice' + '.jpg',
    'Tandoori Chicken': 'tandoori_chicken' + '.jpg',
    'Chicken Tikka': 'chicken_tikka' + '.jpg',
    'Hot and Sour Veg Soup': 'hot_and_sour_veg_soup' + '.jpg',
    'Fresh Lime Soda': 'fresh_lime_soda' + '.jpg',
    'Fish Curry': 'fish_curry' + '.jpg',
    'Chicken Dum Biryani': 'chicken_dum_biryani' + '.jpg',
    'Paneer Biryani': 'paneer_biryani' + '.jpg',
    'Mutton Biryani': 'mutton_biryani' + '.jpg',
    'Mango Lassi': 'mango_lassi' + '.jpg',
    'Sweet Lassi': 'sweet_lassi' + '.jpg',
    'Paneer Lababdar': 'paneer_lababdar' + '.jpg',
    'Cold Coffee': 'cold_coffee' + '.jpg',
    'Masala Chai': 'masala_chai' + '.jpg',
    'Chicken Hakka Noodles': 'chicken_hakka_noodles' + '.jpg',
    'Veg Dum Biryani': 'veg_dum_biryani' + '.jpg',
    'Egg Biryani': 'egg_biryani' + '.jpg',
    'Chocolate Brownie': 'chocolate_brownie' + '.jpg',
    'Gajar Ka Halwa': 'gajar_ka_halwa' + '.jpg',
    'Chicken Biryani Combo': 'chicken_biryani_combo' + '.jpg',
    'Paneer Combo': 'paneer_combo' + '.jpg',
    'South Indian Tiffin Combo': 'south_indian_tiffin_combo' + '.jpg',
    'Chicken Manchow Soup': 'chicken_manchow_soup' + '.jpg',
    'Chicken Clear Soup': 'chicken_clear_soup' + '.jpg',
    'Malai Chicken Tikka': 'malai_chicken_tikka' + '.jpg',
    'Tandoori Mushroom': 'tandoori_mushroom' + '.jpg',
    'Kaju Curry': 'kaju_curry' + '.jpg',
    'Palak Paneer': 'palak_paneer' + '.jpg',
    'Veg Kolhapuri': 'veg_kolhapuri' + '.jpg',
    'Prawns Masala': 'prawns_masala' + '.jpg',
    'Rasmalai': 'rasmalai' + '.jpg',
}
saved = 0
for dish_name, filename in mapping.items():
    path = Path(settings.MEDIA_ROOT) / "food_items" / filename
    if not path.is_file():
        print("FILE MISSING:", filename)
        continue
    matches = MenuItem.objects.filter(name=dish_name)
    if not matches.exists():
        print("MENU ITEM NOT FOUND:", dish_name)
        continue
    for item in matches:
        item.image = "food_items/" + filename
        item.save(update_fields=["image"])
        saved += 1
        print("SAVED:", dish_name, "->", filename)
print("TOTAL ASSIGNMENTS:", saved)