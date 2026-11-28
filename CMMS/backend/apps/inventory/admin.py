"""Cadastro do inventário no admin do Django."""

from django.contrib import admin

from apps.inventory.models import Asset, Department, PlantUnit, ProductionLine


@admin.register(PlantUnit)
class PlantUnitAdmin(admin.ModelAdmin):
    list_display = ["code", "name", "is_active"]
    search_fields = ["code", "name"]
    list_filter = ["is_active"]


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ["code", "name", "plant_unit", "is_active"]
    list_filter = ["plant_unit", "is_active"]
    search_fields = ["code", "name"]


@admin.register(ProductionLine)
class ProductionLineAdmin(admin.ModelAdmin):
    list_display = ["code", "name", "department", "is_active"]
    list_filter = ["department__plant_unit", "is_active"]
    search_fields = ["code", "name"]


@admin.register(Asset)
class AssetAdmin(admin.ModelAdmin):
    list_display = ["code", "name", "line", "depth", "status", "is_archived"]
    list_filter = ["status", "is_archived", "line__department__plant_unit"]
    search_fields = ["code", "name"]
    readonly_fields = ["depth", "path"]
