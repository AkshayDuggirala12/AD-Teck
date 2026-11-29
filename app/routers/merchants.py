import random
from datetime import datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.orm import Session

import models
import schemas
from app.core.config import DEV_TEST_MODE
from app.core.database import SessionLocal, get_db
from app.core.geo import calculate_distance
from app.core.location import CITY_COORDINATES
from app.core.realtime import broadcast_shift_taken, manager
from app.core.security import get_current_user_token

router = APIRouter(tags=["merchants"])


async def execute_razorpay_route_transfer(partner_bank_id: str, amount: float, description: str):
    """
    Simulates the Razorpay Route API for Escrow Settlement.
    Transfers funds to the Partner's connected account while leaving exactly ₹1 
    in the platform's Nodal Account.
    """
    print(f"💸 [RAZORPAY ROUTE] Transferring ₹{amount} to Partner Account ({partner_bank_id}).")
    print(f"🏦 [PLATFORM WALLET] Retained exactly ₹1.00 Commission in Nodal Escrow.")
    
    # In production, this returns the Razorpay settlement ID
    return f"setl_rzp_{random.randint(100000, 999999)}"


async def dispatch_shift_notifications(
    shift_id: int,
    merchant_lat: float,
    merchant_lng: float,
    role_category: str,
    shift_type: str = "INSTANT",
    max_radius: float = 7.0,
    is_tier_2: bool = False,
    is_campus_only: bool = False,
    target_college: str = None,
    display_role: str = None  # Optional label for the push title (e.g. boosted gigs); skill checks always use role_category
):
    db = SessionLocal()
    title_role = display_role or role_category
    try:
        # 1. Scan for ALL online partners in the city
        partners = db.query(models.PartnerProfile).filter(
            models.PartnerProfile.is_online == True,
            models.PartnerProfile.wallet_balance >= -100.00  # 🛑 NEGATIVE BALANCE BLOCKER
        ).all()

        for p in partners:
            # 2. Campus Logic: If it's a student gig, block non-students
            if is_campus_only:
                if not p.is_student or p.college_name != target_college:
                    continue

            # 3. TIER 2 SKILL LOCK
            if is_tier_2:
                if not p.skills or role_category not in p.skills:
                    continue

            # 4. 📍 DUAL-TIER RADAR PING (7 km INSTANT vs 13 km SCHEDULED)
            dist = calculate_distance(merchant_lat, merchant_lng, float(p.lat or 0), float(p.lng or 0))

            if dist <= max_radius:
                if shift_type == "SCHEDULED":
                    message = {
                        "type": "NEW_SCHEDULED_GIG",
                        "title": f"📅 SCHEDULED GIG: {title_role}!",
                        "shift_id": shift_id,
                        "distance": round(dist, 2),
                        "radius_tier": f"{max_radius}km",
                        "message": "New planned shift nearby! Tap to view details and book. 📋"
                    }
                else:
                    message = {
                        "type": "NEW_SOS",
                        "title": f"🚨 INSTANT GIG: {title_role}!",
                        "shift_id": shift_id,
                        "distance": round(dist, 2),
                        "radius_tier": f"{max_radius}km",
                        "message": "Fastest finger first! Tap to accept before it's gone. ⏳"
                    }

                # Fire the ping directly to the partner's device
                await manager.send_personal_message(message, p.user_id)

    finally:
        db.close()


