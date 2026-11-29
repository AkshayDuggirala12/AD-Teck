import os
from datetime import datetime, timedelta
from typing import List

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

import models
import schemas
from app.core.database import engine, get_db
from app.core.notifications import send_expo_push_notifications, send_status_update_alert
from app.core.realtime import manager
from app.core.seed import seed_role_catalog
from app.core.security import get_current_user_token

router = APIRouter(tags=["admin"])


if os.getenv("ENABLE_DB_RESET_ENDPOINT", "false").strip().lower() in {"1", "true", "yes"}:
    @router.post("/reset-db", include_in_schema=False)
    def reset_database(db: Session = Depends(get_db)):
        models.Base.metadata.drop_all(bind=engine)
        models.Base.metadata.create_all(bind=engine)
        seed_role_catalog(db)
        return {"message": "Database reset successful! Fresh tables created and roles seeded."}

@router.get("/admin/audit-logs")
def get_audit_logs(db: Session = Depends(get_db), current_user: dict = Depends(get_current_user_token)):
    if current_user.get("role") != "ADMIN":
        raise HTTPException(status_code=403, detail="Super Admin access required.")
    
    # Fetches the latest 100 actions taken by any manager across the platform
    logs = db.query(models.ManagerActionLog).order_by(models.ManagerActionLog.id.desc()).limit(100).all()
    return logs

@router.post("/admin/roles/catalog", response_model=schemas.RoleCatalogResponse)
def add_role_to_catalog(
    role_data: schemas.RoleCatalogCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_token)
):
    if str(current_user.get("role")).upper() != "ADMIN":
        raise HTTPException(status_code=403, detail="Super Admin access required.")

    existing = db.query(models.RoleCatalog).filter(
        models.RoleCatalog.role_name.ilike(role_data.role_name)
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="Role already exists in catalog.")

    new_role = models.RoleCatalog(**role_data.dict())
    db.add(new_role)
    db.commit()
    db.refresh(new_role)
    return new_role

@router.get("/admin/zonal-managers/pending", response_model=List[schemas.ZonalManagerProfileResponse])
def get_pending_zonal_managers(
    db: Session = Depends(get_db), 
    current_user: dict = Depends(get_current_user_token)
):
    # Security: ONLY the Super Admin (CEO) can see this list
    if current_user.get("role") != "ADMIN":
        raise HTTPException(status_code=403, detail="Super Admin access required.")
        
    pending = db.query(models.ZonalManagerProfile).filter(
        models.ZonalManagerProfile.verification_status == "PENDING"
    ).all()
    
    return pending

@router.patch("/admin/zonal-managers/{manager_id}/verify")
def verify_zonal_manager(
    manager_id: int, 
    request: schemas.VerifyRequest,
    background_tasks: BackgroundTasks, # 🚀 NEW
    db: Session = Depends(get_db), 
    current_user: dict = Depends(get_current_user_token)
):
    if current_user.get("role") != "ADMIN":
        raise HTTPException(status_code=403, detail="Super Admin access required.")

    manager = db.query(models.ZonalManagerProfile).filter(models.ZonalManagerProfile.user_id == manager_id).first()
    manager_user = db.query(models.User).filter(models.User.id == manager_id).first() # Fetch phone

    if not manager or not manager_user:
        raise HTTPException(status_code=404, detail="Zonal Manager profile not found.")

    manager.verification_status = request.status

    if request.status == "HOLD":
        manager.hold_until = request.hold_until
        manager.correction_notes = None
    elif request.status == "REQUIRES_CORRECTION":
        manager.correction_notes = request.correction_notes
        manager.hold_until = None
    else:
        manager.hold_until = None
        manager.correction_notes = None

    db.commit()

    # 🚀 Fire Async Notification
    background_tasks.add_task(
        send_status_update_alert, 
        manager_user.phone, 
        "Zonal Manager", 
        request.status, 
        request.correction_notes
    )

    return {"message": f"Zonal Manager {manager_id} has been successfully updated to {request.status}."}

