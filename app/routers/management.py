from typing import List

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

import models
import schemas
from app.core.database import get_db
from app.core.location import ZONE_MAPPING
from app.core.management import log_manager_action
from app.core.notifications import send_status_update_alert
from app.core.security import get_current_user_token

router = APIRouter(tags=["management"])


@router.post("/manager/profile/", response_model=schemas.ManagerProfileResponse)
def create_or_update_manager_profile(
    profile: schemas.ManagerProfileCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_token)
):
    if current_user.get("role") != "MANAGER":
        raise HTTPException(status_code=403, detail="Only Managers can create this profile.")

    manager_id = int(current_user.get("sub"))
    db_profile = db.query(models.ManagerProfile).filter(models.ManagerProfile.user_id == manager_id).first()

    if db_profile:
        for key, value in profile.dict(exclude_unset=True).items():
            setattr(db_profile, key, value)
        # Reset status to PENDING when user re-applies after rejection
        db_profile.verification_status = "PENDING"
        db.commit()
        db.refresh(db_profile)
        return db_profile

    new_profile = models.ManagerProfile(**profile.dict(), user_id=manager_id)
    db.add(new_profile)
    db.commit()
    db.refresh(new_profile)
    return new_profile

@router.get("/manager/dashboard-data")
def get_manager_data(db: Session = Depends(get_db), current_user: dict = Depends(get_current_user_token)):
    if current_user.get("role") != "MANAGER":
        raise HTTPException(status_code=403, detail="Access Denied! Only Managers allowed.")
    
    manager_id = int(current_user.get("sub"))
    manager = db.query(models.User).filter(models.User.id == manager_id).first()
    
    manager_city = manager.city if manager.city else "TENALI"
    
    merchants_count = db.query(models.User).filter(models.User.role == "MERCHANT", models.User.city == manager_city).count()
    partners_count = db.query(models.User).filter(models.User.role == "PARTNER", models.User.city == manager_city).count()
    
    # 📡 Calculate who is actively on the radar
    online_partners = db.query(models.PartnerProfile).filter(
        models.PartnerProfile.city == manager_city,
        models.PartnerProfile.is_online == True
    ).count()
    
    # Fetch Shifts
    shifts = db.query(models.Shift).filter(models.Shift.zone == manager.zone).order_by(models.Shift.id.desc()).all()
    
    return {
        "city": manager_city,
        "stats": {
            "total_merchants": merchants_count,
            "total_partners": partners_count,
            "online_partners": online_partners,
            "total_shifts": len(shifts)
        },
        "shifts": shifts
    }

@router.post("/zonal-manager/profile/", response_model=schemas.ZonalManagerProfileResponse)
def create_or_update_zonal_manager_profile(
    profile: schemas.ZonalManagerProfileCreate, 
    db: Session = Depends(get_db), 
    current_user: models.User = Depends(get_current_user_token)
):
    # Security Check: Only Zonal Managers can use this endpoint
    if current_user.get("role") != "ZONAL_MANAGER":
        raise HTTPException(status_code=403, detail="Only Zonal Managers can create this profile.")

    zonal_manager_id = int(current_user.get("sub"))
    db_profile = db.query(models.ZonalManagerProfile).filter(models.ZonalManagerProfile.user_id == zonal_manager_id).first()

    if db_profile:
        for key, value in profile.dict(exclude_unset=True).items():
            setattr(db_profile, key, value)
        # Reset status to PENDING when user re-applies after rejection
        db_profile.verification_status = "PENDING"
        db.commit()
        db.refresh(db_profile)
        return db_profile
    else:
        new_profile = models.ZonalManagerProfile(**profile.dict(), user_id=zonal_manager_id)
        db.add(new_profile)
        db.commit()
        db.refresh(new_profile)
        return new_profile

@router.get("/manager/incidents")
def get_manager_incidents(db: Session = Depends(get_db), current_user: dict = Depends(get_current_user_token)):
    if current_user.get("role") != "MANAGER":
        raise HTTPException(status_code=403, detail="Not authorized.")
    
    manager_id = int(current_user.get("sub"))
    incidents = db.query(models.Incident).filter(
        models.Incident.manager_id == manager_id,
        models.Incident.status == "PENDING_MANAGER"
    ).order_by(models.Incident.id.desc()).all()
    
    return incidents

