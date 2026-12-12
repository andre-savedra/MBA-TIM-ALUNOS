from __future__ import annotations

from django.contrib import admin

from apps.inventory.models import Asset, Department, PlantUnit, ProductionLine


@admin.register(PlantUnit)
class PlantUnitAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "is_archived")
    search_fields = ("code", "name")
    list_filter = ("is_archived",)


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "plant_unit", "is_archived")
    search_fields = ("code", "name")
    list_filter = ("plant_unit", "is_archived")


@admin.register(ProductionLine)
class ProductionLineAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "department", "is_archived")
    search_fields = ("code", "name")
    list_filter = ("department", "is_archived")


@admin.register(Asset)
class AssetAdmin(admin.ModelAdmin):
    list_display = (
        "code",
        "name",
        "depth",
        "plant_unit",
        "line",
        "operational_status",
        "is_archived",
    )
    search_fields = ("code", "name")
    list_filter = ("plant_unit", "line", "operational_status", "is_archived")
    readonly_fields = ("depth", "path")
