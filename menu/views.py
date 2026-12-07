
from decimal import Decimal, InvalidOperation

from django.db import transaction, models, IntegrityError
from django.db.models import Sum, Q
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.contrib.auth import get_user_model
from django.utils import timezone

from ml_models.dish_demand_prediction import predict_dish_demand
from ml_models.inventory_forecasting import forecast_inventory_requirements

from .models import (
    FoodCategory,
    MenuItem,
    Order,
    OrderItem,
    InventoryItem,
    StaffManagerMessage,
    CustomerVisit,
    Payment,
    RecipeIngredient,
)

User = get_user_model()


# ==============================
# CUSTOMER CART
# ==============================

def get_cart(request):
    return request.session.get("restaurant_cart", {})


def menu_list(request):
    categories = FoodCategory.objects.all().order_by("name")

    dishes = MenuItem.objects.filter(
        is_available=True
    ).select_related(
        "category"
    ).order_by(
        "category__name", "name"
    )

    category = request.GET.get("category", "")
    food_type = request.GET.get("type", "")
    search = request.GET.get("q", "").strip()

    if category:
        dishes = dishes.filter(category__name=category)

    if food_type == "veg":
        dishes = dishes.filter(is_vegetarian=True)
    elif food_type == "nonveg":
        dishes = dishes.filter(is_vegetarian=False)

    if search:
        dishes = dishes.filter(name__icontains=search)

    cart = get_cart(request)
    cart_count = sum(int(qty) for qty in cart.values())

    return render(request, "menu/menu.html", {
        "categories": categories,
        "dishes": dishes,
        "selected_category": category,
        "food_type": food_type,
        "search_query": search,
        "cart_quantity": cart_count,
    })


@require_POST
def add_to_cart(request, item_id):
    dish = get_object_or_404(
        MenuItem,
        id=item_id,
        is_available=True
    )

    cart = get_cart(request)
    key = str(dish.id)

    cart[key] = int(cart.get(key, 0)) + 1

    request.session["restaurant_cart"] = cart
    request.session.modified = True

    messages.success(request, f"{dish.name} added to cart!")

    return redirect("menu")


def cart_detail(request):
    cart = get_cart(request)

    dishes = MenuItem.objects.filter(
        id__in=cart.keys(),
        is_available=True
    )

    cart_items = []
    total = Decimal("0.00")
    total_quantity = 0

    for dish in dishes:
        quantity = int(cart.get(str(dish.id), 1))
        item_total = dish.price * quantity

        cart_items.append({
            "dish": dish,
            "quantity": quantity,
            "item_total": item_total,
        })

        total += item_total
        total_quantity += quantity

    return render(request, "menu/cart.html", {
        "cart_items": cart_items,
        "total": total,
        "total_quantity": total_quantity,
    })


@require_POST
def update_cart(request, item_id):
    cart = get_cart(request)

    try:
        quantity = int(request.POST.get("quantity", 1))
    except (ValueError, TypeError):
        quantity = 1

    key = str(item_id)

    if quantity <= 0:
        cart.pop(key, None)
    else:
        cart[key] = min(quantity, 99)

    request.session["restaurant_cart"] = cart
    request.session.modified = True

    return redirect("cart")


@require_POST
def remove_from_cart(request, item_id):
    cart = get_cart(request)

    cart.pop(str(item_id), None)

    request.session["restaurant_cart"] = cart
    request.session.modified = True

    return redirect("cart")


@require_POST
def clear_cart(request):
    request.session["restaurant_cart"] = {}
    request.session.modified = True

    return redirect("cart")


# ==============================
# CUSTOMER CHECKOUT AND ORDERS
# ==============================

