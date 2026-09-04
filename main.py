import math
import os
import shutil
import random
from typing import Dict, List
import asyncio
from fastapi import FastAPI, Depends, HTTPException, WebSocket, WebSocketDisconnect, BackgroundTasks, File, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
import models, schemas
from database import SessionLocal, engine
from datetime import datetime
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
import auth
import jwt
from sqlalchemy import func

# Configuration / Setting for platform fee (0% for launch)
PLATFORM_COMMISSION_RATE = 0.00  # Change to 0.01 later for 1%

# Idi Swagger UI ki login ekkada undo chepthundi
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login")
# Idi run avvagane, okavela DB lo tables lekapothe idhe create chestundi
models.Base.metadata.create_all(bind=engine)

app = FastAPI(title="Tenali Gig Platform API")

# --- CORS Configuration ---
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],  # Frontend URL
    allow_credentials=True,
    allow_methods=["*"],  # Allow all HTTP methods (GET, POST, etc.)
    allow_headers=["*"],  # Allow all headers
)
# -------------------------

# Uploads save cheyadaniki oka folder create chestunnam
os.makedirs("static/uploads", exist_ok=True)

# Active partner connections track cheyadaniki manager
class ConnectionManager:
    def __init__(self):
        # Ee dictionary lo {partner_id: websocket_connection} store chestham
        self.active_connections: Dict[int, WebSocket] = {}

    async def connect(self, websocket: WebSocket, partner_id: int):
        await websocket.accept()
        self.active_connections[partner_id] = websocket
        print(f"Partner {partner_id} connected for live alerts!")

    def disconnect(self, partner_id: int):
        if partner_id in self.active_connections:
            del self.active_connections[partner_id]
            print(f"Partner {partner_id} disconnected!")

    async def send_personal_message(self, message: dict, partner_id: int):
        # Partner online lo unte notification vellipothundi
        if partner_id in self.active_connections:
            websocket = self.active_connections[partner_id]
            await websocket.send_json(message)

manager = ConnectionManager()

