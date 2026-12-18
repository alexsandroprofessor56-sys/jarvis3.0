import json
import re
from pathlib import Path

import config
from . import _ctx

NAME = "create_app"

SCHEMA = {
    "name": NAME,
    "description": (
        "Cria um aplicativo ou projeto de software novo a partir de uma descricao em linguagem natural. "
        "Gera os arquivos de codigo, salva numa pasta nova e devolve o caminho e como rodar. "
        "Use quando o usuario pedir para criar um app, jogo, script, site ou programa."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "description": {"type": "string", "description": "O que o app deve fazer, em detalhes."},
            "name": {"type": "string", "description": "Nome curto da pasta do projeto (opcional)."},
            "language": {"type": "string", "description": "Linguagem principal, ex.: python, javascript, html (padrao: python)."},
        },
        "required": ["description"],
    },
}

PLAN_PROMPT = """Voce e um engenheiro de software senior. O usuario quer criar este projeto:

{description}

Linguagem principal: {language}

Responda APENAS com um JSON valido, sem texto antes ou depois, sem cercas de codigo, neste formato:
{{
  "project_slug": "nome_curto_em_snake_case",
  "run_command": "comando para rodar, ex: python main.py",
  "files": [
    {{"path": "main.py", "content": "codigo completo do arquivo"}},
    {{"path": "README.md", "content": "instrucoes"}}
  ]
}}

Regras:
- Codigo completo e funcional, pronto para rodar.
- Inclua todos os arquivos necessarios.
- Use apenas a biblioteca padrao quando possivel, para nao exigir instalacao.
- Escape corretamente o conteudo como string JSON (quebras de linha como \\n, aspas escapadas).
- Seja conciso: um projeto minimo e completo vale mais que um gigante e quebrado.
"""


def _slug(text: str) -> str:
    text = re.sub(r"[^a-zA-Z0-9]+", "_", text).strip("_").lower()
    return text or "projeto"


def _extract_json(raw: str) -> dict:
    raw = raw.strip()
    raw = re.sub(r"^```(?:json)?", "", raw).strip()
    raw = re.sub(r"```$", "", raw).strip()
    start = raw.find("{")
    end = raw.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("resposta do modelo sem JSON")
    return json.loads(raw[start : end + 1])


def run(args: dict) -> str:
    client = _ctx.state.get("client")
    model = _ctx.state.get("codegen_model", config.CODEGEN_MODEL)
    if client is None:
        return "Motor de IA indisponivel para gerar codigo."

    description = str(args.get("description", "")).strip()
    language = str(args.get("language", "python")).strip() or "python"
    requested_name = str(args.get("name", "")).strip()

    if not description:
        return "Descreva o app que devo criar."

    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "user",
                    "content": PLAN_PROMPT.format(
                        description=description, language=language
                    ),
                }
            ],
            temperature=0.2,
        )
        content = response.choices[0].message.content or ""
        plan = _extract_json(content)
    except Exception as exc:
        return f"Falha ao planejar o projeto: {exc}"

    base_name = requested_name or plan.get("project_slug") or "projeto"
    project_dir = config.PROJECTS_DIR / _slug(base_name)
    project_root = project_dir.resolve()
    files = plan.get("files") or []
    if not files:
        return "O modelo nao retornou arquivos; nada foi criado."

    written, skipped = [], []
    try:
        project_dir.mkdir(parents=True, exist_ok=True)
        for item in files:
            rel = str(item.get("path", "")).strip()
            if not rel or Path(rel).is_absolute() or ".." in Path(rel).parts:
                skipped.append(rel or "(vazio)")
                continue
            target = (project_root / rel).resolve()
            if target != project_root and project_root not in target.parents:
                skipped.append(rel)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(str(item.get("content", "")))
            written.append(rel)
    except Exception as exc:
        return f"Falha ao gravar os arquivos: {exc}"

    if not written:
        return "Nenhum arquivo valido foi gerado; nada foi salvo."

    run_command = plan.get("run_command", "")
    result = f"Projeto criado em {project_dir}. Arquivos: {', '.join(written)}."
    if skipped:
        result += f" Ignorados por seguranca: {', '.join(skipped)}."
    if run_command:
        result += f" Para rodar: {run_command}"
    return result
