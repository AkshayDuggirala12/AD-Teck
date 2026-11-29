import random
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

import models
import schemas
from app.core.database import get_db
from app.core.security import create_access_token

router = APIRouter(tags=["auth"])

# Replace this process-local store with a shared, expiring store such as Redis.
mock_otp_store: dict[str, str] = {}


@router.post("/login", response_model=schemas.Token)
def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    user = db.query(models.User).filter(models.User.phone == form_data.username).first()
    if not user:
        raise HTTPException(
            status_code=400,
            detail="User not found with this phone number",
        )

    if user.role in ["MANAGER", "ZONAL_MANAGER"]:
        profile = None
        if user.role == "MANAGER":
            profile = (
                db.query(models.ManagerProfile)
                .filter(models.ManagerProfile.user_id == user.id)
                .first()
            )
        elif user.role == "ZONAL_MANAGER":
            profile = (
                db.query(models.ZonalManagerProfile)
                .filter(models.ZonalManagerProfile.user_id == user.id)
                .first()
            )

        if profile:
            if profile.verification_status == "REJECTED":
                raise HTTPException(status_code=403, detail="ACCOUNT_TERMINATED")

            if profile.verification_status == "HOLD" and profile.hold_until:
                if datetime.utcnow() < profile.hold_until:
                    raise HTTPException(
                        status_code=403,
                        detail=f"ACCOUNT_ON_HOLD|{profile.hold_until.isoformat()}",
                    )

                profile.verification_status = "APPROVED"
                profile.hold_until = None
                db.commit()

    training_status = False
    if user.role == "PARTNER":
        partner = (
            db.query(models.PartnerProfile)
            .filter(models.PartnerProfile.user_id == user.id)
            .first()
        )
        if partner:
            training_status = partner.is_training_completed

    access_token = create_access_token(
        data={
            "sub": str(user.id),
            "role": user.role,
            "training_completed": training_status,
        }
    )

    user.current_session_token = access_token
    db.commit()

    return {"access_token": access_token, "token_type": "bearer"}


@router.post("/partner/send-otp")
def send_partner_otp(
    request: schemas.OTPRequest,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    user = (
        db.query(models.User)
        .filter(models.User.phone == request.phone, models.User.role == "PARTNER")
        .first()
    )
    if not user:
        raise HTTPException(
            status_code=404,
            detail="Partner account not found. Please register first.",
        )

    otp_code = str(random.randint(1000, 9999))
    mock_otp_store[request.phone] = otp_code
    print(
        f"📲 WHATSAPP MESSAGE SENT TO {request.phone}: "
        f"'Your Tenali Gig Partner OTP is {otp_code}'"
    )
    return {"message": "OTP sent successfully via WhatsApp"}


@router.post("/partner/verify-otp", response_model=schemas.Token)
def verify_partner_otp(
    request: schemas.OTPVerify,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    stored_otp = mock_otp_store.get(request.phone)
    if not stored_otp or stored_otp != request.otp:
        raise HTTPException(status_code=400, detail="Invalid or expired OTP")

    user = (
        db.query(models.User)
        .filter(models.User.phone == request.phone, models.User.role == "PARTNER")
        .first()
    )
    if not user:
        raise HTTPException(status_code=404, detail="Partner account not found.")

    training_status = False
    partner = (
        db.query(models.PartnerProfile)
        .filter(models.PartnerProfile.user_id == user.id)
        .first()
    )
    if partner:
        if partner.verification_status == "REJECTED":
            raise HTTPException(status_code=403, detail="ACCOUNT_TERMINATED")
        training_status = partner.is_training_completed

    access_token = create_access_token(
        data={
            "sub": str(user.id),
            "role": user.role,
            "training_completed": training_status,
        }
    )

    user.current_session_token = access_token
    db.commit()
    del mock_otp_store[request.phone]

    return {"access_token": access_token, "token_type": "bearer"}


@router.post("/merchant/send-otp")
def send_merchant_otp(
    request: schemas.OTPRequest,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    user = (
        db.query(models.User)
        .filter(models.User.phone == request.phone, models.User.role == "MERCHANT")
        .first()
    )
    if not user:
        raise HTTPException(
            status_code=404,
            detail=(
                "Merchant account not found. Please contact your local City Manager "
                "for an invite link."
            ),
        )

    otp_code = str(random.randint(1000, 9999))
    mock_otp_store[request.phone] = otp_code
    print(
        f"🏪 WHATSAPP MESSAGE SENT TO {request.phone}: "
        f"'Your Tenali Gig Merchant Login OTP is {otp_code}'"
    )
    return {"message": "OTP sent successfully via WhatsApp"}


@router.post("/merchant/verify-otp", response_model=schemas.Token)
def verify_merchant_otp(
    request: schemas.OTPVerify,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    stored_otp = mock_otp_store.get(request.phone)
    if not stored_otp or stored_otp != request.otp:
        raise HTTPException(status_code=400, detail="Invalid or expired OTP.")

    user = (
        db.query(models.User)
        .filter(models.User.phone == request.phone, models.User.role == "MERCHANT")
        .first()
    )
    if not user:
        raise HTTPException(status_code=404, detail="Merchant account not found.")

    merchant = (
        db.query(models.MerchantProfile)
        .filter(models.MerchantProfile.user_id == user.id)
        .first()
    )
    if merchant:
        if merchant.verification_status == "REJECTED":
            raise HTTPException(
                status_code=403,
                detail="ACCOUNT_TERMINATED: Your access has been revoked.",
            )
        if merchant.verification_status == "HOLD":
            raise HTTPException(
                status_code=403,
                detail=(
                    "ACCOUNT_ON_HOLD: Please clear your dues or contact your "
                    "City Manager."
                ),
            )

    access_token = create_access_token(data={"sub": str(user.id), "role": user.role})

    user.current_session_token = access_token
    db.commit()
    del mock_otp_store[request.phone]

    return {"access_token": access_token, "token_type": "bearer"}
