import argparse, base64, json
from pathlib import Path
from email.message import EmailMessage

SCOPES = [
    "https://www.googleapis.com/auth/gmail.modify",
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/calendar",
    "https://www.googleapis.com/auth/drive",
    "https://www.googleapis.com/auth/contacts",
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/documents",
]

BASE = Path(__file__).resolve().parent
TOKEN = BASE / "token.json"


def _creds():
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    if not TOKEN.exists():
        raise SystemExit(json.dumps({"error": "token_not_found", "path": str(TOKEN)}, ensure_ascii=False))
    creds = Credentials.from_authorized_user_file(str(TOKEN), SCOPES)
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        TOKEN.write_text(creds.to_json(), encoding="utf-8")
    return creds


def _svc(api, version):
    from googleapiclient.discovery import build
    return build(api, version, credentials=_creds(), cache_discovery=False)


def _j(obj):
    import sys
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(json.dumps(obj, ensure_ascii=False))


def gmail_search(a):
    svc = _svc("gmail", "v1")
    res = svc.users().messages().list(userId="me", q=a.query or "", maxResults=max(1, min(100, int(a.max or 10)))).execute()
    out = []
    for m in res.get("messages", []):
        meta = svc.users().messages().get(userId="me", id=m["id"], format="metadata", metadataHeaders=["From","Subject","Date"]).execute()
        headers = {h["name"].lower(): h["value"] for h in meta.get("payload", {}).get("headers", [])}
        out.append({"id": m["id"], "threadId": meta.get("threadId"), "from": headers.get("from",""), "subject": headers.get("subject",""), "date": headers.get("date",""), "snippet": meta.get("snippet","")})
    _j({"messages": out, "count": len(out)})


def gmail_get(a):
    svc = _svc("gmail", "v1")
    _j(svc.users().messages().get(userId="me", id=a.id, format="full").execute())


def gmail_labels(a):
    svc = _svc("gmail", "v1")
    _j(svc.users().labels().list(userId="me").execute())


def gmail_send(a):
    svc = _svc("gmail", "v1")
    msg = EmailMessage(); msg["To"] = a.to; msg["Subject"] = a.subject or ""; msg.set_content(a.body or "")
    if a.cc: msg["Cc"] = a.cc
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    _j(svc.users().messages().send(userId="me", body={"raw": raw}).execute())


def gmail_reply(a):
    svc = _svc("gmail", "v1")
    orig = svc.users().messages().get(userId="me", id=a.id, format="metadata", metadataHeaders=["Subject","From","To","Message-ID","References"]).execute()
    headers = {h["name"].lower(): h["value"] for h in orig.get("payload",{}).get("headers",[])}
    msg = EmailMessage()
    subj = headers.get("subject","")
    if subj and not subj.lower().startswith("re:"): subj = "Re: " + subj
    msg["To"] = headers.get("from","") or a.to or ""
    msg["Subject"] = subj
    if headers.get("message-id"):
        msg["In-Reply-To"] = headers["message-id"]
        msg["References"] = (headers.get("references","") + " " + headers["message-id"]).strip()
    msg.set_content(a.body or "")
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    _j(svc.users().messages().send(userId="me", body={"raw": raw, "threadId": orig.get("threadId")}).execute())


def gmail_modify(a):
    svc = _svc("gmail", "v1")
    body = {}
    if a.add_labels: body["addLabelIds"] = [x.strip() for x in a.add_labels.split(",") if x.strip()]
    if a.remove_labels: body["removeLabelIds"] = [x.strip() for x in a.remove_labels.split(",") if x.strip()]
    _j(svc.users().messages().modify(userId="me", id=a.id, body=body).execute())


def calendar_list(a):
    svc = _svc("calendar", "v3")
    params = {"calendarId": a.calendar or "primary", "maxResults": max(1,min(100,int(a.max or 10))), "singleEvents": True, "orderBy": "startTime"}
    if a.start: params["timeMin"] = a.start
    if a.end: params["timeMax"] = a.end
    _j(svc.events().list(**params).execute())


def calendar_create(a):
    svc = _svc("calendar", "v3")
    event = {"summary": a.summary or "", "start": {"dateTime": a.start}, "end": {"dateTime": a.end}}
    if a.description: event["description"] = a.description
    if a.location: event["location"] = a.location
    if a.attendees:
        event["attendees"] = [{"email": x.strip()} for x in a.attendees.split(",") if x.strip()]
    _j(svc.events().insert(calendarId=a.calendar or "primary", body=event).execute())


def calendar_delete(a):
    svc = _svc("calendar", "v3")
    svc.events().delete(calendarId=a.calendar or "primary", eventId=a.id).execute(); _j({"deleted": True, "id": a.id})


def drive_search(a):
    svc = _svc("drive", "v3")
    _j(svc.files().list(q=a.query or "", pageSize=max(1,min(100,int(a.max or 10))), fields="files(id,name,mimeType,modifiedTime,webViewLink,size)").execute())


