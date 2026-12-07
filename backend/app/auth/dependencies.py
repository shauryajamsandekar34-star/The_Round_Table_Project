from collections.abc import AsyncGenerator
from typing import Optional

from fastapi import Depends, Header, HTTPException, Request, WebSocket, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Subscription, User
from .firebase import FirebaseClaims, InvalidAuthTokenError


async def get_db(request: Request) -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency yielding an async database session."""
    session_factory = request.app.state.session_factory
    async with session_factory() as session:
        yield session


async def upsert_user_from_claims(
    db: AsyncSession,
    claims: FirebaseClaims,
) -> User:
    """Find or create a User record and ensure a baseline free subscription."""
    result = await db.execute(
        select(User).where(User.firebase_uid == claims.uid)
    )
    user = result.scalar_one_or_none()

    if user is None:
        user = User(
            firebase_uid=claims.uid,
            email=claims.email,
            display_name=claims.name or "Roundtable User",
            email_verified=claims.email_verified,
        )
        db.add(user)
        try:
            await db.flush()
            db.add(
                Subscription(
                    user_id=user.id,
                    plan_code="free",
                    status="active",
                    provider="manual",
                )
            )
            await db.commit()
            await db.refresh(user)
            return user
        except IntegrityError:
            await db.rollback()
            retry_res = await db.execute(
                select(User).where(User.firebase_uid == claims.uid)
            )
            existing = retry_res.scalar_one_or_none()
            if existing is not None:
                return existing
            raise

    changed = False
    if claims.email and user.email != claims.email:
        user.email = claims.email
        changed = True
    if claims.email_verified and not user.email_verified:
        user.email_verified = True
        changed = True
    if not user.display_name and claims.name:
        user.display_name = claims.name
        changed = True

    if changed:
        await db.commit()
        await db.refresh(user)

    return user


def _extract_bearer_token(authorization: Optional[str]) -> str:
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Authorization header.",
        )
    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Authorization header format. Expected Bearer token.",
        )
    return parts[1].strip()


async def get_firebase_claims(
    request: Request,
    authorization: Optional[str] = Header(default=None),
) -> FirebaseClaims:
    token = _extract_bearer_token(authorization)
    verifier = request.app.state.token_verifier
    try:
        return await verifier.verify(token)
    except InvalidAuthTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc


async def get_current_user(
    claims: FirebaseClaims = Depends(get_firebase_claims),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Authenticate request via Firebase JWT and return database User."""
    return await upsert_user_from_claims(db, claims)


async def get_optional_user(
    request: Request,
    authorization: Optional[str] = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> Optional[User]:
    """Authenticate request if Bearer token is present; otherwise return None."""
    if not authorization:
        return None
    claims = await get_firebase_claims(request, authorization)
    return await upsert_user_from_claims(db, claims)


async def verify_websocket_user(websocket: WebSocket) -> Optional[User]:
    """Verify Firebase token during WebSocket handshake."""
    token = websocket.query_params.get("token", "").strip()
    if not token:
        auth_header = websocket.headers.get("authorization", "")
        if auth_header.lower().startswith("bearer "):
            token = auth_header.split(" ", 1)[1].strip()

    if not token:
        return None

    verifier = websocket.app.state.token_verifier
    try:
        claims = await verifier.verify(token)
    except InvalidAuthTokenError:
        return None

    session_factory = websocket.app.state.session_factory
    async with session_factory() as db:
        return await upsert_user_from_claims(db, claims)
