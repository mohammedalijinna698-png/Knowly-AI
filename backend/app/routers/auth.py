from datetime import datetime, timezone
from typing import Dict, Tuple

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import RevokedToken, User
from app.schemas import (
    AuthTokenResponse,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    LogoutResponse,
    UserLoginRequest,
    UserOut,
    UserProfileUpdateRequest,
    UserRegisterRequest,
)
from app.services.activity_service import record_activity
from app.utils.rate_limit import rate_limit
from app.utils.security import (
    create_access_token,
    get_current_user,
    get_current_user_and_token,
    hash_password,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

auth_rate_limit = rate_limit("auth", lambda: settings.rate_limit_auth_per_min)


@router.post(
    "/register",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new Knowly AI user account",
    dependencies=[Depends(auth_rate_limit)],
)
def register_user(payload: UserRegisterRequest, db: Session = Depends(get_db)):
    normalized_email = payload.email.strip().lower()

    existing = db.query(User).filter(User.email == normalized_email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email address already exists.",
        )

    user = User(
        full_name=payload.full_name,
        email=normalized_email,
        hashed_password=hash_password(payload.password),
        is_admin=normalized_email in settings.admin_email_list,
    )

    try:
        db.add(user)
        db.flush()
        record_activity(
            db=db,
            user_id=user.id,
            action_type="auth",
            title="Created Knowly AI account",
        )
        db.commit()
        db.refresh(user)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email address already exists.",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to register user in PostgreSQL.",
        ) from exc

    token, expires_in = create_access_token(
        user_id=user.id,
        email=user.email,
        remember_me=False,
    )
    return AuthTokenResponse(
        access_token=token,
        expires_in=expires_in,
        user=UserOut.model_validate(user),
    )


@router.post(
    "/login",
    response_model=AuthTokenResponse,
    summary="Authenticate user and issue JWT access token",
    dependencies=[Depends(auth_rate_limit)],
)
def login_user(payload: UserLoginRequest, db: Session = Depends(get_db)):
    normalized_email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == normalized_email).first()

    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has been deactivated.",
        )

    token, expires_in = create_access_token(
        user_id=user.id,
        email=user.email,
        remember_me=payload.remember_me,
    )
    try:
        record_activity(
            db=db,
            user_id=user.id,
            action_type="auth",
            title="Signed in to Knowly AI",
        )
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to record sign-in session in the database.",
        ) from exc

    return AuthTokenResponse(
        access_token=token,
        expires_in=expires_in,
        user=UserOut.model_validate(user),
    )


@router.get(
    "/me",
    response_model=UserOut,
    summary="Get the currently authenticated user",
)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user


@router.put(
    "/me",
    response_model=UserOut,
    summary="Update the currently authenticated user's profile",
)
def update_me(
    payload: UserProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    current_user.full_name = payload.full_name
    if payload.role is not None:
        current_user.role = payload.role

    try:
        db.add(current_user)
        record_activity(
            db=db,
            user_id=current_user.id,
            action_type="settings",
            title="Updated profile information",
        )
        db.commit()
        db.refresh(current_user)
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to update user profile in PostgreSQL.",
        ) from exc

    return current_user


@router.post(
    "/forgot-password",
    response_model=ForgotPasswordResponse,
    summary="Request password reset guidance without leaking account existence",
    dependencies=[Depends(auth_rate_limit)],
)
def forgot_password(_payload: ForgotPasswordRequest):
    return ForgotPasswordResponse(
        accepted=True,
        message=(
            "If an account exists for that email address, password reset "
            "instructions have been queued. Contact your workspace admin if "
            "email delivery is not configured in this environment."
        ),
    )


@router.post(
    "/logout",
    response_model=LogoutResponse,
    summary="Revoke the current JWT session",
)
def logout_user(
    auth_data: Tuple[User, Dict] = Depends(get_current_user_and_token),
    db: Session = Depends(get_db),
):
    _user, payload = auth_data
    jti = payload["jti"]
    exp_ts = payload.get("exp")
    expires_at = (
        datetime.fromtimestamp(exp_ts, tz=timezone.utc)
        if exp_ts
        else datetime.now(timezone.utc)
    )

    existing = db.query(RevokedToken).filter(RevokedToken.jti == jti).first()
    if not existing:
        try:
            db.add(RevokedToken(jti=jti, expires_at=expires_at))
            db.commit()
        except SQLAlchemyError as exc:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Failed to revoke session token.",
            ) from exc

    return LogoutResponse(
        logged_out=True,
        message="You have been signed out successfully.",
    )