# ==========================================
# STRICT GEOGRAPHIC HIERARCHY MAP
# ==========================================
ZONE_MAPPING = {
    # 1. Andhra Pradesh
    "North Andhra": ["Srikakulam", "Vizianagaram", "Visakhapatnam"],
    "Coastal Andhra": ["Kakinada", "Rajahmundry", "Eluru", "Guntur", "Vijayawada", "Nellore", "Tenali"],
    "Rayalaseema": ["Kurnool", "Kadapa", "Anantapur", "Chittoor", "Tirupati"],

    # 2. Arunachal Pradesh
    "West Division": ["Tawang", "West Kameng", "Papum Pare (Itanagar)", "Lower Subansiri"],
    "Central Division": ["West Siang", "East Siang", "Upper Siang", "Lower Siang"],
    "East Division": ["Lohit", "Anjaw", "Tirap", "Changlang", "Longding"],

    # 3. Assam
    "Lower Assam": ["Guwahati (Kamrup)", "Barpeta", "Bongaigaon", "Dhubri"],
    "North Assam": ["Tezpur (Sonitpur)", "Darrang", "Udalguri"],
    "Central Assam": ["Nagaon", "Morigaon", "Karbi Anglong"],
    "Upper Assam": ["Jorhat", "Dibrugarh", "Tinsukia", "Sivasagar"],
    "Barak Valley": ["Silchar (Cachar)", "Karimganj", "Hailakandi"],

    # 4. Bihar
    "Mithila": ["Darbhanga", "Madhubani", "Samastipur", "Muzaffarpur", "Sitamarhi"],
    "Seemanchal": ["Purnia", "Kishanganj", "Katihar", "Araria"],
    "Anga": ["Munger", "Bhagalpur", "Banka", "Lakhisarai", "Jamui"],
    "Magadh": ["Patna", "Gaya", "Nalanda", "Nawada", "Jehanabad"],
    "Bhojpur": ["Ara (Bhojpur)", "Buxar", "Sasaram (Rohtas)", "Kaimur"],

    # 5. Chhattisgarh
    "Raipur Plains": ["Raipur", "Durg", "Bhilai", "Rajnandgaon", "Bemetara", "Balod"],
    "Bastar": ["Jagdalpur", "Bijapur", "Sukma", "Dantewada", "Narayanpur", "Kondagaon"],
    "Surguja": ["Ambikapur", "Koriya", "Jashpur", "Balrampur", "Korba"],

    # 6. Goa
    "North Goa": ["Panaji", "Mapusa (Bardez)", "Bicholim", "Pernem"],
    "South Goa": ["Margao (Salcete)", "Ponda", "Quepem", "Canacona", "Sanguem"],

    # 7. Gujarat
    "North Gujarat": ["Mehsana", "Patan", "Banaskantha", "Sabarkantha", "Gandhinagar"],
    "Central Gujarat": ["Ahmedabad", "Vadodara", "Anand", "Kheda", "Panchmahal"],
    "South Gujarat": ["Surat", "Navsari", "Valsad", "Bharuch", "Tapi", "Dang"],
    "Saurashtra": ["Rajkot", "Jamnagar", "Junagadh", "Bhavnagar", "Porbandar", "Amreli"],
    "Kutch": ["Bhuj", "Gandhidham", "Mandvi"],

    # 8. Haryana
    "South Haryana": ["Gurugram", "Faridabad", "Rewari", "Mahendragarh", "Palwal"],
    "Central Haryana": ["Rohtak", "Jhajjar", "Sonipat", "Panipat", "Jind"],
    "North Haryana": ["Ambala", "Kurukshetra", "Kaithal", "Panchkula", "Yamunanagar"],
    "West Haryana": ["Hisar", "Bhiwani", "Sirsa", "Fatehabad", "Charkhi Dadri"],

    # 9. Himachal Pradesh
    "Lower HP": ["Kangra", "Una", "Hamirpur", "Bilaspur", "Solan"],
    "Central HP": ["Shimla", "Mandi", "Sirmaur", "Chamba"],
    "Tribal Belt": ["Kinnaur", "Lahaul & Spiti", "Kullu"],

    # 10. Jharkhand
    "North Chotanagpur": ["Hazaribagh", "Ramgarh", "Bokaro", "Dhanbad", "Giridih", "Koderma"],
    "South Chotanagpur": ["Ranchi", "Khunti", "Gumla", "Simdega", "Lohardaga"],
    "Kolhan": ["Jamshedpur (East Singhbhum)", "West Singhbhum", "Saraikela-Kharsawan"],
    "Santhal Pargana": ["Dumka", "Deoghar", "Godda", "Sahibganj", "Pakur", "Jamtara"],

    # 11. Karnataka
    "Coastal Karnataka": ["Mangalore (Dakshina Kannada)", "Udupi", "Uttara Kannada"],
    "Malnad": ["Shimoga", "Chikmagalur", "Kodagu", "Hassan"],
    "Old Mysore": ["Mysore", "Mandya", "Chamarajanagar"],
    "Bengaluru/Central": ["Bengaluru Urban", "Ramanagara", "Tumkur", "Kolar", "Chikkaballapur"],
    "North Karnataka": ["Hubli-Dharwad", "Belgaum", "Bijapur", "Gulbarga", "Bellary", "Raichur"],

    # 12. Kerala
    "Malabar": ["Kasaragod", "Kannur", "Kozhikode", "Wayanad", "Malappuram"],
    "Central Kerala": ["Thrissur", "Palakkad", "Ernakulam", "Idukki"],
    "Travancore": ["Kottayam", "Alappuzha", "Pathanamthitta", "Kollam", "Thiruvananthapuram"],

    # 13. Madhya Pradesh
    "Malwa MP": ["Indore", "Ujjain", "Dewas", "Ratlam", "Bhopal"],
    "Nimar": ["Khandwa", "Khargone", "Burhanpur"],
    "Bundelkhand MP": ["Sagar", "Chhatarpur", "Tikamgarh", "Damoh", "Panna"],
    "Mahakoshal": ["Jabalpur", "Narsinghpur", "Seoni", "Mandla", "Balaghat"],
    "Baghelkhand": ["Rewa", "Satna", "Sidhi", "Singrauli", "Shahdol"],

    # 14. Maharashtra
    "Vidarbha": ["Nagpur", "Amravati", "Akola", "Yavatmal", "Chandrapur"],
    "Marathwada": ["Chhatrapati Sambhajinagar (Aurangabad)", "Nanded", "Latur", "Beed", "Parbhani"],
    "Khandesh": ["Jalgaon", "Dhule", "Nandurbar"],
    "Western Maharashtra": ["Pune", "Satara", "Sangli", "Kolhapur", "Solapur"],
    "Konkan": ["Mumbai", "Thane", "Raigad", "Ratnagiri", "Sindhudurg"],

    # 15. Manipur
    "Imphal Valley": ["Imphal East", "Imphal West", "Thoubal", "Bishnupur", "Kakching"],
    "North Hills Manipur": ["Senapati", "Tamenglong", "Kangpokpi", "Ukhrul"],
    "South Hills Manipur": ["Churachandpur", "Chandel", "Noney", "Pherzawl", "Tengnoupal"],

    # 16. Meghalaya
    "Khasi Hills": ["Shillong (East Khasi Hills)", "West Khasi Hills", "Ri-Bhoi"],
    "Jaintia Hills": ["Jowai (West Jaintia Hills)", "East Jaintia Hills"],
    "Garo Hills": ["Tura (West Garo Hills)", "East Garo Hills", "South Garo Hills", "North Garo Hills"],

    # 17. Mizoram
    "North Mizoram": ["Aizawl", "Kolasib", "Mamit"],
    "Central Mizoram": ["Serchhip", "Champhai", "Khawzawl"],
    "South Mizoram": ["Lunglei", "Lawngtlai", "Saiha"],

    # 18. Nagaland
    "North Nagaland": ["Mokokchung", "Wokha", "Zunheboto", "Longleng"],
    "Central Nagaland": ["Kohima", "Dimapur", "Peren"],
    "East Nagaland": ["Tuensang", "Mon", "Kiphire", "Noklak"],

    # 19. Odisha
    "Coastal Odisha": ["Bhubaneswar (Khordha)", "Cuttack", "Puri", "Jagatsinghpur", "Kendrapara"],
    "North Odisha": ["Balasore", "Bhadrak", "Mayurbhanj", "Keonjhar"],
    "Central Odisha": ["Dhenkanal", "Angul", "Nayagarh"],
    "Western Odisha": ["Sambalpur", "Bargarh", "Bolangir", "Sundargarh"],
    "Southern Odisha": ["Koraput", "Malkangiri", "Nabarangpur", "Rayagada", "Kalahandi"],

    # 20. Punjab
    "Majha": ["Amritsar", "Gurdaspur", "Tarn Taran", "Pathankot"],
    "Malwa Punjab": ["Ludhiana", "Patiala", "Bathinda", "Ferozepur", "Sangrur", "Moga"],
    "Doaba": ["Jalandhar", "Hoshiarpur", "Kapurthala", "Nawanshahr"],

    # 21. Rajasthan
    "Marwar": ["Jodhpur", "Barmer", "Jaisalmer", "Pali"],
    "Mewar": ["Udaipur", "Chittorgarh", "Rajsamand", "Bhilwara"],
    "Shekhawati": ["Sikar", "Jhunjhunu", "Churu"],
    "Dhundhar": ["Jaipur", "Ajmer", "Tonk", "Dausa"],
    "Hadoti": ["Kota", "Bundi", "Baran", "Jhalawar"],

    # 22. Sikkim
    "East Sikkim": ["Gangtok"],
    "West Sikkim": ["Gyalshing"],
    "North Sikkim": ["Mangan"],
    "South Sikkim": ["Namchi"],

    # 23. Tamil Nadu
    "Chennai Metro": ["Chennai", "Tiruvallur", "Kanchipuram", "Vellore", "Tiruvannamalai"],
    "Kongu Nadu": ["Coimbatore", "Erode", "Salem", "Tiruppur", "Namakkal"],
    "Southern TN": ["Madurai", "Tirunelveli", "Thoothukudi", "Virudhunagar", "Tenkasi"],
    "Cauvery Delta": ["Thanjavur", "Tiruchirappalli", "Nagapattinam", "Thiruvarur", "Karur"],
    "Nilgiris": ["The Nilgiris", "Dindigul", "Theni"],

    # 24. Telangana
    "Central Telangana": ["Hyderabad", "Medchal", "Rangareddy", "Medak"],
    "North Telangana": ["Nizamabad", "Karimnagar", "Adilabad"],
    "South Telangana": ["Mahabubnagar", "Nagarkurnool", "Wanaparthy"],
    "East Telangana": ["Warangal", "Khammam", "Bhadradri Kothagudem"],

    # 25. Tripura
    "West Tripura": ["Agartala", "Sepahijala", "Khowai"],
    "South Tripura": ["Udaipur", "Gomati"],
    "North Tripura": ["Dharmanagar", "Unakoti", "Kailashahar"],

    # 26. Uttar Pradesh
    "Western UP": ["Meerut", "Ghaziabad", "Noida (Gautam Buddh Nagar)", "Agra", "Aligarh"],
    "Rohilkhand": ["Bareilly", "Moradabad", "Rampur", "Pilibhit", "Shahjahanpur"],
    "Central UP": ["Lucknow", "Kanpur", "Unnao", "Sitapur", "Barabanki"],
    "Purvanchal": ["Varanasi", "Gorakhpur", "Azamgarh", "Ballia", "Jaunpur"],
    "Bundelkhand UP": ["Jhansi", "Lalitpur", "Chitrakoot", "Banda", "Hamirpur"],

    # 27. Uttarakhand
    "Garhwal": ["Chamoli", "Dehradun", "Haridwar", "Pauri Garhwal", "Rudraprayag", "Tehri Garhwal", "Uttarkashi"],
    "Kumaon": ["Nainital (Haldwani)", "Almora", "Udham Singh Nagar", "Pithoragarh", "Bageshwar", "Champawat"],

    # 28. West Bengal
    "North Bengal": ["Darjeeling", "Siliguri", "Jalpaiguri", "Cooch Behar", "Alipurduar"],
    "Malda-Murshidabad": ["Malda", "Murshidabad", "Uttar Dinajpur", "Dakshin Dinajpur"],
    "Kolkata Metro": ["Kolkata", "Howrah", "North 24 Parganas", "South 24 Parganas"],
    "Rarh Region": ["Bankura", "Purulia", "Bardhaman", "Birbhum"],
    "Coastal South Bengal": ["Medinipur (Purba/Paschim)", "Jhargram"],
}

