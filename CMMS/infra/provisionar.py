"""Provisiona o CMMS na Azure e faz o primeiro deploy.

Cria (ou reaproveita) um Resource Group, um App Service Plan Linux e UM Web App
que serve a API, o MCP e o frontend na mesma origem: sem CORS a configurar.
O banco é SQLite no disco persistente do App Service (/home/data).

Se uma região ou SKU não tiver cota/permissão, tenta a próxima combinação.
Cada chamada ao Azure tem tempo limite, então o script não fica travado.

Uso (na pasta CMMS, com 'az login' feito):
    macOS/Linux:  python3 infra/provisionar.py
    Windows:      py infra\\provisionar.py

Opções úteis:
    --regioes brazilsouth,eastus2     ordem das regiões a tentar
    --skus B1,F1                      ordem dos planos (B1 ~US$13/mês com Always On; F1 grátis)
    --admin-email voce@escola.br      login do administrador criado no primeiro start
    --sem-deploy                      só cria a infraestrutura
"""

from __future__ import annotations

import argparse
import secrets
import string
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from azure_comum import (  # noqa: E402
    ERROS_FATAIS,
    ERROS_TROCAR_REGIAO,
    aguardar_saude,
    az,
    az_json,
    carregar_estado,
    falhar,
    gerar_pacote,
    info,
    publicar,
    resumo_erro,
    salvar_estado,
    titulo,
    verificar_login,
)

REGIOES_PADRAO = (
    "brazilsouth,eastus2,eastus,centralus,southcentralus,westus2,westus3,"
    "canadacentral,northeurope,westeurope"
)
RUNTIMES = ("PYTHON:3.13", "PYTHON:3.12")


def sufixo_novo() -> str:
    return "".join(secrets.choice(string.ascii_lowercase + string.digits) for _ in range(6))


def senha_nova() -> str:
    return secrets.token_urlsafe(14)


def classificar(erro: str) -> str:
    if any(chave in erro for chave in ERROS_FATAIS):
        return "fatal"
    if "already exists" in erro:  # nome de Web App é global na Azure
        return "nome"
    if any(chave in erro for chave in ERROS_TROCAR_REGIAO):
        return "trocar"
    return "trocar"  # na dúvida, tenta outra combinação em vez de parar


def garantir_grupo(estado: dict, regioes: list[str]) -> None:
    titulo("Resource Group")
    grupo = estado["resource_group"]
    existe, _ = az_json("group", "show", "--name", grupo, timeout=60)
    if existe:
        info(f"Reaproveitando {grupo} ({existe.get('location')})")
        return
    for regiao in regioes:
        codigo, _, erro = az("group", "create", "--name", grupo, "--location", regiao, timeout=120)
        if codigo == 0:
            info(f"Criado {grupo} em {regiao}")
            return
        if classificar(erro) == "fatal":
            falhar("Sem permissão para criar Resource Group: " + resumo_erro(erro))
        info(f"{regiao}: não foi possível criar o grupo ({resumo_erro(erro)}); próxima região…")
    falhar("Nenhuma região aceitou o Resource Group. Confira as políticas da assinatura.")