@router.patch("/manager/incidents/{incident_id}/action")
def manager_incident_action(
    incident_id: int, 
    req: schemas.IncidentActionRequest, 
    db: Session = Depends(get_db), 
    current_user: dict = Depends(get_current_user_token)
):
    if current_user.get("role") != "MANAGER":
        raise HTTPException(status_code=403, detail="Not authorized.")
        
    incident = db.query(models.Incident).filter(models.Incident.id == incident_id).first()
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found.")

    SEVERE_TAGS = ["Theft / Financial Loss", "Assault / Harassment"]

    # 🛑 THE TRAP: If a manager tries to REJECT a severe incident
    if req.action == "REJECTED" and incident.category in SEVERE_TAGS:
        incident.status = "ESCALATED_ADMIN"
        db.commit()
        # Note: In a real-time setup, we would fire a WebSocket event to the Admin dashboard here.
        return {
            "message": "SECURITY ALERT: Severe incident rejection intercepted. Automatically escalated to Super Admin for review.",
            "status": "ESCALATED_ADMIN"
        }
        
    # Otherwise, process normally
    incident.status = req.action
    db.commit()
    return {"message": f"Incident marked as {req.action}.", "status": incident.status}

@router.get("/zonal-manager/search")
def search_city_managers_for_zonal(
    query: str,
    db: Session = Depends(get_db), 
    current_user: dict = Depends(get_current_user_token)
):
    # 🚀 TG-201: Uppercase standardizer prevents 403 token mismatches
    if str(current_user.get("role")).upper() != "ZONAL_MANAGER":
        raise HTTPException(status_code=403, detail="Not authorized.")
        
    zonal_manager_id = int(current_user.get("sub"))
    zm_user = db.query(models.User).filter(models.User.id == zonal_manager_id).first()
    if not zm_user or not zm_user.zone:
        raise HTTPException(status_code=400, detail="Zonal Manager record or assigned zone missing.")

    # Search City Managers, but lock it so they can ONLY see their own Zone
    city_managers = db.query(models.User).filter(
        models.User.role == "MANAGER",
        models.User.zone == zm_user.zone, 
        or_(
            models.User.city.ilike(f"%{query}%"),
            models.User.phone.ilike(f"%{query}%")
        )
    ).all()
    
    if not city_managers:
        raise HTTPException(status_code=404, detail="No City Managers found.")
        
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

@router.get("/zonal-manager/profile/", response_model=schemas.ZonalManagerProfileResponse)
def get_zonal_manager_profile(
    db: Session = Depends(get_db), 
    current_user: dict = Depends(get_current_user_token)
):
    if current_user.get("role") != "ZONAL_MANAGER":
        raise HTTPException(status_code=403, detail="Only Zonal Managers can view this.")

    zonal_manager_id = int(current_user.get("sub"))
    profile = db.query(models.ZonalManagerProfile).filter(models.ZonalManagerProfile.user_id == zonal_manager_id).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found.")
    return profile

@router.get("/zonal-manager/my-cities")
def get_zonal_manager_cities(
    db: Session = Depends(get_db), 
    current_user: dict = Depends(get_current_user_token)
):
    # 1. Gatekeeper: Only Zonal Managers
    if current_user.get("role") != "ZONAL_MANAGER":
        raise HTTPException(status_code=403, detail="Not authorized.")
        
    zm_id = int(current_user.get("sub"))
    
    # 2. Fetch their profile to see which macro-zone they control
    profile = db.query(models.ZonalManagerProfile).filter(models.ZonalManagerProfile.user_id == zm_id).first()
    
    if not profile or not profile.assigned_zone:
        raise HTTPException(status_code=404, detail="Profile or Zone assignment not found.")
        
    # 3. Pull ONLY the micro-cities that belong to their specific zone
    zone_name = profile.assigned_zone
    allowed_cities = ZONE_MAPPING.get(zone_name, [])
    
    # 4. If they have a valid zone but we haven't mapped the cities yet, return an empty array
    return {
        "zone": zone_name,
        "cities": allowed_cities
    }

@router.get("/zonal-manager/pending-managers", response_model=List[schemas.ManagerProfileResponse])
def get_pending_city_managers(
    db: Session = Depends(get_db), 
    current_user: dict = Depends(get_current_user_token)
):
    if current_user.get("role") != "ZONAL_MANAGER":
        raise HTTPException(status_code=403, detail="Not authorized.")
        
    # Security: Zonal Manager must be APPROVED by CEO before they can see City Managers
    zonal_manager_id = int(current_user.get("sub"))
    zonal_profile = db.query(models.ZonalManagerProfile).filter(models.ZonalManagerProfile.user_id == zonal_manager_id).first()
    if not zonal_profile or zonal_profile.verification_status != "APPROVED":
        raise HTTPException(status_code=403, detail="You must be approved by the CEO first.")

    # Fetch all City Managers waiting for approval
    pending = db.query(models.ManagerProfile).filter(models.ManagerProfile.verification_status == "PENDING").all()
    return pending