# WebSocket Endpoint (App ee link ki connect avthundi)
@app.websocket("/ws/notifications/{partner_id}")
async def websocket_endpoint(websocket: WebSocket, partner_id: int):
    await manager.connect(websocket, partner_id)
    try:
        while True:
            # Connection open ga unchadaniki chinna loop
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(partner_id)


# Database session get cheskodaniki function
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# Token valid ah kadda check chese function (Idi paina undali)
def get_current_user_token(token: str = Depends(oauth2_scheme)):
    try:
        payload = jwt.decode(token, auth.SECRET_KEY, algorithms=[auth.ALGORITHM])
        return payload
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Invalid token. Please login again.")

@app.get("/")
def read_root():
    return {"message": "Welcome to Tenali Gig Platform API! The backend is live."}

# Database Reset Endpoint (Fresh tables with new columns)
@app.get("/reset-db")
def reset_database():
    # Idi patha tables anni delete chesi, kotha columns tho fresh ga create chesthundi
    models.Base.metadata.drop_all(bind=engine)
    models.Base.metadata.create_all(bind=engine)
    return {"message": "Database reset successful! Fresh tables created."}

# Login API Endpoint
@app.post("/login", response_model=schemas.Token)
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.phone == form_data.username).first()
    if not user:
        raise HTTPException(status_code=400, detail="User not found with this phone number")

    # Disciplinary logic: Check Manager & Zonal Manager status before login.
    if user.role in ["MANAGER", "ZONAL_MANAGER"]:
        profile = None
        if user.role == "MANAGER":
            profile = db.query(models.ManagerProfile).filter(models.ManagerProfile.user_id == user.id).first()
        elif user.role == "ZONAL_MANAGER":
            profile = db.query(models.ZonalManagerProfile).filter(models.ZonalManagerProfile.user_id == user.id).first()

        if profile:
            if profile.verification_status == "REJECTED":
                raise HTTPException(status_code=403, detail="ACCOUNT_TERMINATED")

            if profile.verification_status == "HOLD" and profile.hold_until:
                if datetime.utcnow() < profile.hold_until:
                    raise HTTPException(
                        status_code=403,
                        detail=f"ACCOUNT_ON_HOLD|{profile.hold_until.isoformat()}",
                    )

                # The hold has expired, so restore the account automatically.
                profile.verification_status = "APPROVED"
                profile.hold_until = None
                db.commit()

    # Partner training status logic
    training_status = False
    if user.role == "PARTNER":
        partner = db.query(models.PartnerProfile).filter(models.PartnerProfile.user_id == user.id).first()
        if partner:
            training_status = partner.is_training_completed

    access_token = auth.create_access_token(
        data={"sub": str(user.id), "role": user.role, "training_completed": training_status}
    )
    return {"access_token": access_token, "token_type": "bearer"}