def drive_get(a):
    svc = _svc("drive", "v3")
    _j(svc.files().get(fileId=a.id, fields="id,name,mimeType,modifiedTime,webViewLink,size,owners,parents").execute())


def _safe_local_path(raw: str) -> Path:
    path = Path(raw).expanduser().resolve()
    home = Path.home().resolve()
    if home != path and home not in path.parents:
        raise SystemExit(json.dumps({"error": "path_outside_home", "path": str(path)}, ensure_ascii=False))
    return path


def drive_upload(a):
    svc = _svc("drive", "v3")
    local = _safe_local_path(a.path)
    if not local.exists() or not local.is_file():
        raise SystemExit(json.dumps({"error": "file_not_found", "path": str(local)}, ensure_ascii=False))
    from googleapiclient.http import MediaFileUpload
    name = a.name or local.name
    meta = {"name": name}
    if a.parent:
        meta["parents"] = [a.parent]
    media = MediaFileUpload(str(local), resumable=False)
    res = svc.files().create(body=meta, media_body=media, fields="id,name,mimeType,webViewLink,size,parents").execute()
    _j(res)


def drive_create_folder(a):
    svc = _svc("drive", "v3")
    name = getattr(a, "name", "") or getattr(a, "folder_name", "")
    meta = {"name": name, "mimeType": "application/vnd.google-apps.folder"}
    if a.parent:
        meta["parents"] = [a.parent]
    _j(svc.files().create(body=meta, fields="id,name,mimeType,webViewLink,parents").execute())


def drive_share(a):
    svc = _svc("drive", "v3")
    body = {"type": getattr(a, "type", "user") or "user", "role": getattr(a, "role", "reader") or "reader"}
    email = getattr(a, "email", "") or ""
    domain = getattr(a, "domain", "") or ""
    if email:
        body["emailAddress"] = email
    if domain:
        body["domain"] = domain
    notify = bool(getattr(a, "notify", False))
    res = svc.permissions().create(fileId=a.id, body=body, sendNotificationEmail=notify, fields="id,type,role,emailAddress,domain").execute()
    _j(res)


def drive_delete(a):
    svc = _svc("drive", "v3")
    # Google Drive API delete is permanent; keep --permanent for compatibility
    svc.files().delete(fileId=a.id).execute()
    _j({"deleted": True, "id": a.id, "permanent": bool(getattr(a, "permanent", False))})


def drive_download(a):
    svc = _svc("drive", "v3")
    out = getattr(a, "output", "") or getattr(a, "path", "") or ""
    if not out:
        # default to home/Downloads-like name
        meta = svc.files().get(fileId=a.id, fields="name").execute()
        out = str(Path.home() / (meta.get("name") or a.id))
    local = _safe_local_path(out)
    local.parent.mkdir(parents=True, exist_ok=True)
    from googleapiclient.http import MediaIoBaseDownload
    import io
    request = svc.files().get_media(fileId=a.id)
    fh = io.FileIO(str(local), "wb")
    downloader = MediaIoBaseDownload(fh, request)
    done = False
    while not done:
        status, done = downloader.next_chunk()
    fh.close()
    _j({"downloaded": True, "id": a.id, "path": str(local)})


def contacts_list(a):
    svc = _svc("people", "v1")
    _j(svc.people().connections().list(resourceName="people/me", pageSize=max(1,min(100,int(a.max or 10))), personFields="names,emailAddresses,phoneNumbers").execute())


def sheets_get(a):
    svc = _svc("sheets", "v4")
    _j(svc.spreadsheets().values().get(spreadsheetId=a.id, range=a.range or "A1:Z1000").execute())


def sheets_create(a):
    svc = _svc("sheets", "v4")
    _j(svc.spreadsheets().create(body={"properties":{"title":a.title or "Sem titulo"}}, fields="spreadsheetId,spreadsheetUrl,properties").execute())


def sheets_update(a):
    svc = _svc("sheets", "v4")
    body = {"values": json.loads(a.values_json or "[]")}
    _j(svc.spreadsheets().values().update(spreadsheetId=a.id, range=a.range, valueInputOption="USER_ENTERED", body=body).execute())


def sheets_append(a):
    svc = _svc("sheets", "v4")
    body = {"values": json.loads(a.values_json or "[]")}
    _j(svc.spreadsheets().values().append(spreadsheetId=a.id, range=a.range, valueInputOption="USER_ENTERED", insertDataOption="INSERT_ROWS", body=body).execute())


def docs_get(a):
    svc = _svc("docs", "v1")
    _j(svc.documents().get(documentId=a.id).execute())


def docs_create(a):
    svc = _svc("docs", "v1")
    doc = svc.documents().create(body={"title": a.title or "Sem titulo"}).execute()
    doc_id = doc.get("documentId")
    if a.body:
        svc.documents().batchUpdate(documentId=doc_id, body={"requests":[{"insertText":{"location":{"index":1},"text":a.body}}]}).execute()
    _j(doc)


