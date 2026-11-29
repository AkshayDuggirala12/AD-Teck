from typing import List

from fastapi import APIRouter, Depends, Form, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session
from twilio.rest import Client

import models
import schemas
from app.core.config import NGROK_BASE_URL, TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_PHONE_NUMBER
from app.core.database import get_db
from app.core.realtime import manager
from app.core.security import get_current_user_token

router = APIRouter(tags=["communications"])


@router.post("/manager/trigger-call/{partner_id}")
def manager_proxy_call(
    partner_id: int, 
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_token)
):
    if current_user.get("role") != "MANAGER":
        raise HTTPException(status_code=403, detail="Unauthorized")
    
    manager_user = db.query(models.User).filter(models.User.id == int(current_user.get("sub"))).first()
    
    try:
        client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
        # Twilio calls the Manager first
        call = client.calls.create(
            to=f"+91{manager_user.phone}", 
            from_=TWILIO_PHONE_NUMBER,
            url=f"{NGROK_BASE_URL}/twilio/bridge/manager/{partner_id}"
        )
        return {"message": "Call initiated! Please answer your phone to be bridged to the Partner."}
    except Exception as e:
        print(f"Twilio Error: {e}")
        raise HTTPException(status_code=500, detail="Failed to initiate secure call.")

@router.api_route("/twilio/bridge/manager/{partner_id}", methods=["GET", "POST"])
def twilio_bridge_manager(partner_id: int, db: Session = Depends(get_db)):
    partner_user = db.query(models.User).filter(models.User.id == partner_id).first()
    
    twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
    <Response>
        <Say>Connecting to Tenali Gig Partner for investigation. Please hold.</Say>
        <Dial callerId="{TWILIO_PHONE_NUMBER}">
            <Number>+91{partner_user.phone}</Number>
        </Dial>
    </Response>
    """
    return Response(content=twiml, media_type="application/xml")

@router.post("/bookings/{booking_id}/dispute")
def escalate_payout_dispute(
    booking_id: int, 
    request: schemas.DisputeRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_token)
):
    if current_user.get("role") != "PARTNER":
        raise HTTPException(status_code=403, detail="Only partners can initiate a payout dispute.")

    partner_id = int(current_user.get("sub"))
    
    # Verify the booking exists and belongs to this partner
    booking = db.query(models.ShiftBooking).filter(
        models.ShiftBooking.id == booking_id,
        models.ShiftBooking.partner_id == partner_id
    ).first()
    
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found.")

    if booking.payout_status != "COMPLETED":
        raise HTTPException(status_code=400, detail="You can only dispute a completed gig.")

    shift = db.query(models.Shift).filter(models.Shift.id == booking.shift_id).first()
    merchant_user = db.query(models.User).filter(models.User.id == shift.merchant_id).first()
    partner_user = db.query(models.User).filter(models.User.id == partner_id).first()
    
    # Find the local City Manager to mediate the call
    local_manager = db.query(models.User).filter(
        models.User.role == "MANAGER", 
        models.User.city == merchant_user.city
    ).first()

    if not local_manager:
        raise HTTPException(status_code=400, detail="No active City Manager in this zone to mediate the dispute.")

    # 1. Update the database state
    booking.payout_status = "DISPUTED"
    db.commit()

    # 2. Trigger the 3-Way Conference via Twilio
    try:
        client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
        
        # Twilio dials the City Manager first
        call = client.calls.create(
            to=f"+91{local_manager.phone}", 
            from_=TWILIO_PHONE_NUMBER,
            url=f"{NGROK_BASE_URL}/twilio/bridge/dispute/{booking_id}"
        )
        return {
            "message": "Dispute logged. A 3-way mediation call is being initiated by the City Manager.",
            "status": "DISPUTED"
        }
    except Exception as e:
        print(f"Twilio Dispute Error: {e}")
        raise HTTPException(status_code=500, detail="Failed to initiate mediation call.")

@router.post("/twilio/bridge/dispute/join")
@router.get("/twilio/bridge/dispute/join")
def twilio_dispute_join(conf: str):
    twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
    <Response>
        <Say>Tenali Gig Dispute Mediation. Please wait for the City Manager.</Say>
        <Dial>
            <Conference>{conf}</Conference>
        </Dial>
    </Response>
    """
    return Response(content=twiml, media_type="application/xml")