@router.get("/admin/search-zone")
def search_zone_manager(
    query: str,
    db: Session = Depends(get_db), 
    current_user: dict = Depends(get_current_user_token)
):
    # Standardize casing to prevent 403 drops
    if str(current_user.get("role")).upper() != "ADMIN":
        raise HTTPException(status_code=403, detail="Super Admin access required.")
        
    zonal_managers = db.query(models.User).filter(
        models.User.role == "ZONAL_MANAGER",
        or_(
            models.User.zone.ilike(f"%{query}%"),
            models.User.phone.ilike(f"%{query}%")
        )
    ).all()
    
    if not zonal_managers:
        raise HTTPException(status_code=404, detail="No Zonal Manager found for this region.")
        
    results = []
    for zm in zonal_managers:
        profile = db.query(models.ZonalManagerProfile).filter(models.ZonalManagerProfile.user_id == zm.id).first()
        if profile:
            results.append({
                "user_id": zm.id,
                "role_label": "ZONAL MANAGER",
                "phone": zm.phone,
                "assigned_zone": zm.zone,
                "full_name": getattr(profile, "full_name", "Unknown Name"),
                "verification_status": getattr(profile, "verification_status", "PENDING"),
                # 🚀 NEW HR FIELDS
                "gender": getattr(profile, "gender", None),
                "education_qualification": getattr(profile, "education_qualification", None),
                "education_certificate_image": getattr(profile, "education_certificate_image", None),
                "current_address": getattr(profile, "current_address", None),
                # EXISTING FIELDS
                "selfie_image": getattr(profile, "selfie_image", None),
                "bank_account": getattr(profile, "bank_account", None),
                "ifsc_code": getattr(profile, "ifsc_code", None),
                "upi_id": getattr(profile, "upi_id", None)
            })
            
    return results

@router.get("/admin/search-manager")
def search_city_manager(
    query: str,
    db: Session = Depends(get_db), 
    current_user: dict = Depends(get_current_user_token)
):
    if str(current_user.get("role")).upper() != "ADMIN":
        raise HTTPException(status_code=403, detail="Super Admin access required.")
        
    # 🚀 TG-202: Powerful Multi-Column Search
    city_managers = db.query(models.User).filter(
        models.User.role == "MANAGER",
        or_(
            models.User.zone.ilike(f"%{query}%"),
            models.User.city.ilike(f"%{query}%"),
            models.User.phone.ilike(f"%{query}%")
        )
    ).all()
    
    if not city_managers:
        raise HTTPException(status_code=404, detail="No City Manager found for this search.")
        
    results = []
    for cm in city_managers:
        profile = db.query(models.ManagerProfile).filter(models.ManagerProfile.user_id == cm.id).first()
        if profile:
            results.append({
                "user_id": cm.id,
                "role_label": "CITY MANAGER", 
                "phone": cm.phone,
                "assigned_zone": cm.zone,
                "city": cm.city, # <-- Passing City to the UI
                "full_name": getattr(profile, "full_name", "Unknown Name"),
                "verification_status": getattr(profile, "verification_status", "PENDING"),
                # 🚀 NEW HR FIELDS
                "gender": getattr(profile, "gender", None),
                "education_qualification": getattr(profile, "education_qualification", None),
                "education_certificate_image": getattr(profile, "education_certificate_image", None),
                "current_address": getattr(profile, "current_address", None),
                # EXISTING FIELDS
                "selfie_image": getattr(profile, "selfie_image", None),
                "bank_account": getattr(profile, "bank_account", None),
                "ifsc_code": getattr(profile, "ifsc_code", None),
                "upi_id": getattr(profile, "upi_id", None)
            })
            
    return results

@router.patch("/admin/city-managers/{manager_id}/verify")
def admin_verify_city_manager(
    manager_id: int, 
    request: schemas.VerifyRequest,
    background_tasks: BackgroundTasks, # 🚀 NEW
    db: Session = Depends(get_db), 
    current_user: dict = Depends(get_current_user_token)
):
    if current_user.get("role") != "ADMIN":
        raise HTTPException(status_code=403, detail="Super Admin access required.")

    manager = db.query(models.ManagerProfile).filter(models.ManagerProfile.user_id == manager_id).first()
    manager_user = db.query(models.User).filter(models.User.id == manager_id).first() # Fetch phone

    if not manager or not manager_user:
        raise HTTPException(status_code=404, detail="City Manager profile not found.")

    manager.verification_status = request.status

    if request.status == "HOLD":
        manager.hold_until = request.hold_until
        manager.correction_notes = None
    elif request.status == "REQUIRES_CORRECTION":
        manager.correction_notes = request.correction_notes
        manager.hold_until = None
    else:
        manager.hold_until = None
        manager.correction_notes = None

    db.commit()

    # 🚀 Fire Async Notification
    background_tasks.add_task(
        send_status_update_alert, 
        manager_user.phone, 
        "City Manager", 
        request.status, 
        request.correction_notes
    )

    return {"message": f"City Manager {manager_id} has been successfully updated to {request.status}."}

