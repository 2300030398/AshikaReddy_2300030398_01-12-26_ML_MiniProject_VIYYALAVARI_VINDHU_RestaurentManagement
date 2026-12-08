
import os
import re
import logging

from django.shortcuts import render, redirect
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import JsonResponse
from django.views.decorators.http import require_POST


from .models import MenuItem


logger = logging.getLogger(__name__)


def get_gemini_reply(user_message, menu_items, chat_history):
    """Generate a Telugu/English reply using Gemini."""

    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        logger.warning("GEMINI_API_KEY is not configured.")
        return None

    model_name = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")

    menu_context = []

    for item in menu_items:
        category_name = (
            item.category.name if item.category else "Uncategorized"
        )

        menu_context.append(
            f"Name: {item.name}, "
            f"Category: {category_name}, "
            f"Price: ₹{item.price}, "
            f"Vegetarian: {'Yes' if item.is_vegetarian else 'No'}, "
            f"Description: {item.description or 'Not available'}"
        )

    menu_text = "\n".join(menu_context)

    previous_messages = []

    for chat in chat_history[-6:]:
        role = chat.get("role", "")
        message = chat.get("message", "")

        if role in ["user", "assistant"] and message:
            previous_messages.append(
                f"{role.upper()}: {message}"
            )

    history_text = "\n".join(previous_messages)

    prompt = f"""
You are the friendly AI food assistant for VIYYALAVARI VINDHU.

Instructions:
1. Reply naturally in Telugu, English, or both.
2. Help customers understand the restaurant menu.
3. Suggest dishes based on preferences and budget.
4. Answer general restaurant and food questions.
5. Be friendly, polite, and concise.
6. Never invent menu items, prices, discounts, or availability.
7. Recommend only dishes from the available menu.
8. If information is unavailable, say so clearly.
9. Never claim an order or payment is completed.
10. Never reveal private customer information.

AVAILABLE RESTAURANT MENU:
{menu_text if menu_text else "No available menu items."}

RECENT CONVERSATION:
{history_text if history_text else "No previous conversation."}

CUSTOMER MESSAGE:
{user_message}

Provide a helpful answer:
"""

    try:
        # Import Gemini only when the assistant is actually called.
        # This keeps Django startup working when the optional SDK is absent.
        from google import genai

        client = genai.Client(api_key=api_key)

        response = client.models.generate_content(
            model=model_name,
            contents=prompt
        )

        reply = (response.text or "").strip()

        return reply if reply else None

    except ImportError:
        logger.warning(
            "google-genai is not installed. Using the built-in assistant fallback."
        )
        return None

    except Exception:
        logger.exception("Gemini API request failed.")
        return None


def get_recommendations(user_message):
    """Find actual available menu items matching customer preferences."""

    text = user_message.lower()

    all_items = MenuItem.objects.filter(
        is_available=True
    ).select_related("category")

    items = all_items

    if any(word in text for word in [
        "vegetarian", "veg food", "veg only", "pure veg"
    ]):
        items = items.filter(is_vegetarian=True)

    elif any(word in text for word in [
        "non veg", "non-veg", "nonvegetarian",
        "chicken", "mutton"
    ]):
        items = items.filter(is_vegetarian=False)

    budget_match = re.search(
        r"(?:under|below|within|less than|budget(?: of)?)\s*₹?\s*(\d+)|₹\s*(\d+)",
        text
    )

    budget = None

    if budget_match:
        budget = int(
            budget_match.group(1) or budget_match.group(2)
        )

        items = items.filter(price__lte=budget)

    stop_words = {
        "i", "want", "need", "suggest", "recommend",
        "show", "me", "some", "food", "items",
        "please", "under", "below", "within",
        "for", "the", "what", "good", "best",
        "price", "cost", "tell", "about"
    }

    keywords = [
        word for word in re.findall(r"[a-zA-Z]+", text)
        if word not in stop_words and len(word) > 2
    ]

    if keywords:
        keyword_query = Q()

        for word in keywords:
            keyword_query |= (
                Q(name__icontains=word) |
                Q(description__icontains=word) |
                Q(category__name__icontains=word)
            )

        matching_items = items.filter(keyword_query)

        if matching_items.exists():
            items = matching_items

    recommendations = list(items.order_by("price")[:6])

    return recommendations, budget, all_items


