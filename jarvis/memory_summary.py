"""Resumo automatico de longo prazo para a memoria do Jarvis.
Analisa interacoes e extrai fatos relevantes para persistencia de forma nao obstrutiva.
"""

from __future__ import annotations

from jarvis import memory as jarvis_memory


def auto_summarize_interaction(user_input: str, assistant_reply: str) -> None:
    """Extrai informacoes importantes da conversa e salva na memoria de longo prazo de forma segura."""
    try:
        text = f"{user_input} {assistant_reply}".lower()
        # Heuristicas simples e rapidas para evitar travamentos ou chamadas desnecessarias a LLM
        keywords = ["moro em", "trabalho com", "gosto de", "meu nome é", "prefiro", "anote"]
        for kw in keywords:
            if kw in text:
                # Salva de forma limpa como fato se relevante
                fact = f"Interacao relevante: {user_input[:100]}"
                jarvis_memory.add_fact(fact)
                break
    except Exception as exc:
        print(f"[memory_summary] Erro ao resumir interacao: {exc}")
