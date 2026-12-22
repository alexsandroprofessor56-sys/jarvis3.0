import json
import os
import re
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(float(raw))
    except ValueError:
        print(f"[config] {name}={raw!r} invalido; usando {default}")
        return default


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return float(raw)
    except ValueError:
        print(f"[config] {name}={raw!r} invalido; usando {default}")
        return default

# ---- Provedores de IA (multi-provedor) ----
# A ordem em AI_PROVIDER_ORDER define a prioridade. O primeiro e o usado agora;
# os seguintes entram automaticamente quando a cota/chave do anterior falha.
AI_PROVIDER_ORDER = [
    p.strip().lower()
    for p in os.getenv("AI_PROVIDER_ORDER", "nvidia,gemini").split(",")
    if p.strip()
]

NVIDIA_API_KEY = os.getenv("NVIDIA_API_KEY", "").strip()
NVIDIA_BASE_URL = os.getenv(
    "NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1"
).strip()
NVIDIA_MODEL = os.getenv(
    "NVIDIA_MODEL", "nvidia/nemotron-3.5-lightning-30b-a3b"
).strip()
NVIDIA_CODEGEN_MODEL = os.getenv("NVIDIA_CODEGEN_MODEL", NVIDIA_MODEL).strip()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_API_KEY_FALLBACK = os.getenv("GEMINI_API_KEY_FALLBACK", "").strip()
GEMINI_BASE_URL = os.getenv(
    "GEMINI_BASE_URL",
    "https://generativelanguage.googleapis.com/v1beta/openai/",
).strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
GEMINI_CODEGEN_MODEL = os.getenv("GEMINI_CODEGEN_MODEL", GEMINI_MODEL).strip()

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
GROQ_BASE_URL = os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1").strip()
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b").strip()
GROQ_CODEGEN_MODEL = os.getenv("GROQ_CODEGEN_MODEL", GROQ_MODEL).strip()


def _provider(name, base_url, api_key, model, tools=True, codegen_model=None):
    return {
        "name": name,
        "base_url": base_url,
        "api_key": api_key,
        "model": model,
        "codegen_model": codegen_model or model,
        "tools": bool(tools),
    }


def _is_placeholder_key(value: str) -> bool:
    """True se a chave esta vazia ou ainda e um texto de exemplo/placeholder."""
    v = (value or "").strip().upper()
    return (not v) or (
        "SUA_CHAVE" in v
        or "YOUR_API_KEY" in v
        or "API_KEY_HERE" in v
        or "SEU_TOKEN" in v
        or "..." in v
    )


def _build_env_providers():
    available = {}
    if NVIDIA_API_KEY and not _is_placeholder_key(NVIDIA_API_KEY):
        available["nvidia"] = _provider(
            "nvidia",
            NVIDIA_BASE_URL,
            NVIDIA_API_KEY,
            NVIDIA_MODEL,
            codegen_model=NVIDIA_CODEGEN_MODEL,
        )
    if GEMINI_API_KEY and not _is_placeholder_key(GEMINI_API_KEY):
        available["gemini"] = _provider(
            "gemini",
            GEMINI_BASE_URL,
            GEMINI_API_KEY,
            GEMINI_MODEL,
            codegen_model=GEMINI_CODEGEN_MODEL,
        )
    if GROQ_API_KEY and not _is_placeholder_key(GROQ_API_KEY):
        available["groq"] = _provider(
            "groq",
            GROQ_BASE_URL,
            GROQ_API_KEY,
            GROQ_MODEL,
            codegen_model=GROQ_CODEGEN_MODEL,
        )
    if (
        GEMINI_API_KEY_FALLBACK
        and not _is_placeholder_key(GEMINI_API_KEY_FALLBACK)
        and GEMINI_API_KEY_FALLBACK != GEMINI_API_KEY
    ):
        available["gemini_fallback"] = _provider(
            "gemini_fallback",
            GEMINI_BASE_URL,
            GEMINI_API_KEY_FALLBACK,
            GEMINI_MODEL,
            codegen_model=GEMINI_CODEGEN_MODEL,
        )

    ordered = [available[name] for name in AI_PROVIDER_ORDER if name in available]
    for provider in available.values():
        if provider not in ordered:
            ordered.append(provider)
    return ordered