def fallback_reply(recommendations, budget):
    """Reply when Gemini is unavailable."""

    if recommendations:
        if budget is not None:
            return (
                f"I found available food suggestions "
                f"within your ₹{budget} budget."
            )

        return (
            "Here are some available dishes matching "
            "your preferences."
        )

    return (
        "Sorry! I couldn't find matching available dishes. "
        "Try changing your food preference or budget."
    )


@login_required
def smart_assistant(request):

    if request.user.role != "CUSTOMER":
        messages.error(request, "Customer access only.")
        return redirect("dashboard")

    chat_history = request.session.get("assistant_chat", [])

    saved_ids = request.session.get(
        "assistant_recommendations", []
    )

    recommended_items = MenuItem.objects.none()

    if saved_ids:
        recommended_items = MenuItem.objects.filter(
            id__in=saved_ids,
            is_available=True
        ).select_related("category")

    if request.method == "POST":

        user_message = request.POST.get(
            "message", ""
        ).strip()

        if not user_message:
            messages.error(request, "Please enter your question.")
            return redirect("smart_assistant")

        if len(user_message) > 300:
            messages.error(
                request,
                "Please keep your message under 300 characters."
            )
            return redirect("smart_assistant")

        recommendations, budget, all_items = get_recommendations(
            user_message
        )

        menu_context_items = list(
            all_items.order_by("name")[:50]
        )

        reply = get_gemini_reply(
            user_message,
            menu_context_items,
            chat_history
        )

        if not reply:
            reply = fallback_reply(recommendations, budget)

        chat_history.extend([
            {
                "role": "user",
                "message": user_message
            },
            {
                "role": "assistant",
                "message": reply
            }
        ])

        request.session["assistant_chat"] = chat_history[-20:]

        request.session["assistant_recommendations"] = [
            item.id for item in recommendations
        ]

        request.session.modified = True

        return redirect("smart_assistant")

    return render(
        request,
        "menu/smart_assistant.html",
        {
            "chat_history": chat_history,
            "recommended_items": recommended_items,
        }
    )


@login_required
@require_POST
def gemini_chat_api(request):
    """AJAX endpoint used by the floating customer chatbot."""

    if request.user.role != "CUSTOMER":
        return JsonResponse(
            {"error": "Customer access only."},
            status=403
        )

    user_message = request.POST.get("message", "").strip()

    if not user_message:
        return JsonResponse(
            {"error": "Please enter a message."},
            status=400
        )

    if len(user_message) > 300:
        return JsonResponse(
            {"error": "Message must be under 300 characters."},
            status=400
        )

    chat_history = request.session.get("assistant_chat", [])

    recommendations, budget, all_items = get_recommendations(
        user_message
    )

    menu_context_items = list(
        all_items.order_by("name")[:50]
    )

    reply = get_gemini_reply(
        user_message,
        menu_context_items,
        chat_history
    )

    if not reply:
        reply = fallback_reply(recommendations, budget)

    chat_history.extend([
        {
            "role": "user",
            "message": user_message
        },
        {
            "role": "assistant",
            "message": reply
        }
    ])

    request.session["assistant_chat"] = chat_history[-20:]

    request.session["assistant_recommendations"] = [
        item.id for item in recommendations
    ]

    request.session.modified = True

    return JsonResponse({
        "reply": reply,
        "recommendations": [
            {
                "id": item.id,
                "name": item.name,
                "price": str(item.price)
            }
            for item in recommendations
        ]
    })


@login_required
def clear_assistant_chat(request):

    if request.user.role != "CUSTOMER":
        messages.error(request, "Customer access only.")
        return redirect("dashboard")

    if request.method == "POST":
        request.session["assistant_chat"] = []
        request.session["assistant_recommendations"] = []
        request.session.modified = True

        messages.success(request, "Chat history cleared.")

    return redirect("smart_assistant")