@app.post("/partner/register")
def register_partner(request: schemas.PartnerRegisterRequest, db: Session = Depends(get_db)):
    # 1. Check if this phone number is already registered
    existing_user = db.query(models.User).filter(models.User.phone == request.phone).first()
    if existing_user:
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

# Create User API Endpoint
@app.post("/users/", response_model=schemas.UserResponse)
def create_user(user: schemas.UserCreate, db: Session = Depends(get_db)):
    # SQL Loki kotha user ni add chesthunnam
    db_user = models.User(phone=user.phone, role=user.role)
    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    return db_user


@app.get("/users/{user_id}", response_model=schemas.UserResponse)
def get_user(user_id: int, db: Session = Depends(get_db)):
    db_user = db.query(models.User).filter(models.User.id == user_id).first()
    if db_user is None:
        raise HTTPException(status_code=404, detail="User not found")
        
    return db_user

@app.get("/users/me", response_model=schemas.UserResponse)
def get_current_user_info(
    db: Session = Depends(get_db), 
    token_data: dict = Depends(get_current_user_token)
):
    user_id = int(token_data.get("sub"))
    user = db.query(models.User).filter(models.User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user

# --- RAPIDO STYLE INSTANT DISPATCH RADAR ---
async def dispatch_shift_notifications(
    shift_id: int,
    merchant_lat: float,
    merchant_lng: float,
    role_category: str,
    is_tier_2: bool = False,
    is_campus_only: bool = False,
    target_college: str = None
):
    db = SessionLocal()
    try:
        # 1. Scan for ALL online partners in the city
        partners = db.query(models.PartnerProfile).filter(models.PartnerProfile.is_online == True).all()
        for p in partners:
            # 2. Campus Logic: If it's a student gig, block non-students
            if is_campus_only:
                if not p.is_student or p.college_name != target_college:
                    continue
            # 3. 🚨 TIER 2 SKILL LOCK: If it's a skilled gig (like Biryani Chef),
            # check if the partner actually has that skill!
            if is_tier_2:
                if not p.skills or role_category not in p.skills:
                    continue # Skip this partner, they don't have the skill
            # 4. 📍 THE 5KM RADAR PING
            dist = calculate_distance(merchant_lat, merchant_lng, float(p.lat or 0), float(p.lng or 0))
            if dist <= 5.0:
                message = {
                    "title": f"🚨 INSTANT GIG: {role_category}!",
                    "shift_id": shift_id,
                    "distance": round(dist, 2),
                    "message": "Fastest finger first! Tap to accept before it's gone. ⏳"
                }
                # Fire the ping to their phone!
                await manager.send_personal_message(message, p.user_id)

    finally:
        db.close()

# Create Shift API Endpoint (Updated with Campus Logic)
@app.post("/shifts/", response_model=schemas.ShiftResponse)
def create_shift(
    shift: schemas.ShiftCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    # Merchant eh zone vadu ani theluskoni, aa shift ki same zone istham
    merchant = db.query(models.User).filter(models.User.id == shift.merchant_id).first()
    merchant_zone = merchant.zone if merchant else "TENALI"

    db_shift = models.Shift(
        merchant_id=shift.merchant_id,
        role_category=shift.role_category,
        pay_rate=shift.pay_rate,
        start_time=shift.start_time,
        end_time=shift.end_time,
        status="OPEN",
        is_campus_only=shift.is_campus_only,
        target_college=shift.target_college,
        zone=merchant_zone
    )
    db.add(db_shift)
    db.commit()
    db.refresh(db_shift)

    # Ivi kotha coordinates (Partner vi, merchant vi same isthunnam)
    merchant_lat = 16.4419
    merchant_lng = 80.6225

    # 🚀 TIER 1 VS TIER 2 DETECTOR
    TIER_1_ROLES = [
        "Service Boy", "Kitchen Helper", "Dishwasher", "Stock Loader",
        "Bag Packer", "Event Setup Crew", "Ticket Checker", "Warehouse Packer",
        "Xerox/Print Boy", "Queue Manager", "Floor Sweeper", "Vehicle Washer",
        "Fabric Sorter", "Measurement Assistant"
    ]

    # If the requested role is NOT in the Tier 1 list, it requires verified skills!
    is_tier_2 = db_shift.role_category not in TIER_1_ROLES

    # Fire the Rapido Dispatch Radar
    background_tasks.add_task(
        dispatch_shift_notifications,
        db_shift.id,
        merchant_lat,
        merchant_lng,
        db_shift.role_category,
        is_tier_2,
        db_shift.is_campus_only,
        db_shift.target_college
    )

    return db_shift

# Get all shifts
@app.get("/shifts/")
def get_all_shifts(db: Session = Depends(get_db)):
    # Latest post chesina shift first ravadaniki descending order lo thesthundi
    shifts = db.query(models.Shift).order_by(models.Shift.id.desc()).all()
    return shifts

# Partner gig accept chesinappudu hit ayye route (WITH STRICT VALIDATION)
@app.post("/shifts/{shift_id}/accept")
def accept_shift(shift_id: int, partner_id: int, db: Session = Depends(get_db)):
    active_shift = db.query(models.Shift).filter(
        models.Shift.partner_id == partner_id,
        models.Shift.status.in_(["ACCEPTED", "IN_PROGRESS"])
    ).first()

    if active_shift:
        raise HTTPException(status_code=400, detail="You already have an active gig!")

    shift = db.query(models.Shift).filter(models.Shift.id == shift_id).first()
    if not shift:
        raise HTTPException(status_code=404, detail="Shift not found")
    if shift.status != "OPEN":
        raise HTTPException(status_code=400, detail="Too late! Shift is already accepted by someone else.")

    shift.status = "ACCEPTED"
    shift.partner_id = partner_id

    # 🚀 GENERATE THE RAPIDO OTP
    otp_code = str(random.randint(1000, 9999))

    # Create the booking record for Check-in / Check-out tracking.
    booking = models.ShiftBooking(
        shift_id=shift.id,
        partner_id=partner_id,
        start_otp=otp_code, # <-- Save OTP to database
        payout_status="PENDING"
    )
    db.add(booking)
    db.commit()
    db.refresh(booking)
    
    return {"message": "Shift successfully accepted", "shift_id": shift.id, "booking_id": booking.id}

# --- CREATE OR UPDATE PARTNER PROFILE API ---
@app.post("/partner/profile/", response_model=schemas.PartnerProfileResponse)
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

    # --- PARTNER PHASE 2 ACTIVATION ---
@app.patch("/partner/profile/activate")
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

# --- CREATE OR UPDATE MANAGER PROFILE API ---
@app.post("/manager/profile/", response_model=schemas.ManagerProfileResponse)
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

# --- CREATE OR UPDATE MERCHANT PROFILE API ---
@app.post("/merchant/profile/", response_model=schemas.MerchantProfileResponse)
def create_or_update_merchant_profile(
    profile: schemas.MerchantProfileCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user_token)
):
    # Security Check: Only Merchants can use this endpoint
    if current_user.get("role") != "MERCHANT":
        raise HTTPException(status_code=403, detail="Only Merchants can create this profile.")

    merchant_id = int(current_user.get("sub"))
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

@app.get("/merchant/profile/", response_model=schemas.MerchantProfileResponse)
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

# --- MERCHANT PHASE 2 ACTIVATION ---
@app.patch("/merchant/profile/activate")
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

@app.get("/business-types")
def get_business_types(db: Session = Depends(get_db)):
    # This automatically finds every unique business type you've ever saved!
    types = db.query(models.MerchantProfile.business_type).distinct().all()
    
    # We provide a default list just in case the database is empty on day 1
    default_types = ["RESTAURANT", "CLOUD KITCHEN", "SHOPPING MALL", "RETAIL SHOP", "CSC / MEE SEVA", "DAIRY"]
    
    # Merge defaults with anything new the Managers have typed in
    db_types = [t[0] for t in types if t[0]]
    combined_types = list(set(default_types + db_types))
    
    return {"business_types": combined_types}

@app.post("/bookings/", response_model=schemas.BookingResponse)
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

# Haversine formula function
def calculate_distance(lat1, lon1, lat2, lon2):
    R = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon1 - lon2)
    a = math.sin(dlat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    c = 2 * math.asin(math.sqrt(a))
    return R * c

@app.get("/find-nearby-partners/")
def find_nearby_partners(shop_lat: float, shop_lng: float, db: Session = Depends(get_db)):
    partners = db.query(models.PartnerProfile).filter(models.PartnerProfile.is_online == True).all()
    nearby_list = []
    for p in partners:
        dist = calculate_distance(shop_lat, shop_lng, float(p.lat), float(p.lng))
        if dist <= 20.0:
            nearby_list.append({"partner_id": p.user_id, "name": p.full_name, "distance": round(dist, 2)})
    return {"nearby_partners": nearby_list}

@app.post("/upload-document/")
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

# --- UPGRADED: SELF-HEALING ACTIVE BOOKING ROUTE ---
@app.get("/partner/active-booking")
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
    
    return {
        "id": booking.id,
        "shift_id": booking.shift_id,
        "start_otp": booking.start_otp, # 🚀 NEW: Send OTP to Partner UI
        "check_in_time": booking.check_in_time,
        "role_category": shift.role_category,
        "pay_rate": shift.pay_rate,
        "merchant_name": merchant_profile.business_name if merchant_profile else "Merchant", # 🔥 Changed to business_name
        "merchant_phone": merchant_user.phone if merchant_user else "N/A",
        "merchant_address": merchant_profile.address if merchant_profile else "Tenali, Andhra Pradesh" # 🔥 Changed to address
    }


# --- MERCHANT ROUTE TO SEE PARTNER DETAILS ---
@app.get("/merchant/my-gigs")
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
    result = []
    for shift in shifts:
        shift_data = {
            "id": shift.id,
            "role_category": shift.role_category,
            "pay_rate": shift.pay_rate,
            "status": shift.status,
            "start_time": shift.start_time,
            "partner": None,
            "booking_id": None # 🚀 NEW: We need this so the Merchant can verify the OTP
        }
        if shift.partner_id:
            partner = db.query(models.PartnerProfile).filter(models.PartnerProfile.user_id == shift.partner_id).first()
            partner_user = db.query(models.User).filter(models.User.id == shift.partner_id).first()
            # 🚀 NEW: Fetch the active booking to get its ID
            booking = db.query(models.ShiftBooking).filter(
                models.ShiftBooking.shift_id == shift.id,
                models.ShiftBooking.payout_status == "PENDING"
            ).first()
            
            if booking:
                shift_data["booking_id"] = booking.id
            if partner and partner_user:
                shift_data["partner"] = {
                    "name": partner.full_name,
                    "phone": partner_user.phone,
                    "aadhaar_no": partner.aadhaar_no,
                    "selfie": None,
                }
        result.append(shift_data)
    return result


# 1. Check-In API Endpoint
@app.post("/bookings/{booking_id}/check-in")
def check_in_shift(booking_id: int, otp: str, db: Session = Depends(get_db)):
    # Booking unna ledha check cheyadam
    booking = db.query(models.ShiftBooking).filter(models.ShiftBooking.id == booking_id).first()
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
        
    if booking.check_in_time:
        raise HTTPException(status_code=400, detail="Already checked in!")

    # 🔒 THE SECURE HANDSHAKE
    if booking.start_otp != otp:
        raise HTTPException(status_code=400, detail="Invalid OTP! Please ask the partner for the correct 4-digit code.")

    booking.check_in_time = datetime.utcnow()

    # Change the main shift status to "IN PROGRESS" so the Merchant dashboard updates
    shift = db.query(models.Shift).filter(models.Shift.id == booking.shift_id).first()
    if shift:
        shift.status = "IN_PROGRESS"

    db.commit()
    db.refresh(booking)
    return {"message": "OTP Verified! Shift started successfully.", "check_in_time": booking.check_in_time}

# 2. Check-Out & Payout API Endpoint
@app.post("/bookings/{booking_id}/check-out")
def check_out_shift(booking_id: int, payment_mode: str = "CASH", db: Session = Depends(get_db)):
    booking = db.query(models.ShiftBooking).filter(models.ShiftBooking.id == booking_id).first()
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
        
    if not booking.check_in_time:
        raise HTTPException(status_code=400, detail="Cannot check out without checking in first!")
        
    if booking.check_out_time:
        raise HTTPException(status_code=400, detail="Already checked out!")
        
    booking.check_out_time = datetime.utcnow()
    booking.payout_status = "COMPLETED"
    
    # Calculate payout with 0% platform fee
    shift = db.query(models.Shift).filter(models.Shift.id == booking.shift_id).first()

    # 🐛 THE BUG FIX: Actually tell the Shift table the job is over!
    shift.status = "COMPLETED"

    total_pay = float(shift.pay_rate)
    commission = round(total_pay * PLATFORM_COMMISSION_RATE, 2)
    partner_amt = total_pay - commission
    
    db_transaction = models.Transaction(
        booking_id=booking.id,
        total_amount=total_pay,
        platform_commission=commission,
        partner_payout=partner_amt,
        utr_no=f"{payment_mode}_" + str(int(datetime.utcnow().timestamp()))
    )
    
    db.add(db_transaction)
    db.commit()
    db.refresh(booking)
    
    return {
        "message": f"Gig completed successfully via {payment_mode}!",
        "total_amount": total_pay,
        "platform_commission": commission,
        "partner_payout": partner_amt,
        "payout_status": booking.payout_status
    }

# --- EARNINGS & WALLET API ---
@app.get("/earnings/", response_model=schemas.EarningsResponse)
def get_partner_earnings(
    db: Session = Depends(get_db),
    token_data: dict = Depends(get_current_user_token) # Token tho security
):
    # Only partners matrame idhi chudagalagali
    if token_data.get("role") != "PARTNER":
        raise HTTPException(status_code=403, detail="Only partners can view earnings!")
        
    partner_id = int(token_data.get("sub"))
    
    # 1. Total Completed Shifts Count
    completed_shifts = db.query(models.ShiftBooking).filter(
        models.ShiftBooking.partner_id == partner_id,
        models.ShiftBooking.payout_status == "COMPLETED"
    ).count()
    
    # 2. Total Earnings Calculation (Transactions table nunchi sum chestunnam)
    total_amount = db.query(func.sum(models.Transaction.partner_payout)).join(
        models.ShiftBooking, models.Transaction.booking_id == models.ShiftBooking.id
    ).filter(
        models.ShiftBooking.partner_id == partner_id,
        models.ShiftBooking.payout_status == "COMPLETED"
    ).scalar()
    
    return {
        "partner_id": partner_id,
        "total_shifts_completed": completed_shifts,
        "total_earnings": float(total_amount) if total_amount else 0.0
    }

# --- MANAGER DASHBOARD API ---
@app.get("/manager/dashboard-data")
def get_manager_data(phone: str, db: Session = Depends(get_db)):
    # 1. Mundu manager evaro, vadi zone ento kanukkuntam
    manager = db.query(models.User).filter(models.User.phone == phone).first()
    
    if not manager or manager.role != "MANAGER":
        raise HTTPException(status_code=403, detail="Access Denied! Only Managers allowed.")
    
    manager_zone = manager.zone
    
    # 2. Aa zone lo unna total merchants and partners ni count chestham
    merchants_count = db.query(models.User).filter(
        models.User.role == "MERCHANT", 
        models.User.zone == manager_zone
    ).count()
    
    partners_count = db.query(models.User).filter(
        models.User.role == "PARTNER", 
        models.User.zone == manager_zone
    ).count()
    
    # 3. Aa zone lo unna shifts anni thestham
    shifts = db.query(models.Shift).filter(models.Shift.zone == manager_zone).order_by(models.Shift.id.desc()).all()
    
    return {
        "zone": manager_zone,
        "stats": {
            "total_merchants": merchants_count,
            "total_partners": partners_count,
            "total_shifts": len(shifts)
        },
        "shifts": shifts
    }

# ==========================================
#         ZONAL MANAGER ONBOARDING
# ==========================================
@app.post("/zonal-manager/profile/", response_model=schemas.ZonalManagerProfileResponse)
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

# ==========================================
#         SUPER ADMIN / CEO ROUTES
# ==========================================
@app.get("/admin/zonal-managers/pending", response_model=List[schemas.ZonalManagerProfileResponse])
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

@app.patch("/admin/zonal-managers/{manager_id}/verify")
def verify_zonal_manager(
    manager_id: int, 
    request: schemas.VerifyRequest,
    db: Session = Depends(get_db), 
    current_user: dict = Depends(get_current_user_token)
):
    if current_user.get("role") != "ADMIN":
        raise HTTPException(status_code=403, detail="Super Admin access required.")

    manager = db.query(models.ZonalManagerProfile).filter(models.ZonalManagerProfile.user_id == manager_id).first()
    if not manager:
        raise HTTPException(status_code=404, detail="Zonal Manager profile not found.")

    manager.verification_status = request.status

    # Save the hold time, or clear it if approved/rejected.
    if request.status == "HOLD":
        manager.hold_until = request.hold_until
    else:
        manager.hold_until = None

    db.commit()
    return {"message": f"Zonal Manager {manager_id} has been successfully updated to {request.status}."}

# --- ADMIN ROUTE: SEARCH ZONAL MANAGER BY ZONE ---
@app.get("/admin/search-zone")
def search_zone_manager(
    query: str,
    db: Session = Depends(get_db), 
    current_user: dict = Depends(get_current_user_token)
):
    # Gatekeeper: Only Super Admin
    if current_user.get("role") != "ADMIN":
        raise HTTPException(status_code=403, detail="Super Admin access required.")
        
    zonal_managers = db.query(models.User).filter(
        models.User.role == "ZONAL_MANAGER",
        models.User.zone.ilike(f"%{query}%")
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
                "selfie_image": getattr(profile, "selfie_image", None),
                "bank_account": getattr(profile, "bank_account", None),
                "ifsc_code": getattr(profile, "ifsc_code", None),
                "upi_id": getattr(profile, "upi_id", None)
            })
            
    return results