def criar_app(estado: dict, regioes: list[str], skus: list[str]) -> None:
    """Tenta região x SKU até um plano + Web App funcionarem."""

    titulo("App Service (plano + Web App)")
    grupo = estado["resource_group"]
    if estado.get("app_name"):
        app, _ = az_json("webapp", "show", "-g", grupo, "-n", estado["app_name"], timeout=60)
        if app:
            info(f"Reaproveitando {estado['app_name']} ({app.get('location')})")
            return
        info("O Web App registrado não existe mais; criando de novo.")

    falhas = []
    for regiao in regioes:
        for sku in skus:
            plano = f"cmms-plan-{sku.lower()}-{regiao}-{estado['suffix']}"
            info(f"Tentando {sku} em {regiao}…")
            codigo, _, erro = az(
                "appservice", "plan", "create",
                "-g", grupo, "-n", plano,
                "--location", regiao, "--sku", sku, "--is-linux",
                timeout=180,
            )  # fmt: skip
            if codigo != 0:
                tipo = classificar(erro)
                if tipo == "fatal":
                    falhar("Sem permissão para criar o App Service Plan: " + resumo_erro(erro))
                falhas.append(f"{sku}/{regiao}: {resumo_erro(erro)}")
                info(f"  recusado: {resumo_erro(erro)}")
                if codigo == 124:
                    # Cortamos a espera, mas a Azure pode concluir a criação sozinha:
                    # tenta remover para não sobrar um plano pago esquecido.
                    apagado, _, _ = az(
                        "appservice", "plan", "delete", "-g", grupo, "-n", plano, "--yes",
                        timeout=90,
                    )  # fmt: skip
                    if apagado != 0:
                        estado.setdefault("planos_a_conferir", []).append(plano)
                        salvar_estado(estado)
                continue

            for _tentativa_nome in range(3):
                nome = f"cmms-{estado['suffix']}"
                criado = False
                for runtime in RUNTIMES:
                    codigo, _, erro = az(
                        "webapp", "create",
                        "-g", grupo, "-p", plano, "-n", nome,
                        "--runtime", runtime,
                        timeout=240,
                    )  # fmt: skip
                    if codigo == 0:
                        criado = True
                        break
                    if "runtime" not in erro.lower():
                        break  # erro não é de versão do Python: não adianta outro runtime
                if criado:
                    estado.update(
                        app_name=nome, plan_name=plano, location=regiao, sku=sku, runtime=runtime
                    )
                    salvar_estado(estado)
                    info(f"Criado {nome}: {sku} em {regiao}, {runtime}")
                    return
                if classificar(erro) == "nome":
                    estado["suffix"] = sufixo_novo()  # nome global já usado: troca o sufixo
                    salvar_estado(estado)
                    continue
                break
            falhas.append(f"Web App em {sku}/{regiao}: {resumo_erro(erro)}")
            info(f"  Web App recusado: {resumo_erro(erro)}; removendo o plano vazio…")
            az("appservice", "plan", "delete", "-g", grupo, "-n", plano, "--yes", timeout=180)

    print("\nNenhuma combinação funcionou. Motivos:")
    for linha in falhas:
        print("  -", linha)
    falhar(
        "Sem cota de App Service nas regiões tentadas. Peça cota em https://aka.ms/azure-quota "
        "(Provider: App Service) ou rode com outras --regioes."
    )


