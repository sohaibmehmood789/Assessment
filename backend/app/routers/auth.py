from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..deps import get_current_user
from ..models import Role, User, Vendor, VendorStatus
from ..schemas import LoginIn, RegisterIn, TokenOut, UserOut
from ..security import create_access_token, hash_password, verify_password
from ..services.serializers import slugify

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
def register(data: RegisterIn, db: Session = Depends(get_db)):
    email = data.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")

    user = User(
        email=email,
        password_hash=hash_password(data.password),
        full_name=data.full_name.strip(),
        role=Role(data.role),
    )
    db.add(user)
    db.flush()

    if data.role == "vendor":
        base = slugify(data.store_name or data.full_name)
        slug, n = base, 1
        while db.scalar(select(Vendor.id).where(Vendor.slug == slug)):
            n += 1
            slug = f"{base}-{n}"
        db.add(
            Vendor(
                user_id=user.id,
                store_name=data.store_name.strip(),
                slug=slug,
                phone=data.phone,
                gstin=data.gstin,
                description=data.description,
                status=VendorStatus.pending,  # admin must approve before selling
                commission_rate=get_settings().default_commission_rate,
            )
        )
    db.commit()
    db.refresh(user)
    return TokenOut(access_token=create_access_token(user.id, user.role.value), user=UserOut.model_validate(user))


@router.post("/login", response_model=TokenOut)
def login(data: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    # Same error for unknown email / wrong password to avoid user enumeration.
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Account disabled")
    return TokenOut(access_token=create_access_token(user.id, user.role.value), user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user
