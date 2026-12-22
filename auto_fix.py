"""Auto-correção de código via IA (self-healing) para o Jarvis.

Quando o Jarvis encerra com um Traceback Python, este módulo:
  1. Identifica o arquivo do projeto responsável pelo erro
  2. Envia o traceback + código ao provedor de IA configurado
  3. Valida o código devolvido com compile() (sem executar)
  4. Faz backup do arquivo original antes de sobrescrever
  5. Reinicia o Jarvis (até MAX_ATTEMPTS vezes)

SEGURANÇA:
  - Nunca edita arquivos de credenciais/configuração sensível
  - Nunca edita arquivos fora da pasta do projeto
  - Limite de tentativas para evitar loops e gasto de cota
  - Toda alteração é registrada em log e backup
"""

import json
import os
import re
import shutil
import subprocess
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

import config

BASE_DIR = Path(__file__).resolve().parent
BACKUP_DIR = BASE_DIR / ".auto_fix_backups"
LOG_FILE = BASE_DIR / "auto_fix.log"

MAX_ATTEMPTS = 2          # máximo de correções automáticas por ciclo
MAX_FILE_CHARS = 60000    # limite de código enviado à IA
MAX_RESPONSE_CHARS = 120000
QUOTA_BACKOFF = 120       # segundos de espera quando a cota da IA acabar

# Sinalizado quando todos os provedores pagos estiverem sem cota
QUOTA_EXHAUSTED = False

# Arquivos que a IA NUNCA pode alterar
PROTECTED_NAMES = {
    ".env",
    ".env.example",
    "providers.json",
    "providers.json.example",
    "credentials.json",
    "token.json",
    "google_access_summary.txt",
    "auto_fix.py",
    "config.py",
    "orquestrador.py",
    ".gitignore",
    "memory.json",
    "reminders.json",
}


def _log(msg: str) -> None:
    line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] [AUTO_FIX] {msg}"
    print(line, flush=True)
    try:
        with LOG_FILE.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except Exception:
        pass


def _enabled() -> bool:
    raw = os.getenv("JARVIS_AUTO_FIX", "1").strip().lower()
    return raw in ("1", "true", "yes", "on")


def _extract_source_file(stderr: str) -> Path | None:
    """Encontra o último arquivo do projeto citado no traceback."""
    pattern = re.compile(r'File\s+"([^"]+\.py)",\s+line\s+(\d+)')
    candidates = []
    for match in pattern.finditer(stderr or ""):
        raw_path, line_no = match.group(1), int(match.group(2))
        try:
            path = Path(raw_path).resolve()
        except Exception:
            continue
        if BASE_DIR not in path.parents and path != BASE_DIR:
            continue
        if path.name in PROTECTED_NAMES:
            continue
        if not path.exists() or not path.is_file():
            continue
        candidates.append((path, line_no))
    return candidates[-1][0] if candidates else None


def _is_provider_error(stderr: str) -> bool:
    """Erros de API/rede já são tratados pelo brain.py — não são bugs de código."""
    msg = (stderr or "").lower()
    hints = (
        "error code: 400", "error code: 401", "error code: 403",
        "error code: 404", "error code: 429", "apitimeouterror",
        "connectionerror", "readtimeout", "quota", "rate limit",
        "api key not valid", "authentication",
    )
    return any(h in msg for h in hints) and "traceback (most recent call last)" not in msg


def _is_quota_error(exc: Exception) -> bool:
    """True se o erro for cota esgotada / limite de requisições / billing."""
    msg = str(exc).lower()
    return any(h in msg for h in (
        "429", "402", "quota", "resource_exhausted", "insufficient_quota",
        "billing", "rate limit", "too many requests", "exceeded",
    ))