@router.patch("/zonal-manager/managers/{manager_id}/verify")
def verify_city_manager(
    manager_id: int, 
    request: schemas.VerifyRequest,
    db: Session = Depends(get_db), 
    current_user: dict = Depends(get_current_user_token)
):
    if current_user.get("role") != "ZONAL_MANAGER":
        raise HTTPException(status_code=403, detail="Not authorized.")
        
    manager = db.query(models.ManagerProfile).filter(models.ManagerProfile.user_id == manager_id).first()
    if not manager:
        raise HTTPException(status_code=404, detail="City Manager not found.")
        
    manager.verification_status = request.status
    
    log_manager_action(db, int(current_user.get("sub")), request.status, manager_id, "MANAGER")
    
    db.commit()
    return {"message": f"City Manager successfully {request.status}."}

@router.post("/zonal-manager/invite-manager")
def invite_city_manager(
    request: schemas.InviteCityManagerRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_token)
):
    # 1. Gatekeeper: Only Zonal Managers can invite City Managers
    if current_user.get("role") != "ZONAL_MANAGER":
        raise HTTPException(status_code=403, detail="Zonal Manager access required.")
    
    # 2. Get the Zonal Manager's assigned zone so the City Manager inherits it
    zm_user = db.query(models.User).filter(models.User.id == int(current_user.get("sub"))).first()
    if not zm_user or not zm_user.zone:
        raise HTTPException(status_code=400, detail="Zonal Manager's zone is not configured properly.")

    # 3. Check if this phone number is already registered
    existing_user = db.query(models.User).filter(models.User.phone == request.phone).first()
    if existing_user:
        raise HTTPException(status_code=400, detail="User with this phone number already exists.")

    # 🚀 [v1.1-Bug-1] THE FIX: Geographic Lock for City Managers
    existing_city_manager = db.query(models.User).filter(
        models.User.role == "MANAGER",
        models.User.city == request.assigned_city
    ).first()
    
    if existing_city_manager:
        raise HTTPException(
            status_code=400, 
            detail=f"Already {request.assigned_city} has a manager, so you cannot invite them."
        )

    # 4. Create the pre-authorized User row for the City Manager
    new_user = models.User(
        phone=request.phone,
        role="MANAGER",
        zone=zm_user.zone,          
        city=request.assigned_city  
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    return {
        "message": f"City Manager invited successfully for {request.assigned_city} under {zm_user.zone}!", 
        "user_id": new_user.id
    }

@router.get("/manager/profile/", response_model=schemas.ManagerProfileResponse)
def get_manager_profile(
    db: Session = Depends(get_db), 
    current_user: dict = Depends(get_current_user_token)
):
    if current_user.get("role") != "MANAGER":
        raise HTTPException(status_code=403, detail="Only Managers can view this.")

    manager_id = int(current_user.get("sub"))
    profile = db.query(models.ManagerProfile).filter(models.ManagerProfile.user_id == manager_id).first()
    
    # Gatekeeper check: If no profile, throw 404 to trigger onboarding redirect
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found.")
        
    return profile

@router.patch("/manager/profile/activate")
def activate_manager(
    activation_data: schemas.ProfileActivation,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_token)
):
    if current_user.get("role") != "MANAGER":
        raise HTTPException(status_code=403, detail="Not authorized.")
        
    manager_id = int(current_user.get("sub"))
    profile = db.query(models.ManagerProfile).filter(models.ManagerProfile.user_id == manager_id).first()
    
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found.")
        
    if profile.verification_status != "APPROVED":
        raise HTTPException(status_code=400, detail="You must be approved by the Zonal Manager before activating your account.")
        
    # Save the final details
    profile.selfie_image = activation_data.selfie_image
    profile.bank_account = activation_data.bank_account
    profile.ifsc_code = activation_data.ifsc_code
    profile.upi_id = activation_data.upi_id
    
    # Mark as fully active!
    profile.is_verified = True 
    db.commit()
    
    return {"message": "City Manager Account fully activated!"}

