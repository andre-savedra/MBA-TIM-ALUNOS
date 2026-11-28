from django.apps import AppConfig
from django.conf import settings


class TelemetryConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.telemetry"
    verbose_name = "Telemetria industrial"

    def ready(self) -> None:
        # Mantém a conexão MQTT viva dentro do processo do backend; testes,
        # migrações e o processo pai do runserver são ignorados.
        if not settings.MQTT_EMBEDDED_SUPERVISOR:
            return

        from apps.telemetry.supervisor import start_background_supervisor

        start_background_supervisor()
