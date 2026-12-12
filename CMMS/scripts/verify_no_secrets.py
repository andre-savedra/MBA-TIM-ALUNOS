#!/usr/bin/env python3
"""Falha se encontrar credenciais com aparência real versionadas.

Uso: python scripts/verify_no_secrets.py [raiz]
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

SKIP_DIRS = {
    ".git",
    ".venv",
    "node_modules",
    "dist",
    "staticfiles",
    ".uv-cache",
    ".npm-cache",
    ".azure",
    ".azure-cli",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    "coverage",
    ".mypy_cache",
    ".tools",
    ".tmp",
    ".edge-profile",
}

SKIP_FILES = {".env", ".env.local", ".env.production", "package-lock.json"}

ALLOWED_MARKERS = (
    "troque",
    "replace",
    "example",
    "dev-only",
    "ci-only",
    "test-only",
    "chave-em-producao",
    "<",
    "xxxx",
)

PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("Chave AWS", re.compile(r"AKIA[0-9A-Z]{16}")),
    (
        "Chave privada",
        re.compile(r"-----BEGIN (?:RSA |OPENSSH |EC |DSA )?PRIVATE KEY-----"),
    ),
    (
        "URL de banco com senha",
        re.compile(r"postgres(?:ql)?://[^\s:@/]+:[^\s@/]{8,}@"),
    ),
    (
        "Atribuição de segredo",
        re.compile(
            r"(?i)\b(?:secret_key|client_secret|api_key|apikey|password|mqtt_password)"
            r"\s*[:=]\s*[\"']([^\"']{12,})[\"']"
        ),
    ),
    (
        "Segredo em variável de ambiente",
        re.compile(
            r"(?m)^\s*(?:SECRET_KEY|POWERBI_CLIENT_SECRET|MQTT_PASSWORD|API_KEY)"
            r"[ \t]*=[ \t]*([A-Za-z0-9_\-+/=]{20,})[ \t]*$"
        ),
    ),
    (
        "Token JWT versionado",
        re.compile(r"eyJhbGciOi[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}\."),
    ),
]

TEXT_SUFFIXES = {
    ".py",
    ".ts",
    ".js",
    ".vue",
    ".json",
    ".yml",
    ".yaml",
    ".md",
    ".txt",
    ".sh",
    ".toml",
    ".ini",
    ".cfg",
    ".env",
    ".example",
}


def is_candidate(path: Path) -> bool:
    if path.name in SKIP_FILES:
        return False
    if any(part in SKIP_DIRS for part in path.parts):
        return False
    if path.is_symlink() or not path.is_file():
        return False
    if path.stat().st_size > 1_500_000:
        return False
    return path.suffix in TEXT_SUFFIXES or path.name.startswith(".env")


def main() -> int:
    root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path.cwd()
    findings: list[str] = []
    scanned = 0
    for path in root.rglob("*"):
        if not is_candidate(path):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        scanned += 1
        for label, pattern in PATTERNS:
            for match in pattern.finditer(text):
                value = match.group(1) if match.groups() else match.group(0)
                if any(marker in value.lower() for marker in ALLOWED_MARKERS):
                    continue
                line = text.count("\n", 0, match.start()) + 1
                findings.append(f"{path.relative_to(root)}:{line}: {label}")

    if findings:
        print("Credenciais em potencial encontradas:", file=sys.stderr)
        for finding in findings:
            print(f"  - {finding}", file=sys.stderr)
        return 1
    print(f"OK: nenhum segredo aparente em {scanned} arquivos verificados.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