def docs_append(a):
    svc = _svc("docs", "v1")
    doc = svc.documents().get(documentId=a.id).execute()
    end = doc.get("body",{}).get("content",[])[-1].get("endIndex",1) - 1
    if end < 1: end = 1
    _j(svc.documents().batchUpdate(documentId=a.id, body={"requests":[{"insertText":{"location":{"index":end},"text":a.body or ""}}]}).execute())


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="service", required=True)

    gmail = sub.add_parser("gmail").add_subparsers(dest="action", required=True)
    s = gmail.add_parser("search"); s.add_argument("query", nargs="?", default=""); s.add_argument("--max", default="10"); s.set_defaults(fn=gmail_search)
    s = gmail.add_parser("get"); s.add_argument("id"); s.set_defaults(fn=gmail_get)
    s = gmail.add_parser("labels"); s.set_defaults(fn=gmail_labels)
    s = gmail.add_parser("send"); s.add_argument("--to", required=True); s.add_argument("--subject", default=""); s.add_argument("--body", default=""); s.add_argument("--cc", default=""); s.set_defaults(fn=gmail_send)
    s = gmail.add_parser("reply"); s.add_argument("id"); s.add_argument("--body", default=""); s.add_argument("--to", default=""); s.set_defaults(fn=gmail_reply)
    s = gmail.add_parser("modify"); s.add_argument("id"); s.add_argument("--add-labels", dest="add_labels", default=""); s.add_argument("--remove-labels", dest="remove_labels", default=""); s.set_defaults(fn=gmail_modify)

    cal = sub.add_parser("calendar").add_subparsers(dest="action", required=True)
    s = cal.add_parser("list"); s.add_argument("--max", default="10"); s.add_argument("--start", default=None); s.add_argument("--end", default=None); s.add_argument("--calendar", default="primary"); s.set_defaults(fn=calendar_list)
    s = cal.add_parser("create"); s.add_argument("--summary", default=""); s.add_argument("--start", required=True); s.add_argument("--end", required=True); s.add_argument("--description", default=""); s.add_argument("--location", default=""); s.add_argument("--attendees", default=""); s.add_argument("--calendar", default="primary"); s.set_defaults(fn=calendar_create)
    s = cal.add_parser("delete"); s.add_argument("id"); s.add_argument("--calendar", default="primary"); s.set_defaults(fn=calendar_delete)

    drive = sub.add_parser("drive").add_subparsers(dest="action", required=True)
    s = drive.add_parser("search"); s.add_argument("query", nargs="?", default=""); s.add_argument("--max", default="10"); s.set_defaults(fn=drive_search)
    s = drive.add_parser("get"); s.add_argument("id"); s.set_defaults(fn=drive_get)
    s = drive.add_parser("upload"); s.add_argument("path"); s.add_argument("--name", default=""); s.add_argument("--parent", default=""); s.set_defaults(fn=drive_upload)
    s = drive.add_parser("create-folder"); s.add_argument("name"); s.add_argument("--parent", default=""); s.set_defaults(fn=drive_create_folder)
    s = drive.add_parser("share"); s.add_argument("id"); s.add_argument("--email", default=""); s.add_argument("--role", default="reader"); s.add_argument("--type", default="user"); s.add_argument("--domain", default=""); s.add_argument("--notify", action="store_true"); s.set_defaults(fn=drive_share)
    s = drive.add_parser("delete"); s.add_argument("id"); s.add_argument("--permanent", action="store_true"); s.set_defaults(fn=drive_delete)
    s = drive.add_parser("download"); s.add_argument("id"); s.add_argument("--output", default=""); s.add_argument("--path", dest="path", default=""); s.set_defaults(fn=drive_download)

    contacts = sub.add_parser("contacts").add_subparsers(dest="action", required=True)
    s = contacts.add_parser("list"); s.add_argument("--max", default="10"); s.set_defaults(fn=contacts_list)

    sheets = sub.add_parser("sheets").add_subparsers(dest="action", required=True)
    s = sheets.add_parser("get"); s.add_argument("id"); s.add_argument("--range", default="A1:Z1000"); s.set_defaults(fn=sheets_get)
    s = sheets.add_parser("create"); s.add_argument("--title", default="Sem titulo"); s.set_defaults(fn=sheets_create)
    s = sheets.add_parser("update"); s.add_argument("id"); s.add_argument("--range", required=True); s.add_argument("--values-json", dest="values_json", required=True); s.set_defaults(fn=sheets_update)
    s = sheets.add_parser("append"); s.add_argument("id"); s.add_argument("--range", required=True); s.add_argument("--values-json", dest="values_json", required=True); s.set_defaults(fn=sheets_append)

    docs = sub.add_parser("docs").add_subparsers(dest="action", required=True)
    s = docs.add_parser("get"); s.add_argument("id"); s.set_defaults(fn=docs_get)
    s = docs.add_parser("create"); s.add_argument("--title", default="Sem titulo"); s.add_argument("--body", default=""); s.set_defaults(fn=docs_create)
    s = docs.add_parser("append"); s.add_argument("id"); s.add_argument("--body", default=""); s.set_defaults(fn=docs_append)

    a = p.parse_args(); a.fn(a)

if __name__ == "__main__":
    main()