@router.patch("/manager/partners/{partner_id}/verify")
def verify_partner(
    partner_id: int, 
    request: schemas.VerifyRequest, 
    background_tasks: BackgroundTasks, 
    db: Session = Depends(get_db), 
    current_user: dict = Depends(get_current_user_token)
):
    if current_user.get("role") != "MANAGER":
        raise HTTPException(status_code=403, detail="Not authorized.")
        
    # 🚀 TASK 1.6.1: THE INTEGRITY GATE
    if request.status == "APPROVED" and not request.documents_verified:
        raise HTTPException(
            status_code=400, 
            detail="SECURITY VIOLATION: You must visually verify all KYC documents before approving."
        )
        
    partner = db.query(models.PartnerProfile).filter(models.PartnerProfile.user_id == partner_id).first()
    partner_user = db.query(models.User).filter(models.User.id == partner_id).first() 

    if not partner or not partner_user:
        raise HTTPException(status_code=404, detail="Partner not found.")
        
    partner.verification_status = request.status
    partner.correction_notes = request.correction_notes if request.status == "REQUIRES_CORRECTION" else None
    
    log_manager_action(db, int(current_user.get("sub")), request.status, partner_id, "PARTNER")
    db.commit()

    background_tasks.add_task(
        send_status_update_alert, 
        partner_user.phone, 
        "Partner", 
        request.status, 
        request.correction_notes
    )
    
    return {"message": f"Partner successfully {request.status}."}

@router.post("/manager/invite-merchant")
def invite_merchant(
    request: schemas.InviteMerchantRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_token)
):
    # 1. Gatekeeper: Only City Managers can invite confidential merchants
    if current_user.get("role") != "MANAGER":
        raise HTTPException(status_code=403, detail="City Manager access required.")
    
    # 2. Get the City Manager's assigned zone and city so the Merchant inherits them exactly
    cm_user = db.query(models.User).filter(models.User.id == int(current_user.get("sub"))).first()
    if not cm_user or not cm_user.city:
        raise HTTPException(status_code=400, detail="City Manager's territory is not configured properly.")

    # 3. Check if this phone number is already registered
    existing_user = db.query(models.User).filter(models.User.phone == request.phone).first()
    if existing_user:
        raise HTTPException(status_code=400, detail="Merchant with this phone number already exists.")

    # 4. Create the pre-authorized User row for the Merchant
    new_user = models.User(
        phone=request.phone,
        role="MERCHANT",
        zone=cm_user.zone,  
        city=cm_user.city,  
        business_type=request.business_type # 🔥 BUG FIX: Save it here!
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    return {
        "message": f"Confidential Merchant invite created successfully for {cm_user.city}!", 
        "user_id": new_user.id
    }

@router.patch("/manager/merchants/{merchant_id}/verify")
def verify_merchant(
    merchant_id: int, 
    request: schemas.VerifyRequest, 
    background_tasks: BackgroundTasks, 
    db: Session = Depends(get_db), 
    current_user: dict = Depends(get_current_user_token)
):
    if current_user.get("role") != "MANAGER":
        raise HTTPException(status_code=403, detail="Not authorized.")
        
    # 🚀 TASK 1.6.1: THE INTEGRITY GATE
    if request.status == "APPROVED" and not request.documents_verified:
        raise HTTPException(
            status_code=400, 
            detail="SECURITY VIOLATION: You must visually verify all Merchant documents before approving."
        )
        
    merchant = db.query(models.MerchantProfile).filter(models.MerchantProfile.user_id == merchant_id).first()
    merchant_user = db.query(models.User).filter(models.User.id == merchant_id).first() 

    if not merchant or not merchant_user:
        raise HTTPException(status_code=404, detail="Merchant not found.")
        
    merchant.verification_status = request.status
    merchant.correction_notes = request.correction_notes if request.status == "REQUIRES_CORRECTION" else None
    
    log_manager_action(db, int(current_user.get("sub")), request.status, merchant_id, "MERCHANT")
    db.commit()

    background_tasks.add_task(
        send_status_update_alert, 
        merchant_user.phone, 
        "Merchant", 
        request.status, 
        request.correction_notes
    )
    
    return {"message": f"Merchant successfully {request.status}."}

@router.get("/manager/pending-approvals")
def get_manager_pending_approvals(
    db: Session = Depends(get_db), 
    current_user: dict = Depends(get_current_user_token)
):
    if current_user.get("role") != "MANAGER":
        raise HTTPException(status_code=403, detail="Only Managers can view this.")
    
    manager_id = int(current_user.get("sub"))
    manager_user = db.query(models.User).filter(models.User.id == manager_id).first()
    manager_city = manager_user.city if manager_user and manager_user.city else (manager_user.zone if manager_user else "TENALI")
    
    # 1. Fetch Pending Partners
    pending_partners = db.query(models.PartnerProfile).filter(
        models.PartnerProfile.verification_status == "PENDING",
        models.PartnerProfile.city == manager_city
    ).all()

    # 🚀 2. Fetch Suspended/Hold Partners for the Rejection Room
    hold_partners = db.query(models.PartnerProfile).filter(
        models.PartnerProfile.verification_status == "HOLD",
        models.PartnerProfile.city == manager_city
    ).all()
    
    # 3. Fetch Pending Merchants
    pending_merchants = db.query(models.MerchantProfile).join(
        models.User, models.MerchantProfile.user_id == models.User.id
    ).filter(
        models.MerchantProfile.verification_status == "PENDING",
        models.User.city == manager_city 
    ).all()
    
    return {
        "pending_partners": pending_partners,
        "hold_partners": hold_partners, # <-- Included in response
        "pending_merchants": pending_merchants
    }

@router.patch("/zonal-manager/profile/activate")
def activate_zonal_manager(
    activation_data: schemas.ProfileActivation,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_token)
):
    if current_user.get("role") != "ZONAL_MANAGER":
        raise HTTPException(status_code=403, detail="Not authorized.")
        
    manager_id = int(current_user.get("sub"))
    profile = db.query(models.ZonalManagerProfile).filter(models.ZonalManagerProfile.user_id == manager_id).first()
    
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found.")
        
    if profile.verification_status != "APPROVED":
        raise HTTPException(status_code=400, detail="You must be approved by the CEO before activating your account.")
        
    # 🔥 FIXED: Correctly mapping the payload to the database columns
    profile.selfie_image = activation_data.selfie_image
    profile.bank_account_no = activation_data.bank_account
    profile.ifsc_code = activation_data.ifsc_code
    profile.upi_id = activation_data.upi_id
    
    profile.is_verified = True 
    db.commit()
    
    return {"message": "Account fully activated!"}

