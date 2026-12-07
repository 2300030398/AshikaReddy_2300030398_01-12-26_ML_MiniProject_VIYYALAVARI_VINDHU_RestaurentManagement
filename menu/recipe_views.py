
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_POST

from .models import RecipeIngredient, MenuItem, InventoryItem


def manager_access(request):
    return (
        request.user.is_authenticated
        and request.user.role in ["MANAGER", "SUPERUSER"]
    )


@login_required
def recipe_management(request):
    if not manager_access(request):
        messages.error(request, "You are not authorized.")
        return redirect("dashboard")

    if request.method == "POST":
        menu_item_id = request.POST.get("menu_item")
        inventory_item_id = request.POST.get("inventory_item")
        quantity_value = request.POST.get("quantity_per_serving", "").strip()

        try:
            menu_item = get_object_or_404(MenuItem, id=menu_item_id)
            inventory_item = get_object_or_404(
                InventoryItem,
                id=inventory_item_id
            )

            quantity = Decimal(quantity_value)

            if not quantity.is_finite() or quantity <= 0:
                raise ValueError

            RecipeIngredient.objects.create(
                menu_item=menu_item,
                inventory_item=inventory_item,
                quantity_per_serving=quantity
            )

            messages.success(request, "Recipe ingredient added successfully!")

        except (InvalidOperation, ValueError, TypeError):
            messages.error(request, "Enter a valid positive quantity.")

        except IntegrityError:
            messages.error(
                request,
                "This ingredient is already mapped to this menu item. Please edit it."
            )

        return redirect("recipe_management")

    recipes = RecipeIngredient.objects.select_related(
        "menu_item",
        "inventory_item"
    )

    context = {
        "recipes": recipes,
        "menu_items": MenuItem.objects.all().order_by("name"),
        "inventory_items": InventoryItem.objects.all().order_by("name"),
        "total_recipes": recipes.count(),
    }

    return render(
        request,
        "menu/recipe_management.html",
        context
    )


@login_required
def recipe_edit(request, recipe_id):
    if not manager_access(request):
        messages.error(request, "You are not authorized.")
        return redirect("dashboard")

    recipe = get_object_or_404(RecipeIngredient, id=recipe_id)

    if request.method == "POST":
        try:
            menu_item = get_object_or_404(
                MenuItem,
                id=request.POST.get("menu_item")
            )
            inventory_item = get_object_or_404(
                InventoryItem,
                id=request.POST.get("inventory_item")
            )
            quantity = Decimal(
                request.POST.get("quantity_per_serving", "").strip()
            )

            if not quantity.is_finite() or quantity <= 0:
                raise ValueError

            recipe.menu_item = menu_item
            recipe.inventory_item = inventory_item
            recipe.quantity_per_serving = quantity
            recipe.save()

            messages.success(request, "Recipe updated successfully!")
            return redirect("recipe_management")

        except (InvalidOperation, ValueError, TypeError):
            messages.error(request, "Enter valid recipe details.")

        except IntegrityError:
            messages.error(request, "This recipe mapping already exists.")

    context = {
        "recipe": recipe,
        "menu_items": MenuItem.objects.all().order_by("name"),
        "inventory_items": InventoryItem.objects.all().order_by("name"),
    }

    return render(
        request,
        "menu/recipe_edit.html",
        context
    )


@login_required
@require_POST
def recipe_delete(request, recipe_id):
    if not manager_access(request):
        messages.error(request, "You are not authorized.")
        return redirect("dashboard")

    recipe = get_object_or_404(RecipeIngredient, id=recipe_id)
    recipe.delete()

    messages.success(request, "Recipe ingredient deleted successfully!")
    return redirect("recipe_management")
