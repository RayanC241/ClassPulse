from dataclasses import dataclass

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .supabase_client import get_admin_client

bearer = HTTPBearer(auto_error=False)


@dataclass
class CurrentUser:
    id: str
    email: str | None
    role: str
    full_name: str


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> CurrentUser:
    if creds is None:
        raise HTTPException(status_code=401, detail="Missing token")

    admin = get_admin_client()
    try:
        res = admin.auth.get_user(creds.credentials)
        user = res.user if res else None
    except Exception:
        user = None
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    rows = (
        admin.table("profiles")
        .select("role, full_name")
        .eq("id", user.id)
        .limit(1)
        .execute()
        .data
    )
    if not rows:
        raise HTTPException(status_code=403, detail="No profile for this user")

    return CurrentUser(
        id=user.id,
        email=user.email,
        role=rows[0]["role"],
        full_name=rows[0].get("full_name") or "",
    )


def require_teacher(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    if user.role != "teacher":
        raise HTTPException(status_code=403, detail="Teachers only")
    return user