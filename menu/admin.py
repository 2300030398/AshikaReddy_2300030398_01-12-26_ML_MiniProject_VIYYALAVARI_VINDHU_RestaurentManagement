from django.contrib import admin

# Register your models here.
from django.contrib import admin
from .models import FoodCategory, MenuItem


@admin.register(FoodCategory)
class FoodCategoryAdmin(admin.ModelAdmin):
    list_display = ('name',)
    search_fields = ('name',)


@admin.register(MenuItem)
class MenuItemAdmin(admin.ModelAdmin):
    list_display = (
        'name',
        'category',
        'price',
        'is_vegetarian',
        'is_available',
    )
    list_filter = ('category', 'is_vegetarian', 'is_available')
    search_fields = ('name',)