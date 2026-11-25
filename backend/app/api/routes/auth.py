from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import create_access_token, hash_password, verify_password
from app.db import models as M
from app.db.session import get_db
from app.schemas import DemoLoginIn, LoginIn, PasswordChangeIn, RegisterIn, TokenOut, UserOut, UserUpdateIn
from app.services.common import log_event

router = APIRouter(prefix="/api/auth", tags=["Auth"])


def _token(db: Session, u: M.User) -> TokenOut:
    u.last_login_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    log_event(db, u.id, "login")
    tok, exp = create_access_token(u.id, u.role)
    return TokenOut(access_token=tok, expires_in=exp, user=UserOut.model_validate(u))


@router.post("/register", response_model=TokenOut, status_code=201, summary="Đăng ký tài khoản")
def register(data: RegisterIn, db: Session = Depends(get_db)):
    email = data.email.lower()
    if db.scalar(select(M.User).where(func.lower(M.User.email) == email)):
        raise AppError(409, "email_taken", "Email đã được sử dụng")
    u = M.User(email=email, password_hash=hash_password(data.password), full_name=data.full_name, role="user")
    db.add(u)
    db.commit()
    db.add(M.LearnerProfile(user_id=u.id))
    db.commit()
    log_event(db, u.id, "register")
    return _token(db, u)


@router.post("/login", response_model=TokenOut, summary="Đăng nhập")
def login(data: LoginIn, db: Session = Depends(get_db)):
    u = db.scalar(select(M.User).where(func.lower(M.User.email) == data.email.strip().lower()))
    if u is None or not verify_password(data.password, u.password_hash):
        raise AppError(401, "bad_credentials", "Email hoặc mật khẩu không đúng")
    if not u.is_active:
        raise AppError(403, "inactive_user", "Tài khoản đã bị khóa")
    return _token(db, u)


@router.get("/demo-accounts", summary="Danh sách tài khoản demo (người học thật của bộ dữ liệu)")
def demo_accounts(db: Session = Depends(get_db)):
    """Chọn các người học có hồ sơ đầy đủ 3 trường và lịch sử dài để minh họa luồng CF + CBF."""
    n = (select(M.Interaction.user_id, func.count().label("n")).where(M.Interaction.status.in_(M.LEARNED_STATUSES))
         .group_by(M.Interaction.user_id).subquery())
    rows = db.execute(select(M.User, M.LearnerProfile, n.c.n).join(M.LearnerProfile, M.LearnerProfile.user_id == M.User.id)
                      .join(n, n.c.user_id == M.User.id)
                      .where(M.User.is_dataset_user, M.User.is_active, M.LearnerProfile.field_of_study.is_not(None),
                             M.LearnerProfile.career_goal.is_not(None), M.LearnerProfile.interests.is_not(None),
                             n.c.n.between(4, 12))
                      .order_by(n.c.n.desc(), M.User.id).limit(8)).all()
    return {"password_hint": "Mật khẩu demo được cấu hình bằng DEMO_PASSWORD trong .env",
            "demo_login_enabled": get_settings().env == "development",
            "accounts": [{"user_id": u.id, "email": u.email, "full_name": u.full_name, "field_of_study": p.field_of_study,
                          "career_goal": p.career_goal, "interests": p.interests, "n_history": int(k)} for u, p, k in rows]}


@router.post("/demo-login", response_model=TokenOut, summary="Đăng nhập nhanh bằng tài khoản demo (chỉ môi trường development)")
def demo_login(data: DemoLoginIn, db: Session = Depends(get_db)):
    if get_settings().env != "development":
        raise AppError(403, "demo_disabled", "Đăng nhập demo chỉ bật ở môi trường development")
    u = db.get(M.User, data.user_id)
    if u is None or not u.is_dataset_user or not u.is_active:
        raise AppError(404, "not_found", "Không tìm thấy tài khoản demo")
    return _token(db, u)


@router.get("/me", response_model=UserOut, summary="Thông tin tài khoản hiện tại")
def me(user: M.User = Depends(current_user)):
    return user


@router.put("/me", response_model=UserOut, summary="Cập nhật thông tin cá nhân")
def update_me(data: UserUpdateIn, user: M.User = Depends(current_user), db: Session = Depends(get_db)):
    user.full_name = data.full_name
    db.commit()
    return user


@router.put("/me/password", status_code=204, summary="Đổi mật khẩu")
def change_password(data: PasswordChangeIn, user: M.User = Depends(current_user), db: Session = Depends(get_db)):
    if not verify_password(data.current_password, user.password_hash):
        raise AppError(400, "bad_password", "Mật khẩu hiện tại không đúng")
    try:
        RegisterIn.strong(data.new_password)
    except ValueError as e:
        raise AppError(422, "weak_password", str(e)) from e
    user.password_hash = hash_password(data.new_password)
    db.commit()


@router.post("/logout", status_code=204, summary="Đăng xuất (client hủy token)")
def logout(user: M.User = Depends(current_user), db: Session = Depends(get_db)):
    log_event(db, user.id, "logout")
