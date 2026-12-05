from base64 import b64decode
from binascii import Error as Base64Error
from datetime import datetime, timezone
from hashlib import sha256
from typing import Any
from urllib.parse import urlencode
import secrets
import time

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import RedirectResponse
import httpx
import os

from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from .auth import authenticate_user, create_access_token, get_current_user, get_or_create_oauth_user, get_signed_in_user, register_user, require_roles
from .database import SessionLocal, UserRecord

from .agent import config_status, configure, invoke
from .mcp import list_mcp_servers
from .skills import list_skills
from .services.opportunities import list_competitions, list_opportunities, list_technology_frontier
from .services.paper_calls import list_paper_calls
from .services.web_search import search_web
from .database import append_session_message, get_session_snapshot
from .database import delete_session as db_delete_session, get_project_state as db_get_project_state, get_session as db_get_session, increment_usage, list_project_states, list_sessions, save_project_state, save_session

app = FastAPI(title="Roadwise LangGraph Agent")
cors_origins = [item.strip() for item in os.getenv("ROADWISE_CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",") if item.strip()]
app.add_middleware(CORSMiddleware, allow_origins=cors_origins, allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"], allow_headers=["Content-Type", "Authorization"])

OAUTH_STATES: dict[str, tuple[str, float]] = {}
OAUTH_PROVIDERS = {"github", "google"}


def oauth_config(provider: str) -> tuple[str, str, str]:
    frontend_url = os.getenv("ROADWISE_FRONTEND_URL", "http://localhost:3000").rstrip("/")
    api_url = os.getenv("ROADWISE_API_URL", "http://127.0.0.1:4000").rstrip("/")
    if provider == "github":
        return os.getenv("GITHUB_CLIENT_ID", ""), os.getenv("GITHUB_CLIENT_SECRET", ""), f"{api_url}/api/auth/oauth/github/callback"
    return os.getenv("GOOGLE_CLIENT_ID", ""), os.getenv("GOOGLE_CLIENT_SECRET", ""), f"{api_url}/api/auth/oauth/google/callback"


def oauth_redirect_url(user: UserRecord) -> str:
    frontend_url = os.getenv("ROADWISE_FRONTEND_URL", "http://localhost:3000").rstrip("/")
    query = urlencode({"oauth_token": create_access_token(user), "email": user.email, "role": user.role})
    return f"{frontend_url}/#{query}"


def normalize_project_stages(value: Any) -> list[dict[str, Any]] | None:
    if not isinstance(value, list):
        return None
    stages = []
    for item in value:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or item.get("label") or "").strip()
        if not name:
            continue
        tasks = item.get("tasks")
        order = len(stages) + 1
        stages.append({
            "id": str(item.get("id") or f"stage-{order}"),
            "name": name,
            "description": str(item.get("description") or ""),
            "tasks": [task.strip() for task in tasks if isinstance(task, str) and task.strip()] if isinstance(tasks, list) else [],
            "order": order,
        })
    return stages or None


class AgentConfig(BaseModel):
    apiKey: str = Field(min_length=1)
    model: str = "deepseek-v4-flash"
    baseUrl: str = "https://api.deepseek.com/v1"

class AgentModel(BaseModel):
    model: str = Field(min_length=1)


class AuthRequest(BaseModel):
    email: str
    password: str


AVATAR_MAX_BYTES = 2 * 1024 * 1024
AVATAR_TYPES = {"image/png", "image/jpeg", "image/webp", "image/gif"}


class AvatarRequest(BaseModel):
    avatar: str = Field(max_length=4 * ((AVATAR_MAX_BYTES + 2) // 3) + 32)
    onlyIfMissing: bool = False


class RoleRequest(BaseModel):
    role: str = Field(pattern="^(admin|member|viewer)$")


@app.get("/api/health")
async def health():
    return {"ok": True, "service": "roadwise-langgraph-agent"}


@app.post("/api/auth/register")
async def register(payload: AuthRequest):
    try:
        user = register_user(payload.email, payload.password)
        return {"user": {"id": user.user_id, "email": user.email, "role": user.role}, "accessToken": create_access_token(user)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/auth/login")
async def login(payload: AuthRequest):
    user = authenticate_user(payload.email, payload.password)
    if not user:
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    return {"user": {"id": user.user_id, "email": user.email, "role": user.role}, "accessToken": create_access_token(user)}


@app.get("/api/auth/me")
async def me(user: dict[str, str] = Depends(get_current_user)):
    return {"user": user}


@app.get("/api/auth/avatar")
def get_avatar(user: dict[str, str] = Depends(get_signed_in_user)):
    with SessionLocal() as db:
        avatar = db.scalar(select(UserRecord.avatar_data_url).where(UserRecord.user_id == user["user_id"]))
    return {"avatar": avatar}


@app.put("/api/auth/avatar")
def save_avatar(payload: AvatarRequest, user: dict[str, str] = Depends(get_signed_in_user)):
    header, _, encoded = payload.avatar.partition(",")
    media_type = header.removeprefix("data:").removesuffix(";base64")
    if media_type not in AVATAR_TYPES or header != f"data:{media_type};base64":
        raise HTTPException(status_code=422, detail="请选择 PNG、JPEG、WebP 或 GIF 图片")
    try:
        decoded = b64decode(encoded, validate=True)
    except (Base64Error, ValueError) as exc:
        raise HTTPException(status_code=422, detail="无法读取头像图片") from exc
    if not 0 < len(decoded) <= AVATAR_MAX_BYTES:
        raise HTTPException(status_code=422, detail="头像图片须小于或等于 2MB")
    account = UserRecord.user_id == user["user_id"]
    statement = update(UserRecord).where(account, UserRecord.is_active.is_(True))
    if payload.onlyIfMissing:
        statement = statement.where(UserRecord.avatar_data_url.is_(None))
    with SessionLocal() as db:
        avatar = db.scalar(statement.values(avatar_data_url=payload.avatar).returning(UserRecord.avatar_data_url))
        if avatar is None and payload.onlyIfMissing:
            avatar = db.scalar(select(UserRecord.avatar_data_url).where(account, UserRecord.is_active.is_(True)))
        if avatar is None:
            raise HTTPException(status_code=401, detail="账号不可用")
        db.commit()
    return {"avatar": avatar}


@app.get("/api/auth/oauth/{provider}/start")
async def oauth_start(provider: str):
    if provider not in OAUTH_PROVIDERS:
        raise HTTPException(status_code=404, detail="不支持的登录提供方")
    client_id, client_secret, redirect_uri = oauth_config(provider)
    if not client_id or not client_secret:
        raise HTTPException(status_code=503, detail=f"尚未配置 {provider.title()} OAuth 客户端密钥")
    state = secrets.token_urlsafe(32)
    OAUTH_STATES[state] = (provider, time.time() + 600)
    if provider == "github":
        params = {"client_id": client_id, "redirect_uri": redirect_uri, "scope": "read:user user:email", "state": state}
        url = "https://github.com/login/oauth/authorize?" + urlencode(params)
    else:
        params = {"client_id": client_id, "redirect_uri": redirect_uri, "response_type": "code", "scope": "openid email profile", "state": state, "access_type": "online", "prompt": "select_account"}
        url = "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params)
    return RedirectResponse(url)


@app.get("/api/auth/oauth/{provider}/callback")
async def oauth_callback(provider: str, code: str = "", state: str = "", error: str | None = None):
    state_record = OAUTH_STATES.pop(state, None)
    if error or not state_record or state_record[0] != provider or state_record[1] < time.time():
        raise HTTPException(status_code=400, detail="OAuth 登录已取消或已过期")
    client_id, client_secret, redirect_uri = oauth_config(provider)
    if not code:
        raise HTTPException(status_code=400, detail="OAuth 未返回授权码")
    async with httpx.AsyncClient(timeout=15) as client:
        if provider == "github":
            token_response = await client.post("https://github.com/login/oauth/access_token", data={"client_id": client_id, "client_secret": client_secret, "code": code, "redirect_uri": redirect_uri}, headers={"Accept": "application/json"})
            token_response.raise_for_status()
            access_token = token_response.json().get("access_token")
            if not access_token:
                raise HTTPException(status_code=400, detail="GitHub 未返回访问令牌")
            headers = {"Authorization": f"Bearer {access_token}", "Accept": "application/vnd.github+json"}
            profile = (await client.get("https://api.github.com/user", headers=headers)).json()
            emails = (await client.get("https://api.github.com/user/emails", headers=headers)).json()
            email = next((item.get("email") for item in emails if item.get("primary") and item.get("verified")), None) or profile.get("email")
        else:
            token_response = await client.post("https://oauth2.googleapis.com/token", data={"client_id": client_id, "client_secret": client_secret, "code": code, "redirect_uri": redirect_uri, "grant_type": "authorization_code"})
            token_response.raise_for_status()
            access_token = token_response.json().get("access_token")
            if not access_token:
                raise HTTPException(status_code=400, detail="Google 未返回访问令牌")
            profile = (await client.get("https://openidconnect.googleapis.com/v1/userinfo", headers={"Authorization": f"Bearer {access_token}"})).json()
            email = profile.get("email") if profile.get("email_verified") else None
    try:
        user = get_or_create_oauth_user(str(email or ""))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return RedirectResponse(oauth_redirect_url(user))


@app.get("/api/auth/users")
async def users(_: dict[str, str] = Depends(require_roles("admin"))):
    with SessionLocal() as db:
        records = db.query(UserRecord).order_by(UserRecord.created_at.desc()).all()
        return {"users": [{"id": item.user_id, "email": item.email, "role": item.role, "isActive": item.is_active} for item in records]}


@app.patch("/api/auth/users/{user_id}/role")
async def update_user_role(user_id: str, payload: RoleRequest, _: dict[str, str] = Depends(require_roles("admin"))):
    with SessionLocal.begin() as db:
        user = db.get(UserRecord, user_id)
        if not user:
            raise HTTPException(status_code=404, detail="用户不存在")
        user.role = payload.role
        return {"id": user.user_id, "email": user.email, "role": user.role, "isActive": user.is_active}


@app.get("/api/project-agent/config")
async def get_config():
    return config_status()

@app.get("/api/project-agent/usage")
async def get_usage(user: dict[str, str] = Depends(get_current_user)):
    # DeepSeek 账单以 token 为准；在未返回账单明细时，提供字符到 token 的保守估算。
    stats = increment_usage(0, 0, user["user_id"])
    input_tokens = round(stats.get("inputChars", 0) / 2)
    output_tokens = round(stats.get("outputChars", 0) / 2)
    return {**stats, "inputTokensEstimated": input_tokens, "outputTokensEstimated": output_tokens, "totalTokensEstimated": input_tokens + output_tokens}

@app.get("/api/project-agent/skills")
async def get_skills():
    return {"skills": list_skills(), "mcpServers": list_mcp_servers()}


@app.get("/api/opportunities/{category}")
async def get_opportunities(category: str, refresh: bool = False):
    if category not in {"events", "technology", "investment"}:
        raise HTTPException(status_code=404, detail="不支持的机会类型")
    return await list_opportunities(category, force_refresh=refresh)


@app.get("/api/technology-frontier")
async def get_technology_frontier(refresh: bool = False):
    return await list_technology_frontier(force_refresh=refresh)


@app.get("/api/competitions")
async def get_competitions(view: str = "active"):
    if view not in {"registering", "upcoming", "active", "all"}:
        raise HTTPException(status_code=422, detail="view 只能是 registering、upcoming、active 或 all")
    return list_competitions(view)  # type: ignore[arg-type]


@app.get("/api/paper-calls")
async def get_paper_calls(refresh: bool = False):
    return await list_paper_calls(force_refresh=refresh)


@app.get("/api/search")
async def search(query: str, limit: int = 8, _: dict[str, str] = Depends(get_current_user)):
    """前端或 Agent 调试用的公开联网检索入口。"""
    if not query.strip():
        raise HTTPException(status_code=422, detail="query 不能为空")
    return await search_web(query, limit)

@app.get("/api/project-agent/sessions/{session_id}")
async def get_session(session_id: str, user: dict[str, str] = Depends(get_current_user)):
    messages, deleted = get_session_snapshot(session_id, user["user_id"])
    return {"sessionId": session_id, "messages": messages, "deleted": deleted}


@app.get("/api/project-agent/sessions")
async def get_sessions(user: dict[str, str] = Depends(get_current_user)):
    return {"sessions": list_sessions(user["user_id"])}

@app.get("/api/project-agent/projects/{project_id}")
async def get_project_state(project_id: str, user: dict[str, str] = Depends(get_current_user)):
    return db_get_project_state(project_id, user["user_id"]) or {"projectId": project_id, "attachments": [], "graph": [], "reviews": []}


@app.get("/api/project-agent/projects")
async def get_projects(user: dict[str, str] = Depends(get_current_user)):
    return {"projects": list_project_states(user["user_id"])}


@app.put("/api/project-agent/sessions/{session_id}")
async def put_session(session_id: str, payload: dict[str, Any], user: dict[str, str] = Depends(get_current_user)):
    messages = payload.get("messages")
    if "messages" in payload and not isinstance(messages, list):
        raise HTTPException(status_code=422, detail="messages 必须是数组")
    title, pinned = payload.get("title"), payload.get("pinned")
    try:
        saved = save_session(
            session_id, messages, str(title)[:240] if title else None, user["user_id"],
            pinned=pinned if isinstance(pinned, bool) else None,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    if not saved:
        raise HTTPException(status_code=410, detail="会话已删除或不存在")
    return {"sessionId": session_id, "messages": db_get_session(session_id, user["user_id"]) if messages is not None else None}


@app.delete("/api/project-agent/sessions/{session_id}")
async def delete_agent_session(session_id: str, user: dict[str, str] = Depends(get_current_user)):
    try:
        deleted = db_delete_session(session_id, user["user_id"])
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return {"sessionId": session_id, "deleted": deleted}


@app.put("/api/project-agent/projects/{project_id}")
async def put_project(project_id: str, state: dict[str, Any], user: dict[str, str] = Depends(get_current_user)):
    save_project_state(project_id, state, user["user_id"])
    return db_get_project_state(project_id, user["user_id"])


@app.post("/api/project-agent/config")
async def save_config(config: AgentConfig):
    try:
        configure(config.apiKey, config.model, config.baseUrl)
        return config_status()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@app.post("/api/project-agent/model")
async def save_model(config: AgentModel):
    try:
        from .agent import update_model
        update_model(config.model)
        return config_status()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/project-agent")
async def project_agent(request: dict[str, Any], user: dict[str, str] = Depends(get_current_user)):
    if request.get("action") not in {"chat", "generate", "update", "review"}:
        raise HTTPException(status_code=400, detail="不支持的 Agent action")
    try:
        requested_session = request.get("sessionId")
        if requested_session is not None and (
            not isinstance(requested_session, str) or not requested_session.strip() or len(requested_session) > 180
        ):
            raise HTTPException(status_code=422, detail="会话 ID 无效")
        session_id = requested_session or "default"
        text = str(request.get("displayMessage") or request.get("message") or "")
        user_message = {"role": "user", "text": text}
        if isinstance(request.get("skills"), list):
            user_message["skills"] = request["skills"]
        if isinstance(request.get("attachments"), list):
            user_message["attachments"] = [
                {key: item[key] for key in ("name", "isFolder", "fileCount") if key in item}
                for item in request["attachments"] if isinstance(item, dict)
            ]
        title = str(request.get("sessionTitle") or text.strip()[:24] or "新会话")[:240]
        messages = append_session_message(session_id, user_message, user["user_id"], title=title, create=True)
        if messages is None:
            raise HTTPException(status_code=410, detail="会话已删除，请新建会话")
        action = request["action"]
        project_id = request.get("projectId")
        session_project = requested_session and project_id in (None, "", "current-project")
        if session_project:
            project_id = f"session:{sha256(session_id.encode()).hexdigest()}"
        else:
            project_id = project_id or "current-project"
        original_state = db_get_project_state(project_id, user["user_id"]) or {}
        project_context = dict(original_state)
        legacy_stages = project_context.pop("graph", None)
        if "stages" not in project_context:
            project_context["stages"] = normalize_project_stages(legacy_stages) or []
        if session_project and not project_context["stages"]:
            # An older conversation can supply its own plan without reading the legacy shared project.
            for message in reversed(messages[:-1]):
                previous = message.get("result")
                if message.get("role") != "agent" or not isinstance(previous, dict) or previous.get("action") not in {"generate", "update"}:
                    continue
                stages = normalize_project_stages(previous.get("stages") or previous.get("graph"))
                if stages:
                    project_context["stages"] = stages
                    for key in ("projectName", "projectType", "summary"):
                        if previous.get(key):
                            project_context.setdefault(key, previous[key])
                    break
        request_for_agent = {
            **request,
            "projectId": project_id,
            "conversation": messages[:-1][-12:],
            "projectContext": project_context,
        }
        result = await invoke(request_for_agent)
        result["projectId"] = project_id

        if action in {"generate", "update"}:
            result.pop("graph", None)
            result["stages"] = normalize_project_stages(result.get("stages"))

        if action == "review" or (action in {"generate", "update"} and result["stages"] is not None):
            state = db_get_project_state(project_id, user["user_id"]) or {"projectId": project_id}
            uploaded = request.get("attachments") or []
            if action == "generate":
                for key in ("projectName", "projectType", "typeReason", "summary", "stages"):
                    if key in result:
                        state[key] = result[key]
                if result.get("projectType") in {"个人项目", "创业项目", "企业项目"}:
                    state["client"] = result["projectType"]
                originals = {item["name"]: item for item in uploaded if isinstance(item, dict) and item.get("name")}
                summaries = result.get("attachments")
                state["attachments"] = [
                    {**originals.get(item.get("name"), {}), **item}
                    for item in summaries if isinstance(item, dict)
                ] if isinstance(summaries, list) and summaries else uploaded
            elif action == "update":
                if state.get("stages", state.get("graph")) != original_state.get("stages", original_state.get("graph")):
                    raise HTTPException(status_code=409, detail="项目计划已有更新，请重试本次编辑")
                state["stages"] = result["stages"]
                state["edits"] = [*(state.get("edits") or []), result]
            else:
                existing_materials = state.get("attachments") or []
                material_names = {item.get("name") for item in existing_materials if isinstance(item, dict)}
                state["attachments"] = [
                    *existing_materials,
                    *(item for item in uploaded if isinstance(item, dict) and item.get("name") not in material_names),
                ]
                state["reviews"] = [*(state.get("reviews") or []), result]
                versions = state.get("reviewVersions") or []
                state["reviewVersions"] = [*versions, {
                    "version": f"v{len(versions) + 1}",
                    "date": datetime.now(timezone.utc).isoformat(),
                    "attachments": [item["name"] for item in uploaded if isinstance(item, dict) and item.get("name")],
                    "result": result,
                }]
            state["userQuestions"] = [*(state.get("userQuestions") or []), request.get("message", "")]
            state["materialAnalysis"] = result.get("message") or state.get("materialAnalysis", "")
            save_project_state(project_id, state, user["user_id"])
        reply = {"role": "agent", "text": result.get("message") or "Agent 已返回结果。", "result": result}
        saved_messages = append_session_message(session_id, reply, user["user_id"])
        if saved_messages is None:
            raise HTTPException(status_code=410, detail="会话已删除")
        increment_usage(len(text), len(reply["text"]), user["user_id"])
        return {**result, "sessionId": session_id, "sessionMessages": saved_messages}
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except HTTPException:
        raise
    except RuntimeError as exc:
        raise HTTPException(status_code=503 if "尚未配置" in str(exc) else 502, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Agent 调用失败：{exc}") from exc
