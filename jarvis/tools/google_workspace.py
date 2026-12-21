import json
import os
import subprocess
import sys
from pathlib import Path

import config


def _no_window_kwargs() -> dict:
    if os.name != "nt":
        return {}
    kwargs = {}
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    if flags:
        kwargs["creationflags"] = flags
    try:
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = 0
        kwargs["startupinfo"] = startupinfo
    except Exception:
        pass
    return kwargs

NAME = "google_workspace"

READ_ACTIONS = (
    "gmail_search", "gmail_get", "gmail_labels", "calendar_list",
    "drive_search", "drive_get", "contacts_list", "sheets_get", "docs_get",
)
WRITE_ACTIONS = (
    "gmail_send", "gmail_reply", "gmail_modify",
    "calendar_create", "calendar_delete",
    "drive_upload", "drive_create_folder", "drive_share", "drive_delete", "drive_download",
    "sheets_create", "sheets_update", "sheets_append",
    "docs_create", "docs_append",
)
ALL_ACTIONS = READ_ACTIONS + WRITE_ACTIONS

SCHEMA = {
    "name": NAME,
    "description": (
        "Acessa e EDITA Google Workspace (Gmail, Calendar, Drive, Contacts, Sheets, Docs) "
        "usando o script local ja autenticado. Leitura: buscar e-mails/eventos/arquivos, "
        "ler planilhas/docs. Edicao: enviar/responder e-mails, criar/apagar eventos, "
        "enviar e organizar arquivos no Drive, criar/editar planilhas e documentos. "
        "Acoes de escrita pedem confirmacao (a menos que JARVIS_GOOGLE_CONFIRM_ALWAYS=0). "
        "Acoes: " + " | ".join(ALL_ACTIONS) + "."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "action": {"type": "string", "description": " | ".join(ALL_ACTIONS)},
            "query": {"type": "string", "description": "Busca (gmail/drive) ou ID (gmail_get, gmail_reply, gmail_modify, drive_get/download/delete/share, sheets_get/update/append, docs_get/append, calendar_delete)."},
            "max": {"type": "integer", "description": "Max resultados (gmail_search, drive_search, calendar_list, contacts_list)."},
            "to": {"type": "string", "description": "Destinatario (gmail_send)."},
            "cc": {"type": "string", "description": "Copia (gmail_send)."},
            "subject": {"type": "string", "description": "Assunto (gmail_send)."},
            "body": {"type": "string", "description": "Corpo (gmail_send/gmail_reply) ou texto inicial (docs_create)."},
            "text": {"type": "string", "description": "Texto a anexar (docs_append)."},
            "add_labels": {"type": "string", "description": "Labels para adicionar, separadas por virgula (gmail_modify)."},
            "remove_labels": {"type": "string", "description": "Labels para remover, separadas por virgula (gmail_modify)."},
            "from_date": {"type": "string", "description": "Inicio ISO para calendar_list (YYYY-MM-DD)."},
            "to_date": {"type": "string", "description": "Fim ISO para calendar_list (YYYY-MM-DD)."},
            "calendar": {"type": "string", "description": "ID do calendario (padrao primary)."},
            "summary": {"type": "string", "description": "Titulo do evento (calendar_create)."},
            "start": {"type": "string", "description": "Inicio do evento ISO com timezone (calendar_create)."},
            "end": {"type": "string", "description": "Fim do evento ISO com timezone (calendar_create)."},
            "location": {"type": "string", "description": "Local do evento (calendar_create)."},
            "description": {"type": "string", "description": "Descricao do evento (calendar_create)."},
            "attendees": {"type": "string", "description": "Emails dos convidados, separados por virgula (calendar_create)."},
            "path": {"type": "string", "description": "Caminho local do arquivo (drive_upload) ou destino (drive_download). Deve ser dentro da home."},
            "name": {"type": "string", "description": "Nome do arquivo/pasta no Drive (drive_upload/create_folder)."},
            "parent": {"type": "string", "description": "ID da pasta pai no Drive."},
            "role": {"type": "string", "description": "Permissao: reader|commenter|writer|fileOrganizer|organizer|owner (drive_share)."},
            "share_type": {"type": "string", "description": "user|group|domain|anyone (drive_share)."},
            "email": {"type": "string", "description": "Email para compartilhar (drive_share)."},
            "domain": {"type": "string", "description": "Dominio para compartilhar (drive_share type=domain)."},
            "notify": {"type": "boolean", "description": "Notificar ao compartilhar (drive_share)."},
            "permanent": {"type": "boolean", "description": "Apagar permanentemente (drive_delete; padrao: mover para lixeira)."},
            "sheet_id": {"type": "string", "description": "ID da planilha (sheets_get/update/append)."},
            "doc_id": {"type": "string", "description": "ID do documento (docs_get/append)."},
            "range": {"type": "string", "description": "Range A1 (sheets_get/update/append; padrao A1:Z50)."},
            "values": {"type": "string", "description": "JSON array de arrays para sheets_update/append, ex: [[\"a\",1],[\"b\",2]]."},
            "title": {"type": "string", "description": "Titulo da planilha/documento (sheets_create/docs_create)."},
            "sheet_name": {"type": "string", "description": "Nome da aba inicial (sheets_create)."},
        },
        "required": ["action"],
    },
}