@router.get("/zonal-manager/transfers/pending")
def get_pending_transfers(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_token)
):
    if current_user.get("role") != "ZONAL_MANAGER":
        raise HTTPException(status_code=403, detail="Unauthorized")

    zm_id = int(current_user.get("sub"))
    zm_profile = db.query(models.ZonalManagerProfile).filter(models.ZonalManagerProfile.user_id == zm_id).first()
    if not zm_profile:
        raise HTTPException(status_code=404, detail="Zonal Manager profile not found.")

    # Fetch all PENDING transfer requests where the TARGET zone is this Zonal Manager's assigned zone
    transfers = db.query(models.ZoneTransferRequest).filter(
        models.ZoneTransferRequest.to_zone == zm_profile.assigned_zone,
        models.ZoneTransferRequest.status == "PENDING"
    ).all()

    results = []
    for t in transfers:
        partner_profile = db.query(models.PartnerProfile).filter(models.PartnerProfile.user_id == t.partner_id).first()
        if partner_profile:
            results.append({
                "transfer_id": t.id,
                "partner_id": t.partner_id,
                "partner_name": partner_profile.full_name,
                "from_zone": t.from_zone,
                "to_zone": t.to_zone,
                "rating": getattr(partner_profile, "rating", 5.0),
                "created_at": t.created_at
            })

    return results

@router.patch("/zonal-manager/transfers/{transfer_id}/approve")
def approve_zone_transfer(
    transfer_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_token)
):
    if current_user.get("role") != "ZONAL_MANAGER":
        raise HTTPException(status_code=403, detail="Unauthorized")

    zm_id = int(current_user.get("sub"))
    zm_profile = db.query(models.ZonalManagerProfile).filter(models.ZonalManagerProfile.user_id == zm_id).first()
    if not zm_profile:
        raise HTTPException(status_code=404, detail="Zonal Manager profile not found.")

    transfer = db.query(models.ZoneTransferRequest).filter(models.ZoneTransferRequest.id == transfer_id).first()
    if not transfer or transfer.status != "PENDING":
        raise HTTPException(status_code=404, detail="Transfer request not found or already processed.")

    # Ensure the Zonal Manager is approving a transfer INTO their own territory
    if (transfer.to_zone or "").strip().lower() != zm_profile.assigned_zone.strip().lower():
        raise HTTPException(status_code=403, detail="You can only approve transfers into your assigned zone.")

    partner_user = db.query(models.User).filter(models.User.id == transfer.partner_id).first()
    partner_profile = db.query(models.PartnerProfile).filter(models.PartnerProfile.user_id == transfer.partner_id).first()
    if not partner_user or not partner_profile:
        raise HTTPException(status_code=404, detail="Partner not found.")

    # Execute Migration
    transfer.status = "APPROVED"
    partner_user.zone = transfer.to_zone
    partner_profile.roaming_status = "ACTIVE"

    db.commit()
    return {"message": "Migration approved. Partner has been successfully transferred to your zone."}
