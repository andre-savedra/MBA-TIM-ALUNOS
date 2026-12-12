from django.apps import AppConfig


class TelemetryConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.telemetry"
    verbose_name = "Telemetria IIoT"

    def ready(self) -> None:
        # A conexão MQTT roda no processo web, independente do frontend.
        from apps.telemetry.mqtt_manager import maybe_start_manager

        maybe_start_manager()