@router.post("/admin/invite-zonal-manager")
def invite_zonal_manager(
    request: schemas.InviteZonalManagerRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_token)
):
    # 1. Gatekeeper: Only Super Admin can do this
    if current_user.get("role") != "ADMIN":
        raise HTTPException(status_code=403, detail="Super Admin access required.")

    # 2. Check if this phone number is already registered
    existing_user = db.query(models.User).filter(models.User.phone == request.phone).first()
    if existing_user:
        raise HTTPException(status_code=400, detail="User with this phone number already exists.")

    #    [v1.2-Bug-1] THE FIX: Geographic Lock for Zonal Managers
    existing_zone_manager = db.query(models.User).filter(
        models.User.role == "ZONAL_MANAGER",
        models.User.zone == request.assigned_zone
    ).first()
    
    if existing_zone_manager:
        raise HTTPException(
            status_code=400, 
            detail=f"Already {request.assigned_zone} has a manager, so you cannot invite them."
        )

    # 3. Create the pre-authorized User row for the Zonal Manager
    new_user = models.User(
        phone=request.phone,
        role="ZONAL_MANAGER",
        zone=request.assigned_zone
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    return {
        "message": f"Zonal Manager invited successfully for {request.assigned_zone}!", 
        "user_id": new_user.id
    }

@router.get("/admin/dashboard-stats", response_model=schemas.AdminDashboardResponse)
def get_admin_dashboard_stats(
    db: Session = Depends(get_db), 
    current_user: dict = Depends(get_current_user_token)
):
    # Absolute God-Mode Gatekeeper
    if current_user.get("role") != "ADMIN":
        raise HTTPException(status_code=403, detail="Super Admin access required.")

    # 1. Financial Ledger Calculations
    # Sum of all ₹1 fees retained by the platform
    total_rev = db.query(func.sum(models.Transaction.platform_commission)).scalar() or 0.0
    
    # Sum of all payouts sent to partners
    total_partner_payouts = db.query(func.sum(models.Transaction.partner_payout)).scalar() or 0.0
    
    # Total Escrow Processed (Total Revenue + Total Partner Payouts)
    total_escrow_processed = total_rev + total_partner_payouts

    # 2. Total active users across all cities
    merchants_count = db.query(models.User).filter(models.User.role == "MERCHANT").count()
    partners_count = db.query(models.User).filter(models.User.role == "PARTNER").count()
    
    # 3. Total active gigs (Open, Accepted, or Running right now)
    active_gigs = db.query(models.Shift).filter(
        models.Shift.status.in_(["OPEN", "ACCEPTED", "IN_PROGRESS"])
    ).count()

    # 4. Grab the 15 most recent financial transactions across the platform
    recent_txs = db.query(models.Transaction).order_by(models.Transaction.id.desc()).limit(15).all()

    return {
        "total_revenue": float(total_rev),
        "total_partner_payouts": float(total_partner_payouts), # New field for UI
        "total_escrow_processed": float(total_escrow_processed), # New field for UI
        "total_merchants": merchants_count,
        "total_partners": partners_count,
        "active_gigs_count": active_gigs,
        "recent_transactions": recent_txs
    }

@router.get("/admin/shifts/active")
def get_all_active_shifts_admin(
    db: Session = Depends(get_db), 
    current_user: dict = Depends(get_current_user_token)
):
    # Gatekeeper: Only Super Admin
    if current_user.get("role") != "ADMIN":
        raise HTTPException(status_code=403, detail="Super Admin access required.")

    # 🛑 MTC-2: Added "EXPIRED" to the list so admins can still track unattended gigs
    active_statuses = ["OPEN", "ACCEPTED", "IN_PROGRESS", "UNMATCHED_PENDING_BOOST", "EXPIRED_SCHEDULED", "EXPIRED"]
    
    shifts = db.query(models.Shift).filter(
        models.Shift.status.in_(active_statuses)
    ).order_by(models.Shift.id.desc()).all()
    
    return shifts

@router.post("/admin/broadcast-push")
def admin_broadcast_push(
    broadcast: schemas.BroadcastPushRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_token)
):
    if current_user.get("role") != "ADMIN":
        raise HTTPException(status_code=403, detail="Super Admin access required.")

    query = db.query(models.User).filter(models.User.push_token.isnot(None))

    if broadcast.target_role.upper() != "ALL":
        query = query.filter(models.User.role == broadcast.target_role.upper())

    if broadcast.target_zone:
        query = query.filter(models.User.zone == broadcast.target_zone)

    if broadcast.target_city:
        query = query.filter(models.User.city == broadcast.target_city)

    target_users = query.all()
    tokens = [user.push_token for user in target_users if user.push_token]

    if not tokens:
        return {"message": "No users found matching these criteria with registered push tokens."}

    background_tasks.add_task(
        send_expo_push_notifications,
        push_tokens=tokens,
        title=broadcast.title,
        message=broadcast.message,
        data=broadcast.data_payload,
    )

    return {
        "message": f"Broadcast queued successfully to {len(tokens)} users.",
        "target_count": len(tokens),
    }