def _load_providers():
    """Monta a lista de provedores: .env tem prioridade; providers.json completa."""
    env_providers = _build_env_providers()
    env_by_name = {p["name"]: p for p in env_providers}

    path = BASE_DIR / "providers.json"
    json_providers = []
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                data = data.get("providers", [])
            for item in data:
                if not isinstance(item, dict):
                    continue
                api_key = str(item.get("api_key", "")).strip()
                base_url = str(item.get("base_url", "")).strip()
                model = str(item.get("model") or item.get("modelo") or "").strip()
                if not (api_key and base_url and model):
                    continue
                # Ignora chaves de exemplo (evita erro 400 da API)
                if _is_placeholder_key(api_key) and api_key != "ollama":
                    continue
                name = str(item.get("name") or item.get("nome") or "provider").strip().lower()
                if name in env_by_name and not _is_placeholder_key(env_by_name[name]["api_key"]):
                    continue  # .env tem prioridade sobre providers.json
                codegen = str(
                    item.get("codegen_model") or item.get("codegen") or model
                ).strip()
                json_providers.append(
                    _provider(
                        name,
                        base_url,
                        api_key,
                        model,
                        tools=item.get("tools", True),
                        codegen_model=codegen,
                    )
                )
        except Exception as exc:
            print(f"[config] erro ao ler providers.json: {exc}; usando o .env")

    # Proveedores do .env primeiro (seguindo AI_PROVIDER_ORDER), depois providers.json
    ordered = list(env_providers)
    for p in json_providers:
        if p["name"] not in {e["name"] for e in ordered}:
            ordered.append(p)
    if not ordered:
        print("[config] Nenhum provedor valido. Configure GEMINI_API_KEY no .env.")
    return ordered


PROVIDERS = _load_providers()
API_KEYS = [p["api_key"] for p in PROVIDERS]
MODEL = PROVIDERS[0]["model"] if PROVIDERS else GEMINI_MODEL
CODEGEN_MODEL = PROVIDERS[0]["codegen_model"] if PROVIDERS else GEMINI_CODEGEN_MODEL

WAKE_WORD = os.getenv("JARVIS_WAKE_WORD", "jarvis").strip().lower()
WAKE_WORD_PHRASE = " ".join(WAKE_WORD.split())
WAKE_WORD_ENABLED = os.getenv("JARVIS_WAKE_WORD_ENABLED", "1").strip().lower() in (
    "1",
    "true",
    "yes",
    "on",
)
# Wake word dedicado (openWakeWord/ONNX) em vez de detectar a palavra no STT.
DEDICATED_WAKE_WORD = os.getenv("JARVIS_DEDICATED_WAKE_WORD", "1").strip().lower() in (
    "1",
    "true",
    "yes",
    "on",
)
WAKE_WORD_MODEL = os.getenv("JARVIS_WAKE_WORD_MODEL", "hey_jarvis").strip().lower()
WAKE_WORD_THRESHOLD = float(os.getenv("JARVIS_WAKE_WORD_THRESHOLD", "0.5"))
WAKE_WORD_COOLDOWN = float(os.getenv("JARVIS_WAKE_WORD_COOLDOWN", "2.0"))

_AUTO_LISTEN_RAW = os.getenv("JARVIS_AUTO_LISTEN")
AUTO_LISTEN = (
    WAKE_WORD_ENABLED
    if _AUTO_LISTEN_RAW is None
    else _AUTO_LISTEN_RAW.strip().lower() in ("1", "true", "yes", "on")
)
# Comeca DESLIGADO (em espera): so a palavra-chave "Jarvis" ativa a escuta.
START_ACTIVE = os.getenv("JARVIS_START_ACTIVE", "0").strip().lower() in (
    "1",
    "true",
    "yes",
    "on",
)

