import json, os, socket, subprocess, time
from pathlib import Path

try:
    import ctypes
except Exception:
    ctypes = None

try:
    from dotenv import load_dotenv
except Exception:
    load_dotenv = None

# Diretorio do projeto - deduzido automaticamente do local deste arquivo
JARVIS_DIR = Path(__file__).resolve().parent
PYTHON_EXE = JARVIS_DIR / ".venv" / "Scripts" / "pythonw.exe"
PYTHON_EXE_FALLBACK = JARVIS_DIR / ".venv" / "Scripts" / "python.exe"
PROVIDERS_FILE = JARVIS_DIR / "providers.json"
LOG_FILE = JARVIS_DIR / "orquestrador.log"


def _log(msg: str) -> None:
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    try:
        print(line, flush=True)
    except Exception:
        pass
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with LOG_FILE.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except Exception:
        pass


def check_internet() -> bool:
    try:
        socket.create_connection(("8.8.8.8", 53), timeout=2)
        return True
    except OSError:
        return False


def _load_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _is_placeholder_key(value: str) -> bool:
    v = (value or "").strip().upper()
    return (not v) or (
        "SUA_CHAVE" in v
        or "YOUR_API_KEY" in v
        or "API_KEY_HERE" in v
        or "SEU_TOKEN" in v
        or "..." in v
    )


def sync_providers(has_internet: bool) -> None:
    """Escolhe provider por conectividade: Gemini (online) / Hermes local (offline)."""
    current = _load_json(PROVIDERS_FILE)
    providers = []
    if isinstance(current, dict) and isinstance(current.get("providers"), list):
        providers = [p for p in current["providers"] if isinstance(p, dict)]
    elif isinstance(current, list):
        providers = [p for p in current if isinstance(p, dict)]

    gemini_existing = None
    local_existing = None
    extras = []
    for p in providers:
        name = str(p.get("name", "")).strip().lower()
        if name == "gemini":
            key = str(p.get("api_key", "")).strip()
            if not _is_placeholder_key(key):
                gemini_existing = p
            continue
        if name == "gemma_local":
            local_existing = p
            continue
        extras.append(p)

    local = local_existing or {
        "name": "gemma_local",
        "base_url": "http://localhost:11434/v1",
        "api_key": "ollama",
        "model": "hermes3",
        "codegen_model": "hermes3",
        "tools": True,
    }
    local["name"] = "gemma_local"
    local["base_url"] = local.get("base_url") or "http://localhost:11434/v1"
    local["api_key"] = local.get("api_key") or "ollama"
    local["model"] = local.get("model") or "hermes3"
    local["codegen_model"] = local.get("codegen_model") or local["model"]
    local["tools"] = bool(local.get("tools", True))

    env_key = (os.getenv("GEMINI_API_KEY", "") or "").strip()
    existing_key = str((gemini_existing or {}).get("api_key", "") or "").strip()
    key = env_key if (env_key and not _is_placeholder_key(env_key)) else (existing_key if not _is_placeholder_key(existing_key) else "")
    gemini = None
    if key:
        gemini = gemini_existing or {}
        gemini["name"] = "gemini"
        gemini["base_url"] = (os.getenv("GEMINI_BASE_URL", gemini.get("base_url", "https://generativelanguage.googleapis.com/v1beta/openai/")) or "").strip() or "https://generativelanguage.googleapis.com/v1beta/openai/"
        gemini["api_key"] = key
        gemini["model"] = (os.getenv("GEMINI_MODEL", gemini.get("model", "gemini-2.5-pro")) or "gemini-2.5-pro").strip()
        gemini["codegen_model"] = (os.getenv("GEMINI_CODEGEN_MODEL", gemini.get("codegen_model", gemini["model"])) or gemini["model"]).strip()
        gemini["tools"] = True

    ordered = []
    if has_internet and gemini:
        ordered = [gemini, local]  # online: Gemini primeiro, Hermes fallback
        mode = "ONLINE -> Gemini (principal) + Hermes (fallback)"
    else:
        ordered = [local]          # offline: Hermes local
        if gemini:
            ordered.append(gemini) # mantém gemini como fallback se voltar rede depois? não necessário, mas inofensivo
        mode = "OFFLINE -> Hermes local"

    for p in extras:
        if p not in ordered:
            ordered.append(p)

    try:
        PROVIDERS_FILE.write_text(json.dumps({"providers": ordered}, indent=2, ensure_ascii=False), encoding="utf-8")
        _log(f"Providers sincronizados ({mode}).")
    except Exception as exc:
        _log(f"Falha ao salvar providers.json: {exc}")


def _python_exe() -> Path:
    if PYTHON_EXE.exists():
        return PYTHON_EXE
    if PYTHON_EXE_FALLBACK.exists():
        return PYTHON_EXE_FALLBACK
    return Path(os.getenv("PYTHON", "python"))


_SINGLE_INSTANCE_HANDLE = None


def _acquire_single_instance(name: str = "Local\\JarvisOrquestradorMutex") -> bool:
    """Evita duas instancias do orquestrador ao mesmo tempo (Windows)."""
    global _SINGLE_INSTANCE_HANDLE
    if os.name != "nt" or ctypes is None:
        return True
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        handle = kernel32.CreateMutexW(None, False, name)
        _SINGLE_INSTANCE_HANDLE = handle
        err = ctypes.get_last_error()
        if not handle:
            return True
        # ERROR_ALREADY_EXISTS = 183
        if err == 183:
            return False
        return True
    except Exception:
        return True


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        if os.name == "nt" and ctypes is not None:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
            if h:
                kernel32.CloseHandle(h)
                return True
            return False
        os.kill(pid, 0)
        return True
    except Exception:
        return False


def _acquire_lockfile(path: Path) -> bool:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.write(fd, str(os.getpid()).encode("utf-8", errors="ignore"))
        os.close(fd)
        return True
    except FileExistsError:
        try:
            old_pid = int(path.read_text(encoding="utf-8", errors="ignore").strip() or "0")
        except Exception:
            old_pid = 0
        if _pid_alive(old_pid):
            return False
        try:
            path.unlink(missing_ok=True)
            fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode("utf-8", errors="ignore"))
            os.close(fd)
            return True
        except Exception:
            return False
    except Exception:
        return True


def main() -> None:
    if load_dotenv is not None:
        try:
            load_dotenv(JARVIS_DIR / ".env")
        except Exception:
            pass
    if not _acquire_single_instance() or not _acquire_lockfile(JARVIS_DIR / ".orquestrador.lock"):
        _log("Outra instancia do orquestrador ja esta rodando. Saindo.")
        return
    _log("Orquestrador Jarvis iniciado (modo hibrido online/offline).")
    while True:
        try:
            internet = check_internet()
            _log(f"Internet detectada: {internet}")
            sync_providers(internet)

            exe = _python_exe()
            cmd = [str(exe), "main.py", "--gui"]
            _log(f"Iniciando: {' '.join(cmd)}")
            proc = subprocess.Popen(cmd, cwd=str(JARVIS_DIR))
            code = proc.wait()
            _log(f"Jarvis encerrou (code={code}). Reiniciando em 5s...")
        except KeyboardInterrupt:
            _log("Orquestrador interrompido pelo usuario.")
            break
        except Exception as exc:
            _log(f"Erro no orquestrador: {exc}. Reiniciando em 5s...")
        time.sleep(5)


if __name__ == "__main__":
    main()
