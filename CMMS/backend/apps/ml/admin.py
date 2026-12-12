from django.contrib import admin

from apps.ml.models import AnomalyEvent, AnomalyModel


@admin.register(AnomalyModel)
class AnomalyModelAdmin(admin.ModelAdmin):
    list_display = ("name", "asset", "deployment", "last_status", "last_score", "created_at")
    list_filter = ("deployment",)


@admin.register(AnomalyEvent)
class AnomalyEventAdmin(admin.ModelAdmin):
    list_display = ("model", "reading_at", "score", "origin", "order", "order_created")