# --- ADMIN ROUTE: SEARCH CITY MANAGER BY ZONE ---
@app.get("/admin/search-manager")
def search_city_manager(
    query: str,
    db: Session = Depends(get_db), 
    current_user: dict = Depends(get_current_user_token)
):
    # Gatekeeper: Only Super Admin
    if current_user.get("role") != "ADMIN":
        raise HTTPException(status_code=403, detail="Super Admin access required.")
        
    # Search User table for City Managers where the zone contains the query string
    city_managers = db.query(models.User).filter(
        models.User.role == "MANAGER",
        models.User.zone.ilike(f"%{query}%")
    ).all()
    
    if not city_managers:
        raise HTTPException(status_code=404, detail="No City Manager found for this region.")
        
    results = []
    for cm in city_managers:
        # Fetch from the ManagerProfile table instead!
        profile = db.query(models.ManagerProfile).filter(models.ManagerProfile.user_id == cm.id).first()
        if profile:
            results.append({
                "user_id": cm.id,
                "role_label": "CITY MANAGER", # 🔥 This tells the frontend what badge to show
                "phone": cm.phone,
                "assigned_zone": cm.zone,
                "full_name": getattr(profile, "full_name", "Unknown Name"),
                "verification_status": getattr(profile, "verification_status", "PENDING"),
                "selfie_image": getattr(profile, "selfie_image", None),
                "bank_account": getattr(profile, "bank_account", None),
                "ifsc_code": getattr(profile, "ifsc_code", None),
                "upi_id": getattr(profile, "upi_id", None)
            })
            
    return results