DEFAULT_SCRIPT = Path.home() / ".hermes/skills/.archive/google-workspace/scripts/google_api.py"


def _script() -> Path:
    p = os.getenv("JARVIS_GOOGLE_API_SCRIPT", "").strip()
    if p:
        return Path(os.path.expanduser(p))
    # Fallback: script local no projeto
    local = Path(getattr(config, "BASE_DIR", Path.cwd())) / "google_api.py"
    if local.exists():
        return local
    return DEFAULT_SCRIPT


def _safe_path(raw: str) -> str:
    """Resolve caminho local e garante que fica dentro da home do usuario."""
    raw = (raw or "").strip()
    if not raw:
        return ""
    p = Path(os.path.expanduser(raw)).resolve()
    try:
        p.relative_to(config.HOME)
    except Exception:
        return ""
    return str(p)


def _friendly_error(text: str) -> str:
    if "People API has not been used" in text or "SERVICE_DISABLED" in text:
        return (
            "Contatos indisponiveis: a People API esta desativada no projeto Google. "
            "Ative em https://console.developers.google.com/apis/api/people.googleapis.com/overview "
            "e aguarde alguns minutos."
        )
    if "insufficient permissions" in text.lower() or "SCOPE" in text.upper():
        return "Permissao Google insuficiente e preciso autorizar novamente os escopos."
    if "invalid_grant" in text.lower() or "Token has been expired" in text:
        return "Token Google expirado: rode o fluxo de autorizacao novamente."
    return ""


def _run(cmd: list[str]) -> str:
    script = _script()
    if not script.exists():
        return f"Script Google Workspace nao encontrado: {script}"
    python_exe = os.getenv("JARVIS_PYTHON", "").strip() or sys.executable or "python"
    try:
        r = subprocess.run(
            [python_exe, str(script)] + cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=45,
            **_no_window_kwargs(),
        )
    except Exception as exc:
        return f"Falha ao executar integracao Google: {exc}"
    out = (r.stdout or "").strip()
    err = (r.stderr or "").strip()
    if r.returncode != 0:
        raw = err or out or f"codigo {r.returncode}"
        friendly = _friendly_error(raw)
        if friendly:
            return friendly
        return f"Erro Google Workspace: {raw[:2000]}"
    friendly = _friendly_error(err + "\n" + out)
    if friendly:
        return friendly
    if out:
        try:
            data = json.loads(out)
            out = json.dumps(data, ensure_ascii=False)[:6000]
        except Exception:
            out = out[:6000]
    return out or "(sem saida)"


def _id(args: dict, *keys: str) -> str:
    for k in keys:
        v = str(args.get(k, "")).strip()
        if v:
            return v
    return ""