@router.post("/shifts/", response_model=schemas.ShiftResponse)
def create_shift(
    shift: schemas.ShiftCreate,
    background_tasks: BackgroundTasks,
    confirm_duplicate: bool = False, # 🚀 MTC-4: Backend Validator Flag
    db: Session = Depends(get_db)
):
    # --- 🛑 20-MINUTE GEOFENCE TRAVEL TIME RULE ---
    now = datetime.utcnow()
    time_diff = shift.start_time.replace(tzinfo=None) - now

    if time_diff < timedelta(minutes=20):
        raise HTTPException(
            status_code=400,
            detail="Too soon! Please schedule the job at least 20 minutes from now to give the Partner time to travel to your location."
        )
    # ---------------------------------------------

    # 🚀 MTC-4 FIX: BACKEND CONCURRENT GIG VALIDATOR
    if not confirm_duplicate:
        active_gigs = db.query(models.Shift).filter(
            models.Shift.merchant_id == shift.merchant_id,
            models.Shift.status.in_(["OPEN", "ACCEPTED", "IN_PROGRESS", "UNMATCHED_PENDING_BOOST"])
        ).first()
        
        if active_gigs:
            raise HTTPException(
                status_code=409, # 409 Conflict
                detail="ACTIVE_GIG_WARNING"
            )

    # Pull the merchant's actual registered shop GPS from their profile
    merchant_profile = db.query(models.MerchantProfile).filter(
        models.MerchantProfile.user_id == shift.merchant_id
    ).first()

    merchant_lat = float(merchant_profile.lat) if merchant_profile and merchant_profile.lat else 16.2375
    merchant_lng = float(merchant_profile.lng) if merchant_profile and merchant_profile.lng else 80.6475

    # 🚀 v2.2.6 REMOTE OVERRIDE CALCULATION
    is_remote = False
    if shift.device_lat is not None and shift.device_lng is not None:
        # Check distance between live phone and physical shop
        dist_from_shop = calculate_distance(shift.device_lat, shift.device_lng, merchant_lat, merchant_lng)
        if dist_from_shop > 0.5:  # Greater than 500 meters
            is_remote = True

    # Determine shift urgency type (explicit or inferred by start buffer)
    shift_type = getattr(shift, "shift_type", "INSTANT") or "INSTANT"
    shift_type = shift_type.upper()

    # Dynamic radius selection: 7 km for instant, 13 km for scheduled
    dispatch_radius = 13.0 if shift_type == "SCHEDULED" else 7.0

    merchant = db.query(models.User).filter(models.User.id == shift.merchant_id).first()
    merchant_zone = merchant.zone if merchant else "TENALI"

    db_shift = models.Shift(
        merchant_id=shift.merchant_id,
        role_category=shift.role_category,
        pay_rate=shift.pay_rate,
        start_time=shift.start_time,
        end_time=shift.end_time,
        shift_type=shift_type, # 🚀 v2.2.2 DUAL-TIER FLAG
        status="OPEN",
        is_campus_only=shift.is_campus_only,
        target_college=shift.target_college,
        zone=merchant_zone,
        is_remote_booking=is_remote # 🚀 v2.2.6 Flag injected here
    )
    db.add(db_shift)
    db.commit()
    db.refresh(db_shift)

    # 🚀 TIER 1 VS TIER 2 DETECTOR (DYNAMIC v2.2.1 ENGINE)
    role_entry = db.query(models.RoleCatalog).filter(
        models.RoleCatalog.role_name.ilike(db_shift.role_category),
        models.RoleCatalog.is_active == True
    ).first()

    is_tier_2 = (role_entry.tier == 2) if role_entry else False

    # 🚀 v2.2.2 DUAL-TIER DISPATCH CALL
    background_tasks.add_task(
        dispatch_shift_notifications,
        shift_id=db_shift.id,
        merchant_lat=merchant_lat,  # 📍 STRICTLY SHOP COORDINATES
        merchant_lng=merchant_lng,  # 📍 STRICTLY SHOP COORDINATES
        role_category=db_shift.role_category,
        shift_type=shift_type,
        max_radius=dispatch_radius,
        is_tier_2=is_tier_2,
        is_campus_only=db_shift.is_campus_only,
        target_college=db_shift.target_college
    )

    return db_shift


