
from django.urls import path
from . import views
from . import chat_views
from . import rewards_views
from . import assistant_views
from . import analytics_views
from . import ml_prediction_views
from . import recipe_views


urlpatterns = [
    # Customer Menu
    path("", views.menu_list, name="menu"),

    # Cart
    path("cart/", views.cart_detail, name="cart"),
    path("cart/add/<int:item_id>/", views.add_to_cart, name="add_to_cart"),
    path("cart/update/<int:item_id>/", views.update_cart, name="update_cart"),
    path("cart/remove/<int:item_id>/", views.remove_from_cart, name="remove_from_cart"),
    path("cart/clear/", views.clear_cart, name="clear_cart"),

    # Orders
    path("checkout/", views.checkout, name="checkout"),
    path("order-success/<str:order_code>/", views.order_success, name="order_success"),
    path("my-orders/", views.my_orders, name="my_orders"),

    # Staff
    path("staff/orders/", views.staff_orders, name="staff_orders"),
    path(
        "staff/orders/<int:order_id>/status/",
        views.update_order_status,
        name="update_order_status",
    ),

    # Manager Dashboard
    path("manager/dashboard/", views.manager_dashboard, name="manager_dashboard"),

    # Inventory
    path("manager/inventory/", views.inventory_dashboard, name="inventory_dashboard"),
    path(
        "manager/inventory/delete/<int:item_id>/",
        views.delete_inventory_item,
        name="delete_inventory_item",
    ),

    # Staff Manager Chat
    path(
        "staff-manager-chat/",
        chat_views.staff_manager_chat,
        name="staff_manager_chat",
    ),

    # Customer Visits and Rewards
    path("manager/visits/", rewards_views.manager_visits, name="manager_visits"),
    path("my-rewards/", rewards_views.my_rewards, name="my_rewards"),

    # Smart Assistant
    path("smart-assistant/", assistant_views.smart_assistant, name="smart_assistant"),
    path(
        "smart-assistant/clear/",
        assistant_views.clear_assistant_chat,
        name="clear_assistant_chat",
    ),

    # Sales Analytics
    path(
        "manager/sales-analytics/",
        analytics_views.daily_sales_analytics,
        name="daily_sales_analytics",
    ),

    # ML Sales Prediction
    path(
        "manager/ml-prediction/",
        ml_prediction_views.ml_prediction_dashboard,
        name="ml_prediction",
    ),
    path(
        "manager/ml-prediction/train/",
        ml_prediction_views.train_ml_prediction,
        name="train_ml_prediction",
    ),

    # Manager Payments
    path("manager/payments/", views.manager_payments, name="manager_payments"),
    path(
        "manager/payments/<int:payment_id>/action/",
        views.manager_payment_action,
        name="manager_payment_action",
    ),

    # ML Dish Demand Prediction
    path(
        "manager/dish-demand/",
        ml_prediction_views.dish_demand_dashboard,
        name="dish_demand",
    ),
    path("manager/inventory/", views.inventory_dashboard, name="inventory_dashboard"),path("manager/recipes/", recipe_views.recipe_management, name="recipe_management"),
path("manager/recipes/edit/<int:recipe_id>/", recipe_views.recipe_edit, name="recipe_edit"),
path("manager/recipes/delete/<int:recipe_id>/", recipe_views.recipe_delete, name="recipe_delete"),
path(
    "smart-assistant/api/",
    assistant_views.gemini_chat_api,
    name="gemini_chat_api",
)

]
