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
    """Mantem os provedores validos configurados, respeitando AI_PROVIDER_ORDER.

    Nunca sobrescreve chaves validas com placeholders nem descarta provedores
    configurados pelo usuario (ex.: NVIDIA principal + Gemini fallback).
    """
    current = _load_json(PROVIDERS_FILE)
    raw = []
    if isinstance(current, dict) and isinstance(current.get("providers"), list):
        raw = [p for p in current["providers"] if isinstance(p, dict)]
    elif isinstance(current, list):
        raw = [p for p in current if isinstance(p, dict)]

    by_name = {}
    for p in raw:
        name = str(p.get("name", "")).strip().lower()
        key = str(p.get("api_key", "")).strip()
        if name and not _is_placeholder_key(key):
            by_name[name] = {**p, "name": name}

    # Chaves do .env tem prioridade (e nao sao placeholder)
    env_map = {
        "nvidia": ("NVIDIA_API_KEY", "NVIDIA_BASE_URL", "NVIDIA_MODEL", "NVIDIA_CODEGEN_MODEL",
                   "https://integrate.api.nvidia.com/v1", "nvidia/nemotron-3.5-lightning-30b-a3b"),
        "gemini": ("GEMINI_API_KEY", "GEMINI_BASE_URL", "GEMINI_MODEL", "GEMINI_CODEGEN_MODEL",
                   "https://generativelanguage.googleapis.com/v1beta/openai/", "gemini-2.5-flash"),
        "groq": ("GROQ_API_KEY", "GROQ_BASE_URL", "GROQ_MODEL", "GROQ_CODEGEN_MODEL",
                 "https://api.groq.com/openai/v1", "openai/gpt-oss-20b"),
    }
    for name, (k_env, k_url, k_model, k_codegen, d_url, d_model) in env_map.items():
        key = (os.getenv(k_env, "") or "").strip()
        if not _is_placeholder_key(key):
            base = by_name.get(name, {})
            model = (os.getenv(k_model) or base.get("model") or d_model).strip()
            by_name[name] = {
                "name": name,
                "base_url": (os.getenv(k_url) or base.get("base_url") or d_url).strip(),
                "api_key": key,
                "model": model,
                "codegen_model": (os.getenv(k_codegen) or base.get("codegen_model") or model).strip(),
                "tools": True,
            }

    # Garante o provedor local como fallback
    local = by_name.get("gemma_local") or {
        "name": "gemma_local",
        "base_url": "http://localhost:11434/v1",
        "api_key": "ollama",
        "model": "hermes3",
        "codegen_model": "hermes3",
        "tools": True,
    }
    local.setdefault("base_url", "http://localhost:11434/v1")
    local.setdefault("api_key", "ollama")
    local.setdefault("model", "hermes3")
    local.setdefault("codegen_model", local["model"])
    by_name["gemma_local"] = local

    order = [n.strip().lower() for n in os.getenv("AI_PROVIDER_ORDER", "gemini,nvidia").split(",") if n.strip()]
    ordered = [by_name[n] for n in order if n in by_name]
    for name, prov in by_name.items():
        if prov not in ordered:
            ordered.append(prov)

    if not has_internet:
        # Sem internet: local primeiro, cloud como fallback
        ordered = [local] + [p for p in ordered if p is not local]
        mode = "OFFLINE -> Hermes local (primeiro)"
    else:
        mode = "ONLINE -> " + ", ".join(p["name"] for p in ordered)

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
            wait_s = 5
            try:
                import auto_fix
                code = auto_fix.run_with_autofix(cmd, cwd=str(JARVIS_DIR))
                if getattr(auto_fix, "QUOTA_EXHAUSTED", False):
                    wait_s = auto_fix.QUOTA_BACKOFF
                    _log(f"Cota da IA esgotada: aguardando {wait_s}s antes de reiniciar.")
            except Exception as exc:
                _log(f"Auto-fix indisponivel ({exc}); iniciando sem correcao automatica.")
                proc = subprocess.Popen(cmd, cwd=str(JARVIS_DIR))
                code = proc.wait()
            _log(f"Jarvis encerrou (code={code}). Reiniciando em {wait_s}s...")
        except KeyboardInterrupt:
            _log("Orquestrador interrompido pelo usuario.")
            break
        except Exception as exc:
            _log(f"Erro no orquestrador: {exc}. Reiniciando em 5s...")
        time.sleep(wait_s)


if __name__ == "__main__":
    main()
