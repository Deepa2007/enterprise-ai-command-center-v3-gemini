from datetime import datetime, timezone
from uuid import uuid4
from pathlib import Path
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File
from fastapi.responses import HTMLResponse
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from sqlalchemy import desc, inspect, text
from app.config import settings
from app.db import Base, engine, get_db
from app.models import User, Conversation, Message, Approval, KnowledgeDocument, AuditEvent
from app.security import hash_password, verify_password, create_access_token, get_current_user, require_admin
from app.schemas import ChatRequest, ChatResponse, ApprovalDecision, ActionRequest, SQLQueryRequest
from app.audit import record_audit
from app.agents.graph import run_agent
from app.services.knowledge import ingest_document
from app.services.llm import llm_available
from app.services.actions import execute_action
from app.services.business_sql import run_readonly_query
from app.services.sandbox import run_pytest_zip

app = FastAPI(title=settings.app_name, version="3.0.0", description="Enterprise business and software engineering assistant with approval-gated integrations")
Base.metadata.create_all(bind=engine)

def migrate_v3_columns():
    """Small additive migration so an existing V2 SQLite/Postgres DB can start V3."""
    columns = {c["name"] for c in inspect(engine).get_columns("approvals")}
    with engine.begin() as conn:
        if "action_payload" not in columns:
            conn.execute(text("ALTER TABLE approvals ADD COLUMN action_payload JSON"))
        if "action_result" not in columns:
            conn.execute(text("ALTER TABLE approvals ADD COLUMN action_result TEXT"))

migrate_v3_columns()

def bootstrap():
    from app.db import SessionLocal
    db = SessionLocal()
    try:
        if not db.query(User).filter_by(username=settings.bootstrap_admin_username).first():
            db.add(User(username=settings.bootstrap_admin_username,
                        password_hash=hash_password(settings.bootstrap_admin_password), role="admin"))
            db.commit()
    finally:
        db.close()
bootstrap()

@app.get("/", response_class=HTMLResponse)
def home():
    return Path(__file__).resolve().parent.parent.joinpath("web", "index.html").read_text(encoding="utf-8")

@app.get("/health")
def health():
    return {"status": "ok", "version": "3.0.0", "llm_configured": llm_available()}

@app.post("/api/auth/login")
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(User).filter_by(username=form.username).first()
    if not user or not verify_password(form.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Incorrect username or password")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account disabled")
    record_audit(db, user.id, "auth.login", "Successful login")
    return {"access_token": create_access_token(user), "token_type": "bearer"}

@app.get("/api/auth/me")
def me(user: User = Depends(get_current_user)):
    return {"id": user.id, "username": user.username, "role": user.role}

def ensure_conversation(db: Session, user: User, conversation_id: str | None):
    if conversation_id:
        convo = db.query(Conversation).filter_by(id=conversation_id, user_id=user.id).first()
        if not convo:
            raise HTTPException(status_code=404, detail="Conversation not found")
        return convo
    convo = Conversation(id=str(uuid4()), user_id=user.id, title="New conversation")
    db.add(convo); db.commit(); db.refresh(convo)
    return convo

def approval_intent(message: str):
    text = message.lower()
    actions = {
        "send": ["send an email", "send email", "send a message", "notify everyone", "send notification"],
        "delete": ["delete ", "remove permanently", "drop table"],
        "deploy": ["deploy ", "release to production", "publish to production"],
        "payment": ["make payment", "pay invoice", "transfer money"],
        "external_write": ["update customer record", "change employee record", "modify production"]
    }
    for action, phrases in actions.items():
        if any(p in text for p in phrases):
            return action
    return None

