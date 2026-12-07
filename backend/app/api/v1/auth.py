"""Authentication and account endpoints."""

from __future__ import annotations

from fastapi import APIRouter, status

from app.api.deps import AuthServiceDep, CurrentUserDep, SettingsDep
from app.core.security import IssuedToken, verify_firebase_id_token
from app.schemas.auth import (
    AuthResponse,
    FirebaseAuthRequest,
    LoginRequest,
    RefreshRequest,
    RefreshResponse,
    RegisterRequest,
    UpdateProfileRequest,
    UserRead,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _auth_response(user, token: IssuedToken) -> AuthResponse:
    return AuthResponse(
        access_token=token.access_token,
        token_type=token.token_type,
        expires_at=token.expires_at,
        user=UserRead.model_validate(user),
    )


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED, summary="Create an account")
def register(payload: RegisterRequest, service: AuthServiceDep) -> AuthResponse:
    user, token = service.register(email=payload.email, password=payload.password, full_name=payload.full_name)
    return _auth_response(user, token)


@router.post("/login", response_model=AuthResponse, summary="Sign in")
def login(payload: LoginRequest, service: AuthServiceDep) -> AuthResponse:
    user, token = service.authenticate(email=payload.email, password=payload.password)
    return _auth_response(user, token)


@router.post("/firebase", response_model=AuthResponse, summary="Sign in with a Firebase ID token")
def firebase_login(payload: FirebaseAuthRequest, service: AuthServiceDep, settings: SettingsDep) -> AuthResponse:
    identity = verify_firebase_id_token(payload.id_token, settings=settings)
    user, _token = service.authenticate_firebase(identity=identity)
    # Use the verified Firebase ID token as the API bearer token (stateless, UID-derived).
    from datetime import datetime, timezone, timedelta
    token = IssuedToken(access_token=payload.id_token.strip(), token_type="bearer", expires_at=datetime.now(timezone.utc) + timedelta(hours=1))
    return _auth_response(user, token)


@router.post("/refresh", response_model=RefreshResponse, summary="Refresh access token")
def refresh_token(payload: RefreshRequest, settings: SettingsDep) -> RefreshResponse:
    from app.core.security import decode_access_token, create_access_token
    try:
        decoded = decode_access_token(payload.refresh_token, settings=settings)
        user_id = decoded.get("sub")
    except Exception:
        from app.core.exceptions import UnauthorizedError
        raise UnauthorizedError("Invalid or expired refresh token.")
    if not user_id:
        from app.core.exceptions import UnauthorizedError
        raise UnauthorizedError("Invalid refresh token.")
    token = create_access_token(user_id=user_id, settings=settings)
    return RefreshResponse(access_token=token.access_token, token_type=token.token_type, expires_at=token.expires_at)


@router.get("/me", response_model=UserRead, summary="Get the current user's profile")
def get_me(current_user: CurrentUserDep, service: AuthServiceDep) -> UserRead:
    user = service.get_user(current_user.owner_id)
    return UserRead.model_validate(user)


@router.patch("/me", response_model=UserRead, summary="Update the current user's profile")
def update_me(payload: UpdateProfileRequest, current_user: CurrentUserDep, service: AuthServiceDep) -> UserRead:
    user = service.update_profile(user_id=current_user.owner_id, full_name=payload.full_name)
    return UserRead.model_validate(user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, summary="Sign out")
def logout() -> None:
    # Firebase client signs out on frontend; backend tokens are stateless.
    return None