@router.get("/admin/active-territories")
def get_active_territories(db: Session = Depends(get_db), current_user: dict = Depends(get_current_user_token)):
    if str(current_user.get("role")).upper() != "ADMIN":
        raise HTTPException(status_code=403, detail="Super Admin access required.")

    # 1. Fetch Approved Zonal Managers
    approved_zonals = db.query(models.ZonalManagerProfile, models.User).join(
        models.User, models.ZonalManagerProfile.user_id == models.User.id
    ).filter(models.ZonalManagerProfile.verification_status == "APPROVED").all()

    # 2. Fetch Approved City Managers
    approved_cities = db.query(models.ManagerProfile, models.User).join(
        models.User, models.ManagerProfile.user_id == models.User.id
    ).filter(models.ManagerProfile.verification_status == "APPROVED").all()

    territories = {}

    # Group Zonal Managers
    for profile, user in approved_zonals:
        zone = user.zone
        if zone not in territories:
            territories[zone] = {"zonal_manager": None, "city_managers": []}
        territories[zone]["zonal_manager"] = {
            "name": profile.full_name,
            "phone": user.phone,
            "gender": profile.gender,
            "education": profile.education_qualification
        }

    # Group City Managers under their respective Zones
    for profile, user in approved_cities:
        zone = user.zone
        if zone not in territories:
            territories[zone] = {"zonal_manager": None, "city_managers": []}
        
        territories[zone]["city_managers"].append({
            "city": user.city,
            "name": profile.full_name,
            "phone": user.phone,
            "gender": profile.gender,
            "education": profile.education_qualification
        })

    # Convert the dictionary to a list for the frontend
    return [{"zone": k, **v} for k, v in territories.items()]

@router.post("/admin/ads", response_model=schemas.CampaignResponse)
def create_campaign(
    campaign: schemas.CampaignCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_token)
):
    # Security: Only Super Admin can schedule platform-wide advertisements
    if current_user.get("role") != "ADMIN":
        raise HTTPException(status_code=403, detail="Super Admin access required to schedule ads.")

    new_campaign = models.Campaign(**campaign.dict())
    db.add(new_campaign)
    db.commit()
    db.refresh(new_campaign)
    return new_campaign

@router.get("/admin/incidents")
def get_all_incidents(db: Session = Depends(get_db), current_user: dict = Depends(get_current_user_token)):
    if current_user.get("role") != "ADMIN":
        raise HTTPException(status_code=403, detail="Super Admin access required.")
        
    # Fetch all incidents, but put ESCALATED_ADMIN ones at the very top
    incidents = db.query(models.Incident).order_by(
        (models.Incident.status == 'ESCALATED_ADMIN').desc(), 
        models.Incident.id.desc()
    ).all()
    
    return incidents

