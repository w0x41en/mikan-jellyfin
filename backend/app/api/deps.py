from fastapi import Depends, HTTPException, Request, status
from sqlmodel import Session

from app.core.config import Settings, get_settings
from app.core.security import SessionPrincipal, verify_session_token
from app.db.session import get_session


def require_admin(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> SessionPrincipal:
    token = request.cookies.get(settings.session_cookie_name)
    principal = verify_session_token(token, settings)
    if principal is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="未登录")
    return principal


def db_session(session: Session = Depends(get_session)) -> Session:
    return session
