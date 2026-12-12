"""Funções compartilhadas pelos scripts de provisão e de deploy do CMMS na Azure.

Só biblioteca padrão do Python: roda igual no macOS e no Windows, usando a
sessão já logada do Azure CLI (``az login``).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

# Console do Windows redirecionado para arquivo não quebra com acentos.
for _fluxo in (sys.stdout, sys.stderr):
    try:
        _fluxo.reconfigure(errors="replace")
    except (AttributeError, ValueError):
        pass

ROOT = Path(__file__).resolve().parents[1]  # pasta CMMS
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
STATE_FILE = ROOT / ".azure" / "cmms-azure.json"  # .azure/ está no .gitignore
BUILD_DIR = ROOT / ".azure" / "build"

# Erros que significam "esta região/SKU não serve agora": tentar a próxima.
ERROS_TROCAR_REGIAO = (
    "SubscriptionIsOverQuotaForSku",
    "quota",
    "Quota",
    "RequestDisallowedByPolicy",
    "RequestDisallowedByAzure",
    "LocationNotAvailableForResourceType",
    "NoRegisteredProviderFound",
    "is not available",
    "not available in",
    "No available instances",
    "capacity",
    "ServerFarmCreationNotAllowed",
    "Free tier",
    "free tier",
    "tempo esgotado",
)
# Erros que não se resolvem trocando de região.
ERROS_FATAIS = ("AuthorizationFailed", "InvalidAuthenticationToken", "az login")


def titulo(texto: str) -> None:
    print(f"\n=== {texto} ===", flush=True)


def info(texto: str) -> None:
    print(f"  {texto}", flush=True)


def falhar(texto: str) -> None:
    print(f"\n[ERRO] {texto}", flush=True)
    sys.exit(1)


def resumo_erro(texto: str) -> str:
    linhas = [linha.strip() for linha in texto.splitlines() if linha.strip()]
    for linha in linhas:
        if "ERROR" in linha or "Code" in linha or "error" in linha:
            return linha[:300]
    return (linhas[-1] if linhas else "erro desconhecido")[:300]


def _executavel(nome: str) -> str:
    caminho = shutil.which(nome) or shutil.which(f"{nome}.cmd") or shutil.which(f"{nome}.exe")
    if not caminho:
        falhar(f"Não encontrei o comando '{nome}' no PATH.")
    return caminho


def az(*args: str, timeout: int = 300) -> tuple[int, str, str]:
    """Executa o Azure CLI com limite de tempo. Nunca trava o script."""

    comando = [_executavel("az"), *args, "--only-show-errors"]
    # Opcional: CMMS_AZ_TIMEOUT_MAX encurta todos os limites (útil em testes).
    timeout = min(timeout, int(os.environ.get("CMMS_AZ_TIMEOUT_MAX", timeout)))
    try:
        resultado = subprocess.run(
            comando,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return 124, "", f"tempo esgotado após {timeout}s"
    return resultado.returncode, resultado.stdout.strip(), resultado.stderr.strip()


def az_json(*args: str, timeout: int = 300):  # noqa: ANN201
    codigo, saida, erro = az(*args, "-o", "json", timeout=timeout)
    if codigo != 0:
        return None, erro
    try:
        return json.loads(saida) if saida else {}, ""
    except json.JSONDecodeError:
        return None, saida


def rodar(comando: list[str], pasta: Path, timeout: int = 900) -> None:
    """Executa uv/npm mostrando a saída; aborta com mensagem clara se falhar."""

    executavel = _executavel(comando[0])
    try:
        resultado = subprocess.run([executavel, *comando[1:]], cwd=pasta, timeout=timeout)
    except subprocess.TimeoutExpired:
        falhar(f"'{' '.join(comando)}' passou de {timeout}s.")
    if resultado.returncode != 0:
        falhar(f"'{' '.join(comando)}' falhou em {pasta}.")


def carregar_estado() -> dict:
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {}


def salvar_estado(estado: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(estado, indent=2, ensure_ascii=False), encoding="utf-8")
    try:
        os.chmod(STATE_FILE, 0o600)
    except OSError:
        pass


def verificar_login() -> dict:
    conta, erro = az_json("account", "show", timeout=60)
    if conta is None:
        falhar("Azure CLI sem sessão. Rode 'az login' e tente de novo.\n" + resumo_erro(erro))
    info(f"Assinatura: {conta.get('name')} ({conta.get('id')})")
    info(f"Usuário: {conta.get('user', {}).get('name')}")
    return conta


# ------------------------------------------------------------------ pacote
IGNORAR_PASTAS = {
    ".venv",
    "__pycache__",
    "staticfiles",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    "tests",
    "node_modules",
}
IGNORAR_ARQUIVOS = {"db.sqlite3", ".env", ".DS_Store"}


def _adicionar_pasta(arquivo: zipfile.ZipFile, origem: Path, destino: str) -> int:
    total = 0
    for caminho in sorted(origem.rglob("*")):
        relativo = caminho.relative_to(origem)
        if any(parte in IGNORAR_PASTAS for parte in relativo.parts):
            continue
        if caminho.is_dir() or caminho.name in IGNORAR_ARQUIVOS or caminho.suffix == ".pyc":
            continue
        # Barras "/" sempre: zip gerado no Windows precisa abrir no Linux da Azure.
        arquivo.write(caminho, f"{destino}/{relativo.as_posix()}")
        total += 1
    return total


def gerar_pacote(saida: Path | None = None, instalar_frontend: bool = True) -> Path:
    """Gera o zip único: backend + frontend compilado + startup + requirements."""

    titulo("Empacotando backend e frontend")
    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    requisitos = BUILD_DIR / "requirements.txt"
    info("Exportando dependências do backend (uv export)…")
    executavel = _executavel("uv")
    resultado = subprocess.run(
        [
            executavel,
            "export",
            "--frozen",
            "--no-dev",
            "--no-hashes",
            "--no-emit-project",
            "--format",
            "requirements-txt",
        ],
        cwd=BACKEND,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=300,
    )
    if resultado.returncode != 0:
        falhar("uv export falhou:\n" + resultado.stderr)
    requisitos.write_text(resultado.stdout, encoding="utf-8")

    if instalar_frontend and not (FRONTEND / "node_modules").exists():
        info("Instalando dependências do frontend (npm ci)…")
        rodar(["npm", "ci", "--no-audit", "--no-fund"], FRONTEND)
    info("Compilando o frontend (npm run build)…")
    rodar(["npm", "run", "build"], FRONTEND)
    if not (FRONTEND / "dist" / "index.html").exists():
        falhar("O build do frontend não gerou frontend/dist/index.html.")

    destino = saida or BUILD_DIR / "cmms-app.zip"
    destino.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as arquivo:
        arquivo.write(requisitos, "requirements.txt")
        # Finais de linha LF: um startup.sh com CRLF (checkout no Windows) não roda no Linux.
        startup = (ROOT / "scripts" / "startup.sh").read_bytes().replace(b"\r\n", b"\n")
        arquivo.writestr("scripts/startup.sh", startup)
        n_back = _adicionar_pasta(arquivo, BACKEND, "backend")
        n_front = _adicionar_pasta(arquivo, FRONTEND / "dist", "frontend/dist")
    tamanho = destino.stat().st_size / 1024 / 1024
    info(f"Pacote: {destino} ({tamanho:.1f} MB, {n_back} arquivos do backend, {n_front} do frontend)")
    return destino


# ------------------------------------------------------------------ deploy
def publicar(grupo: str, app: str, pacote: Path) -> None:
    titulo(f"Publicando em {app}")
    info("Enviando o pacote; a Azure instala as dependências Python (pode levar 3–8 min)…")
    codigo, _, erro = az(
        "webapp",
        "deploy",
        "--resource-group",
        grupo,
        "--name",
        app,
        "--src-path",
        str(pacote),
        "--type",
        "zip",
        "--clean",
        "true",
        "--restart",
        "true",
        "--track-status",
        "false",
        timeout=1500,
    )
    if codigo != 0:
        if "tempo esgotado" in erro:
            info("O envio passou do tempo limite; conferindo se a aplicação subiu mesmo assim…")
        else:
            falhar(
                "Falha no envio do pacote: " + resumo_erro(erro) + "\n"
                f"Logs: az webapp log tail -g {grupo} -n {app}"
            )


def aguardar_saude(url: str, limite_s: int = 900) -> bool:
    """Espera /api/v1/health responder. O primeiro start no F1 pode ser lento."""

    titulo("Aguardando a aplicação responder")
    alvo = url.rstrip("/") + "/api/v1/health"
    inicio = time.time()
    tentativa = 0
    while time.time() - inicio < limite_s:
        tentativa += 1
        try:
            with urllib.request.urlopen(alvo, timeout=30) as resposta:  # noqa: S310
                corpo = resposta.read().decode("utf-8", "replace")
                if resposta.status == 200 and '"ok"' in corpo:
                    info(f"Saudável após {int(time.time() - inicio)}s: {alvo}")
                    return True
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as exc:
            motivo = getattr(exc, "code", None) or type(exc).__name__
            if tentativa % 3 == 1:
                info(f"ainda iniciando ({motivo}), {int(time.time() - inicio)}s…")
        time.sleep(15)
    return False