@login_required
def checkout(request):
    cart = get_cart(request)

    if not cart:
        messages.warning(request, "Your cart is empty.")
        return redirect("menu")

    dishes = MenuItem.objects.filter(
        id__in=cart.keys(),
        is_available=True
    )

    cart_items = []
    subtotal_amount = Decimal("0.00")

    for dish in dishes:
        quantity = int(cart.get(str(dish.id), 0))

        if quantity <= 0:
            continue

        item_subtotal = dish.price * quantity
        subtotal_amount += item_subtotal

        cart_items.append({
            "dish": dish,
            "quantity": quantity,
            "subtotal": item_subtotal,
        })

    if not cart_items:
        messages.warning(
            request,
            "No available dishes in your cart."
        )
        return redirect("menu")

    today = timezone.localdate()
    month_start = today.replace(day=1)

    visit_count = CustomerVisit.objects.filter(
        customer=request.user,
        visit_date__gte=month_start,
        visit_date__lte=today
    ).count()

    discount_amount = Decimal("0.00")

    if visit_count > 10:
        discount_amount = (
            subtotal_amount * Decimal("0.20")
        ).quantize(Decimal("0.01"))

    total_amount = subtotal_amount - discount_amount

    if request.method == "POST":

        transaction_id = request.POST.get(
            "transaction_id", ""
        ).strip()

        if not transaction_id:
            messages.error(
                request,
                "Please enter your PhonePe transaction ID."
            )
            return redirect("checkout")

        if len(transaction_id) > 100:
            messages.error(
                request,
                "Invalid transaction ID."
            )
            return redirect("checkout")

        try:
            with transaction.atomic():

                order = Order.objects.create(
                    customer=request.user,
                    subtotal_amount=subtotal_amount,
                    discount_amount=discount_amount,
                    total_amount=total_amount
                )

                for item in cart_items:
                    dish = item["dish"]

                    OrderItem.objects.create(
                        order=order,
                        menu_item=dish,
                        item_name=dish.name,
                        price=dish.price,
                        quantity=item["quantity"],
                        subtotal=item["subtotal"],
                    )

                Payment.objects.create(
                    order=order,
                    payment_method="PHONEPE_UPI",
                    transaction_id=transaction_id,
                    amount=total_amount,
                    status="PENDING"
                )

        except IntegrityError:
            messages.error(
                request,
                "This transaction ID was already submitted."
            )
            return redirect("checkout")

        request.session["restaurant_cart"] = {}
        request.session.modified = True

        messages.success(
            request,
            "Payment details submitted. Waiting for manager verification."
        )

        return redirect(
            "order_success",
            order_code=order.order_code
        )

    return render(request, "menu/checkout.html", {
        "cart_items": cart_items,
        "total": total_amount,
        "subtotal_amount": subtotal_amount,
        "discount_amount": discount_amount,
        "visit_count": visit_count,
        "discount_eligible": visit_count > 10,
    })


@login_required
def order_success(request, order_code):
    order = get_object_or_404(
        Order.objects.prefetch_related("items"),
        order_code=order_code,
        customer=request.user
    )

    return render(request, "menu/order_success.html", {
        "order": order
    })


@login_required
def my_orders(request):
    orders = Order.objects.filter(
        customer=request.user
    ).order_by("-created_at")

    return render(request, "menu/my_orders.html", {
        "orders": orders
    })


# ==============================
# STAFF KITCHEN DASHBOARD
# ==============================

@login_required
def staff_orders(request):

    if request.user.role not in ["STAFF", "SUPERUSER"]:
        messages.error(request, "You are not authorized.")
        return redirect("dashboard")

    orders = Order.objects.exclude(
        status__in=["COMPLETED", "CANCELLED"]
    ).filter(
        Q(payment__isnull=True) |
        Q(payment__status="VERIFIED")
    ).prefetch_related(
        "items"
    ).order_by("created_at")

    return render(request, "menu/staff_orders.html", {
        "orders": orders
    })


@login_required
@require_POST
def update_order_status(request, order_id):

    if request.user.role not in ["STAFF", "SUPERUSER"]:
        messages.error(
            request,
            "You are not authorized to update orders."
        )
        return redirect("dashboard")

    order = get_object_or_404(Order, id=order_id)

    try:
        payment = order.payment

        if payment.status != "VERIFIED":
            messages.error(
                request,
                "This order's payment is not verified yet."
            )
            return redirect("staff_orders")

    except Payment.DoesNotExist:
        pass

    allowed_statuses = [
        "CONFIRMED",
        "PREPARING",
        "READY",
        "SERVED",
        "COMPLETED",
    ]

    new_status = request.POST.get(
        "status", ""
    ).strip().upper()

    if new_status not in allowed_statuses:
        messages.error(request, "Invalid order status.")
        return redirect("staff_orders")

    order.status = new_status
    order.save(update_fields=["status", "updated_at"])

    messages.success(
        request,
        f"Order {order.order_code} status updated to "
        f"{order.get_status_display()}!"
    )

    return redirect("staff_orders")


# ==============================
# MANAGER DASHBOARD WITH ML
# ==============================