@app.post("/api/chat", response_model=ChatResponse)
def chat(payload: ChatRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    convo = ensure_conversation(db, user, payload.conversation_id)
    prior = db.query(Message).filter_by(conversation_id=convo.id).order_by(Message.id.asc()).all()
    history = [{"role": m.role, "content": m.content} for m in prior[-12:]]
    db.add(Message(conversation_id=convo.id, role="user", content=payload.message))
    action = approval_intent(payload.message)
    if action:
        approval = Approval(user_id=user.id, conversation_id=convo.id, action_type=action,
                            requested_action=payload.message, status="pending")
        db.add(approval)
        answer = ("This request appears to involve a consequential action. I created a pending approval "
                  "record. No external action has been executed. Version 3 records approvals and can execute configured actions only after administrator approval; "
                  "a connector and a separately secured execution worker are required before approved actions can run.")
        db.add(Message(conversation_id=convo.id, role="assistant", content=answer, agent="approval"))
        db.commit()
        record_audit(db, user.id, "approval.created", f"approval_id={approval.id}; type={action}")
        return ChatResponse(conversation_id=convo.id, answer=answer, agent="approval",
                            approval_required=True, approval_id=approval.id)
    if settings.require_llm and not llm_available():
        raise HTTPException(status_code=503, detail="OPENAI_API_KEY is required when REQUIRE_LLM=true")
    try:
        answer, agent, citations = run_agent(db, payload.message, history)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Agent request failed: {type(exc).__name__}. Check server logs and model configuration.")
    db.add(Message(conversation_id=convo.id, role="assistant", content=answer, agent=agent))
    if convo.title == "New conversation":
        convo.title = payload.message[:80]
    convo.updated_at = datetime.now(timezone.utc)
    db.commit()
    record_audit(db, user.id, "agent.completed", f"conversation={convo.id}; agent={agent}")
    return ChatResponse(conversation_id=convo.id, answer=answer, agent=agent, citations=citations)

@app.get("/api/conversations")
def conversations(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.query(Conversation).filter_by(user_id=user.id).order_by(desc(Conversation.updated_at)).limit(100).all()
    return [{"id": x.id, "title": x.title, "updated_at": x.updated_at.isoformat()} for x in rows]

@app.get("/api/conversations/{conversation_id}")
def conversation_detail(conversation_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    convo = db.query(Conversation).filter_by(id=conversation_id, user_id=user.id).first()
    if not convo:
        raise HTTPException(status_code=404, detail="Conversation not found")
    messages = db.query(Message).filter_by(conversation_id=conversation_id).order_by(Message.id).all()
    return {"id": convo.id, "title": convo.title, "messages": [{"role": m.role, "content": m.content, "agent": m.agent} for m in messages]}

@app.post("/api/knowledge/upload")
async def upload_knowledge(file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    data = await file.read(settings.max_upload_mb * 1024 * 1024 + 1)
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail="File exceeds configured upload limit")
    try:
        doc, count, duplicate = ingest_document(db, file.filename or "upload", file.content_type or "application/octet-stream", data, user.id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    record_audit(db, user.id, "knowledge.ingested", f"document_id={doc.id}; chunks={count}; duplicate={duplicate}")
    return {"id": doc.id, "filename": doc.filename, "chunks_added": count, "duplicate": duplicate,
            "embedding_mode": "openai" if llm_available() else "lexical"}

@app.get("/api/knowledge")
def knowledge_list(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    docs = db.query(KnowledgeDocument).order_by(desc(KnowledgeDocument.created_at)).all()
    return [{"id": d.id, "filename": d.filename, "created_at": d.created_at.isoformat(),
             "chunks": len(d.chunks)} for d in docs]

@app.get("/api/approvals")
def approvals(db: Session = Depends(get_db), user: User = Depends(require_admin)):
    rows = db.query(Approval).order_by(desc(Approval.created_at)).limit(200).all()
    return [{"id": a.id, "username": db.get(User, a.user_id).username if db.get(User, a.user_id) else "unknown",
             "action_type": a.action_type, "requested_action": a.requested_action, "status": a.status,
             "created_at": a.created_at.isoformat(), "decision_comment": a.decision_comment, "action_result": a.action_result} for a in rows]

@app.post("/api/approvals/{approval_id}/decision")
def decide_approval(approval_id: int, payload: ApprovalDecision, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    approval = db.get(Approval, approval_id)
    if not approval:
        raise HTTPException(status_code=404, detail="Approval not found")
    if approval.status != "pending":
        raise HTTPException(status_code=409, detail="Approval has already been decided")
    approval.status = payload.decision
    approval.decision_comment = payload.comment[:2000]
    approval.decided_by = user.id
    approval.decided_at = datetime.now(timezone.utc)
    db.commit()
    execution = "not_performed"
    if payload.decision == "approved" and approval.action_payload:
        try:
            result = execute_action(approval.action_type, approval.action_payload)
            approval.action_result = str(result)[:8000]
            execution = "completed"
        except Exception as exc:
            approval.action_result = f"execution_error: {type(exc).__name__}: {str(exc)[:1000]}"
            execution = "failed"
        db.commit()
    record_audit(db, user.id, "approval.decided", f"approval_id={approval.id}; decision={payload.decision}; execution={execution}")
    return {"id": approval.id, "status": approval.status, "execution": execution, "result": approval.action_result}

@app.get("/api/audit")
def audit_events(db: Session = Depends(get_db), user: User = Depends(require_admin)):
    rows = db.query(AuditEvent).order_by(desc(AuditEvent.created_at)).limit(200).all()
    return [{"id": x.id, "event_type": x.event_type, "detail": x.detail,
             "created_at": x.created_at.isoformat()} for x in rows]


@app.post("/api/actions/request")
def request_action(payload: ActionRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Create an approval request; this endpoint never executes the requested action."""
    data = payload.payload
    if payload.action_type == "email.send":
        if set(data) - {"to", "subject", "body"} or not all(data.get(k) for k in ("to", "subject", "body")):
            raise HTTPException(status_code=400, detail="Email payload requires only to, subject and body")
        if len(data["body"]) > 20000 or len(data["subject"]) > 250:
            raise HTTPException(status_code=400, detail="Email content exceeds limits")
    elif payload.action_type == "slack.post":
        if set(data) != {"text"} or not data.get("text") or len(data["text"]) > 10000:
            raise HTTPException(status_code=400, detail="Slack payload requires text (max 10000 characters)")
    elif payload.action_type == "github.pull_request":
        required = ("owner", "repo", "branch", "title", "files")
        if not all(data.get(k) for k in required) or set(data) - set(required) - {"base", "body"}:
            raise HTTPException(status_code=400, detail="GitHub PR requires owner, repo, branch, title and files; optional base/body")
        if not isinstance(data["files"], list) or not 1 <= len(data["files"]) <= 30:
            raise HTTPException(status_code=400, detail="Provide 1 to 30 Git tree file entries")
        import re
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", data["owner"]) or not re.fullmatch(r"[A-Za-z0-9_.-]+", data["repo"]):
            raise HTTPException(status_code=400, detail="Invalid GitHub owner or repository name")
        if not re.fullmatch(r"[A-Za-z0-9._/-]+", data["branch"]) or ".." in data["branch"]:
            raise HTTPException(status_code=400, detail="Invalid Git branch name")
        for item in data["files"]:
            if not isinstance(item, dict) or set(item) != {"path", "mode", "type", "content"} or item["mode"] != "100644" or item["type"] != "blob":
                raise HTTPException(status_code=400, detail="Each Git tree entry must contain path, mode=100644, type=blob, content")
            if not isinstance(item["path"], str) or not isinstance(item["content"], str) or item["path"].startswith("/") or ".." in item["path"].split("/") or len(item["content"]) > 100000:
                raise HTTPException(status_code=400, detail="Unsafe Git path or file content too large")
    convo = ensure_conversation(db, user, payload.conversation_id)
    approval = Approval(user_id=user.id, conversation_id=convo.id, action_type=payload.action_type,
                        requested_action=f"Requested {payload.action_type}", action_payload=data, status="pending")
    db.add(approval); db.commit(); db.refresh(approval)
    record_audit(db, user.id, "action.requested", f"approval_id={approval.id}; action={payload.action_type}")
    return {"approval_id": approval.id, "status": "pending", "message": "Action queued for administrator approval; nothing has been executed."}

@app.post("/api/business/query")
def business_query(payload: SQLQueryRequest, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    try:
        result = run_readonly_query(payload.sql, payload.params)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Business database query failed: {type(exc).__name__}")
    record_audit(db, user.id, "business.sql.read", f"returned_rows={result['row_count']}")
    return result

@app.post("/api/engineering/run-tests")
async def engineering_run_tests(file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(require_admin)):
    if not (file.filename or "").lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="Upload a ZIP workspace archive")
    data = await file.read(settings.workspace_max_mb * 1024 * 1024 + 1)
    if len(data) > settings.workspace_max_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Workspace archive exceeds configured limit")
    try:
        result = run_pytest_zip(data)
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    record_audit(db, user.id, "engineering.tests", f"status={result['status']}; exit={result['exit_code']}")
    return result

@app.get("/api/integrations/status")
def integrations_status(user: User = Depends(require_admin)):
    from app.config import settings as cfg
    return {"github": bool(cfg.github_token), "slack": bool(cfg.slack_webhook_url),
            "smtp": bool(cfg.smtp_host and cfg.smtp_from), "business_database": bool(cfg.business_database_url),
            "docker_runner_enabled": cfg.enable_docker_runner}
