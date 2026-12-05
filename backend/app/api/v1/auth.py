"""Authentication and account endpoints."""

from __future__ import annotations

from fastapi import APIRouter, status

from app.api.deps import AuthServiceDep, CurrentUserDep, DbSession, SettingsDep
from app.core.security import IssuedToken, verify_firebase_id_token
from app.db.models import User
from app.schemas.auth import (
    AuthResponse,
    FirebaseAuthRequest,
    LoginRequest,
    RegisterRequest,
    UpdateProfileRequest,
    UserRead,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _auth_response(user: User, token: IssuedToken) -> AuthResponse:
    return AuthResponse(
        access_token=token.access_token,
        token_type=token.token_type,
        expires_at=token.expires_at,
        user=UserRead.model_validate(user),
    )


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an account",
)
def register(
    payload: RegisterRequest,
    service: AuthServiceDep,
    session: DbSession,
) -> AuthResponse:
    user, token = service.register(
        email=payload.email,
        password=payload.password,
        full_name=payload.full_name,
    )
    session.commit()
    return _auth_response(user, token)


@router.post(
    "/login",
    response_model=AuthResponse,
    summary="Sign in and receive an access token",
)
def login(
    payload: LoginRequest,
    service: AuthServiceDep,
) -> AuthResponse:
    user, token = service.login(
        email=payload.email,
        password=payload.password,
    )
    return _auth_response(user, token)


@router.post(
    "/firebase",
    response_model=AuthResponse,
    summary="Exchange a Firebase ID token for an API session",
)
def firebase_login(
    payload: FirebaseAuthRequest,
    service: AuthServiceDep,
    session: DbSession,
    settings: SettingsDep,
) -> AuthResponse:
    identity = verify_firebase_id_token(payload.id_token, settings)
    user, token = service.authenticate_firebase(
        identity=identity,
        full_name=payload.full_name,
    )
    session.commit()
    return _auth_response(user, token)


@router.get("/me", response_model=UserRead, summary="Read the current account")
def read_me(
    current_user: CurrentUserDep,
    service: AuthServiceDep,
) -> UserRead:
    return UserRead.model_validate(service.get_user(current_user.owner_id))


@router.patch(
    "/me",
    response_model=UserRead,
    summary="Update the current account",
)
def update_me(
    payload: UpdateProfileRequest,
    current_user: CurrentUserDep,
    service: AuthServiceDep,
    session: DbSession,
) -> UserRead:
    user = service.update_profile(
        current_user.owner_id, full_name=payload.full_name
    )
    session.commit()
    return UserRead.model_validate(user)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Invalidate the client session",
)
def logout() -> None:
    # Stateless tokens are discarded by the client. Keeping the endpoint makes
    # the contract explicit and gives future server-side revocation a home.
    return None
