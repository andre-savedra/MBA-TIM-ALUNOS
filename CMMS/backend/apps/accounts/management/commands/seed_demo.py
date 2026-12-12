"""Cria um ambiente de demonstração idempotente (apenas desenvolvimento)."""

from __future__ import annotations

import json
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.accounts.models import User
from apps.inventory.models import Asset, Department, PlantUnit, ProductionLine
from apps.maintenance.models import MaintenanceOrder
from apps.maintenance.services import assign, create_request, transition
from apps.telemetry.models import TelemetryMessage, TelemetrySource

DEMO_USERS = [
    ("admin@cmms.local", "Admin@12345", "admin", "Administrador", "SENAI"),
    ("analista@cmms.local", "Analista@12345", "analista_manutencao", "Ana", "Analista"),
    ("manutencao@cmms.local", "Manutencao@12345", "manutencao", "Marcos", "Mecânico"),
    ("operador@cmms.local", "Operador@12345", "operador", "Olga", "Operadora"),
    ("ia-servico@cmms.local", "Servico@12345", "analista_manutencao", "IA", "Serviço"),
]


class Command(BaseCommand):
    help = "Cria usuários, inventário, ordens e telemetria de demonstração."

    def add_arguments(self, parser):  # noqa: ANN001
        parser.add_argument(
            "--force",
            action="store_true",
            help="Permite executar com DEBUG=False (não recomendado).",
        )

    def handle(self, *args, **options):  # noqa: ANN002, ANN003
        if not settings.DEBUG and not options["force"]:
            raise CommandError(
                "seed_demo é exclusivo para desenvolvimento. Use --force conscientemente."
            )

        users = {}
        for email, password, role, first_name, last_name in DEMO_USERS:
            user, created = User.objects.get_or_create(
                email=email,
                defaults={
                    "role": role,
                    "first_name": first_name,
                    "last_name": last_name,
                    "is_active": True,
                    "is_service_account": email == "ia-servico@cmms.local",
                },
            )
            changed = created
            if user.role != role:
                user.role = role
                changed = True
            if email == "ia-servico@cmms.local" and not user.is_service_account:
                user.is_service_account = True
                changed = True
            if created:
                user.set_password(password)
                changed = True
            if changed:
                user.save()
            users[role] = user
            users[email] = user

        unit, _ = PlantUnit.objects.get_or_create(
            code="UF-SENAI",
            defaults={"name": "Unidade SENAI", "address": "Av. da Indústria, 1000"},
        )
        department, _ = Department.objects.get_or_create(
            plant_unit=unit, code="USINAGEM", defaults={"name": "Usinagem"}
        )
        line, _ = ProductionLine.objects.get_or_create(
            department=department, code="LIN-CNC", defaults={"name": "Linha CNC"}
        )

        assets = {}
        for code, name, status in [
            ("PAT-1001", "Torno CNC 01", Asset.Status.OPERANDO),
            ("PAT-1002", "Fresadora Universal", Asset.Status.EM_MANUTENCAO),
            ("PAT-1003", "Compressor de Ar", Asset.Status.OPERANDO),
        ]:
            asset, _ = Asset.objects.get_or_create(
                plant_unit=unit,
                code=code,
                defaults={
                    "name": name,
                    "line": line,
                    "operational_status": status,
                    "asset_type": "equipamento",
                },
            )
            assets[code] = asset

        sub, _ = Asset.objects.get_or_create(
            plant_unit=unit,
            code="PAT-1001-MOTOR",
            defaults={
                "name": "Motor principal",
                "line": line,
                "parent": assets["PAT-1001"],
                "asset_type": "componente",
            },
        )

        if not MaintenanceOrder.objects.exists():
            today = timezone.localdate()
            overdue = create_request(
                asset=assets["PAT-1002"],
                description="Fusos com folga e ruído excessivo durante o corte.",
                priority=MaintenanceOrder.Priority.ALTA,
                user=users["operador"],
            )
            transition(
                overdue,
                MaintenanceOrder.Status.ABERTA,
                users["analista_manutencao"],
                due_date=today - timedelta(days=2),
            )
            assign(overdue, users["manutencao"], users["analista_manutencao"])

            soon = create_request(
                asset=sub,
                description="Motor principal aquecendo acima do normal.",
                priority=MaintenanceOrder.Priority.CRITICA,
                user=users["operador"],
            )
            transition(
                soon,
                MaintenanceOrder.Status.ABERTA,
                users["analista_manutencao"],
                due_date=today + timedelta(days=4),
            )

            future = create_request(
                asset=assets["PAT-1001"],
                description="Troca preventiva do fluido de corte.",
                priority=MaintenanceOrder.Priority.MEDIA,
                user=users["operador"],
            )
            transition(
                future,
                MaintenanceOrder.Status.ABERTA,
                users["analista_manutencao"],
                due_date=today + timedelta(days=15),
            )

            done = create_request(
                asset=assets["PAT-1003"],
                description="Substituição do filtro de ar.",
                priority=MaintenanceOrder.Priority.BAIXA,
                user=users["operador"],
            )
            transition(
                done,
                MaintenanceOrder.Status.ABERTA,
                users["analista_manutencao"],
                due_date=today - timedelta(days=1),
            )
            transition(done, MaintenanceOrder.Status.EM_EXECUCAO, users["manutencao"])
            transition(
                done,
                MaintenanceOrder.Status.ENCERRADA,
                users["manutencao"],
                executed_service="Filtro substituído e sistema testado.",
                hours_worked=1.5,
                materials="Filtro de ar modelo FA-220",
            )

        source, _ = TelemetrySource.objects.get_or_create(
            asset=assets["PAT-1003"],
            defaults={
                "topic": "senai/linha-cnc/compressor",
                "expected_variables": ["pressao", "temperatura", "motor.rpm"],
                "inactivity_limit_minutes": 30,
                "description": "Compressor monitorado por gateway IIoT.",
            },
        )
        if not source.messages.exists():
            now = timezone.now()
            for index in range(12):
                sample = {
                    "pressao": round(6.8 + index * 0.02, 2),
                    "temperatura": round(68 + index * 0.4, 1),
                    "motor": {"rpm": 1750 + index * 3},
                    "gateway": {"rssi": -58, "firmware": "2.3.1"},
                }
                TelemetryMessage.objects.create(
                    source=source,
                    topic=source.topic,
                    received_at=now - timedelta(minutes=55 - index * 5),
                    payload=sample,
                    raw_payload=json.dumps(sample),
                    status=TelemetryMessage.Status.ACCEPTED,
                )

        self.stdout.write(self.style.SUCCESS("Ambiente de demonstração pronto."))
        self.stdout.write("Usuários (senha entre parênteses):")
        for email, password, role, *_ in DEMO_USERS:
            self.stdout.write(f"  {email} ({password}) - {role}")
