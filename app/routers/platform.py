import mimetypes
import os
import shutil
from datetime import datetime, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response, StreamingResponse
from sqlalchemy.orm import Session

import models
import schemas
from app.core.database import get_db
from app.core.geo import calculate_distance
from app.core.location import ZONE_MAPPING
from app.core.realtime import manager
from app.core.security import get_current_user_token

router = APIRouter(tags=["platform"])


@router.get("/static/uploads/{file_name}")
def stream_video(file_name: str, request: Request):
    uploads_dir = os.path.realpath(os.path.join("static", "uploads"))
    file_path = os.path.realpath(os.path.join(uploads_dir, file_name))
    try:
        is_within_uploads = (
            os.path.normcase(os.path.commonpath((uploads_dir, file_path)))
            == os.path.normcase(uploads_dir)
        )
    except ValueError:
        is_within_uploads = False

    if not is_within_uploads or not os.path.isfile(file_path):
        raise HTTPException(status_code=404, detail="File not found")

    file_size = os.path.getsize(file_path)
    content_type, _ = mimetypes.guess_type(file_path)
    content_type = content_type or "application/octet-stream"

    range_header = request.headers.get("range")
    if not range_header:
        return FileResponse(
            file_path,
            media_type=content_type,
            headers={"Accept-Ranges": "bytes"},
        )

    try:
        unit, separator, range_spec = range_header.partition("=")
        if not separator or unit.strip().lower() != "bytes" or "," in range_spec:
            raise ValueError("Invalid byte range")

        range_start, separator, range_end = range_spec.strip().partition("-")
        if not separator:
            raise ValueError("Invalid byte range")

        if not range_start:
            suffix_length = int(range_end)
            if suffix_length <= 0:
                return Response(
                    status_code=416,
                    headers={"Content-Range": f"bytes */{file_size}"},
                )
            start = max(file_size - suffix_length, 0)
            end = file_size - 1
        else:
            start = int(range_start)
            end = int(range_end) if range_end else file_size - 1
    except ValueError:
        return Response(status_code=400, content="Invalid Range Header")

    if start >= file_size or end < start:
        return Response(
            status_code=416,
            headers={"Content-Range": f"bytes */{file_size}"},
        )
    end = min(end, file_size - 1)
    chunk_size = end - start + 1

    def file_iterator(path, chunk_start, size):
        with open(path, "rb") as file:
            file.seek(chunk_start)
            bytes_read = 0
            while bytes_read < size:
                read_len = min(1024 * 1024, size - bytes_read)
                chunk = file.read(read_len)
                if not chunk:
                    break
                bytes_read += len(chunk)
                yield chunk

    headers = {
        "Content-Range": f"bytes {start}-{end}/{file_size}",
        "Accept-Ranges": "bytes",
        "Content-Length": str(chunk_size),
        "Content-Type": content_type,
    }
    return StreamingResponse(
        file_iterator(file_path, start, chunk_size),
        status_code=206,
        headers=headers,
    )

@router.get("/zones")
def get_zones():
    return {"zones": list(ZONE_MAPPING.keys())}

@router.get("/cities")
def get_all_cities():
    all_cities = []
    # Extract all cities from the ZONE_MAPPING dictionary
    for city_list in ZONE_MAPPING.values():
        all_cities.extend(city_list)
    
    # Remove duplicates and sort alphabetically for the frontend dropdown
    sorted_cities = sorted(list(set(all_cities)))
    return {"cities": sorted_cities}

@router.websocket("/ws/notifications/{partner_id}")
async def websocket_endpoint(websocket: WebSocket, partner_id: int):
    await manager.connect(websocket, partner_id)
    try:
        while True:
            # Connection open ga unchadaniki chinna loop
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(partner_id)

@router.get("/")
def read_root():
    return {"message": "Welcome to Tenali Gig Platform API! The backend is live."}

@router.get("/health", tags=["health"])
def health_check():
    return {"status": "ok"}

