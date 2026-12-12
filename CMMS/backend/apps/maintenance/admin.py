from __future__ import annotations

from django.contrib import admin

from apps.maintenance.models import MaintenanceOrder, OrderEvent


class OrderEventInline(admin.TabularInline):
    model = OrderEvent
    extra = 0
    can_delete = False
    readonly_fields = (
        "event_type",
        "from_status",
        "to_status",
        "actor",
        "note",
        "metadata",
        "created_at",
    )

    def has_add_permission(self, request, obj=None):  # noqa: ANN001, ARG002
        return False


@admin.register(MaintenanceOrder)
class MaintenanceOrderAdmin(admin.ModelAdmin):
    list_display = (
        "number",
        "asset",
        "status",
        "priority",
        "due_date",
        "assignee",
        "created_at",
    )
    list_filter = ("status", "priority", "assignee")
    search_fields = ("number", "description", "asset__name", "asset__code")
    readonly_fields = ("number", "created_at", "updated_at", "closed_late")
    inlines = [OrderEventInline]


@admin.register(OrderEvent)
class OrderEventAdmin(admin.ModelAdmin):
    list_display = ("order", "event_type", "from_status", "to_status", "actor", "created_at")
    list_filter = ("event_type",)
    readonly_fields = (
        "order",
        "event_type",
        "from_status",
        "to_status",
        "actor",
        "note",
        "metadata",
        "created_at",
    )

    def has_add_permission(self, request):  # noqa: ANN001
        return False

    def has_delete_permission(self, request, obj=None):  # noqa: ANN001, ARG002
        return False
