
import json
import re
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand

from menu.models import MenuItem


DISH_SEARCHES = {
    "Mutton Biryani": [
        "mutton biryani",
        "lamb biryani",
    ],
    "Veg Dum Biryani": [
        "vegetable dum biryani",
        "vegetable biryani",
    ],
    "Egg Biryani": [
        "egg biryani",
    ],
    "Chocolate Brownie": [
        "chocolate brownie dessert",
    ],
    "Gajar Ka Halwa": [
        "gajar ka halwa",
        "carrot halwa Indian dessert",
    ],
}


def api_request(params):
    url = "https://commons.wikimedia.org/w/api.php?" + urlencode(params)

    request = Request(
        url,
        headers={
            "User-Agent": "ViyyalaVariVindhu/1.0 (menu photo downloader)"
        },
    )

    with urlopen(request, timeout=25) as response:
        return json.loads(response.read().decode("utf-8"))


def search_image(search_term):
    search_data = api_request({
        "action": "query",
        "format": "json",
        "list": "search",
        "srnamespace": 6,
        "srlimit": 10,
        "srsearch": search_term,
    })

    results = search_data.get("query", {}).get("search", [])

    for result in results:
        title = result.get("title", "").lower()

        if any(word in title for word in [
            "logo", "icon", "poster", "map", "flag"
        ]):
            continue

        page_data = api_request({
            "action": "query",
            "format": "json",
            "prop": "imageinfo",
            "titles": result["title"],
            "iiprop": "url",
            "iiurlwidth": 900,
        })

        pages = page_data.get("query", {}).get("pages", {})

        for page in pages.values():
            image_info = page.get("imageinfo", [])

            if image_info:
                image_url = (
                    image_info[0].get("thumburl")
                    or image_info[0].get("url")
                )

                if image_url:
                    return image_url

    return None


def download_image(url):
    request = Request(
        url,
        headers={"User-Agent": "Mozilla/5.0"},
    )

    with urlopen(request, timeout=30) as response:
        content_type = response.headers.get("Content-Type", "").lower()

        if not content_type.startswith("image/"):
            raise ValueError("Downloaded content is not an image.")

        data = response.read()

        if len(data) < 5000:
            raise ValueError("Image file is too small.")

    extension = urlparse(url).path.rsplit(".", 1)[-1].lower()

    if extension not in ["jpg", "jpeg", "png", "webp"]:
        extension = "jpg"

    return data, extension


class Command(BaseCommand):
    help = "Download photos for the five remaining menu dishes."

    def handle(self, *args, **options):
        saved = 0
        failed = 0

        for dish_name, search_terms in DISH_SEARCHES.items():

            dish = MenuItem.objects.filter(
                name=dish_name,
                is_available=True,
                image=""
            ).first()

            if not dish:
                self.stdout.write(
                    self.style.WARNING(
                        f"Skipped: {dish_name} (already has a photo or is unavailable)"
                    )
                )
                continue

            self.stdout.write(f"\nSearching: {dish_name}")

            try:
                image_url = None

                for term in search_terms:
                    image_url = search_image(term)

                    if image_url:
                        break

                if not image_url:
                    raise ValueError("No matching image found.")

                image_data, extension = download_image(image_url)

                safe_name = re.sub(
                    r"[^a-zA-Z0-9_-]+",
                    "_",
                    dish_name.lower()
                )

                dish.image.save(
                    f"{safe_name}.{extension}",
                    ContentFile(image_data),
                    save=True
                )

                saved += 1
                self.stdout.write(
                    self.style.SUCCESS(f"Photo saved: {dish_name}")
                )

            except Exception as error:
                failed += 1
                self.stdout.write(
                    self.style.ERROR(f"Failed: {dish_name} - {error}")
                )

        self.stdout.write("\n" + "=" * 40)
        self.stdout.write(self.style.SUCCESS(f"Photos saved: {saved}"))
        self.stdout.write(self.style.WARNING(f"Failed: {failed}"))