@router.post("/shifts/{shift_id}/boost")
def apply_shift_boost(
    shift_id: int,
    request: schemas.ShiftBoostRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_token)
):
    if current_user.get("role") != "MERCHANT":
        raise HTTPException(status_code=403, detail="Only merchants can boost shifts.")

    merchant_id = int(current_user.get("sub"))

    shift = db.query(models.Shift).filter(
        models.Shift.id == shift_id,
        models.Shift.merchant_id == merchant_id
    ).first()

    if not shift:
        raise HTTPException(status_code=404, detail="Shift not found or unauthorized.")

    # 🛑 MTC-3 FIX: Allow boost if explicitly EXPIRED, or if mathematically 5 minutes 
    # have passed (in case the frontend timer beats the server's cron job sweep)
    is_mathematically_expired = False
    if shift.status == "OPEN" and shift.shift_type == "INSTANT":
        time_elapsed = datetime.utcnow() - shift.created_at
        if time_elapsed.total_seconds() >= 295:  # 295s gives a 5-second network grace buffer
            is_mathematically_expired = True

    if shift.status not in ["UNMATCHED_PENDING_BOOST", "EXPIRED"] and not is_mathematically_expired:
        raise HTTPException(status_code=400, detail="This shift is not eligible for a boost.")

    # 1. Apply the financial incentive
    shift.pay_rate = float(shift.pay_rate) + request.boost_amount

    # 2. Reset the clock! Reopen the shift and update created_at to trigger a fresh 300s countdown
    shift.status = "OPEN"
    shift.created_at = datetime.utcnow()

    db.commit()
    db.refresh(shift)

    # 3. Pull Merchant GPS for the Radar ping
    merchant_profile = db.query(models.MerchantProfile).filter(
        models.MerchantProfile.user_id == merchant_id
    ).first()
    merchant_lat = float(merchant_profile.lat) if merchant_profile and merchant_profile.lat else 16.2375
    merchant_lng = float(merchant_profile.lng) if merchant_profile and merchant_profile.lng else 80.6475

    # 4. Fire the Rapido Dispatch Radar again (with the higher pay!)
    role_entry = db.query(models.RoleCatalog).filter(
        models.RoleCatalog.role_name.ilike(shift.role_category),
        models.RoleCatalog.is_active == True
    ).first()
    is_tier_2 = (role_entry.tier == 2) if role_entry else False

    background_tasks.add_task(
        dispatch_shift_notifications,
        shift_id=shift.id,
        merchant_lat=merchant_lat,
        merchant_lng=merchant_lng,
        role_category=shift.role_category,  # Real role name, so the Tier 2 skill lock still matches
        shift_type=shift.shift_type,
        max_radius=7.0,  # Instant gigs stick to 7km
        is_tier_2=is_tier_2,
        is_campus_only=shift.is_campus_only,
        target_college=shift.target_college,
        display_role=f"🔥 BOOSTED: {shift.role_category} (₹{shift.pay_rate})"  # Visual flag for Partners
    )

    return {
        "message": f"Boost applied! Shift pay increased to ₹{shift.pay_rate} and re-broadcasted to local partners.",
        "new_pay_rate": shift.pay_rate
    }


@router.post("/shifts/{shift_id}/silent-cancel")
def silent_cancel_open_shift(
    shift_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_token)
):
    if current_user.get("role") != "MERCHANT":
        raise HTTPException(status_code=403, detail="Only merchants can silently drop shifts.")

    merchant_id = int(current_user.get("sub"))

    # 🔒 ROW LOCK: Prevent race condition if a partner hits "Accept" at the exact same millisecond
    shift = db.query(models.Shift).filter(
        models.Shift.id == shift_id,
        models.Shift.merchant_id == merchant_id
    ).with_for_update().first()

    if not shift:
        raise HTTPException(status_code=404, detail="Shift not found or unauthorized.")

    # 🛑 Strictly enforce that only OPEN shifts can be silently aborted
    if shift.status != "OPEN":
        raise HTTPException(
            status_code=400,
            detail="Shift is no longer OPEN. It may have been accepted already. You must use the standard penalty cancellation."
        )

    # 1. Silently drop the shift state
    shift.status = "CANCELLED"
    db.commit()

    # 2. Fire the WebSocket broadcast to instantly wipe the gig pin from all active Partner maps
    # We reuse the `broadcast_shift_taken` function since it achieves the exact same UI wipe on the frontend.
    background_tasks.add_task(broadcast_shift_taken, shift.id)

    return {"message": "Shift broadcast aborted successfully.", "status": shift.status}