def _max(args: dict, default: int = 10) -> str:
    try:
        return str(max(1, min(100, int(args.get("max", default)))))
    except Exception:
        return str(default)


def run(args: dict) -> str:
    action = str(args.get("action", "")).strip().lower()
    q = _id(args, "query", "sheet_id", "doc_id")
    mx = _max(args)

    if action not in ALL_ACTIONS:
        return "Acao desconhecida. Use: " + ", ".join(ALL_ACTIONS) + "."

    # --- Gmail (leitura) ---
    if action == "gmail_search":
        return _run(["gmail", "search", q, "--max", mx]) if q else "Informe a query da busca."
    if action == "gmail_get":
        return _run(["gmail", "get", q]) if q else "Informe o ID da mensagem."
    if action == "gmail_labels":
        return _run(["gmail", "labels"])

    # --- Gmail (edicao) ---
    if action == "gmail_send":
        to = str(args.get("to", "")).strip()
        subject = str(args.get("subject", "")).strip()
        body = str(args.get("body", "")).strip()
        if not to or not subject:
            return "Informe to e subject para gmail_send."
        cmd = ["gmail", "send", "--to", to, "--subject", subject, "--body", body]
        cc = str(args.get("cc", "")).strip()
        if cc:
            cmd += ["--cc", cc]
        return _run(cmd)
    if action == "gmail_reply":
        if not q:
            return "Informe o ID da mensagem em query."
        body = str(args.get("body", "")).strip()
        if not body:
            return "Informe o body da resposta."
        return _run(["gmail", "reply", q, "--body", body])
    if action == "gmail_modify":
        if not q:
            return "Informe o ID da mensagem em query."
        cmd = ["gmail", "modify", q]
        add = str(args.get("add_labels", "")).strip()
        remove = str(args.get("remove_labels", "")).strip()
        if not add and not remove:
            return "Informe add_labels e/ou remove_labels."
        if add:
            cmd += ["--add-labels", add]
        if remove:
            cmd += ["--remove-labels", remove]
        return _run(cmd)

    # --- Calendar (leitura) ---
    if action == "calendar_list":
        cmd = ["calendar", "list", "--max", mx]
        fd = str(args.get("from_date", "")).strip()
        td = str(args.get("to_date", "")).strip()
        if fd:
            cmd += ["--start", fd]  # correcao: o script usa --start/--end
        if td:
            cmd += ["--end", td]
        cal = str(args.get("calendar", "")).strip() or "primary"
        cmd += ["--calendar", cal]
        return _run(cmd)

    # --- Calendar (edicao) ---
    if action == "calendar_create":
        summary = str(args.get("summary", "")).strip()
        start = str(args.get("start", "")).strip()
        end = str(args.get("end", "")).strip()
        if not summary or not start or not end:
            return "Informe summary, start e end para calendar_create."
        cmd = ["calendar", "create", "--summary", summary, "--start", start, "--end", end]
        cal = str(args.get("calendar", "")).strip() or "primary"
        cmd += ["--calendar", cal]
        for flag, key in (
            ("--location", "location"),
            ("--description", "description"),
            ("--attendees", "attendees"),
        ):
            val = str(args.get(key, "")).strip()
            if val:
                cmd += [flag, val]
        return _run(cmd)
    if action == "calendar_delete":
        if not q:
            return "Informe o ID do evento em query."
        cal = str(args.get("calendar", "")).strip() or "primary"
        return _run(["calendar", "delete", q, "--calendar", cal])

    # --- Drive (leitura) ---
    if action == "drive_search":
        return _run(["drive", "search", q, "--max", mx]) if q else "Informe a query da busca."
    if action == "drive_get":
        return _run(["drive", "get", q]) if q else "Informe o ID do arquivo."
    if action == "contacts_list":
        return _run(["contacts", "list", "--max", mx])

    # --- Drive (edicao) ---
    if action == "drive_upload":
        path = _safe_path(str(args.get("path", "")))
        if not path:
            return "Informe um caminho valido dentro da home para drive_upload."
        if not Path(path).exists():
            return "Arquivo nao encontrado para drive_upload."
        cmd = ["drive", "upload", path]
        name = str(args.get("name", "")).strip()
        parent = str(args.get("parent", "")).strip()
        if name:
            cmd += ["--name", name]
        if parent:
            cmd += ["--parent", parent]
        return _run(cmd)
    if action == "drive_download":
        if not q:
            return "Informe o ID do arquivo em query."
        cmd = ["drive", "download", q]
        path = _safe_path(str(args.get("path", "")))
        if path:
            cmd += ["--output", path]
        elif str(args.get("path", "")).strip():
            return "Destino de drive_download deve estar dentro da home."
        return _run(cmd)
    if action == "drive_create_folder":
        name = str(args.get("name", "")).strip()
        if not name:
            return "Informe o nome da pasta para drive_create_folder."
        cmd = ["drive", "create-folder", name]
        parent = str(args.get("parent", "")).strip()
        if parent:
            cmd += ["--parent", parent]
        return _run(cmd)
    if action == "drive_share":
        if not q:
            return "Informe o ID do arquivo em query."
        role = str(args.get("role", "")).strip() or "reader"
        stype = str(args.get("share_type", "")).strip() or "user"
        cmd = ["drive", "share", q, "--role", role, "--type", stype]
        email = str(args.get("email", "")).strip()
        domain = str(args.get("domain", "")).strip()
        if stype in ("user", "group") and not email:
            return "Informe email para compartilhar com user/group."
        if stype == "domain" and not domain:
            return "Informe domain para compartilhar com domain."
        if email:
            cmd += ["--email", email]
        if domain:
            cmd += ["--domain", domain]
        if args.get("notify"):
            cmd += ["--notify"]
        return _run(cmd)
    if action == "drive_delete":
        if not q:
            return "Informe o ID do arquivo em query."
        cmd = ["drive", "delete", q]
        if args.get("permanent"):
            cmd += ["--permanent"]
        return _run(cmd)

    # --- Sheets ---
    if action == "sheets_get":
        sid = _id(args, "sheet_id", "query")
        if not sid:
            return "Informe o ID da planilha."
        rng = str(args.get("range", "")).strip() or "A1:Z50"
        return _run(["sheets", "get", sid, rng])
    if action in ("sheets_update", "sheets_append"):
        sid = _id(args, "sheet_id", "query")
        if not sid:
            return "Informe o ID da planilha."
        rng = str(args.get("range", "")).strip() or "A1"
        values = str(args.get("values", "")).strip()
        if not values:
            return "Informe values como JSON (ex: [[\"a\",1],[\"b\",2]])."
        try:
            parsed = json.loads(values)
            if not isinstance(parsed, list):
                raise ValueError("deve ser lista")
            values = json.dumps(parsed, ensure_ascii=False)
        except Exception as exc:
            return f"values invalido (JSON array de arrays): {exc}"
        sub = "update" if action == "sheets_update" else "append"
        return _run(["sheets", sub, sid, rng, "--values", values])
    if action == "sheets_create":
        title = str(args.get("title", "")).strip()
        if not title:
            return "Informe o titulo da planilha."
        cmd = ["sheets", "create", "--title", title]
        sn = str(args.get("sheet_name", "")).strip()
        if sn:
            cmd += ["--sheet-name", sn]
        return _run(cmd)

    # --- Docs ---
    if action == "docs_get":
        did = _id(args, "doc_id", "query")
        return _run(["docs", "get", did]) if did else "Informe o ID do documento."
    if action == "docs_create":
        title = str(args.get("title", "")).strip()
        if not title:
            return "Informe o titulo do documento."
        cmd = ["docs", "create", "--title", title]
        body = str(args.get("body", "")).strip()
        if body:
            cmd += ["--body", body]
        return _run(cmd)
    if action == "docs_append":
        did = _id(args, "doc_id", "query")
        text = str(args.get("text", "")).strip()
        if not did or not text:
            return "Informe doc_id e text para docs_append."
        return _run(["docs", "append", did, "--text", text])

    return "Acao nao implementada."