@router.post("/admin/containment/freeze")
def freeze_account(
    req: schemas.FreezeRequest, 
    db: Session = Depends(get_db), 
    current_user: dict = Depends(get_current_user_token)
):
    if current_user.get("role") != "ADMIN":
        raise HTTPException(status_code=403, detail="Super Admin access required.")
        
    user = db.query(models.User).filter(models.User.id == req.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
        
    # Route the freeze command to the correct profile table based on their role
    profile = None
    if user.role == "PARTNER":
        profile = db.query(models.PartnerProfile).filter(models.PartnerProfile.user_id == req.user_id).first()
    elif user.role == "MANAGER":
        profile = db.query(models.ManagerProfile).filter(models.ManagerProfile.user_id == req.user_id).first()
    elif user.role == "MERCHANT":
        profile = db.query(models.MerchantProfile).filter(models.MerchantProfile.user_id == req.user_id).first()

    if profile:
        # Applying the global "HOLD" status instantly locks them out based on our existing login gatekeeper
        profile.verification_status = "HOLD"
        
        # Force offline if it's a partner
        if hasattr(profile, 'is_online'):
            profile.is_online = False
            
        db.commit()
        return {"message": f"Containment successful. {user.role} #{req.user_id} has been frozen. Reason logged: {req.reason}"}
        
    raise HTTPException(status_code=400, detail="Profile not found for containment.")

@router.post("/admin/cron/instant-timeout")
def execute_instant_match_timeout(background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    now = datetime.utcnow()
    # Find shifts exactly 5 minutes (300 seconds) old
    timeout_threshold = now - timedelta(seconds=300)

    # Target: INSTANT shifts still OPEN past the 5-minute mark
    unmatched_shifts = db.query(models.Shift).filter(
        models.Shift.shift_type == "INSTANT",
        models.Shift.status == "OPEN", 
        models.Shift.created_at <= timeout_threshold
    ).all()

    timeout_count = 0
    for shift in unmatched_shifts:
        # 🛑 Explicitly flag as EXPIRED
        shift.status = "EXPIRED"
        timeout_count += 1

        # 🚀 MTC-9: Send WebSocket payload to the Merchant to trigger the Boost/Republish UI
        message = {
            "type": "GIG_TIMEOUT",
            "shift_id": shift.id,
            "message": "No partners accepted your gig. Tap to boost the pay and try again."
        }
        background_tasks.add_task(manager.send_personal_message, message, shift.merchant_id)

    db.commit()
    return {"message": f"Timeout sweep complete. {timeout_count} instant shifts marked as EXPIRED and merchants notified."}

@router.post("/admin/cron/expired-shifts-sweep")
def execute_expired_scheduled_sweep(db: Session = Depends(get_db)):
    now = datetime.utcnow()

    # Target: SCHEDULED shifts still OPEN past their planned start_time
    expired_shifts = db.query(models.Shift).filter(
        models.Shift.shift_type == "SCHEDULED",
        models.Shift.status == "OPEN",
        models.Shift.start_time <= now
    ).all()

    expired_count = 0
    for shift in expired_shifts:
        # Halt the broadcast and flag for merchant intervention
        shift.status = "EXPIRED_SCHEDULED"
        expired_count += 1

        # NOTE: In production, trigger a Firebase push notification or WebSocket
        # ping to the Merchant alerting them to reschedule and boost the pay rate.

    db.commit()
    return {"message": f"Sweep complete. {expired_count} scheduled shifts expired and await rescheduling."}

@router.post("/admin/cron/ghost-timeout")
def execute_ghost_partner_sweep(db: Session = Depends(get_db)):
    now = datetime.utcnow()
    
    # Target: Partners who haven't entered the Check-In PIN 15 minutes past the start time
    cutoff_time = now - timedelta(minutes=15)
    
    ghost_shifts = db.query(models.Shift).filter(
        models.Shift.status == "ACCEPTED",
        models.Shift.start_time < cutoff_time
    ).all()
    
    ghost_count = 0
    for shift in ghost_shifts:
        booking = db.query(models.ShiftBooking).filter(
            models.ShiftBooking.shift_id == shift.id,
            models.ShiftBooking.payout_status == "PENDING"
        ).first()
        
        partner_id = shift.partner_id
        
        # 1. Terminate the active booking
        if booking:
            booking.payout_status = "GHOST_CANCELLATION"
            
        # 2. Unlock the shift and throw it back onto the live radar for others
        shift.status = "OPEN"
        shift.partner_id = None
        
        # 3. 🚨 Financial Penalty (Hits their wallet directly)
        partner_profile = db.query(models.PartnerProfile).filter(models.PartnerProfile.user_id == partner_id).first()
        if partner_profile:
            penalty = 50.0  # ₹50 fine for a No-Show
            partner_profile.wallet_balance = float(partner_profile.wallet_balance) - penalty
            
            wallet_ledger = models.WalletTransaction(
                partner_id=partner_id,
                amount=-penalty,
                transaction_type="GHOST_PENALTY",
                description=f"No-show penalty for Shift #{shift.id}"
            )
            db.add(wallet_ledger)
            # Note: Because of our Negative Balance Blocker from earlier, if this drops 
            # them below -₹100, they are instantly banned from the radar.
            
        ghost_count += 1
        
    db.commit()
    return {"message": f"Sweep complete. {ghost_count} ghost partners penalized and shifts reopened."}

@router.post("/admin/cron/auto-checkout")
def execute_auto_checkout_sweep(background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    now = datetime.utcnow()

    # Target: Shifts that ended over 30 minutes ago but are still IN_PROGRESS
    checkout_threshold = now - timedelta(minutes=30)

    auto_checkout_shifts = db.query(models.Shift).filter(
        models.Shift.status == "IN_PROGRESS",
        models.Shift.end_time <= checkout_threshold
    ).all()

    checkout_count = 0
    for shift in auto_checkout_shifts:
        booking = db.query(models.ShiftBooking).filter(
            models.ShiftBooking.shift_id == shift.id,
            models.ShiftBooking.payout_status == "PENDING"
        ).first()

        if not booking:
            continue

        # 1. Update Lifecycle States
        booking.check_out_time = now
        booking.payout_status = "COMPLETED"
        shift.status = "COMPLETED"

        # 2. 💰 DYNAMIC ESCROW LOGIC (Checking for first gig of day)
        # The current booking is excluded so it doesn't count itself
        today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        completed_today = db.query(models.ShiftBooking).filter(
            models.ShiftBooking.partner_id == booking.partner_id,
            models.ShiftBooking.id != booking.id,
            models.ShiftBooking.payout_status == "COMPLETED",
            models.ShiftBooking.check_out_time >= today_start
        ).count()

        partner_fee = 1.00 if completed_today == 0 else 0.00
        merchant_fee = 1.00
        
        total_pay = float(shift.pay_rate)
        partner_amt = total_pay - partner_fee
        platform_commission = merchant_fee + partner_fee

        partner_profile = db.query(models.PartnerProfile).filter(models.PartnerProfile.user_id == booking.partner_id).first()

        if partner_profile:
            # Execute automated digital escrow release to the partner's wallet
            partner_profile.wallet_balance = float(partner_profile.wallet_balance) + partner_amt

            if partner_fee > 0:
                wallet_ledger = models.WalletTransaction(
                    partner_id=booking.partner_id,
                    amount=-partner_fee,
                    transaction_type="COMMISSION_FEE",
                    description=f"Platform fee for Shift #{shift.id} (Auto-checkout)"
                )
                db.add(wallet_ledger)

            payout_ledger = models.WalletTransaction(
                partner_id=booking.partner_id,
                amount=partner_amt,
                transaction_type="GIG_PAYOUT",
                description=f"Auto-Payout for Shift #{shift.id} (Escrow Released)"
            )
            db.add(payout_ledger)

        # 3. Record master transaction audit trail
        db_transaction = models.Transaction(
            booking_id=booking.id,
            total_amount=total_pay,
            platform_commission=platform_commission,
            partner_payout=partner_amt,
            utr_no=f"AUTO_UPI_{int(now.timestamp())}"
        )
        db.add(db_transaction)
        
        # 🚀 MTC-10: Dispatch Targeted Push Alerts
        merchant_user = db.query(models.User).filter(models.User.id == shift.merchant_id).first()
        partner_user = db.query(models.User).filter(models.User.id == booking.partner_id).first()

        if merchant_user and merchant_user.push_token:
            background_tasks.add_task(
                send_expo_push_notifications,
                push_tokens=[merchant_user.push_token],
                title="🏁 Shift Auto-Completed",
                message=f"Your {shift.role_category} shift ended 30 mins ago. Payment was successfully routed.",
                data={"shift_id": shift.id, "route": "/wallet"}
            )
            
        if partner_user and partner_user.push_token:
            background_tasks.add_task(
                send_expo_push_notifications,
                push_tokens=[partner_user.push_token],
                title="💰 Payout Received!",
                message=f"₹{partner_amt} has been credited to your wallet for the {shift.role_category} shift.",
                data={"shift_id": shift.id, "route": "/earnings"}
            )

        checkout_count += 1

    db.commit()
    return {"message": f"Auto-checkout sweep complete. {checkout_count} shifts closed and escrow funds disbursed."}