@router.post("/merchant/profile/", response_model=schemas.MerchantProfileResponse)
def create_or_update_merchant_profile(
    profile: schemas.MerchantProfileCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_token)
):
    # Security check: only merchants can use this endpoint.
    if current_user.get("role") != "MERCHANT":
        raise HTTPException(status_code=403, detail="Only Merchants can create this profile.")

    merchant_id = int(current_user.get("sub"))
    merchant_user = db.query(models.User).filter(models.User.id == merchant_id).first()
    assigned_city = merchant_user.city if merchant_user and merchant_user.city else "Tenali"

    city_coords = CITY_COORDINATES.get(assigned_city, CITY_COORDINATES["DEFAULT"])
    distance = calculate_distance(
        profile.lat,
        profile.lng,
        city_coords[0],
        city_coords[1],
    )

    # 🔥 Temporarily changed from 15.0 to 5000.0 for local testing
    if distance > 5000.0:
        raise HTTPException(
            status_code=403,
            detail=(
                f"Registration Blocked: You are {round(distance, 2)}km away. "
                f"You must be physically present inside {assigned_city} "
                "to activate your merchant account."
            ),
        )

    db_profile = db.query(models.MerchantProfile).filter(models.MerchantProfile.user_id == merchant_id).first()

    if db_profile:
        # Update existing profile
        for key, value in profile.dict(exclude_unset=True).items():
            setattr(db_profile, key, value)
        # Reset status to PENDING when user re-applies after rejection
        db_profile.verification_status = "PENDING"
        db.commit()
        db.refresh(db_profile)
        return db_profile

    new_profile = models.MerchantProfile(**profile.dict(), user_id=merchant_id)
    db.add(new_profile)
    db.commit()
    db.refresh(new_profile)
    return new_profile


@router.get("/merchant/profile/", response_model=schemas.MerchantProfileResponse)
def get_merchant_profile(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_token)
):
    if current_user.get("role") != "MERCHANT":
        raise HTTPException(status_code=403, detail="Only Merchants can view this profile.")

    merchant_id = int(current_user.get("sub"))
    db_profile = db.query(models.MerchantProfile).filter(models.MerchantProfile.user_id == merchant_id).first()

    if not db_profile:
        raise HTTPException(status_code=404, detail="Profile not found. Please complete onboarding.")

    return db_profile


@router.patch("/merchant/profile/activate")
def activate_merchant(
    activation_data: schemas.ProfileActivation,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_token)
):
    if current_user.get("role") != "MERCHANT":
        raise HTTPException(status_code=403, detail="Not authorized.")
        
    merchant_id = int(current_user.get("sub"))
    profile = db.query(models.MerchantProfile).filter(models.MerchantProfile.user_id == merchant_id).first()
    
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found.")
        
    if profile.verification_status != "APPROVED":
        raise HTTPException(status_code=400, detail="You must be approved by the City Manager before activating your account.")
        
    profile.selfie_image = activation_data.selfie_image
    profile.bank_account_no = activation_data.bank_account
    profile.ifsc_code = activation_data.ifsc_code
    profile.upi_id = activation_data.upi_id
    
    # 🔥 FIX: Changed to 'is_active'
    profile.is_active = True 
    db.commit()
    
    return {"message": "Merchant Account fully activated!"}


@router.get("/business-types")
def get_business_types(db: Session = Depends(get_db)):
    # This automatically finds every unique business type you've ever saved!
    types = db.query(models.MerchantProfile.business_type).distinct().all()
    
    # We provide a default list just in case the database is empty on day 1
    default_types = ["RESTAURANT", "CLOUD KITCHEN", "SHOPPING MALL", "RETAIL SHOP", "CSC / MEE SEVA", "GROCERY STORE", "PHARMACY", "HOSPITAL", "SCHOOL", "COLLEGE", "EVENT VENUE", "WAREHOUSE", "FACTORY"]
    
    # Merge defaults with anything new the Managers have typed in
    db_types = [t[0] for t in types if t[0]]
    combined_types = list(set(default_types + db_types))
    
    return {"business_types": combined_types}


@router.get("/find-nearby-partners/")
def find_nearby_partners(shop_lat: float, shop_lng: float, db: Session = Depends(get_db)):
    partners = db.query(models.PartnerProfile).filter(models.PartnerProfile.is_online == True).all()
    nearby_list = []
    for p in partners:
        if p.lat is None or p.lng is None:
            continue
        dist = calculate_distance(shop_lat, shop_lng, float(p.lat), float(p.lng))
        if dist <= 7.0:  # 7 km radius
            nearby_list.append({
                "partner_id": p.user_id,
                "name": p.full_name,
                "distance": round(dist, 2),
                "lat": float(p.lat),
                "lng": float(p.lng),
            })
    return {"nearby_partners": nearby_list}


@router.get("/merchant/my-gigs")
def get_merchant_gigs(db: Session = Depends(get_db), token_data: dict = Depends(get_current_user_token)):
    if token_data.get("role") != "MERCHANT":
        raise HTTPException(status_code=403, detail="Not authorized.")
    merchant_id = int(token_data.get("sub"))
    shifts = (
        db.query(models.Shift)
        .filter(models.Shift.merchant_id == merchant_id)
        .order_by(models.Shift.id.desc())
        .all()
    )
    now = datetime.utcnow()

    result = []

    for shift in shifts:
        shift_data = {
            "id": shift.id,
            "role_category": shift.role_category,
            "pay_rate": float(shift.pay_rate),
            "status": shift.status,
            "start_time": shift.start_time.isoformat() + "Z" if shift.start_time else None,
            "end_time": shift.end_time.isoformat() + "Z" if shift.end_time else None,
            "server_time": now.isoformat() + "Z",
            "remaining_seconds": 0,
            "is_shift_completed": False,
            "partner": None,
            "booking_id": None,
            "check_in_time": None
        }
        if shift.partner_id:
            partner = db.query(models.PartnerProfile).filter(models.PartnerProfile.user_id == shift.partner_id).first()
            partner_user = db.query(models.User).filter(models.User.id == shift.partner_id).first()
            booking = db.query(models.ShiftBooking).filter(
                models.ShiftBooking.shift_id == shift.id,
                models.ShiftBooking.payout_status == "PENDING"
            ).first()

            if booking:
                shift_data["booking_id"] = booking.id
                shift_data["check_in_time"] = booking.check_in_time.isoformat() + "Z" if booking.check_in_time else None
                
                # 🚀 MTC-8: Dynamic Timer Calculation
                if shift.status == "IN_PROGRESS" and shift.start_time and shift.end_time and booking.check_in_time:
                    clean_start = shift.start_time.replace(tzinfo=None)
                    clean_end = shift.end_time.replace(tzinfo=None)
                    shift_duration = clean_end - clean_start
                    
                    clean_check_in = booking.check_in_time.replace(tzinfo=None)
                    dynamic_end_time = clean_check_in + shift_duration
                    
                    remaining = int((dynamic_end_time - now).total_seconds())
                    shift_data["remaining_seconds"] = max(0, remaining)
                    shift_data["is_shift_completed"] = remaining <= 0

            if partner and partner_user:
                shift_data["partner"] = {
                    "name": partner.full_name,
                    "phone": partner_user.phone,
                    "aadhaar_no": partner.aadhaar_no,
                    "selfie": None,
                    "lat": float(partner.lat) if partner.lat else None,
                    "lng": float(partner.lng) if partner.lng else None
                }
        result.append(shift_data)
    return result


@router.post("/bookings/{booking_id}/check-in")
def check_in_shift(
    booking_id: int, 
    otp: str, 
    lat: float, # 🚀 NEW: Live GPS Latitude
    lng: float, # 🚀 NEW: Live GPS Longitude
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_token) # <-- SECURITY GATE
):
    # Enforce Merchant-only access
    if current_user.get("role") != "MERCHANT":
        raise HTTPException(status_code=403, detail="Only Merchants can check-in partners.")

    merchant_id = int(current_user.get("sub"))
    
    booking = db.query(models.ShiftBooking).filter(models.ShiftBooking.id == booking_id).first()
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")

    # Ensure this Merchant actually owns this shift
    shift = db.query(models.Shift).filter(models.Shift.id == booking.shift_id).first()
    if shift.merchant_id != merchant_id:
        raise HTTPException(status_code=403, detail="You do not own this shift.")
        
    if booking.check_in_time:
        raise HTTPException(status_code=400, detail="Already checked in!")

    # 🔒 THE SECURE HANDSHAKE (OTP)
    if booking.start_otp != otp:
        raise HTTPException(status_code=400, detail="Invalid OTP! Please check the 4-digit code on the Partner's screen.")

    # 📍 THE GEOFENCE LOCK (200 METERS)
    merchant_profile = db.query(models.MerchantProfile).filter(models.MerchantProfile.user_id == merchant_id).first()
    if not merchant_profile or not merchant_profile.lat or not merchant_profile.lng:
        raise HTTPException(status_code=400, detail="Merchant shop location is missing. Please contact support.")

    # Calculate distance between the live device and the registered shop
    distance_km = calculate_distance(lat, lng, float(merchant_profile.lat), float(merchant_profile.lng))
    
    # 🚀 MTC-7 FIX: Sandbox Override Logic
    # 5.0 km for testing, 0.2 km (200 meters) for strict production security
    max_allowed_distance = 5.0 if DEV_TEST_MODE else 0.2

    if distance_km > max_allowed_distance:
        distance_meters = int(distance_km * 1000)
        raise HTTPException(
            status_code=403, 
            detail=f"Geofence Alert: You are {distance_meters} meters away. You must be physically inside the store to check in!"
        )

    # Mark the actual check-in time
    actual_check_in = datetime.utcnow()
    booking.check_in_time = actual_check_in
    shift.status = "IN_PROGRESS"

    # --- 🛑 AUTO-PENALTY LATE DEDUCTION CALCULATION ---
    scheduled_start = shift.start_time.replace(tzinfo=None)

    if actual_check_in > scheduled_start:
        late_duration = actual_check_in - scheduled_start
        late_minutes = int(late_duration.total_seconds() / 60)

        # Give a 5-minute grace period for traffic/parking
        if late_minutes > 5:
            scheduled_duration_minutes = int((shift.end_time.replace(tzinfo=None) - scheduled_start).total_seconds() / 60)

            if scheduled_duration_minutes > 0:
                per_minute_rate = float(shift.pay_rate) / scheduled_duration_minutes
                penalty = late_minutes * per_minute_rate
                
                new_pay = max(float(shift.pay_rate) - penalty, 0.0)
                shift.pay_rate = new_pay
                print(f"⚠️ PENALTY APPLIED: Partner was {late_minutes} mins late. Pay slashed by ₹{round(penalty, 2)}.")
    # ----------------------------------------------------

    db.commit()
    db.refresh(booking)
    return {"message": "OTP & GPS Verified! Shift started successfully.", "check_in_time": booking.check_in_time}