@login_required
def manager_dashboard(request):

    if request.user.role not in ["MANAGER", "SUPERUSER"]:
        messages.error(request, "You are not authorized.")
        return redirect("dashboard")

    orders = Order.objects.all().order_by("-created_at")

    # --------------------------------
    # 1. RESTAURANT STATISTICS
    # --------------------------------

    stats = {
        "total_orders": orders.count(),

        "pending_orders": orders.filter(
            status__in=["PENDING", "CONFIRMED", "PREPARING"]
        ).count(),

        "completed_orders": orders.filter(
            status="COMPLETED"
        ).count(),

        "total_revenue": orders.filter(
            status="COMPLETED"
        ).aggregate(
            total=Sum("total_amount")
        )["total"] or 0,

        "pending_payment_count": Payment.objects.filter(
            status="PENDING"
        ).count(),
    }

    # --------------------------------
    # 2. DISH DEMAND PREDICTION
    # --------------------------------

    try:
        dish_prediction = predict_dish_demand()

    except Exception as error:
        dish_prediction = {
            "success": False,
            "message": f"Dish prediction unavailable: {error}",
            "forecasts": [],
            "source": "unavailable",
        }

    # --------------------------------
    # 3. LOAD SAVED RECIPE QUANTITIES
    # --------------------------------

    recipe_mapping = {}

    recipes = RecipeIngredient.objects.select_related(
        "menu_item",
        "inventory_item"
    )

    for recipe in recipes:

        dish_name = recipe.menu_item.name
        ingredient_name = recipe.inventory_item.name

        recipe_mapping.setdefault(dish_name, {})[
            ingredient_name
        ] = recipe.quantity_per_serving

    # --------------------------------
    # 4. INVENTORY REQUIREMENT FORECAST
    # --------------------------------

    if dish_prediction.get("success"):

        try:
            inventory_forecast = forecast_inventory_requirements(
                dish_prediction.get("forecasts", []),
                recipe_mapping
            )

        except Exception as error:
            inventory_forecast = {
                "success": False,
                "ingredients": [],
                "total_ingredients": 0,
                "message": f"Inventory forecast unavailable: {error}",
                "source": "unavailable",
            }

    else:

        inventory_forecast = {
            "success": False,
            "ingredients": [],
            "total_ingredients": 0,
            "message": dish_prediction.get(
                "message",
                "Dish demand prediction is currently unavailable."
            ),
            "source": "unavailable",
        }

    # --------------------------------
    # 5. SEND DATA TO MANAGER TEMPLATE
    # --------------------------------

    context = {
        "stats": stats,
        "recent_orders": orders[:10],
        "dish_prediction": dish_prediction,
        "inventory_forecast": inventory_forecast,
    }

    return render(
        request,
        "menu/manager_dashboard.html",
        context
    )


# ==============================
# MANAGER PAYMENT MANAGEMENT
# ==============================

@login_required
def manager_payments(request):

    if request.user.role not in ["MANAGER", "SUPERUSER"]:
        messages.error(request, "You are not authorized.")
        return redirect("dashboard")

    pending_payments = Payment.objects.filter(
        status="PENDING"
    ).select_related(
        "order",
        "order__customer"
    ).order_by("submitted_at")

    return render(request, "menu/manager_payments.html", {
        "pending_payments": pending_payments,
    })


@login_required
@require_POST
def manager_payment_action(request, payment_id):

    if request.user.role not in ["MANAGER", "SUPERUSER"]:
        messages.error(request, "You are not authorized.")
        return redirect("dashboard")

    try:
        with transaction.atomic():

            payment = get_object_or_404(
                Payment.objects.select_for_update().select_related("order"),
                id=payment_id
            )

            if payment.status != "PENDING":
                messages.warning(
                    request,
                    "This payment has already been processed."
                )
                return redirect("manager_payments")

            action = request.POST.get(
                "action", ""
            ).strip().upper()

            if action == "VERIFY":

                payment.status = "VERIFIED"
                payment.verified_by = request.user
                payment.verified_at = timezone.now()

                payment.save(update_fields=[
                    "status",
                    "verified_by",
                    "verified_at"
                ])

                payment.order.status = "CONFIRMED"
                payment.order.save(update_fields=[
                    "status",
                    "updated_at"
                ])

                messages.success(
                    request,
                    "Payment verified and order confirmed."
                )

            elif action == "REJECT":

                payment.status = "REJECTED"
                payment.verified_by = request.user
                payment.verified_at = timezone.now()

                payment.save(update_fields=[
                    "status",
                    "verified_by",
                    "verified_at"
                ])

                messages.warning(
                    request,
                    "Payment rejected."
                )

            else:
                messages.error(request, "Invalid payment action.")

    except Exception:
        messages.error(
            request,
            "Unable to process payment. Please try again."
        )

    return redirect("manager_payments")


# ==============================
# INVENTORY MANAGEMENT
# ==============================

