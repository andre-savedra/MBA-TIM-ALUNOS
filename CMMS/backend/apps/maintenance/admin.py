"""Admin das ordens de manutenção."""

from django.contrib import admin

from apps.maintenance.models import MaintenanceOrder, OrderEvent


class OrderEventInline(admin.TabularInline):
    model = OrderEvent
    extra = 0
    readonly_fields = ["event_type", "from_status", "to_status", "actor", "message", "created_at"]
    can_delete = False


@admin.register(MaintenanceOrder)
class MaintenanceOrderAdmin(admin.ModelAdmin):
    list_display = ["number", "title", "asset", "status", "priority", "assignee", "due_date"]
    list_filter = ["status", "priority"]
    search_fields = ["title", "description", "asset__code", "asset__name"]
    readonly_fields = ["opened_at", "closed_at", "closed_late", "created_at", "updated_at"]
    inlines = [OrderEventInline]


@admin.register(OrderEvent)
class OrderEventAdmin(admin.ModelAdmin):
    list_display = ["order", "event_type", "from_status", "to_status", "actor", "created_at"]
    readonly_fields = ["order", "event_type", "from_status", "to_status", "actor", "message",
                       "created_at"]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
