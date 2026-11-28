"""Popula um ambiente de demonstração com dados realistas e idempotentes."""

from __future__ import annotations

import json
import os
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.accounts.models import Role, User
from apps.inventory.models import Asset, Department, PlantUnit, ProductionLine
from apps.maintenance.models import MaintenanceOrder, OrderPriority, OrderStatus
from apps.maintenance.services import create_order, transition
from apps.telemetry.models import TelemetrySource
from apps.telemetry.services import store_message

DEMO_PASSWORD = os.environ.get("DEMO_PASSWORD", "SenhaForte#2024")


class Command(BaseCommand):
    help = "Cria usuários, inventário, ordens e telemetria de demonstração."

    def handle(self, *args, **options):
        users = self._seed_users()
        plant = self._seed_inventory()
        self._seed_orders(users, plant)
        self._seed_telemetry(plant)

        self.stdout.write(self.style.SUCCESS("Dados de demonstração prontos."))
        self.stdout.write("")
        self.stdout.write(f"Acessos (senha: {DEMO_PASSWORD})")
        for role, user in users.items():
            self.stdout.write(f"  {role:22} {user.email}")

    # ------------------------------------------------------------------ usuários
    def _seed_users(self) -> dict[str, User]:
        specs = [
            ("admin", "admin@senai.br", "Administrador", "Sistema", Role.ADMIN),
            ("analista", "analista@senai.br", "Ana", "Analista", Role.ANALISTA),
            ("manutencao", "manutencao@senai.br", "Marcos", "Manutenção", Role.MANUTENCAO),
            ("operador", "operador@senai.br", "Olga", "Operadora", Role.OPERADOR),
        ]
        created: dict[str, User] = {}
        for key, email, first, last, role in specs:
            user, was_created = User.objects.get_or_create(
                email=email,
                defaults={
                    "first_name": first,
                    "last_name": last,
                    "role": role,
                    "is_staff": role == Role.ADMIN,
                    "is_superuser": role == Role.ADMIN,
                },
            )
            if was_created or not user.password:
                user.set_password(DEMO_PASSWORD)
                user.save(update_fields=["password"])
            if user.role != role:
                user.role = role
                user.save(update_fields=["role"])
            created[key] = user
        return created

    # ----------------------------------------------------------------- inventário
    def _seed_inventory(self) -> dict:
        unit, _ = PlantUnit.objects.get_or_create(
            code="UF1", defaults={"name": "Unidade Fabril 1"}
        )
        department, _ = Department.objects.get_or_create(
            plant_unit=unit, code="USI", defaults={"name": "Usinagem"}
        )
        line, _ = ProductionLine.objects.get_or_create(
            department=department, code="LM1", defaults={"name": "Linha de Montagem"}
        )
        line2, _ = ProductionLine.objects.get_or_create(
            department=department, code="LE1", defaults={"name": "Linha de Embalagem"}
        )

        compressor, _ = Asset.objects.get_or_create(
            line=line,
            parent=None,
            code="AT-1000",
            defaults={"name": "Compressor principal", "asset_type": "Compressor"},
        )
        motor, _ = Asset.objects.get_or_create(
            line=line,
            parent=compressor,
            code="AT-1001",
            defaults={"name": "Motor do compressor", "asset_type": "Motor"},
        )
        Asset.objects.get_or_create(
            line=line,
            parent=motor,
            code="AT-1002",
            defaults={"name": "Rolamento dianteiro", "asset_type": "Componente"},
        )
        Asset.objects.get_or_create(
            line=line2,
            parent=None,
            code="AT-2000",
            defaults={"name": "Esteira de embalagem", "asset_type": "Transportador"},
        )
        return {
            "unit": unit,
            "department": department,
            "line": line,
            "line2": line2,
            "compressor": compressor,
            "motor": motor,
        }

    # -------------------------------------------------------------------- ordens
    def _seed_orders(self, users: dict[str, User], plant: dict) -> None:
        if MaintenanceOrder.objects.exists():
            return

        today = timezone.localdate()
        analyst = users["analista"]
        maintenance = users["manutencao"]
        operator = users["operador"]

        # Atrasada, em execução, com responsável
        late = create_order(
            asset=plant["compressor"],
            title="Vazamento de óleo no compressor",
            description="Vazamento contínuo na base do compressor; há óleo acumulado no piso.",
            priority=OrderPriority.ALTA,
            actor=operator,
        )
        transition(late, OrderStatus.OPEN, analyst, due_date=today - timedelta(days=2))
        transition(late, OrderStatus.IN_PROGRESS, analyst)
        late.assignee = maintenance
        late.save(update_fields=["assignee"])
        late.started_at = timezone.now() - timedelta(hours=6)
        late.save(update_fields=["started_at"])

        # Vencendo em 4 dias
        soon = create_order(
            asset=plant["motor"],
            title="Ruído anormal no motor",
            description="Ruído metálico intermitente acima de 1200 rpm.",
            priority=OrderPriority.MEDIA,
            actor=operator,
        )
        transition(soon, OrderStatus.OPEN, analyst, due_date=today + timedelta(days=4))

        # Dentro do prazo
        planned = create_order(
            asset=plant["line2"].assets.first(),
            title="Lubrificação programada da esteira",
            description="Rotina preventiva trimestral de lubrificação dos rolamentos.",
            priority=OrderPriority.BAIXA,
            actor=analyst,
            due_date=today + timedelta(days=20),
        )
        planned.assignee = maintenance
        planned.save(update_fields=["assignee"])

        # Solicitação pendente de aprovação
        create_order(
            asset=plant["motor"],
            title="Temperatura elevada",
            description="Sensor indica 85 °C após duas horas de operação.",
            priority=OrderPriority.CRITICA,
            actor=operator,
        )

        # Encerrada no prazo
        finished = create_order(
            asset=plant["compressor"],
            title="Troca de filtro de ar",
            description="Filtro saturado, substituição conforme plano de manutenção.",
            priority=OrderPriority.MEDIA,
            actor=analyst,
            due_date=today - timedelta(days=1),
        )
        transition(finished, OrderStatus.IN_PROGRESS, analyst)
        transition(
            finished,
            OrderStatus.CLOSED,
            analyst,
            executed_service="Filtro substituído e teste de estanqueidade realizado.",
            hours_worked=1.5,
            materials="Filtro de ar modelo FA-220",
        )

    # ----------------------------------------------------------------- telemetria
    def _seed_telemetry(self, plant: dict) -> None:
        source, _ = TelemetrySource.objects.get_or_create(
            asset=plant["compressor"],
            defaults={
                "topic": "cmms/uf1/usi/lm1/at-1000",
                "variables": ["temperatura", "vibracao", "pressao"],
                "offline_after_seconds": 300,
            },
        )
        if source.messages.exists():
            return

        now = timezone.now()
        for index in range(24):
            received = now - timedelta(minutes=(24 - index) * 5)
            payload = {
                "temperatura": round(62 + (index % 5) * 0.8, 2),
                "vibracao": round(2.1 + (index % 4) * 0.12, 2),
                "pressao": round(7.4 + (index % 3) * 0.05, 2) if index % 7 else None,
                "estado": "ligado" if index % 9 else "desligado",
                "contador": index * 120,
                "origem": {"gateway": "gw-01", "protocolo": "mqtt"},
            }
            store_message(
                topic=source.topic,
                raw=json.dumps(payload),
                received_at=received,
            )
