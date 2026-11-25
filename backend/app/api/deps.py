from __future__ import annotations

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.security import decode_token
from app.db import models as M
from app.db.session import get_db

bearer = HTTPBearer(auto_error=False)


def _user_from_token(db: Session, cred: HTTPAuthorizationCredentials | None) -> M.User | None:
    if cred is None:
        return None
    try:
        payload = decode_token(cred.credentials)
    except jwt.ExpiredSignatureError as e:
        raise AppError(401, "token_expired", "Phiên đăng nhập đã hết hạn") from e
    except jwt.PyJWTError as e:
        raise AppError(401, "invalid_token", "Token không hợp lệ") from e
    user = db.get(M.User, int(payload["sub"]))
    if user is None or not user.is_active:
        raise AppError(401, "inactive_user", "Tài khoản không tồn tại hoặc đã bị khóa")
    return user


def current_user(db: Session = Depends(get_db), cred: HTTPAuthorizationCredentials | None = Depends(bearer)) -> M.User:
    user = _user_from_token(db, cred)
    if user is None:
        raise AppError(401, "not_authenticated", "Vui lòng đăng nhập")
    return user


def optional_user(db: Session = Depends(get_db), cred: HTTPAuthorizationCredentials | None = Depends(bearer)) -> M.User | None:
    return _user_from_token(db, cred)


def admin_user(user: M.User = Depends(current_user)) -> M.User:
    if user.role != "admin":
        raise AppError(403, "forbidden", "Chỉ quản trị viên được truy cập")
    return user
