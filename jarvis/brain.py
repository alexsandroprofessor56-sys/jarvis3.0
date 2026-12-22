import json
import time

import config
from jarvis import memory as jarvis_memory, safety, tools

PROVIDER_ERROR_HINTS = (
    "api key",
    "api_key",
    "invalid",
    "permission",
    "unauthenticated",
    "quota",
    "resource_exhausted",
    "exhausted",
    "400",
    "401",
    "403",
    "404",
    "429",
    "billing",
    "exceeded",
    "rate limit",
    "too many requests",
    "timeout",
    "timed out",
    "connection",
    "500",
    "502",
    "503",
    "504",
    "overloaded",
    "not found",
    "model not found",
    "does not support tools",
    "tool use is not supported",
    "tools are not supported",
    "tool calling is not supported",
)

EMPTY_REPLY = "Fiz a acao, mas nao tenho uma resposta para falar."
STEP_LIMIT_REPLY = "Nao consegui concluir: foram muitas etapas seguidas. Pode reformular o pedido?"


def _looks_like_provider_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(hint in msg for hint in PROVIDER_ERROR_HINTS)


class Jarvis:
    def __init__(self, confirm=None):
        from openai import OpenAI

        if not config.PROVIDERS:
            raise RuntimeError(
                "Nenhum provedor de IA configurado. Defina NVIDIA_API_KEY ou "
                "GEMINI_API_KEY no .env (ou crie providers.json)."
            )

        self._openai = OpenAI
        self.confirm = confirm
        self.max_steps = int(getattr(config, "MAX_STEPS", 15) or 15)
        self._tool_ran = False
        self._provider_index = 0
        self._provider = config.PROVIDERS[0]
        self._client = self._make_client(self._provider)
        self._messages = self._system_messages()
        tools.configure(self._client, self._provider["codegen_model"])

    @staticmethod
    def _system_messages():
        prompt = config.SYSTEM_PROMPT
        try:
            mem = jarvis_memory.context_block()
        except Exception:
            mem = ""
        if mem:
            prompt = prompt + "\n\nMemoria persistente do usuario (use quando relevante):\n" + mem
        return [{"role": "system", "content": prompt}]

    def _make_client(self, provider):
        timeout = float(getattr(config, "LLM_TIMEOUT", 180.0) or 180.0)
        return self._openai(
            base_url=provider["base_url"],
            api_key=provider["api_key"],
            timeout=timeout,
            max_retries=0,
        )

    def reset(self):
        self._messages = self._system_messages()

    def _activate_provider(self, index: int) -> None:
        self._provider_index = index
        self._provider = config.PROVIDERS[index]
        self._client = self._make_client(self._provider)
        tools.configure(self._client, self._provider["codegen_model"])

    def _rotate_provider(self) -> bool:
        if self._provider_index + 1 >= len(config.PROVIDERS):
            return False
        self._activate_provider(self._provider_index + 1)
        return True

    def _openai_tools(self):
        if not self._provider.get("tools", True):
            return None
        return [{"type": "function", "function": spec} for spec in tools.SPECS]

    def _run_tool(self, name: str, args: dict) -> str:
        required, description = safety.needs_confirmation(name, args)
        if required:
            question = f"Confirmar: {description}?"
            if not (self.confirm and self.confirm(question)):
                return "Acao cancelada pelo usuario. Nada foi feito."
        return tools.execute(name, args)

    @staticmethod
    def _tool_calls_of(message) -> list:
        return list(getattr(message, "tool_calls", None) or [])

    @staticmethod
    def _assistant_message(message) -> dict:
        result = {"role": "assistant", "content": message.content or ""}
        calls = getattr(message, "tool_calls", None) or []
        if calls:
            serialized = []
            for call in calls:
                # Preserva campos extras (ex.: thought_signature do Gemini) para
                # evitar erro 400 ao reenviar tool_calls no turno seguinte.
                if hasattr(call, "model_dump"):
                    item = call.model_dump(exclude_none=True)
                    fn = item.get("function") or {}
                    src_fn = getattr(call, "function", None)
                    fn.setdefault("name", getattr(src_fn, "name", "") or "")
                    fn.setdefault("arguments", (getattr(src_fn, "arguments", "") or "{}"))
                    item["function"] = fn
                    item.setdefault("id", getattr(call, "id", ""))
                    item.setdefault("type", getattr(call, "type", "function") or "function")
                else:
                    item = {
                        "id": getattr(call, "id", ""),
                        "type": getattr(call, "type", "function") or "function",
                        "function": {
                            "name": getattr(getattr(call, "function", None), "name", ""),
                            "arguments": getattr(getattr(call, "function", None), "arguments", "") or "{}",
                        },
                    }
                    extra = getattr(call, "extra_content", None)
                    if extra:
                        item["extra_content"] = extra
                serialized.append(item)
            result["tool_calls"] = serialized
        return result

    def _messages_for_provider(self):
        """Sanitiza mensagens e remove chamadas/respostas invalidas para evitar Erro 400 da API."""
        raw = self._messages
        cleaned = []
        for msg in raw:
            if not isinstance(msg, dict):
                continue
            role = msg.get("role")
            content = msg.get("content")
            tool_calls = msg.get("tool_calls")
            
            # Garantir que mensagens essenciais nao tenham conteudo vazio
            if role == "user" and not str(content or "").strip():
                continue
            if role == "tool" and not str(content or "").strip():
                msg = {**msg, "content": "(executado com sucesso)"}
            if role == "assistant" and not str(content or "").strip() and not tool_calls:
                continue

            if not self._provider.get("tools", True):
                if role == "tool":
                    continue
                if role == "assistant" and tool_calls:
                    cleaned.append({
                        "role": "assistant",
                        "content": content or "(acao executada)",
                    })
                    continue

            cleaned.append(msg)
        return cleaned

    def _request(self):
        import time
        kwargs = {
            "model": self._provider["model"],
            "messages": self._messages_for_provider(),
            "temperature": 0.4,
        }
        openai_tools = self._openai_tools()
        if openai_tools:
            kwargs["tools"] = openai_tools
            kwargs["tool_choice"] = "auto"

        retries = 3
        delay = 3.0
        last_exc = None
        for attempt in range(retries):
            try:
                return self._client.chat.completions.create(**kwargs)
            except Exception as exc:
                last_exc = exc
                msg = str(exc).lower()
                if any(err in msg for err in ("503", "500", "502", "504", "429", "overloaded", "timeout")):
                    if attempt < retries - 1:
                        time.sleep(delay)
                        delay *= 2
                        continue
                raise last_exc
        raise last_exc

    def _respond_once(self, text: str) -> str:
        self._messages.append({"role": "user", "content": text})
        steps = 0
        while True:
            try:
                response = self._request()
            except Exception as exc:
                # Alguns modelos locais (ex.: gemma2 no Ollama) nao suportam tools.
                # Se ainda nao executamos nenhuma tool, desliga tools neste provider
                # e tenta novamente em modo texto puro.
                if (
                    (not self._tool_ran)
                    and steps == 0
                    and self._provider.get("tools", True)
                    and ("does not support tools" in str(exc).lower() or "tool" in str(exc).lower() and "support" in str(exc).lower())
                ):
                    self._provider["tools"] = False
                    print(f"(provedor {self._provider['name']} sem suporte a tools; usando modo texto)")
                    response = self._request()
                else:
                    raise
            message = response.choices[0].message
            self._messages.append(self._assistant_message(message))

            calls = self._tool_calls_of(message)
            if not calls:
                content = (message.content or "").strip()
                return content or EMPTY_REPLY

            if steps >= self.max_steps:
                return STEP_LIMIT_REPLY

            steps += 1
            for call in calls:
                name = call.function.name
                try:
                    args = json.loads(call.function.arguments or "{}")
                except (TypeError, ValueError):
                    args = {}
                if not isinstance(args, dict):
                    args = {}
                self._tool_ran = True
                result = self._run_tool(name, args)
                self._messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call.id,
                        "content": result,
                    }
                )

    @staticmethod
    def _is_rate_limited(exc: Exception) -> bool:
        msg = str(exc).lower()
        return "429" in msg or "rate limit" in msg or "too many requests" in msg or "resource_exhausted" in msg or "quota" in msg

    def respond(self, text: str) -> str:
        text = (text or "").strip()
        if not text:
            return ""
        self._tool_ran = False
        start = len(self._messages)
        rate_limit_tries = 0
        while True:
            try:
                return self._respond_once(text)
            except Exception as exc:
                # Se uma ferramenta ja executou, nao repete em outro provedor:
                # evitamos duplicar efeitos colaterais (comandos, arquivos, etc.).
                if self._tool_ran or not _looks_like_provider_error(exc):
                    raise
                del self._messages[start:]

                # 429/quota: espera curta e tenta de novo no mesmo provedor antes de trocar
                if self._is_rate_limited(exc) and rate_limit_tries < 2:
                    rate_limit_tries += 1
                    wait_s = 2 * rate_limit_tries
                    print(f"(rate limit/quota no provedor {self._provider['name']}; tentando de novo em {wait_s}s)")
                    time.sleep(wait_s)
                    continue

                if not self._rotate_provider():
                    raise exc

                previous = config.PROVIDERS[self._provider_index - 1]["name"]
                print(
                    f"(provedor {previous} falhou; tentando "
                    f"{self._provider['name']})"
                )
                self._tool_ran = False
                start = len(self._messages)
                rate_limit_tries = 0