@login_required
def inventory_dashboard(request):

    if request.user.role not in ["MANAGER", "SUPERUSER"]:
        messages.error(
            request,
            "You are not authorized to access inventory."
        )
        return redirect("dashboard")

    if request.method == "POST":

        item_id = request.POST.get("item_id")
        name = request.POST.get("name", "").strip()
        quantity_value = request.POST.get("quantity")
        unit = request.POST.get("unit", "kg").strip()
        reorder_value = request.POST.get("reorder_level")

        try:
            quantity = Decimal(quantity_value)
            reorder_level = Decimal(reorder_value)

            if (
                not name
                or not unit
                or not quantity.is_finite()
                or not reorder_level.is_finite()
                or quantity < 0
                or reorder_level < 0
            ):
                raise ValueError

            if item_id:

                item = get_object_or_404(
                    InventoryItem,
                    id=item_id
                )

                item.name = name
                item.quantity = quantity
                item.unit = unit
                item.reorder_level = reorder_level
                item.save()

                messages.success(
                    request,
                    "Inventory item updated successfully!"
                )

            else:

                InventoryItem.objects.create(
                    name=name,
                    quantity=quantity,
                    unit=unit,
                    reorder_level=reorder_level
                )

                messages.success(
                    request,
                    "New inventory item added successfully!"
                )

        except (ValueError, TypeError, InvalidOperation):
            messages.error(
                request,
                "Please enter valid inventory details."
            )

        except IntegrityError:
            messages.error(
                request,
                "An item with this name already exists."
            )

        return redirect("inventory_dashboard")

    items = InventoryItem.objects.all().order_by("name")

    low_stock_items = items.filter(
        quantity__lte=models.F("reorder_level")
    )

    context = {
        "items": items,
        "total_items": items.count(),
        "low_stock_items": low_stock_items,
    }

    return render(
        request,
        "menu/inventory_dashboard.html",
        context
    )


@login_required
@require_POST
def delete_inventory_item(request, item_id):

    if request.user.role not in ["MANAGER", "SUPERUSER"]:
        messages.error(request, "You are not authorized.")
        return redirect("dashboard")

    item = get_object_or_404(
        InventoryItem,
        id=item_id
    )

    item.delete()

    messages.success(
        request,
        "Inventory item deleted successfully."
    )

    return redirect("inventory_dashboard")


# ==============================
# STAFF-MANAGER CHAT
# ==============================

@login_required
def staff_manager_chat(request):

    role = request.user.role

    if role not in ["STAFF", "MANAGER", "SUPERUSER"]:
        messages.error(
            request,
            "You are not authorized to access this chat."
        )
        return redirect("dashboard")

    if request.method == "POST":

        recipient_id = request.POST.get("recipient")
        message_text = request.POST.get("message", "").strip()

        recipient = get_object_or_404(
            User,
            id=recipient_id,
            is_active=True
        )

        valid_recipient = (
            (role == "STAFF" and recipient.role == "MANAGER")
            or
            (role == "MANAGER" and recipient.role == "STAFF")
            or
            (
                role == "SUPERUSER"
                and recipient.role in ["STAFF", "MANAGER"]
            )
        )

        if not valid_recipient:
            messages.error(request, "Invalid recipient.")
            return redirect("staff_manager_chat")

        if not message_text:
            messages.error(request, "Please enter a message.")
            return redirect("staff_manager_chat")

        StaffManagerMessage.objects.create(
            sender=request.user,
            recipient=recipient,
            message=message_text
        )

        messages.success(request, "Message sent successfully!")
        return redirect("staff_manager_chat")

    if role == "STAFF":

        contacts = User.objects.filter(
            role="MANAGER",
            is_active=True
        ).order_by("username")

    elif role == "MANAGER":

        contacts = User.objects.filter(
            role="STAFF",
            is_active=True
        ).order_by("username")

    else:

        contacts = User.objects.filter(
            role__in=["STAFF", "MANAGER"],
            is_active=True
        ).exclude(
            id=request.user.id
        ).order_by("username")

    chat_messages = StaffManagerMessage.objects.filter(
        Q(sender=request.user) |
        Q(recipient=request.user)
    ).select_related(
        "sender",
        "recipient"
    ).order_by("-created_at")

    unread_messages = StaffManagerMessage.objects.filter(
        recipient=request.user,
        is_read=False
    )

    unread_messages.update(is_read=True)

    return render(request, "menu/staff_manager_chat.html", {
        "contacts": contacts,
        "chat_messages": chat_messages,
    })