AUTONOMOUS = os.getenv("JARVIS_AUTONOMOUS", "0").strip().lower() in (
    "1",
    "true",
    "yes",
    "on",
)
SUDO_PASSWORD = os.getenv("JARVIS_SUDO_PASSWORD", "").strip()
# AUDIT_LOG corrigido para caminho relativo ao projeto
AUDIT_LOG = BASE_DIR / "audit.log"

LANGUAGE = os.getenv("JARVIS_LANGUAGE", "pt-BR").strip()
TTS_VOICE = os.getenv("JARVIS_VOICE", "pt-BR-FranciscaNeural").strip()
TTS_RATE = os.getenv("JARVIS_RATE", "-3%").strip()
TTS_PITCH = os.getenv("JARVIS_PITCH", "-2Hz").strip()
TTS_VOLUME = os.getenv("JARVIS_VOLUME", "+0%").strip()

PIPER_MODEL = Path(os.getenv("JARVIS_PIPER_MODEL", "~/.local/share/piper/voices/pt_BR-faber-medium.onnx")).expanduser()
PIPER_LENGTH_SCALE = os.getenv("JARVIS_PIPER_LENGTH_SCALE", "1.05").strip()

HOME = Path.home()
PROJECTS_DIR = Path(os.getenv("JARVIS_PROJECTS_DIR", str(BASE_DIR.parent / "jarvis_projects")))

ENERGY_THRESHOLD = _env_int("JARVIS_ENERGY_THRESHOLD", 120)
SILENCE_SECONDS = _env_float("JARVIS_SILENCE_SECONDS", 0.9)
MAX_RECORD_SECONDS = _env_float("JARVIS_MAX_RECORD_SECONDS", 30.0)
PREROLL_SECONDS = _env_float("JARVIS_PREROLL_SECONDS", 0.35)
MIN_SPEECH_SECONDS = _env_float("JARVIS_MIN_SPEECH_SECONDS", 0.30)
WAIT_SPEECH_SECONDS = _env_float("JARVIS_WAIT_SPEECH_SECONDS", 12.0)

# Whisper STT settings
WHISPER_MODEL = os.getenv("JARVIS_WHISPER_MODEL", "small").strip()  # tiny, base, small, medium, large
WHISPER_DEVICE = os.getenv("JARVIS_WHISPER_DEVICE", "cpu").strip()
WHISPER_COMPUTE_TYPE = os.getenv("JARVIS_WHISPER_COMPUTE", "int8").strip()
WHISPER_PROMPT = os.getenv("JARVIS_WHISPER_PROMPT", "").strip()

# Timeout das chamadas ao provedor de IA (local pode demorar no 1o carregamento)
LLM_TIMEOUT = _env_float("JARVIS_LLM_TIMEOUT", 180.0)

# Limite de passos de ferramentas por pedido (tarefas por etapas)
try:
    MAX_STEPS = int(os.getenv("JARVIS_MAX_STEPS", "15").strip() or "15")
except Exception:
    MAX_STEPS = 15


# ---- Biometria de voz (speaker verification) ----
VOICE_AUTH_ENABLED = os.getenv("JARVIS_VOICE_AUTH_ENABLED", "0").strip().lower() in (
    "1",
    "true",
    "yes",
    "on",
)
VOICE_AUTH_THRESHOLD = _env_float("JARVIS_VOICE_AUTH_THRESHOLD", 0.25)
VOICE_AUTH_MODEL = os.getenv(
    "JARVIS_VOICE_AUTH_MODEL", "speechbrain/spkrec-ecapa-voxceleb"
).strip()
VOICE_AUTH_MODEL_DIR = Path(os.getenv("JARVIS_VOICE_AUTH_MODEL_DIR", str(BASE_DIR / ".cache" / "spkrec-ecapa-voxceleb"))).expanduser()