@router.post("/twilio/bridge/dispute/{booking_id}")
@router.get("/twilio/bridge/dispute/{booking_id}")
def twilio_dispute_bridge(booking_id: int, db: Session = Depends(get_db)):
    booking = db.query(models.ShiftBooking).filter(models.ShiftBooking.id == booking_id).first()
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
        
    shift = db.query(models.Shift).filter(models.Shift.id == booking.shift_id).first()
    merchant_user = db.query(models.User).filter(models.User.id == shift.merchant_id).first()
    partner_user = db.query(models.User).filter(models.User.id == booking.partner_id).first()

    merchant_phone = f"+91{merchant_user.phone}"
    partner_phone = f"+91{partner_user.phone}"
    conference_name = f"Dispute_Room_{booking_id}"

    # As soon as the City Manager answers, Twilio reads this message, drops them into 
    # the conference room, and simultaneously dials the Merchant and the Partner to pull them in.
    twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
    <Response>
        <Say>Tenali Gig Mediation. You are now being bridged into a 3-way call regarding a payout dispute.</Say>
        <Dial>
            <Conference>{conference_name}</Conference>
        </Dial>
        <!-- Outbound dial to Merchant -->
        <Dial callerId="{TWILIO_PHONE_NUMBER}">
            <Number url="{NGROK_BASE_URL}/twilio/bridge/dispute/join?conf={conference_name}">{merchant_phone}</Number>
        </Dial>
        <!-- Outbound dial to Partner -->
        <Dial callerId="{TWILIO_PHONE_NUMBER}">
            <Number url="{NGROK_BASE_URL}/twilio/bridge/dispute/join?conf={conference_name}">{partner_phone}</Number>
        </Dial>
    </Response>
    """
    return Response(content=twiml, media_type="application/xml")

@router.post("/bookings/{booking_id}/trigger-call")
def trigger_proxy_call(
    booking_id: int, 
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_token)
):
    booking = db.query(models.ShiftBooking).filter(models.ShiftBooking.id == booking_id).first()
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")

    shift = db.query(models.Shift).filter(models.Shift.id == booking.shift_id).first()
    
    merchant_user = db.query(models.User).filter(models.User.id == shift.merchant_id).first()
    partner_user = db.query(models.User).filter(models.User.id == booking.partner_id).first()

    caller_role = current_user.get("role")
    
    # Determine who clicked the button and who they are trying to reach
    if caller_role == "MERCHANT":
        initiator_phone = merchant_user.phone
        receiver_type = "PARTNER"
    elif caller_role == "PARTNER":
        initiator_phone = partner_user.phone
        receiver_type = "MERCHANT"
    else:
        raise HTTPException(status_code=403, detail="Unauthorized role for calling")

    try:
        client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
        
        # Step 1: Twilio calls the person who clicked the button FIRST
        call = client.calls.create(
            to=f"+91{initiator_phone}", # Assuming Indian numbers
            from_=TWILIO_PHONE_NUMBER,
            # Step 2: When they pick up, Twilio asks this URL what to do next
            url=f"{NGROK_BASE_URL}/twilio/bridge/{booking_id}?target={receiver_type}"
        )
        return {"message": "Call initiated! Please answer your phone to be connected.", "call_sid": call.sid}
    except Exception as e:
        print(f"Twilio Error: {e}")
        raise HTTPException(status_code=500, detail="Failed to initiate secure call. Check your Twilio credentials.")

@router.post("/twilio/bridge/{booking_id}")
@router.get("/twilio/bridge/{booking_id}")
def twilio_bridge_call(booking_id: int, target: str, db: Session = Depends(get_db)):
    booking = db.query(models.ShiftBooking).filter(models.ShiftBooking.id == booking_id).first()
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    shift = db.query(models.Shift).filter(models.Shift.id == booking.shift_id).first()

    # Determine who Twilio needs to dial next
    if target == "PARTNER":
        target_user = db.query(models.User).filter(models.User.id == booking.partner_id).first()
    else:
        target_user = db.query(models.User).filter(models.User.id == shift.merchant_id).first()

    target_phone = f"+91{target_user.phone}"

    # 🚀 v2.2.8: record="record-from-answer" forces Twilio to record the call
    twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
    <Response>
        <Say>Connecting you securely via Tenali Gig. This call is recorded for safety and quality purposes.</Say>
        <Dial callerId="{TWILIO_PHONE_NUMBER}" record="record-from-answer" recordingStatusCallback="{NGROK_BASE_URL}/twilio/recording-callback/{booking_id}">
            <Number>{target_phone}</Number>
        </Dial>
    </Response>
    """
    return Response(content=twiml, media_type="application/xml")

