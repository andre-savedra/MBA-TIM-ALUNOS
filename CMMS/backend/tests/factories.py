from __future__ import annotations

import factory
from factory.django import DjangoModelFactory

from apps.accounts.models import User
from apps.inventory.models import Asset, Department, PlantUnit, ProductionLine
from apps.maintenance.models import MaintenanceOrder
from apps.telemetry.models import TelemetrySource

DEFAULT_PASSWORD = "SenhaForte#123"


class UserFactory(DjangoModelFactory):
    class Meta:
        model = User

    email = factory.Sequence(lambda n: f"user{n}@cmms.local")
    first_name = "Usuário"
    last_name = factory.Sequence(lambda n: f"Teste {n}")
    role = User.Role.OPERADOR
    is_active = True

    @classmethod
    def _create(cls, model_class, *args, **kwargs):
        password = kwargs.pop("password", DEFAULT_PASSWORD)
        return model_class.objects.create_user(*args, password=password, **kwargs)


class AdminFactory(UserFactory):
    role = User.Role.ADMIN
    is_staff = True


class AnalystFactory(UserFactory):
    role = User.Role.ANALISTA_MANUTENCAO


class MaintenanceFactory(UserFactory):
    role = User.Role.MANUTENCAO


class OperatorFactory(UserFactory):
    role = User.Role.OPERADOR


class PlantUnitFactory(DjangoModelFactory):
    class Meta:
        model = PlantUnit

    name = factory.Sequence(lambda n: f"Unidade Fabril {n}")
    code = factory.Sequence(lambda n: f"UF{n:03d}")


class DepartmentFactory(DjangoModelFactory):
    class Meta:
        model = Department

    plant_unit = factory.SubFactory(PlantUnitFactory)
    name = factory.Sequence(lambda n: f"Departamento {n}")
    code = factory.Sequence(lambda n: f"DEP{n:03d}")


class ProductionLineFactory(DjangoModelFactory):
    class Meta:
        model = ProductionLine

    department = factory.SubFactory(DepartmentFactory)
    name = factory.Sequence(lambda n: f"Linha {n}")
    code = factory.Sequence(lambda n: f"LIN{n:03d}")


class AssetFactory(DjangoModelFactory):
    class Meta:
        model = Asset

    plant_unit = factory.SubFactory(PlantUnitFactory)
    department = factory.SubFactory(
        DepartmentFactory, plant_unit=factory.SelfAttribute("..plant_unit")
    )
    line = factory.SubFactory(
        ProductionLineFactory, department=factory.SelfAttribute("..department")
    )
    name = factory.Sequence(lambda n: f"Ativo {n}")
    code = factory.Sequence(lambda n: f"PAT{n:04d}")
    asset_type = "equipamento"


class OrderFactory(DjangoModelFactory):
    class Meta:
        model = MaintenanceOrder

    asset = factory.SubFactory(AssetFactory)
    description = "Vibração anormal no mancal."
    priority = MaintenanceOrder.Priority.MEDIA
    status = MaintenanceOrder.Status.SOLICITADA
    created_by = factory.SubFactory(AdminFactory)


class TelemetrySourceFactory(DjangoModelFactory):
    class Meta:
        model = TelemetrySource

    asset = factory.SubFactory(AssetFactory)
    topic = factory.Sequence(lambda n: f"cmms/ativo/{n}")
    expected_variables = factory.LazyFunction(lambda: ["temperatura", "vibracao"])
