from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from passlib.context import CryptContext

from app.config import settings
from app.models.schemas import TokenResponse, UserRole

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
security = HTTPBearer(auto_error=False)

DEMO_USERS: dict[str, dict] = {
    "engineer@bhel": {
        "password": "bhel2025",
        "role": UserRole.ENGINEER,
        "display_name": "Plant Engineer",
    },
    "manager@bhel": {
        "password": "bhel2025",
        "role": UserRole.MANAGER,
        "display_name": "Operations Manager",
    },
    "trainee@bhel": {
        "password": "bhel2025",
        "role": UserRole.TRAINEE,
        "display_name": "Graduate Trainee",
    },
    "admin@bhel": {
        "password": "bhel2025",
        "role": UserRole.ADMIN,
        "display_name": "Knowledge Admin",
    },
}


def create_access_token(username: str, role: UserRole) -> str:
    expire = datetime.now(timezone.utc) + timedelta(hours=12)
    payload = {"sub": username, "role": role.value, "exp": expire}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def authenticate_user(username: str, password: str) -> TokenResponse | None:
    if not settings.demo_users_enabled:
        return None
    user = DEMO_USERS.get(username)
    if not user or user["password"] != password:
        return None
    role: UserRole = user["role"]
    token = create_access_token(username, role)
    return TokenResponse(
        access_token=token,
        role=role,
        display_name=user["display_name"],
    )


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
) -> dict | None:
    if not credentials:
        if settings.demo_users_enabled:
            return {"sub": "anonymous", "role": UserRole.ENGINEER.value}
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
        )
        return payload
    except JWTError:
        if settings.demo_users_enabled:
            return {"sub": "anonymous", "role": UserRole.ENGINEER.value}
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )
