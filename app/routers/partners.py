import random
from datetime import datetime, timedelta
from typing import List

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

import models
import schemas
from app.core.database import get_db
from app.core.location import ZONE_MAPPING, get_nearest_city_and_zone
from app.core.notifications import send_expo_push_notifications
from app.core.realtime import broadcast_shift_taken
from app.core.security import get_current_user_token

router = APIRouter(tags=["partners"])


@router.get("/shifts/", response_model=List[schemas.ShiftResponse])
def get_all_shifts(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_token)
):
    user_id = int(current_user.get("sub"))
    user = db.query(models.User).filter(models.User.id == user_id).first()
    partner_profile = db.query(models.PartnerProfile).filter(models.PartnerProfile.user_id == user_id).first()

    if not user or not partner_profile:
        return []

    # 🛑 MPTC-1: OFFLINE DATA LEAK BLOCKER
    # If the partner is marked offline, instantly return an empty board.
    if not partner_profile.is_online:
        return []

    # 🛑 v2.2.7 ROAMING BLOCKER
    if getattr(partner_profile, "roaming_status", "ACTIVE") == "RESTRICTED":
        raise HTTPException(
            status_code=403,
            detail="Your account is locked due to roaming. Please submit a Zone Transfer request."
        )

    # 🛑 NEGATIVE BALANCE BLOCKER
    if float(partner_profile.wallet_balance) < -100.00:
        # If they are blocked, return a special error code so the frontend can show the "Recharge" screen
        raise HTTPException(
            status_code=402, # 402 Payment Required
            detail="Low Balance! Please recharge your wallet to view and accept jobs."
        )

    # 🚀 Use their live roaming city, NOT their permanent registration city
    live_partner_city = partner_profile.city

    # Find all local Merchants registered in that city
    local_merchants = db.query(models.User.id).filter(
        models.User.role == "MERCHANT",
        models.User.city == live_partner_city
    ).all()
    local_merchant_ids = [merchant[0] for merchant in local_merchants]

    # If there are no merchants in this city yet, return an empty job board
    if not local_merchant_ids:
        return []

    # Fetch only open shifts posted by those local merchants
    shifts = db.query(models.Shift).filter(
        models.Shift.merchant_id.in_(local_merchant_ids),
        models.Shift.status == "OPEN"
    ).order_by(models.Shift.id.desc()).all()

    if not shifts:
        return []

    # 🚀 PTC-5 FIX: Inject merchant coordinates into the payload for the map!
    # One query for all merchant profiles (avoids an N+1 query per shift)
    merchant_ids = list({shift.merchant_id for shift in shifts})
    profiles = db.query(models.MerchantProfile).filter(
        models.MerchantProfile.user_id.in_(merchant_ids)
    ).all()
    profile_by_user = {p.user_id: p for p in profiles}

    results = []
    for shift in shifts:
        merchant_profile = profile_by_user.get(shift.merchant_id)

        m_lat = float(merchant_profile.lat) if merchant_profile and merchant_profile.lat else 16.2375
        m_lng = float(merchant_profile.lng) if merchant_profile and merchant_profile.lng else 80.6475

        # Keep EVERY existing shift field so nothing the frontend already reads disappears
        shift_data = {c.name: getattr(shift, c.name) for c in shift.__table__.columns}
        shift_data["merchant_lat"] = m_lat
        shift_data["merchant_lng"] = m_lng
        results.append(shift_data)

    return results


@router.post("/shifts/{shift_id}/accept")
def accept_shift(shift_id: int, partner_id: int, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    # 1. Ensure the partner doesn't already have an active gig
    active_shift = db.query(models.Shift).filter(
        models.Shift.partner_id == partner_id,
        models.Shift.status.in_(["ACCEPTED", "IN_PROGRESS"])
    ).first()

    if active_shift:
        raise HTTPException(status_code=400, detail="You already have an active gig!")

    # 2. 🔒 THE ROW LOCK: with_for_update() prevents race conditions!
    # If two partners hit this exact line simultaneously, the database forces 
    # one to wait until the first transaction finishes.
    shift = db.query(models.Shift).filter(
        models.Shift.id == shift_id
    ).with_for_update().first()

    if not shift:
        raise HTTPException(status_code=404, detail="Shift not found")
        
    # 3. Double-check the status after acquiring the lock
    if shift.status != "OPEN":
        # The gig was snagged by whoever got the lock first
        raise HTTPException(status_code=400, detail="Too late! Shift is already accepted by someone else.")

    # 4. Lock the gig to the winning Partner
    shift.status = "ACCEPTED"
    shift.partner_id = partner_id

    # 5. Generate the Check-In PIN
    otp_code = str(random.randint(1000, 9999))

    booking = models.ShiftBooking(
        shift_id=shift.id,
        partner_id=partner_id,
        start_otp=otp_code, 
        payout_status="PENDING"
    )
    db.add(booking)
    
    # 6. Commit releases the padlock so the DB can process the next request
    db.commit()
    db.refresh(booking)
    
    # 7. Broadcast to all remaining online partners that the gig is gone
    background_tasks.add_task(broadcast_shift_taken, shift.id)
    
    # 🚀 SPRINT 2.3: Fire a background Push Notification to the Merchant
    merchant_user = db.query(models.User).filter(models.User.id == shift.merchant_id).first()
    if merchant_user and merchant_user.push_token:
        background_tasks.add_task(
            send_expo_push_notifications,
            push_tokens=[merchant_user.push_token],
            title="✅ Gig Accepted!",
            message="A partner has accepted your shift and is on the way to your store.",
            data={"shift_id": shift.id, "route": "/my-gigs"}
        )

    return {"message": "Shift successfully accepted", "shift_id": shift.id, "booking_id": booking.id}


@router.post("/partner/profile/", response_model=schemas.PartnerProfileResponse)
def create_or_update_partner_profile(
    profile: schemas.PartnerProfileCreate,
    db: Session = Depends(get_db),
    token_data: dict = Depends(get_current_user_token)
):
    if token_data.get("role") != "PARTNER":
        raise HTTPException(status_code=403, detail="Only partners can create/update their profile!")

    partner_id = int(token_data.get("sub"))
    db_profile = db.query(models.PartnerProfile).filter(models.PartnerProfile.user_id == partner_id).first()

    if db_profile:
        # Update existing profile
        db_profile.full_name = profile.full_name
        db_profile.email = profile.email
        db_profile.mobile = profile.mobile
        db_profile.city = profile.city
        db_profile.aadhaar_no = profile.aadhaar_no
        db_profile.aadhaar_front_image = profile.aadhaar_front_image
        db_profile.aadhaar_back_image = profile.aadhaar_back_image
        db_profile.is_student = profile.is_student
        db_profile.skills = profile.skills

        if profile.is_student:
            db_profile.college_name = profile.college_name
            db_profile.college_id_image = profile.college_id_image
        else:
            db_profile.college_name = None
            db_profile.college_id_image = None

        # Reset status to PENDING when user re-applies after rejection
        db_profile.verification_status = "PENDING"
        db_profile.is_verified = False

    else:
        # Create new profile
        db_profile = models.PartnerProfile(
            user_id=partner_id,
            full_name=profile.full_name,
            email=profile.email,
            mobile=profile.mobile,
            city=profile.city,
            aadhaar_no=profile.aadhaar_no,
            aadhaar_front_image=profile.aadhaar_front_image,
            aadhaar_back_image=profile.aadhaar_back_image,
            is_student=profile.is_student,
            skills=profile.skills, # 🚀 THE NEW FIELD
            college_name=profile.college_name if profile.is_student else None,
            college_id_image=profile.college_id_image if profile.is_student else None,
            verification_status="PENDING",
            is_verified=False,
            is_online=False
        )
        db.add(db_profile)

    db.commit()
    db.refresh(db_profile)
    return db_profile


@router.patch("/partner/status")
def update_partner_status(
    status_data: schemas.PartnerStatusUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_token)
):
    # 🔥 FIX: Added .upper() to handle lower-case test accounts seamlessly
    if str(current_user.get("role")).upper() != "PARTNER":
        raise HTTPException(status_code=403, detail="Not authorized.")

    partner_id = int(current_user.get("sub"))
    profile = db.query(models.PartnerProfile).filter(models.PartnerProfile.user_id == partner_id).first()
    user = db.query(models.User).filter(models.User.id == partner_id).first()

    if not profile or not user:
        raise HTTPException(status_code=404, detail="Profile not found.")

    # 🚀 v2.2.7: INTRA-ZONE vs INTER-ZONE ROAMING LOGIC
    if status_data.lat is not None and status_data.lng is not None:
        live_city, live_zone = get_nearest_city_and_zone(status_data.lat, status_data.lng)

        # Backfill legacy users missing a zone
        if not user.zone:
            user.zone = live_zone

        if live_zone.strip().lower() != user.zone.strip().lower():
            # 🛑 INTER-ZONE BREACH: Lock the account
            profile.roaming_status = "RESTRICTED"
            profile.is_online = False
            profile.lat = status_data.lat
            profile.lng = status_data.lng
            db.commit()
            raise HTTPException(
                status_code=403,
                detail=f"RESTRICTED_ROAMING: You have entered {live_zone}. Please request a Zone Transfer to accept local gigs."
            )
        else:
            # ✅ INTRA-ZONE ROAMING: Dynamically update their active city so they see local gigs instantly
            profile.roaming_status = "ACTIVE"
            profile.city = live_city
            profile.lat = status_data.lat
            profile.lng = status_data.lng

    profile.is_online = status_data.is_online
    db.commit()
    return {"message": "Status updated", "is_online": profile.is_online, "active_city": profile.city}


@router.patch("/partner/profile/activate")
def activate_partner(
    activation_data: schemas.ProfileActivation,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_token)
):
    if current_user.get("role") != "PARTNER":
        raise HTTPException(status_code=403, detail="Not authorized.")
        
    partner_id = int(current_user.get("sub"))
    profile = db.query(models.PartnerProfile).filter(models.PartnerProfile.user_id == partner_id).first()
    
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found.")
        
    if profile.verification_status != "APPROVED":
        raise HTTPException(status_code=400, detail="You must be approved by the City Manager before activating your account.")
        
    # Save the final payroll details
    profile.selfie_image = activation_data.selfie_image
    profile.bank_account_no = activation_data.bank_account
    profile.ifsc_code = activation_data.ifsc_code
    profile.upi_id = activation_data.upi_id
    
    profile.is_verified = True 
    db.commit()
    
    return {"message": "Partner Account fully activated!"}


@router.get("/partner/active-booking", response_model=schemas.ActiveBookingResponse)
def get_active_booking(db: Session = Depends(get_db), token_data: dict = Depends(get_current_user_token)):
    if token_data.get("role") != "PARTNER":
        raise HTTPException(status_code=403, detail="Not authorized.")
    
    partner_id = int(token_data.get("sub"))
    
    # 1. Look for ANY active shift in the Shift table first (Catches yesterday's ghost data!)
    shift = db.query(models.Shift).filter(
        models.Shift.partner_id == partner_id,
        models.Shift.status.in_(["ACCEPTED", "IN_PROGRESS"])
    ).first()
    
    if not shift:
        raise HTTPException(status_code=404, detail="No active gigs found.")
        
    # 2. Check if the new ShiftBooking exists for this shift
    booking = db.query(models.ShiftBooking).filter(
        models.ShiftBooking.shift_id == shift.id,
        models.ShiftBooking.payout_status == "PENDING"
    ).first()
    
    # 3. 🚨 SELF-HEALING LOGIC 🚨
    # If they have an accepted shift from yesterday but no booking, create it instantly!
    if not booking:
        booking = models.ShiftBooking(
            shift_id=shift.id,
            partner_id=partner_id,
            start_otp=str(random.randint(1000, 9999)), # Generate OTP so check-in isn't stuck on a null OTP
            payout_status="PENDING"
        )
        db.add(booking)
        db.commit()
        db.refresh(booking)
        print(f"🛠️ Self-healed missing booking for Partner ID: {partner_id}")
        
    # 4. Fetch Merchant details for the Google Map
    merchant_profile = db.query(models.MerchantProfile).filter(models.MerchantProfile.user_id == shift.merchant_id).first()
    merchant_user = db.query(models.User).filter(models.User.id == shift.merchant_id).first()

    now = datetime.utcnow()

    remaining_secs = 0
    is_completed = False

    if shift.status == "IN_PROGRESS" and shift.start_time and shift.end_time and booking.check_in_time:
        clean_start = shift.start_time.replace(tzinfo=None)
        clean_end = shift.end_time.replace(tzinfo=None)
        shift_duration = clean_end - clean_start
        
        clean_check_in = booking.check_in_time.replace(tzinfo=None)
        dynamic_end_time = clean_check_in + shift_duration
        
        remaining = int((dynamic_end_time - now).total_seconds())
        remaining_secs = max(0, remaining)
        is_completed = remaining <= 0

    return {
        "id": booking.id,
        "shift_id": booking.shift_id,
        "status": shift.status,
        "start_otp": booking.start_otp,
        "start_time": shift.start_time.isoformat() + "Z" if shift.start_time else None,
        "end_time": shift.end_time.isoformat() + "Z" if shift.end_time else None,
        "check_in_time": booking.check_in_time.isoformat() + "Z" if booking.check_in_time else None,
        "server_time": now.isoformat() + "Z",
        "remaining_seconds": remaining_secs,
        "is_shift_completed": is_completed,
        "role_category": shift.role_category,
        "pay_rate": float(shift.pay_rate),
        "merchant_name": merchant_profile.business_name if merchant_profile else "Merchant",
        "merchant_phone": merchant_user.phone if merchant_user else "N/A",
        "merchant_address": merchant_profile.address if merchant_profile else "Tenali, Andhra Pradesh",
        "merchant_lat": float(merchant_profile.lat) if merchant_profile and merchant_profile.lat else 16.2375,
        "merchant_lng": float(merchant_profile.lng) if merchant_profile and merchant_profile.lng else 80.6475
    }


@router.get("/earnings/")
def get_partner_earnings_summary(
    db: Session = Depends(get_db),
    token_data: dict = Depends(get_current_user_token)
):
    # Only partners can view their earnings summary
    if token_data.get("role") != "PARTNER":
        raise HTTPException(status_code=403, detail="Only partners can view earnings!")
        
    partner_id = int(token_data.get("sub"))
    
    # 1. Get Live Wallet Balance
    profile = db.query(models.PartnerProfile).filter(models.PartnerProfile.user_id == partner_id).first()
    wallet_balance = float(profile.wallet_balance) if profile and profile.wallet_balance else 0.0
    
    # 2. Total Lifetime Completed Shifts & Total Earnings
    completed_shifts = db.query(models.ShiftBooking).filter(
        models.ShiftBooking.partner_id == partner_id,
        models.ShiftBooking.payout_status == "COMPLETED"
    ).count()
    
    total_amount = db.query(func.sum(models.Transaction.partner_payout)).join(
        models.ShiftBooking, models.Transaction.booking_id == models.ShiftBooking.id
    ).filter(
        models.ShiftBooking.partner_id == partner_id,
        models.ShiftBooking.payout_status == "COMPLETED"
    ).scalar() or 0.0
    
    # 3. Today's Earnings (Since Midnight)
    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    today_amount = db.query(func.sum(models.Transaction.partner_payout)).join(
        models.ShiftBooking, models.Transaction.booking_id == models.ShiftBooking.id
    ).filter(
        models.ShiftBooking.partner_id == partner_id,
        models.ShiftBooking.payout_status == "COMPLETED",
        models.ShiftBooking.check_out_time >= today_start
    ).scalar() or 0.0
    
    # 4. Last Order Earning (Most recent completed payout)
    last_tx = db.query(models.Transaction).join(
        models.ShiftBooking, models.Transaction.booking_id == models.ShiftBooking.id
    ).filter(
        models.ShiftBooking.partner_id == partner_id,
        models.ShiftBooking.payout_status == "COMPLETED"
    ).order_by(models.ShiftBooking.check_out_time.desc()).first()
    
    last_order_earning = float(last_tx.partner_payout) if last_tx else 0.0

    return {
        "partner_id": partner_id,
        "wallet_balance": wallet_balance,
        "today_earnings": float(today_amount),
        "last_order_earning": last_order_earning,
        "total_shifts_completed": completed_shifts,
        "total_earnings": float(total_amount)
    }


@router.get("/earnings/orders")
def get_partner_orders_ledger(
    timeframe: str = "day", # Accepts: day, week, month
    status: str = "completed", # Accepts: completed, cancelled, missed
    db: Session = Depends(get_db),
    token_data: dict = Depends(get_current_user_token)
):
    if token_data.get("role") != "PARTNER":
        raise HTTPException(status_code=403, detail="Unauthorized")
        
    partner_id = int(token_data.get("sub"))
    now = datetime.utcnow()
    
    # 1. Determine Time Window
    if timeframe == "day":
        start_date = now.replace(hour=0, minute=0, second=0, microsecond=0)
    elif timeframe == "week":
        start_date = (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    elif timeframe == "month":
        start_date = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    else:
        start_date = now.replace(hour=0, minute=0, second=0, microsecond=0)

    # 2. Map UI Status to Database Payout Status
    status_filter = []
    if status == "completed":
        status_filter = ["COMPLETED"]
    elif status == "cancelled":
        status_filter = ["CANCELLED_BY_PARTNER"]
    elif status == "missed":
        status_filter = ["GHOST_CANCELLATION"]
        
    # 3. Query Bookings with Merchant Joins
    bookings_query = db.query(models.ShiftBooking, models.Shift, models.MerchantProfile).join(
        models.Shift, models.ShiftBooking.shift_id == models.Shift.id
    ).outerjoin(
        models.MerchantProfile, models.Shift.merchant_id == models.MerchantProfile.user_id
    ).filter(
        models.ShiftBooking.partner_id == partner_id,
        models.ShiftBooking.created_at >= start_date,
        models.ShiftBooking.payout_status.in_(status_filter)
    ).order_by(models.ShiftBooking.created_at.desc())
    
    bookings = bookings_query.all()
    
    # 4. Format Output & Calculate Totals
    total_orders = len(bookings)
    total_earned = 0.0
    orders_list = []
    
    for booking, shift, merchant in bookings:
        payout = 0.0
        if status == "completed":
            tx = db.query(models.Transaction).filter(models.Transaction.booking_id == booking.id).first()
            payout = float(tx.partner_payout) if tx else 0.0
            total_earned += payout
            
        orders_list.append({
            "booking_id": booking.id,
            "shift_id": shift.id,
            "role_category": shift.role_category,
            "shift_type": shift.shift_type,
            "merchant_name": getattr(merchant, "business_name", "Merchant"),
            "date": (booking.created_at + timedelta(hours=5, minutes=30)).strftime("%d %b %Y, %I:%M %p"),
            "amount": payout,
            "status": booking.payout_status
        })
        
    return {
        "timeframe": timeframe,
        "status": status,
        "total_orders": total_orders,
        "total_earned": total_earned,
        "orders": orders_list
    }


@router.get("/partner/wallet")
def get_partner_wallet(db: Session = Depends(get_db), current_user: dict = Depends(get_current_user_token)):
    if current_user.get("role") != "PARTNER":
        raise HTTPException(status_code=403, detail="Only Partners can view their wallet.")

    partner_id = int(current_user.get("sub"))
    profile = db.query(models.PartnerProfile).filter(models.PartnerProfile.user_id == partner_id).first()

    if not profile:
        raise HTTPException(status_code=404, detail="Partner profile not found.")

    # Fetch ledger history (latest 20 transactions)
    transactions = db.query(models.WalletTransaction).filter(
        models.WalletTransaction.partner_id == partner_id
    ).order_by(models.WalletTransaction.id.desc()).limit(20).all()

    history = []
    for t in transactions:
        history.append({
            "id": t.id,
            "amount": float(t.amount),
            "type": t.transaction_type,
            "description": t.description,
            "date": t.created_at.strftime("%d %b %Y, %I:%M %p") if t.created_at else "Unknown"
        })

    return {
        "wallet_balance": float(profile.wallet_balance),
        "transactions": history
    }


@router.post("/partner/wallet/recharge")
def recharge_partner_wallet(
    amount: float,
    payment_ref: str, # e.g., 'UPI_TXN_987654321'
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_token)
):
    if current_user.get("role") != "PARTNER":
        raise HTTPException(status_code=403, detail="Only Partners can recharge their wallets.")
        
    if amount <= 0:
        raise HTTPException(status_code=400, detail="Recharge amount must be greater than zero.")

    partner_id = int(current_user.get("sub"))
    profile = db.query(models.PartnerProfile).filter(models.PartnerProfile.user_id == partner_id).first()
    
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found.")

    # Add the funds to their wallet
    profile.wallet_balance = float(profile.wallet_balance) + amount

    # Log the successful UPI recharge into the ledger
    wallet_ledger = models.WalletTransaction(
        partner_id=partner_id,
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


@router.post("/partner/heal")
def heal_partner_account(db: Session = Depends(get_db), current_user: dict = Depends(get_current_user_token)):
    if str(current_user.get("role")).upper() != "PARTNER":
        raise HTTPException(status_code=403, detail="Not authorized")
        
    partner_id = int(current_user.get("sub"))
    profile = db.query(models.PartnerProfile).filter(models.PartnerProfile.user_id == partner_id).first()
    
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")
        
    if profile.verification_status == "HOLD":
        # 🚀 MATHEMATICAL TIMELOCK: Cannot bypass the 8-minute video!
        if getattr(profile, 'hold_until', None) and datetime.utcnow() < profile.hold_until:
            remaining_seconds = int((profile.hold_until - datetime.utcnow()).total_seconds())
            raise HTTPException(
                status_code=403, 
                detail=f"Training incomplete. Please watch the video for {remaining_seconds} more seconds."
            )

        profile.verification_status = "APPROVED"
        profile.hold_until = None
        
        # Reset strikes for the day
        cancelled_gigs = db.query(models.ShiftBooking).filter(
            models.ShiftBooking.partner_id == partner_id,
            models.ShiftBooking.payout_status == "CANCELLED_BY_PARTNER"
        ).all()
        for gig in cancelled_gigs:
            gig.payout_status = "HEALED_CANCELLATION"
            
        db.commit()
        return {"message": "Training completed! Account fully restored."}
        
    return {"message": "Account is already active."}


@router.get("/partner/profile/", response_model=schemas.PartnerProfileResponse)
def get_partner_profile(
    db: Session = Depends(get_db), 
    current_user: dict = Depends(get_current_user_token)
):
    if current_user.get("role") != "PARTNER":
        raise HTTPException(status_code=403, detail="Only Partners can view this.")

    partner_id = int(current_user.get("sub"))
    profile = db.query(models.PartnerProfile).filter(models.PartnerProfile.user_id == partner_id).first()
    
    # Gatekeeper check: If no profile, throw 404 to trigger onboarding redirect
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found.")
        
    return profile


@router.post("/partner/request-zone-transfer", response_model=schemas.ZoneTransferResponse)
def request_zone_transfer(
    request: schemas.ZoneTransferCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_token)
):
    if current_user.get("role") != "PARTNER":
        raise HTTPException(status_code=403, detail="Unauthorized")

    partner_id = int(current_user.get("sub"))
    user = db.query(models.User).filter(models.User.id == partner_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    if not user.zone:
        raise HTTPException(
            status_code=400,
            detail="Your current zone hasn't been detected yet. Please go online once so we can detect it, then request a transfer."
        )

    # Match the requested zone against the official zone list (case-insensitive)
    target_zone = next(
        (z for z in ZONE_MAPPING.keys() if z.lower() == request.target_zone.strip().lower()),
        None
    )
    if not target_zone:
        raise HTTPException(status_code=400, detail="Unknown target zone.")
    if target_zone.lower() == user.zone.strip().lower():
        raise HTTPException(status_code=400, detail="You are already in this zone.")

    # Check for existing pending request
    existing_req = db.query(models.ZoneTransferRequest).filter(
        models.ZoneTransferRequest.partner_id == partner_id,
        models.ZoneTransferRequest.status == "PENDING"
    ).first()
    if existing_req:
        raise HTTPException(status_code=400, detail="You already have a pending transfer request.")

    transfer = models.ZoneTransferRequest(
        partner_id=partner_id,
        from_zone=user.zone,
        to_zone=target_zone
    )
    db.add(transfer)
    db.commit()
    db.refresh(transfer)
    return transfer
