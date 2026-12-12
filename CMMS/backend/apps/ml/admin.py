from django.contrib import admin

from apps.ml.models import AnomalyDetector, AnomalyEvent


@admin.register(AnomalyDetector)
class AnomalyDetectorAdmin(admin.ModelAdmin):
    list_display = ["name", "asset", "deployment", "persistence", "last_status", "evaluated"]
    list_filter = ["deployment", "origin"]
    search_fields = ["name", "asset__name", "asset__code"]
    readonly_fields = ["params", "metrics", "created_at", "updated_at"]


@admin.register(AnomalyEvent)
class AnomalyEventAdmin(admin.ModelAdmin):
    list_display = ["detector", "reading_at", "score", "threshold", "origin", "order_created"]
    list_filter = ["origin"]
    readonly_fields = [
        "detector",
        "reading_at",
        "score",
        "threshold",
        "contributions",
        "origin",
        "hostname",
        "order",
        "order_created",
        "created_at",
    ]

    def has_add_permission(self, request):
        return False