@router.post("/partner/register")
def register_partner(request: schemas.PartnerRegisterRequest, db: Session = Depends(get_db)):
    # 1. Check if this phone number is already registered AS A PARTNER
    #    🔥 FIX: Scoped by role == "PARTNER" to match the role-scoped lookup used by
    #    /partner/send-otp and /partner/verify-otp. Previously this checked the phone
    #    globally, so a number already registered under a different role (e.g. MERCHANT,
    #    MANAGER) would block partner registration with a 400 here, then fail login with
    #    a 404 because no PARTNER row existed for that phone — a dead-end for the user.
    existing_partner = db.query(models.User).filter(
        models.User.phone == request.phone,
        models.User.role == "PARTNER"
    ).first()
    if existing_partner:
        raise HTTPException(status_code=400, detail="Phone number already registered. Please proceed to login.")

    # 2. Create the User row for the Partner
    # Note: In a massive scale setup, you would have a database table mapping 'City' to 'Zone'. 
    # For now, we lock their city and let the City Manager of that area manage them.
    new_user = models.User(
        phone=request.phone,
        role="PARTNER",
        city=request.city
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    return {
        "message": f"Partner registered successfully for {request.city}! Please login to complete onboarding.", 
        "user_id": new_user.id
    }

@router.post("/users/", response_model=schemas.UserResponse)
def create_user(user: schemas.UserCreate, db: Session = Depends(get_db)):
    # SQL Loki kotha user ni add chesthunnam
    db_user = models.User(phone=user.phone, role=user.role)
    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    return db_user

@router.get("/users/me", response_model=schemas.UserResponse)
def get_current_user_info(
    db: Session = Depends(get_db), 
    token_data: dict = Depends(get_current_user_token)
):
    user_id = int(token_data.get("sub"))
    user = db.query(models.User).filter(models.User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user

@router.patch("/users/push-token")
def update_push_token(
    token_data: schemas.PushTokenUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_token)
):
    user_id = int(current_user.get("sub"))
    user = db.query(models.User).filter(models.User.id == user_id).first()

    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user.push_token = token_data.push_token
    db.commit()

    return {"message": "Push token registered successfully"}

@router.get("/users/{user_id}", response_model=schemas.UserResponse)
def get_user(user_id: int, db: Session = Depends(get_db)):
    db_user = db.query(models.User).filter(models.User.id == user_id).first()
    if db_user is None:
        raise HTTPException(status_code=404, detail="User not found")
        
    return db_user

@router.post("/users/delete-account")
def delete_user_account(db: Session = Depends(get_db), current_user: dict = Depends(get_current_user_token)):
    user_id = int(current_user.get("sub"))
    role = current_user.get("role")
    
    user = db.query(models.User).filter(models.User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if role == "PARTNER":
        profile = db.query(models.PartnerProfile).filter(models.PartnerProfile.user_id == user_id).first()
        if profile:
            # 1. The Financial Gatekeeper
            balance = float(profile.wallet_balance)
            if balance < 0:
                raise HTTPException(
                    status_code=402, 
                    detail=f"Please clear your pending dues of ₹{abs(balance)} before closing your account."
                )
            if balance > 0:
                raise HTTPException(
                    status_code=400, 
                    detail=f"Please withdraw your wallet balance of ₹{balance} before deleting your account."
                )
            
            # 2. Soft Delete & Data Scrambling
            profile.verification_status = "DELETED"
            profile.is_online = False
            profile.full_name = "Deleted Partner"
            profile.email = "deleted@tenaligig.com"
            profile.mobile = "0000000000"
            profile.aadhaar_no = "000000000000"
            profile.bank_account_no = None
            profile.ifsc_code = None
            profile.upi_id = None
            profile.selfie_image = None
            profile.aadhaar_front_image = None
            profile.aadhaar_back_image = None

    elif role == "MERCHANT":
        profile = db.query(models.MerchantProfile).filter(models.MerchantProfile.user_id == user_id).first()
        if profile:
            # Soft Delete & Data Scrambling
            profile.is_active = False
            profile.verification_status = "DELETED"
            profile.owner_name = "Deleted Merchant"
            profile.business_name = "Deleted Business"
            profile.email = "deleted@tenaligig.com"
            profile.mobile = "0000000000"
            profile.aadhaar_no = "000000000000"
            profile.bank_account_no = None
            profile.ifsc_code = None
            profile.upi_id = None
            profile.selfie_image = None
            profile.aadhaar_front_image = None
            profile.aadhaar_back_image = None

    # Scramble the base user login phone to prevent reuse issues while keeping the row
    user.phone = f"DEL_{user.id}_{int(datetime.utcnow().timestamp())}"
    
    db.commit()
    return {"message": "Account successfully deleted. Your financial records have been securely archived."}

@router.get("/roles/catalog", response_model=List[schemas.RoleCatalogResponse])
def get_role_catalog(category: Optional[str] = None, db: Session = Depends(get_db)):
    query = db.query(models.RoleCatalog).filter(models.RoleCatalog.is_active == True)
    if category:
        query = query.filter(models.RoleCatalog.business_category.ilike(f"%{category}%"))
    return query.order_by(models.RoleCatalog.role_name.asc()).all()

@router.get("/categories")
def get_mobile_job_categories(db: Session = Depends(get_db)):
    # Fetch only active roles
    roles = db.query(models.RoleCatalog.role_name).filter(
        models.RoleCatalog.is_active == True
    ).order_by(models.RoleCatalog.role_name.asc()).all()

    # Extract just the string names from the tuples returned by SQLAlchemy
    # This turns [('Dishwasher',), ('Stock Loader',)] into ['Dishwasher', 'Stock Loader']
    category_list = [role[0] for role in roles]

    return {"categories": category_list}

@router.get("/shifts/{shift_id}/status")
def get_shift_status(
    shift_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_token)
):
    shift = db.query(models.Shift).filter(models.Shift.id == shift_id).first()

    if not shift:
        raise HTTPException(status_code=404, detail="Shift not found")

    now = datetime.utcnow()

    response_data = {
        "status": shift.status,
        "created_at": shift.created_at.isoformat() + "Z" if shift.created_at else None,
        "server_time": now.isoformat() + "Z",
        "start_time": shift.start_time.isoformat() + "Z" if shift.start_time else None,
        "end_time": shift.end_time.isoformat() + "Z" if shift.end_time else None,
        "remaining_seconds": 0,
        "is_shift_completed": False
    }

    # 🚀 Attach partner & live telemetry when shift is accepted or running
    if shift.status in ["ACCEPTED", "IN_PROGRESS"] and shift.partner_id:
        booking = db.query(models.ShiftBooking).filter(
            models.ShiftBooking.shift_id == shift.id,
            models.ShiftBooking.payout_status == "PENDING"
        ).first()

        partner_profile = db.query(models.PartnerProfile).filter(
            models.PartnerProfile.user_id == shift.partner_id
        ).first()

        partner_user = db.query(models.User).filter(
            models.User.id == shift.partner_id
        ).first()

        merchant_profile = db.query(models.MerchantProfile).filter(
            models.MerchantProfile.user_id == shift.merchant_id
        ).first()

        if booking and partner_profile and partner_user:
            response_data["booking_id"] = booking.id
            response_data["partner_name"] = partner_profile.full_name
            response_data["partner_phone"] = partner_user.phone
            response_data["partner_lat"] = float(partner_profile.lat) if partner_profile.lat else None
            response_data["partner_lng"] = float(partner_profile.lng) if partner_profile.lng else None
            response_data["shop_lat"] = float(merchant_profile.lat) if merchant_profile and merchant_profile.lat else 16.2375
            response_data["shop_lng"] = float(merchant_profile.lng) if merchant_profile and merchant_profile.lng else 80.6475
            response_data["check_in_time"] = booking.check_in_time.isoformat() + "Z" if booking.check_in_time else None

            # Calculate server-authoritative remaining seconds relative to actual check-in
            if shift.status == "IN_PROGRESS" and shift.start_time and shift.end_time and booking.check_in_time:
                clean_start = shift.start_time.replace(tzinfo=None)
                clean_end = shift.end_time.replace(tzinfo=None)
                shift_duration = clean_end - clean_start
                
                clean_check_in = booking.check_in_time.replace(tzinfo=None)
                dynamic_end_time = clean_check_in + shift_duration
                
                remaining = int((dynamic_end_time - now).total_seconds())
                response_data["remaining_seconds"] = max(0, remaining)
                response_data["is_shift_completed"] = remaining <= 0

    return response_data

@router.post("/bookings/", response_model=schemas.BookingResponse)
def book_shift(
    booking: schemas.BookingCreate,
    db: Session = Depends(get_db),
    token_data: dict = Depends(get_current_user_token) # <--- SECURITY ADDED HERE
):
    # 1. Training Check (Zero Tolerance Policy)
    if token_data.get("role") == "PARTNER" and token_data.get("training_completed") == False:
        raise HTTPException(
            status_code=403,
            detail="Access Denied: Please complete your safety training videos first!"
        )

    # 2. Check if the shift exists
    db_shift = db.query(models.Shift).filter(models.Shift.id == booking.shift_id).first()
    if not db_shift:
        raise HTTPException(status_code=404, detail="Shift not found")
        
    # 3. Check if the shift is still OPEN
    if db_shift.status != "OPEN":
        raise HTTPException(status_code=400, detail="Shift is already booked or closed!")

    # 4. Create the booking record
    db_booking = models.ShiftBooking(
        shift_id=booking.shift_id,
        partner_id=booking.partner_id,
        payout_status="PENDING"
    )
    
    # 5. Update the shift status to BOOKED
    db_shift.status = "BOOKED"
    
    db.add(db_booking)
    db.commit()
    db.refresh(db_booking)
    return db_booking

@router.post("/upload-document/")
async def upload_document(
    file: UploadFile = File(...),
    token_data: dict = Depends(get_current_user_token)
):
    # 1. Allowed file formats (Images, PDF, Doc)
    allowed_types = [
        "image/jpeg",
        "image/png",
        "application/pdf",
        "application/msword", # For .doc
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document" # For .docx
    ]
    
    if file.content_type not in allowed_types:
        raise HTTPException(
            status_code=400,
            detail="Invalid file format! Only JPG, PNG, PDF, and DOC files are allowed."
        )

    # 2. File save process
    user_id = token_data.get("sub")
    file_location = f"static/uploads/{user_id}_{file.filename}"

    with open(file_location, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    return {
        "message": "File uploaded successfully!",
        "file_url": f"/{file_location}",
        "file_type": file.content_type
    }

@router.get("/ads/active")
def get_active_ad(
    role: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_token) 
):
    now = datetime.utcnow()
    
    # 🚀 MPTC-1 FIX: Query for the specific role OR "ALL"
    campaign = db.query(models.Campaign).filter(
        models.Campaign.target_dashboard.in_([role.upper(), "ALL"]),
        models.Campaign.is_active == True,
        models.Campaign.start_date <= now,
        models.Campaign.end_date >= now
    ).order_by(models.Campaign.id.desc()).first()

    if not campaign:
        return {"has_ad": False, "ad": None}

    return {
        "has_ad": True,
        "ad": {
            "id": campaign.id,
            "sponsor_name": campaign.sponsor_name,
            "banner_image_url": campaign.banner_image_url,
            "ad_type": campaign.ad_type, # 🚀 Passes media type to frontend
            "redirect_url": campaign.redirect_url
        }
    }

@router.post("/incidents/report")
async def report_incident(
    partner_id: int = Form(...),
    category: str = Form(...),
    text_description: str = Form(""),
    audio_file: UploadFile = File(None),
    video_file: UploadFile = File(None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_token)
):



    # Gatekeeper: Only Merchants can report incidents
    if current_user.get("role") != "MERCHANT":
        raise HTTPException(status_code=403, detail="Only merchants can report incidents.")
    
    merchant_id = int(current_user.get("sub"))
    
    # 1. Process & Save Audio Voice Note
    audio_url = None
    if audio_file:
        audio_path = f"static/uploads/incident_audio_{merchant_id}_{int(datetime.utcnow().timestamp())}.m4a"
        with open(audio_path, "wb") as buffer:
            shutil.copyfileobj(audio_file.file, buffer)
        audio_url = f"/{audio_path}"
        
    # 2. Process & Save CCTV Video Evidence
    video_url = None
    if video_file:
        video_path = f"static/uploads/incident_video_{merchant_id}_{int(datetime.utcnow().timestamp())}_{video_file.filename}"
        with open(video_path, "wb") as buffer:
            shutil.copyfileobj(video_file.file, buffer)
        video_url = f"/{video_path}"
        
    # 3. Auto-Route to the correct City Manager
    merchant_user = db.query(models.User).filter(models.User.id == merchant_id).first()
    local_manager = db.query(models.User).filter(
        models.User.role == "MANAGER", 
        models.User.city == merchant_user.city
    ).first()
    manager_id = local_manager.id if local_manager else None

    # 4. Save to Database
    new_incident = models.Incident(
        merchant_id=merchant_id,
        partner_id=partner_id,
        manager_id=manager_id,
        category=category,
        text_description=text_description,
        audio_url=audio_url,
        video_url=video_url,
        status="PENDING_MANAGER"
    )
    db.add(new_incident)
    db.commit()
    db.refresh(new_incident)
    
    return {
        "message": "Incident reported successfully. Evidence securely vaulted and routed to local management.", 
        "incident_id": new_incident.id
    }

@router.post("/bookings/{booking_id}/cancel")
def cancel_booking(
    booking_id: int, 
    lat: Optional[float] = None, # 🚀 Anti-Collusion GPS
    lng: Optional[float] = None, # 🚀 Anti-Collusion GPS
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_token)
):
    user_id = int(current_user.get("sub"))
    user_role = current_user.get("role")
    
    booking = db.query(models.ShiftBooking).filter(models.ShiftBooking.id == booking_id).first()
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found.")
        
    shift = db.query(models.Shift).filter(models.Shift.id == booking.shift_id).first()
    
    if shift.status == "COMPLETED" or booking.check_out_time:
        raise HTTPException(status_code=400, detail="Cannot cancel a completed gig.")

    merchant_profile = db.query(models.MerchantProfile).filter(models.MerchantProfile.user_id == shift.merchant_id).first()
    partner_profile = db.query(models.PartnerProfile).filter(models.PartnerProfile.user_id == booking.partner_id).first()

    # 🚀 1. Anti-Collusion GPS Detection
    is_collusion = False
    if lat and lng and merchant_profile and merchant_profile.lat and merchant_profile.lng:
        distance_km = calculate_distance(lat, lng, float(merchant_profile.lat), float(merchant_profile.lng))
        if distance_km <= 0.200: # Within 200 meters of the shop
            is_collusion = True

    # Calculate exact elapsed time since the booking was accepted
    accepted_time = getattr(booking, 'created_at', None) or (datetime.utcnow() - timedelta(minutes=6))
    elapsed_seconds = (datetime.utcnow() - accepted_time).total_seconds()

    # 🛑 MERCHANT CANCELLATION PENALTY ENGINE
    if user_role == "MERCHANT":
        if shift.merchant_id != user_id:
            raise HTTPException(status_code=403, detail="Not your shift.")
            
        penalty_amount = 0.0
        rating_drop = 0.0
        msg = "Gig cancelled."

        if is_collusion:
            penalty_amount = 1.0 # Force the platform fee deduction
            msg = "Suspicious Cancellation Detected. Platform fee of ₹1 deducted."
        elif elapsed_seconds > 60: # 🚀 60-Second Grace Period
            penalty_amount = 2.0
            rating_drop = 1.0
            msg = "Gig cancelled after 60-second grace period. You were fined -₹2 and your rating dropped."
            
        if merchant_profile:
            if penalty_amount > 0:
                merchant_profile.wallet_balance = float(merchant_profile.wallet_balance or 0.0) - penalty_amount
            if rating_drop > 0:
                merchant_profile.rating = max(1.0, float(getattr(merchant_profile, 'rating', 5.0)) - rating_drop)

        # Merchant Daily Limit Check (Max 3)
        today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        m_shifts = db.query(models.Shift.id).filter(models.Shift.merchant_id == user_id).subquery()
        cancels_today = db.query(models.ShiftBooking).filter(
            models.ShiftBooking.shift_id.in_(m_shifts),
            models.ShiftBooking.payout_status == "CANCELLED_BY_MERCHANT",
            models.ShiftBooking.created_at >= today_start
        ).count()

        if cancels_today >= 2 and merchant_profile: # This makes it their 3rd
            merchant_profile.verification_status = "HOLD"
            merchant_profile.hold_until = datetime.utcnow() + timedelta(minutes=8) # 8 Minute Video Lock
            msg = "🚨 ACCOUNT LOCKED: You exceeded 3 cancellations today. Complete the mandatory training video."

        shift.status = "CANCELLED"
        booking.payout_status = "CANCELLED_BY_MERCHANT"
        db.commit()
        return {"message": msg}

    # 🛑 PARTNER CANCELLATION PENALTY ENGINE
    elif user_role == "PARTNER":
        if booking.partner_id != user_id:
            raise HTTPException(status_code=403, detail="Not your booking.")
            
        today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        cancels_today = db.query(models.ShiftBooking).filter(
            models.ShiftBooking.partner_id == user_id,
            models.ShiftBooking.payout_status == "CANCELLED_BY_PARTNER",
            models.ShiftBooking.created_at >= today_start
        ).count()
        
        total_strikes = cancels_today + 1
        penalty_amount = 0.0
        rating_drop = 0.0

        if is_collusion:
            penalty_amount = 1.0 # Force platform fee

        response_msg = f"Gig dropped. You have {max(0, 3 - total_strikes)} free cancellations left today."

        # Partner Limit Check (Max 2 free)
        if total_strikes >= 3:
            penalty_amount += 2.0
            rating_drop = 1.0
            if partner_profile:
                partner_profile.verification_status = "HOLD"
                partner_profile.hold_until = datetime.utcnow() + timedelta(minutes=8) # 8 Minute Video Lock
            response_msg = "🚨 ACCOUNT LOCKED: You exceeded 2 cancellations. You were fined -₹2. Complete the 8-minute training to restore."

        if partner_profile:
            if penalty_amount > 0:
                partner_profile.wallet_balance = float(partner_profile.wallet_balance) - penalty_amount
                wallet_ledger = models.WalletTransaction(
                    partner_id=user_id, amount=-penalty_amount, transaction_type="CANCELLATION_FINE",
                    description=f"Cancellation fine for Shift #{shift.id}"
                )
                db.add(wallet_ledger)
            if rating_drop > 0:
                partner_profile.rating = max(1.0, float(getattr(partner_profile, 'rating', 5.0)) - rating_drop)
            
        booking.payout_status = "CANCELLED_BY_PARTNER"
        shift.status = "OPEN"
        shift.partner_id = None 
        db.commit()
        return {"message": response_msg, "strikes": total_strikes}

    else:
        raise HTTPException(status_code=403, detail="Unauthorized.")
