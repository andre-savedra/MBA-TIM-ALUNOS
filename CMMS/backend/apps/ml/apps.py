from django.apps import AppConfig


class MlConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.ml"
    verbose_name = "Detector de anomalias (ML)"

    def ready(self) -> None:
        from apps.ml import signals  # noqa: F401  (registra o gancho de avaliação)