def _ask_ai(source_path: Path, code: str, stderr: str) -> str | None:
    """Pede ao provedor de IA configurado o arquivo completo corrigido.

    Tenta os provedores em ordem (incluindo o modelo local Ollama, que não
    consome cota paga). Se todos falharem por cota, sinaliza QUOTA_EXHAUSTED.
    """
    global QUOTA_EXHAUSTED
    QUOTA_EXHAUSTED = False
    from openai import OpenAI

    providers = list(config.PROVIDERS)
    if not providers:
        _log("Nenhum provedor de IA configurado; não é possível corrigir.")
        return None

    prompt = (
        "Você é um engenheiro de software corrigindo um bug Python no projeto JARVIS.\n"
        "Analise o traceback abaixo e o código do arquivo indicado.\n"
        "Retorne APENAS o arquivo completo corrigido dentro de um único bloco "
        "```python ... ```, sem explicações fora do bloco.\n"
        "Regras obrigatórias:\n"
        "- Faça a menor alteração necessária para corrigir o erro.\n"
        "- Não remova funcionalidades existentes.\n"
        "- Não adicione dependências novas.\n"
        "- Não insira chaves, senhas nem caminhos absolutos de usuário.\n"
        "- Preserve imports, indentação e estilo do arquivo.\n\n"
        f"ARQUIVO: {source_path.relative_to(BASE_DIR)}\n"
        f"TRACEBACK:\n{stderr[-6000:]}\n\n"
        f"CÓDIGO ATUAL:\n{code[:MAX_FILE_CHARS]}\n"
    )

    last_err = None
    quota_only = bool(providers)
    for prov in providers:
        is_local = prov["name"] == "gemma_local" or "localhost" in prov.get("base_url", "")
        try:
            client = OpenAI(
                base_url=prov["base_url"],
                api_key=prov["api_key"],
                timeout=float(getattr(config, "LLM_TIMEOUT", 180.0) or 180.0),
                max_retries=0,
            )
            resp = client.chat.completions.create(
                model=prov["model"],
                messages=[{"role": "user", "content": prompt}],
                temperature=0.1,
            )
            text = (resp.choices[0].message.content or "").strip()
            quota_only = False
            if not text:
                continue
            match = re.search(r"```(?:python|py)?\s*\n(.*?)```", text, re.S | re.I)
            fixed = match.group(1).strip() if match else text
            if len(fixed) > MAX_RESPONSE_CHARS:
                _log(f"Resposta da IA muito grande ({len(fixed)} chars) em {prov['name']}.")
                continue
            return fixed
        except Exception as exc:
            last_err = exc
            if not _is_quota_error(exc) or is_local:
                quota_only = False
            _log(f"Provedor {prov['name']} falhou ao pedir correção: {str(exc)[:160]}")
            continue
    if quota_only:
        QUOTA_EXHAUSTED = True
        _log(
            "Cota de API esgotada em todos os provedores. "
            f"Nenhuma correção automática sera tentada por {QUOTA_BACKOFF}s. "
            "Aguarde a renovação da cota ou configure Ollama local."
        )
    elif last_err:
        _log(f"Todos os provedores falharam: {str(last_err)[:160]}")
    return None


def _validate_syntax(code: str, filename: str) -> bool:
    try:
        compile(code, filename, "exec")
        return True
    except SyntaxError as exc:
        _log(f"Código devolvido pela IA tem erro de sintaxe: {exc}")
        return False


def _backup_and_write(path: Path, code: str) -> Path:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = BACKUP_DIR / f"{stamp}_{path.name}"
    shutil.copy2(path, backup)
    path.write_text(code + "\n", encoding="utf-8")
    return backup


def fix_from_stderr(stderr: str) -> bool:
    """Tenta corrigir o arquivo responsável pelo traceback. Retorna True se corrigiu."""
    if not _enabled():
        return False
    if _is_provider_error(stderr):
        return False
    if "traceback (most recent call last)" not in (stderr or "").lower():
        return False

    path = _extract_source_file(stderr)
    if not path:
        _log("Nenhum arquivo editável do projeto identificado no traceback.")
        return False

    rel = path.relative_to(BASE_DIR)
    if path.name in PROTECTED_NAMES:
        _log(f"Arquivo protegido ({rel}); não sera alterado automaticamente.")
        return False

    try:
        original = path.read_text(encoding="utf-8")
    except Exception as exc:
        _log(f"Não foi possível ler {rel}: {exc}")
        return False

    _log(f"Erro detectado em {rel}. Solicitando correção à IA...")
    fixed = _ask_ai(path, original, stderr)
    if not fixed or fixed.strip() == original.strip():
        _log("IA não retornou uma correção aplicável.")
        return False
    if not _validate_syntax(fixed, str(path)):
        return False

    backup = _backup_and_write(path, fixed)
    _log(f"Correção aplicada em {rel} (backup: {backup.relative_to(BASE_DIR)}).")
    return True


def run_with_autofix(cmd: list[str], cwd: str | Path | None = None) -> int:
    """Executa o Jarvis e, se houver Traceback Python, tenta corrigir e reiniciar."""
    cwd = str(cwd or BASE_DIR)
    attempts = 0
    while True:
        try:
            proc = subprocess.run(
                cmd,
                cwd=cwd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
        except Exception as exc:
            _log(f"Falha ao iniciar processo: {exc}")
            return 1

        if proc.returncode == 0:
            return 0
        if not _enabled():
            return proc.returncode
        if attempts >= MAX_ATTEMPTS:
            return proc.returncode

        stderr = (proc.stderr or "") + "\n" + (proc.stdout or "")
        if fix_from_stderr(stderr):
            attempts += 1
            _log(f"Reiniciando Jarvis após correção (tentativa {attempts}/{MAX_ATTEMPTS})...")
            time.sleep(2)
            continue
        return proc.returncode


if __name__ == "__main__":
    # Uso manual: python auto_fix.py <arquivo_de_log_com_traceback>
    if len(sys.argv) < 2:
        print("Uso: python auto_fix.py <arquivo_com_traceback>")
        sys.exit(1)
    text = Path(sys.argv[1]).read_text(encoding="utf-8", errors="replace")
    print("Correção aplicada:" if fix_from_stderr(text) else "Nenhuma correção aplicada.")
