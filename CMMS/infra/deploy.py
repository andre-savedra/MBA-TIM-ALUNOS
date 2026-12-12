"""Publica uma nova versão do CMMS no Web App já provisionado.

Gera o pacote (backend + frontend compilado), envia com 'az webapp deploy' e
espera a aplicação responder. Use depois de alterar o código.

Uso (na pasta CMMS, com 'az login' feito):
    macOS/Linux:  python3 infra/deploy.py
    Windows:      py infra\\deploy.py

Sem o arquivo .azure/cmms-azure.json (outra máquina), informe o destino:
    python3 infra/deploy.py --grupo cmms-rg-abc123 --app cmms-abc123

Só gerar o zip, sem publicar (usado pela pipeline):
    python3 infra/deploy.py --somente-pacote --saida dist/cmms-app.zip
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from azure_comum import (  # noqa: E402
    aguardar_saude,
    carregar_estado,
    falhar,
    gerar_pacote,
    info,
    publicar,
    titulo,
    verificar_login,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Publica o CMMS no Web App existente.")
    parser.add_argument("--grupo", help="Resource Group (padrão: o do provisionar.py)")
    parser.add_argument("--app", help="Nome do Web App (padrão: o do provisionar.py)")
    parser.add_argument("--somente-pacote", action="store_true", help="Só gera o zip")
    parser.add_argument("--saida", type=Path, help="Caminho do zip gerado")
    args = parser.parse_args()

    if args.somente_pacote:
        gerar_pacote(args.saida.resolve() if args.saida else None)
        return

    estado = carregar_estado()
    grupo = args.grupo or estado.get("resource_group")
    app = args.app or estado.get("app_name")
    if not grupo or not app:
        falhar(
            "Não sei para onde publicar. Rode antes 'infra/provisionar.py' "
            "ou informe --grupo e --app."
        )

    titulo("Sessão do Azure CLI")
    verificar_login()
    pacote = gerar_pacote(args.saida.resolve() if args.saida else None)
    publicar(grupo, app, pacote)
    url = f"https://{app}.azurewebsites.net"
    if aguardar_saude(url):
        titulo("Publicado")
        info(url)
    else:
        info("A aplicação ainda não respondeu. Logs:")
        info(f"  az webapp log tail -g {grupo} -n {app}")
        sys.exit(2)


if __name__ == "__main__":
    main()