@app.patch("/admin/city-managers/{manager_id}/verify")
def admin_verify_city_manager(
    manager_id: int, 
    request: schemas.VerifyRequest,
    db: Session = Depends(get_db), 
    current_user: dict = Depends(get_current_user_token)
):
    if current_user.get("role") != "ADMIN":
        raise HTTPException(status_code=403, detail="Super Admin access required.")

    manager = db.query(models.ManagerProfile).filter(models.ManagerProfile.user_id == manager_id).first()
    if not manager:
        raise HTTPException(status_code=404, detail="City Manager profile not found.")

    manager.verification_status = request.status

    # Save the hold time, or clear it if approved/rejected.
    if request.status == "HOLD":
        manager.hold_until = request.hold_until
    else:
        manager.hold_until = None

    db.commit()
    return {"message": f"City Manager {manager_id} has been successfully updated to {request.status}."}

@app.post("/admin/invite-zonal-manager")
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


# --- ZONAL MANAGER ROUTE: SEARCH CITY MANAGERS ---
@app.get("/zonal-manager/search")
def search_city_managers_for_zonal(
    query: str,
    db: Session = Depends(get_db), 
    current_user: dict = Depends(get_current_user_token)
):
    # Gatekeeper: Only Zonal Managers
    if current_user.get("role") != "ZONAL_MANAGER":
        raise HTTPException(status_code=403, detail="Not authorized.")
        
    # Search City Managers by Zone OR Phone Number
    city_managers = db.query(models.User).filter(
        models.User.role == "MANAGER",
        (models.User.zone.ilike(f"%{query}%")) | (models.User.phone.ilike(f"%{query}%"))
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
                "full_name": getattr(profile, "full_name", "Unknown Name"),
                "verification_status": getattr(profile, "verification_status", "PENDING"),
                "selfie_image": getattr(profile, "selfie_image", None),
                "bank_account": getattr(profile, "bank_account", None),
                "ifsc_code": getattr(profile, "ifsc_code", None),
                "upi_id": getattr(profile, "upi_id", None)
            })
            
    return results