@router.post("/bookings/{booking_id}/check-out")
async def check_out_shift(  # 🚀 Made async for Razorpay API call
    booking_id: int, 
    payment_mode: str = "CASH", 
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_token)
):
    if current_user.get("role") != "MERCHANT":
        raise HTTPException(status_code=403, detail="Only Merchants can end a shift.")

    merchant_id = int(current_user.get("sub"))
    booking = db.query(models.ShiftBooking).filter(models.ShiftBooking.id == booking_id).first()
    
    if not booking or not booking.check_in_time:
        raise HTTPException(status_code=400, detail="Invalid booking or not checked in.")
    if booking.check_out_time:
        raise HTTPException(status_code=400, detail="Already checked out!")

    shift = db.query(models.Shift).filter(models.Shift.id == booking.shift_id).first()
    if shift.merchant_id != merchant_id:
        raise HTTPException(status_code=403, detail="You do not own this shift.")
        
    booking.check_out_time = datetime.utcnow()
    booking.payout_status = "COMPLETED"
    shift.status = "COMPLETED"

    # --- 💰 Sramasetu Dynamic Escrow Settlement ---
    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    
    # Check if the Partner has completed any OTHER gigs today
    # (the current booking is excluded, otherwise it would count itself and the first-gig fee would never apply)
    completed_today = db.query(models.ShiftBooking).filter(
        models.ShiftBooking.partner_id == booking.partner_id,
        models.ShiftBooking.id != booking.id,
        models.ShiftBooking.payout_status == "COMPLETED",
        models.ShiftBooking.check_out_time >= today_start
    ).count()
    
    # Sramasetu Fee Logic
    partner_fee = 1.00 if completed_today == 0 else 0.00
    merchant_fee = 1.00 # Merchant always pays ₹1 per gig
    
    total_pay = float(shift.pay_rate)
    partner_amt = total_pay - partner_fee
    platform_commission = merchant_fee + partner_fee

    partner_profile = db.query(models.PartnerProfile).filter(models.PartnerProfile.user_id == booking.partner_id).first()
    merchant_profile = db.query(models.MerchantProfile).filter(models.MerchantProfile.user_id == merchant_id).first()
    
    utr_reference = f"{payment_mode}_" + str(int(datetime.utcnow().timestamp()))

    # LOGIC 1: CASH PAYMENT (Offline Settlement / Postpaid Debt)
    if payment_mode == "CASH":
        if merchant_profile:
            # Drop merchant wallet into negative balance
            merchant_profile.wallet_balance = float(merchant_profile.wallet_balance or 0.0) - merchant_fee
            
        if partner_profile and partner_fee > 0:
            # Drop partner wallet into negative balance
            partner_profile.wallet_balance = float(partner_profile.wallet_balance) - partner_fee
            wallet_ledger = models.WalletTransaction(
                partner_id=booking.partner_id,
                amount=-partner_fee, 
                transaction_type="COMMISSION_FEE",
                description=f"Platform fee for Shift #{shift.id} (Cash gig)"
            )
            db.add(wallet_ledger)

    # LOGIC 2: UPI ESCROW PAYMENT (Razorpay Route Settlement)
    elif payment_mode == "UPI":
        if partner_profile:
            bank_id = partner_profile.bank_account_no or partner_profile.upi_id or "PENDING_BANK_ID"
            settlement_id = await execute_razorpay_route_transfer(
                partner_bank_id=bank_id,
                amount=partner_amt, # Partner receives Gig Pay minus ₹1 (first gig of the day only)
                description=f"Payout for Shift #{shift.id}"
            )
            utr_reference = settlement_id

            partner_profile.wallet_balance = float(partner_profile.wallet_balance) + partner_amt
            wallet_ledger = models.WalletTransaction(
                partner_id=booking.partner_id,
                amount=partner_amt, 
                transaction_type="GIG_PAYOUT",
                description=f"Escrow Payout for Shift #{shift.id} (Ref: {settlement_id})"
            )
            db.add(wallet_ledger)

    # Record the master transaction for Super Admin tracking
    db_transaction = models.Transaction(
        booking_id=booking.id,
        total_amount=total_pay,
        platform_commission=platform_commission,
        partner_payout=partner_amt,
        utr_no=utr_reference
    )
    db.add(db_transaction)

    db.commit()
    db.refresh(booking)
    
    return {
        "message": f"Gig completed! ₹{partner_amt} routed to partner. Platform retained ₹{platform_commission}.",
        "total_amount": total_pay,
        "platform_commission": platform_commission,
        "partner_payout": partner_amt,
        "utr_reference": utr_reference,
        "payout_status": booking.payout_status
    }


@router.post("/bookings/{booking_id}/rate")
def rate_completed_gig(
    booking_id: int, 
    rating: int, 
    feedback: str = "",
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_token)
):
    if current_user.get("role") != "MERCHANT":
        raise HTTPException(status_code=403, detail="Only merchants can rate completed shifts.")
        
    if not (1 <= rating <= 5):
        raise HTTPException(status_code=400, detail="Rating must be between 1 and 5 stars.")

    booking = db.query(models.ShiftBooking).filter(models.ShiftBooking.id == booking_id).first()
    if not booking or booking.payout_status != "COMPLETED":
        raise HTTPException(status_code=400, detail="Can only rate completed gigs.")

    # Save the rating to the booking or a dedicated rating table
    booking.rating = rating
    booking.feedback = feedback
    
    # Update Partner's overall rating average
    partner_profile = db.query(models.PartnerProfile).filter(models.PartnerProfile.user_id == booking.partner_id).first()
    if partner_profile:
        current_total = getattr(partner_profile, 'total_ratings_sum', 0.0) or float(partner_profile.rating or 5.0) * max(getattr(partner_profile, 'rating_count', 1), 1)
        current_count = getattr(partner_profile, 'rating_count', 1)
        
        new_count = current_count + 1
        new_sum = current_total + rating
        partner_profile.rating = round(new_sum / new_count, 2)
        partner_profile.rating_count = new_count
        partner_profile.total_ratings_sum = new_sum

    db.commit()
    return {"message": "Rating submitted successfully. Thank you!"}