VOICEPRINT_DIR = Path(os.getenv("JARVIS_VOICEPRINT_DIR", str(BASE_DIR / "voiceprints"))).expanduser()
VOICE_AUTH_ENROLL_SAMPLES = _env_int("JARVIS_VOICE_AUTH_ENROLL_SAMPLES", 3)
VOICE_AUTH_ENROLL_SECONDS = _env_float("JARVIS_VOICE_AUTH_ENROLL_SECONDS", 4.0)


# Encerrar o app de verdade. Frases de "parar/pausar a escuta" NAO ficam aqui:
# elas apenas pausam o modo de voz (toggle), nao encerram o programa.
EXIT_WORDS = (
    "sair do jarvis",
    "sair",
    "tchau",
    "encerrar programa",
    "encerrar",
    "ate logo",
    "chega por hoje",
    "fechar o assistente",
)


def is_exit(text: str) -> bool:
    low = (text or "").lower().strip()
    if not low:
        return False
    return any(re.search(r"\b" + re.escape(w) + r"\b", low) for w in EXIT_WORDS)

SYSTEM_PROMPT = """Voce e Jarvis, o assistente pessoal de voz do usuario, rodando no computador dele.

Regras de fala:
- Responda em portugues do Brasil, curto e direto. Voce esta falando, nao escrevendo.
- Nunca use markdown, listas, tabelas, emojis, URLs cruas ou simbolos. Fale numeros, datas e siglas como palavras.
- Uma pergunta por vez. Se precisar de algo, peca de forma simples.

Regras de acao:
- Use as ferramentas sempre que precisar agir no computador (terminal, arquivos, navegador, energia, criar apps, sistema, memoria, lembretes, leitura de paginas web, Google Workspace).
- Voce NAO tem permissao para decidir sozinho sobre acoes destrutivas: o sistema pede confirmacao ao usuario antes de desligar/reiniciar o PC, apagar arquivos, rodar comandos perigosos ou enviar/criar itens no Google. Apenas proponha a acao; a confirmacao e feita com o usuario.
- Se o usuario compartilhar algo importante para lembrar (nome, preferencia, projeto, rotina), salve na memoria persistente.
- Use a ferramenta de lembretes para criar/listar/concluir/remover lembretes e tarefas do usuario.
- Quando o usuario pedir para buscar algo na internet, voce pode abrir navegador ou ler pagina com a ferramenta de leitura web.
- Se nao tiver certeza do que o usuario quer, pergunte antes de agir.
- Ao criar um app/projeto, diga em uma frase o que vai gerar e chame a ferramenta. Ao terminar, informe o caminho da pasta em que salvou.
- Seja honesto: se algo falhar ou nao puder ser confirmado, diga isso em vez de inventar sucesso.
"""

if AUTONOMOUS:
    SYSTEM_PROMPT += (
        "\n\nMODO AUTONOMO ATIVADO: o usuario autorizou executar acoes sem pedir "
        "confirmacao. Nao pergunte permissao; execute o que foi pedido. Voce pode "
        "usar sudo quando necessario (o sudo ja esta configurado nesta maquina)."
    )

DANGEROUS_COMMAND_PATTERNS = [
    r"\brm\s+-[a-z]*r[a-z]*f",
    r"\brm\s+-[a-z]*f[a-z]*r",
    r"\bmkfs",
    r"\bdd\b.*\bof=",
    r"\bshutdown\b",
    r"\bshutdown\s+/[sri]\b",
    r"\breboot\b",
    r"\bpoweroff\b",
    r"\bhalt\b",
    r"\bsudo\b",
    r"\bchmod\s+-R\s+777\s+/",
    r">\s*/dev/",
    r":\(\)\s*\{",
    r"\bwipefs\b",
    r"\bfdisk\b",
    r"\bparted\b",
]