def configurar(estado: dict) -> None:
    titulo("Configurando o Web App")
    grupo, app = estado["resource_group"], estado["app_name"]
    url = f"https://{app}.azurewebsites.net"
    estado["url"] = url
    settings = {
        "DEBUG": "false",
        "SECRET_KEY": estado["secret_key"],
        # Ambiente educacional: tudo liberado para não haver bloqueio de host/CORS.
        "ALLOWED_HOSTS": "*",
        "CORS_ALLOW_ALL_ORIGINS": "true",
        "CSRF_TRUSTED_ORIGINS": f"{url},https://*.azurewebsites.net,http://localhost:5173",
        "DATABASE_URL": "sqlite:////home/data/cmms.sqlite3",
        "DJANGO_SUPERUSER_EMAIL": estado["admin_email"],
        "DJANGO_SUPERUSER_PASSWORD": estado["admin_password"],
        "MQTT_WORKER_ENABLED": "true",
        "TELEMETRY_INACTIVITY_MINUTES": "30",
        "SCM_DO_BUILD_DURING_DEPLOYMENT": "true",
        "WEBSITES_PORT": "8000",
        "WEBSITES_CONTAINER_START_TIME_LIMIT": "1200",
        "WEBSITES_ENABLE_APP_SERVICE_STORAGE": "true",
        "PYTHONUNBUFFERED": "1",
        "LOG_LEVEL": "INFO",
    }
    pares = [f"{chave}={valor}" for chave, valor in settings.items()]
    codigo, _, erro = az(
        "webapp", "config", "appsettings", "set", "-g", grupo, "-n", app, "--settings", *pares,
        timeout=180,
    )  # fmt: skip
    if codigo != 0:
        falhar("Não foi possível gravar as App Settings: " + resumo_erro(erro))
    extras = ["--always-on", "true"] if estado["sku"] != "F1" else []
    codigo, _, erro = az(
        "webapp", "config", "set", "-g", grupo, "-n", app,
        "--startup-file", "bash scripts/startup.sh", "--ftps-state", "Disabled", *extras,
        timeout=180,
    )  # fmt: skip
    if codigo != 0:
        falhar("Não foi possível definir o comando de inicialização: " + resumo_erro(erro))
    # Logs do container acessíveis por 'az webapp log tail'.
    az("webapp", "log", "config", "-g", grupo, "-n", app,
       "--docker-container-logging", "filesystem", timeout=120)  # fmt: skip
    salvar_estado(estado)
    info(f"URL: {url}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Provisiona o CMMS na Azure.")
    parser.add_argument("--regioes", default=REGIOES_PADRAO)
    parser.add_argument("--skus", default="B1,F1")
    parser.add_argument("--grupo", help="Nome do Resource Group (padrão: cmms-rg-<sufixo>)")
    parser.add_argument("--admin-email", default=None)
    parser.add_argument("--sem-deploy", action="store_true")
    args = parser.parse_args()
    regioes = [r.strip() for r in args.regioes.split(",") if r.strip()]
    skus = [s.strip().upper() for s in args.skus.split(",") if s.strip()]

    titulo("Sessão do Azure CLI")
    verificar_login()

    estado = carregar_estado()
    estado.setdefault("suffix", sufixo_novo())
    estado.setdefault("resource_group", args.grupo or f"cmms-rg-{estado['suffix']}")
    estado.setdefault("secret_key", secrets.token_urlsafe(48))
    estado.setdefault("admin_email", args.admin_email or "admin@cmms.local")
    estado.setdefault("admin_password", senha_nova())
    salvar_estado(estado)

    az("provider", "register", "--namespace", "Microsoft.Web", timeout=60)
    garantir_grupo(estado, regioes)
    criar_app(estado, regioes, skus)
    configurar(estado)

    if not args.sem_deploy:
        pacote = gerar_pacote()
        publicar(estado["resource_group"], estado["app_name"], pacote)
        saudavel = aguardar_saude(estado["url"])
    else:
        saudavel = None

    titulo("Pronto")
    info(f"CMMS:            {estado['url']}")
    info(f"Login:           {estado['admin_email']}")
    info(f"Senha:           {estado['admin_password']}")
    info(f"Plano/Região:    {estado['sku']} em {estado['location']}")
    info(f"Resource Group:  {estado['resource_group']}")
    info(f"Web App:         {estado['app_name']}  (use na pipeline: webAppName)")
    info("Credenciais salvas em CMMS/.azure/cmms-azure.json (fora do git).")
    if estado["sku"] == "F1":
        info("F1 dorme após ~20 min sem acesso e tem 60 min de CPU/dia: o worker MQTT")
        info("para junto. Para a aula inteira no ar, use --skus B1.")
    for plano in estado.get("planos_a_conferir", []):
        info(f"Atenção: confira se sobrou o plano '{plano}' (criação interrompida). Para remover:")
        info(f"  az appservice plan delete -g {estado['resource_group']} -n {plano} --yes")
    if saudavel is False:
        info("A aplicação ainda não respondeu. Veja os logs com:")
        info(f"  az webapp log tail -g {estado['resource_group']} -n {estado['app_name']}")
        sys.exit(2)
    info(f"Para apagar tudo: az group delete -n {estado['resource_group']} --yes --no-wait")


if __name__ == "__main__":
    main()
