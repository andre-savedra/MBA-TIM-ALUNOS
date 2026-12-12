from django.apps import AppConfig


class MlConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.ml"
    verbose_name = "Machine Learning"

    def ready(self) -> None:
        # Avaliação em background: cada mensagem aceita passa pelos modelos ativos.
        from apps.ml import signals  # noqa: F401
