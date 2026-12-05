from __future__ import annotations

import os
import secrets
from uuid import uuid4

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from passlib.context import CryptContext

from ..models.database import SessionLocal, UserRecord

JWT_SECRET = os.getenv("ROADWISE_JWT_SECRET", "")
AUTH_REQUIRED = os.getenv("ROADWISE_AUTH_REQUIRED", "false").lower() == "true"
if AUTH_REQUIRED and len(JWT_SECRET) < 32:
    raise RuntimeError("生产环境必须配置至少 32 位 ROADWISE_JWT_SECRET")
JWT_ALGORITHM = "HS256"
password_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
bearer = HTTPBearer(auto_error=False)


def _claims(user: UserRecord) -> dict[str, str]:
    return {"sub": user.user_id, "email": user.email, "role": user.role}


def create_access_token(user: UserRecord) -> str:
    return jwt.encode(_claims(user), JWT_SECRET or "development-only-secret", algorithm=JWT_ALGORITHM)


def get_current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> dict[str, str]:
    if not AUTH_REQUIRED:
        return {"user_id": "system", "email": "system@roadwise.local", "role": "admin"}
    return get_signed_in_user(credentials)


def get_signed_in_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> dict[str, str]:
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="需要登录")
    try:
        payload = jwt.decode(credentials.credentials, JWT_SECRET or "development-only-secret", algorithms=[JWT_ALGORITHM])
        user_id = str(payload.get("sub", ""))
    except JWTError as exc:
        raise HTTPException(status_code=401, detail="登录凭证无效") from exc
    with SessionLocal() as db:
        user = db.get(UserRecord, user_id)
        if not user or not user.is_active or user.user_id == "system":
            raise HTTPException(status_code=401, detail="用户不存在或已禁用")
        return {"user_id": user.user_id, "email": user.email, "role": user.role}


def require_roles(*roles: str):
    def dependency(user: dict[str, str] = Depends(get_current_user)):
        if user["role"] not in roles:
            raise HTTPException(status_code=403, detail="权限不足")
        return user
    return dependency


def register_user(email: str, password: str, role: str = "member") -> UserRecord:
    if len(password) < 12:
        raise ValueError("密码至少需要 12 位")
    with SessionLocal.begin() as db:
        existing = db.query(UserRecord).filter(UserRecord.email == email.lower()).first()
        if existing:
            raise ValueError("用户名已注册")
        user = UserRecord(user_id=str(uuid4()), email=email.lower(), password_hash=password_context.hash(password), role=role)
        db.add(user)
        return user


def authenticate_user(email: str, password: str) -> UserRecord | None:
    with SessionLocal() as db:
        user = db.query(UserRecord).filter(UserRecord.email == email.lower()).first()
        return user if user and user.is_active and password_context.verify(password, user.password_hash) else None


def get_or_create_oauth_user(email: str) -> UserRecord:
    normalized_email = email.strip().lower()
    if not normalized_email:
        raise ValueError("OAuth 提供方未返回可用邮箱")
    with SessionLocal.begin() as db:
        user = db.query(UserRecord).filter(UserRecord.email == normalized_email).first()
        if user:
            if not user.is_active:
                raise ValueError("账号已被禁用")
            return user
        user = UserRecord(
            user_id=str(uuid4()),
            email=normalized_email,
            password_hash=password_context.hash(secrets.token_urlsafe(32)),
            role="member",
        )
        db.add(user)
        return user