@router.get("/merchant/wallet")
def get_merchant_wallet(db: Session = Depends(get_db), current_user: dict = Depends(get_current_user_token)):
    if current_user.get("role") != "MERCHANT":
        raise HTTPException(status_code=403, detail="Only Merchants can view their wallet.")

    merchant_id = int(current_user.get("sub"))
    profile = db.query(models.MerchantProfile).filter(models.MerchantProfile.user_id == merchant_id).first()

    if not profile:
        raise HTTPException(status_code=404, detail="Merchant profile not found.")

    # Fetch ledger history (reusing WalletTransaction table, partner_id safely stores the user's ID)
    transactions = db.query(models.WalletTransaction).filter(
        models.WalletTransaction.partner_id == merchant_id
    ).order_by(models.WalletTransaction.id.desc()).limit(20).all()

    history = [{
        "id": t.id,
        "amount": float(t.amount),
        "type": t.transaction_type,
        "description": t.description,
        "date": t.created_at.strftime("%d %b %Y, %I:%M %p") if t.created_at else "Unknown"
    } for t in transactions]

    return {
        "wallet_balance": float(profile.wallet_balance or 0.0),
        "transactions": history
    }


@router.post("/merchant/wallet/recharge")
def recharge_merchant_wallet(
    amount: float,
    payment_ref: str, 
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_token)
):
    if current_user.get("role") != "MERCHANT":
        raise HTTPException(status_code=403, detail="Only Merchants can recharge.")
        
    if amount <= 0:
        raise HTTPException(status_code=400, detail="Recharge amount must be greater than zero.")

    merchant_id = int(current_user.get("sub"))
    profile = db.query(models.MerchantProfile).filter(models.MerchantProfile.user_id == merchant_id).first()
    
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found.")

    # Add the funds to clear negative debt
    current_bal = float(profile.wallet_balance or 0.0)
    profile.wallet_balance = current_bal + amount

    wallet_ledger = models.WalletTransaction(
        partner_id=merchant_id, 
        amount=amount, 
        transaction_type="RECHARGE",
        description=f"Wallet top-up via UPI (Ref: {payment_ref})"
    )
    db.add(wallet_ledger)
    db.commit()
    
    return {
        "message": f"Successfully recharged ₹{amount}. Your new balance is ₹{profile.wallet_balance}.",
        "new_balance": float(profile.wallet_balance)
    }


@router.post("/merchant/heal")
def heal_merchant_account(db: Session = Depends(get_db), current_user: dict = Depends(get_current_user_token)):
    if str(current_user.get("role")).upper() != "MERCHANT":
        raise HTTPException(status_code=403, detail="Not authorized")
        
    merchant_id = int(current_user.get("sub"))
    profile = db.query(models.MerchantProfile).filter(models.MerchantProfile.user_id == merchant_id).first()
    
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")
        
    if profile.verification_status == "HOLD":
        # 🚀 MATHEMATICAL TIMELOCK
        if getattr(profile, 'hold_until', None) and datetime.utcnow() < profile.hold_until:
            remaining_seconds = int((profile.hold_until - datetime.utcnow()).total_seconds())
            raise HTTPException(
                status_code=403, 
                detail=f"Training incomplete. Please watch the video for {remaining_seconds} more seconds."
            )

        profile.verification_status = "APPROVED"
        profile.hold_until = None
        
        # Reset strikes
        m_shifts = db.query(models.Shift.id).filter(models.Shift.merchant_id == merchant_id).subquery()
        cancelled_gigs = db.query(models.ShiftBooking).filter(
            models.ShiftBooking.shift_id.in_(m_shifts),
            models.ShiftBooking.payout_status == "CANCELLED_BY_MERCHANT"
        ).all()
        for gig in cancelled_gigs:
            gig.payout_status = "HEALED_CANCELLATION"
            
        db.commit()
        return {"message": "Training completed! Account fully restored."}
        
    return {"message": "Account is already active."}