@router.post("/twilio/recording-callback/{booking_id}")
async def twilio_recording_callback(
    booking_id: int,
    RecordingUrl: str = Form(...),
    db: Session = Depends(get_db)
):
    # Twilio hits this endpoint automatically when a call hangs up.
    # Only accept genuine Twilio recording links so nobody can inject arbitrary URLs into the audit trail.
    if not RecordingUrl.startswith("https://api.twilio.com/"):
        raise HTTPException(status_code=400, detail="Invalid recording URL")

    booking = db.query(models.ShiftBooking).filter(models.ShiftBooking.id == booking_id).first()
    if booking:
        current_logs = list(booking.call_recordings) if booking.call_recordings else []
        recording_mp3 = RecordingUrl + ".mp3" # Ensure it saves as playable audio
        if recording_mp3 not in current_logs: # Twilio can retry a callback - don't store duplicates
            current_logs.append(recording_mp3)
            booking.call_recordings = current_logs

            # NOTE: In production, download this MP3 to an AWS S3 bucket immediately
            # so you aren't paying Twilio's monthly storage fees.
            db.commit()
    return Response(status_code=200)

@router.post("/bookings/{booking_id}/chat", response_model=schemas.ChatMessageResponse)
async def send_chat_message(
    booking_id: int,
    chat: schemas.ChatMessageCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_token)
):
    sender_id = int(current_user.get("sub"))

    booking = db.query(models.ShiftBooking).filter(models.ShiftBooking.id == booking_id).first()
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")

    shift = db.query(models.Shift).filter(models.Shift.id == booking.shift_id).first()
    if not shift:
        raise HTTPException(status_code=404, detail="Shift not found")

    # Security: Only the specific Merchant and Partner can chat
    if sender_id not in [booking.partner_id, shift.merchant_id]:
        raise HTTPException(status_code=403, detail="Not authorized to chat in this booking")

    # 1. Save to uneditable database ledger
    new_message = models.BookingChatMessage(
        booking_id=booking_id,
        sender_id=sender_id,
        message_text=chat.message_text
    )
    db.add(new_message)
    db.commit()
    db.refresh(new_message)

    # 2. Push real-time alert to the other party's phone
    #    (the message is already saved, so a dropped websocket must not fail the request)
    target_id = shift.merchant_id if sender_id == booking.partner_id else booking.partner_id
    try:
        await manager.send_personal_message({
            "type": "NEW_CHAT_MESSAGE",
            "booking_id": booking_id,
            "sender_id": sender_id,
            "message": chat.message_text,
            "timestamp": new_message.created_at.isoformat()
        }, target_id)
    except Exception as e:
        print(f"Chat push failed for user {target_id}: {e}")

    return new_message

@router.get("/bookings/{booking_id}/chat", response_model=List[schemas.ChatMessageResponse])
def get_chat_history(
    booking_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_token)
):
    user_id = int(current_user.get("sub"))
    user_role = current_user.get("role")

    booking = db.query(models.ShiftBooking).filter(models.ShiftBooking.id == booking_id).first()
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    shift = db.query(models.Shift).filter(models.Shift.id == booking.shift_id).first()
    if not shift:
        raise HTTPException(status_code=404, detail="Shift not found")

    # Allow the participants OR a Manager to view the history for dispute resolution
    if user_id not in [booking.partner_id, shift.merchant_id] and user_role not in ["MANAGER", "ADMIN", "ZONAL_MANAGER"]:
        raise HTTPException(status_code=403, detail="Not authorized to view this chat log")

    messages = db.query(models.BookingChatMessage).filter(
        models.BookingChatMessage.booking_id == booking_id
    ).order_by(models.BookingChatMessage.created_at.asc()).all()

    return messages