# ==========================================
#         ZONAL MANAGER DASHBOARD API
# ==========================================

@app.get("/zonal-manager/profile/", response_model=schemas.ZonalManagerProfileResponse)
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

@app.get("/zonal-manager/my-cities")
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

@app.get("/zonal-manager/pending-managers", response_model=List[schemas.ManagerProfileResponse])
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

@app.patch("/zonal-manager/managers/{manager_id}/verify")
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
    db.commit()
    return {"message": f"City Manager successfully {request.status}."}

@app.post("/zonal-manager/invite-manager")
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

    # 4. Create the pre-authorized User row for the City Manager
    new_user = models.User(
        phone=request.phone,
        role="MANAGER",
        zone=zm_user.zone,          # 🔥 Automatically inherits the Zonal Manager's macro-region
        city=request.assigned_city  # 🔥 Assigns the micro-city (e.g., "Kavali")
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    return {
        "message": f"City Manager invited successfully for {request.assigned_city} under {zm_user.zone}!", 
        "user_id": new_user.id
    }

# --- GET PARTNER PROFILE API ---
@app.get("/partner/profile/", response_model=schemas.PartnerProfileResponse)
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


# --- GET MANAGER PROFILE API ---
@app.get("/manager/profile/", response_model=schemas.ManagerProfileResponse)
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

# --- CITY MANAGER PHASE 2 ACTIVATION ---
@app.patch("/manager/profile/activate")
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

# ==========================================
#        CITY MANAGER APPROVAL ROUTES
# ==========================================
@app.patch("/manager/partners/{partner_id}/verify")
def verify_partner(
    partner_id: int, 
    request: schemas.VerifyRequest, 
    db: Session = Depends(get_db), 
    current_user: dict = Depends(get_current_user_token)
):
    if current_user.get("role") != "MANAGER":
        raise HTTPException(status_code=403, detail="Not authorized.")
        
    partner = db.query(models.PartnerProfile).filter(models.PartnerProfile.user_id == partner_id).first()
    if not partner:
        raise HTTPException(status_code=404, detail="Partner not found.")
        
    partner.verification_status = request.status
    db.commit()
    
    return {"message": f"Partner successfully {request.status}."}

@app.post("/manager/invite-merchant")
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

# --- MERCHANT APPROVAL ROUTE ---
@app.patch("/manager/merchants/{merchant_id}/verify")
def verify_merchant(
    merchant_id: int, 
    request: schemas.VerifyRequest, 
    db: Session = Depends(get_db), 
    current_user: dict = Depends(get_current_user_token)
):
    # Security: Only City Managers can approve merchants
    if current_user.get("role") != "MANAGER":
        raise HTTPException(status_code=403, detail="Not authorized.")
        
    merchant = db.query(models.MerchantProfile).filter(models.MerchantProfile.user_id == merchant_id).first()
    if not merchant:
        raise HTTPException(status_code=404, detail="Merchant not found.")
        
    # Update status to APPROVED or REJECTED
    merchant.verification_status = request.status
    db.commit()
    
    return {"message": f"Merchant successfully {request.status}."}

@app.get("/manager/pending-approvals")
def get_manager_pending_approvals(
    db: Session = Depends(get_db), 
    current_user: dict = Depends(get_current_user_token)
):
    if current_user.get("role") != "MANAGER":
        raise HTTPException(status_code=403, detail="Only Managers can view this.")
    
    manager_id = int(current_user.get("sub"))
    manager_user = db.query(models.User).filter(models.User.id == manager_id).first()
    manager_city = manager_user.city if manager_user and manager_user.city else (manager_user.zone if manager_user else "TENALI")
    
    # Partners match perfectly using their profile city
    pending_partners = db.query(models.PartnerProfile).filter(
        models.PartnerProfile.verification_status == "PENDING",
        models.PartnerProfile.city == manager_city
    ).all()
    
    # 🚨 MERCHANTS FIX: Changed models.User.zone to models.User.city!
    pending_merchants = db.query(models.MerchantProfile).join(
        models.User, models.MerchantProfile.user_id == models.User.id
    ).filter(
        models.MerchantProfile.verification_status == "PENDING",
        models.User.city == manager_city # ✅ BUG FIXED HERE
    ).all()
    
    return {
        "pending_partners": pending_partners,
        "pending_merchants": pending_merchants
    }


@app.patch("/zonal-manager/profile/activate")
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