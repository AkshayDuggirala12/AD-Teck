import math
import os
import shutil
import random
import logging
import mimetypes
import requests
from typing import Dict, List, Optional
import asyncio
from fastapi import FastAPI, Depends, HTTPException, WebSocket, WebSocketDisconnect, BackgroundTasks, File, UploadFile, Response, Form, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
import models, schemas
from database import SessionLocal, engine
from datetime import datetime, timedelta
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
import auth
import jwt
from sqlalchemy import func, or_
from twilio.rest import Client

logger = logging.getLogger(__name__)

# Configuration / Setting for platform fee (0% for launch)
PLATFORM_COMMISSION_RATE = 0.01  # Change to 0.01 later for 1%

# 🚀 MTC-7: Sandbox Geofence Override for Developer Testing
# Set to True to expand check-in radius from 200m to 5000m (5km) for single-device testing.
DEV_TEST_MODE = True

# --- CLOUD TELEPHONY (TWILIO) CONFIGURATION ---
TWILIO_ACCOUNT_SID = "your_twilio_account_sid"
TWILIO_AUTH_TOKEN = "your_twilio_auth_token"
TWILIO_PHONE_NUMBER = "+1234567890"  # Your Twilio Virtual Number
NGROK_BASE_URL = "https://your-ngrok-url.ngrok-free.app" # The public URL Twilio will use to hit your webhook

# --- RAZORPAY ROUTE / ESCROW CONFIGURATION (v2.2.9) ---
RAZORPAY_KEY_ID = os.getenv("RAZORPAY_KEY_ID", "rzp_test_yourkey")
RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET", "your_secret")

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

# Idi Swagger UI ki login ekkada undo chepthundi
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login")
# Idi run avvagane, okavela DB lo tables lekapothe idhe create chestundi
models.Base.metadata.create_all(bind=engine)

def seed_role_catalog(db: Session):
    if db.query(models.RoleCatalog).first():
        return  # Already seeded

    default_roles = [
        # 🏪 GROCERY STORE (Kirana / Provision Stores)
        {"business_category": "GROCERY STORE", "role_name": "Shop Helper / Loader", "tier": 1},
        {"business_category": "GROCERY STORE", "role_name": "Stock Arranger", "tier": 1},
        {"business_category": "GROCERY STORE", "role_name": "Bill Estimator / Writer", "tier": 2}, # Skilled manual accountant
        {"business_category": "GROCERY STORE", "role_name": "Delivery Boy", "tier": 2}, 

        # 🖥️ CSC / MEE SEVA (Citizen Service Centers)
        {"business_category": "CSC / MEE SEVA", "role_name": "Queue Manager / Token Issuer", "tier": 1},
        {"business_category": "CSC / MEE SEVA", "role_name": "Data Entry Operator", "tier": 2}, # Needs computer literacy
        {"business_category": "CSC / MEE SEVA", "role_name": "Form Filler / Typist", "tier": 2},

        # 🏥 PHARMACY
        {"business_category": "PHARMACY", "role_name": "Shelf Arranger / Cleaner", "tier": 1},
        {"business_category": "PHARMACY", "role_name": "Skilled Pharmacist / Biller", "tier": 2}, # Needs prescription reading

        # ⚕️ HOSPITAL
        {"business_category": "HOSPITAL", "role_name": "Ward Boy / Attendant", "tier": 1},
        {"business_category": "HOSPITAL", "role_name": "Wheelchair Assistant", "tier": 1},
        {"business_category": "HOSPITAL", "role_name": "Receptionist / Data Entry", "tier": 2},

        # 🛍️ RETAIL SHOP & SHOPPING MALL
        {"business_category": "RETAIL SHOP", "role_name": "Store Sweeper / Cleaner", "tier": 1},
        {"business_category": "RETAIL SHOP", "role_name": "Bag Packer / Loader", "tier": 1},
        {"business_category": "RETAIL SHOP", "role_name": "Salesman / Counter Staff", "tier": 2},
        {"business_category": "RETAIL SHOP", "role_name": "Cashier", "tier": 2},
        {"business_category": "SHOPPING MALL", "role_name": "Trolley Retriever", "tier": 1},
        {"business_category": "SHOPPING MALL", "role_name": "Customer Support Desk", "tier": 2},

        # 🍽️ RESTAURANT & CLOUD KITCHEN
        {"business_category": "RESTAURANT", "role_name": "Kitchen Helper / Cleaner", "tier": 1},
        {"business_category": "RESTAURANT", "role_name": "Dishwasher", "tier": 1},
        {"business_category": "RESTAURANT", "role_name": "Service Boy / Waiter", "tier": 1},
        {"business_category": "RESTAURANT", "role_name": "Chef / Cook", "tier": 2},
        {"business_category": "RESTAURANT", "role_name": "Billing Operator", "tier": 2},
        {"business_category": "CLOUD KITCHEN", "role_name": "Packaging Helper", "tier": 1},
        {"business_category": "CLOUD KITCHEN", "role_name": "Inventory Manager", "tier": 2},

        # 🏭 WAREHOUSE & FACTORY
        {"business_category": "WAREHOUSE", "role_name": "Goods Loader / Unloader", "tier": 1},
        {"business_category": "WAREHOUSE", "role_name": "Sorting Helper", "tier": 1},
        {"business_category": "WAREHOUSE", "role_name": "Inventory Scanner", "tier": 2},
        {"business_category": "FACTORY", "role_name": "Assembly Line Helper", "tier": 1},
        {"business_category": "FACTORY", "role_name": "Machine Operator", "tier": 2},

        # 🎪 EVENT VENUE
        {"business_category": "EVENT VENUE", "role_name": "Chair / Tent Setup Crew", "tier": 1},
        {"business_category": "EVENT VENUE", "role_name": "Catering Helper / Server", "tier": 1},
        {"business_category": "EVENT VENUE", "role_name": "Ticket Checker", "tier": 2},
        {"business_category": "EVENT VENUE", "role_name": "Audio / Light Technician", "tier": 2},
        
        # 🏫 SCHOOL & COLLEGE
        {"business_category": "SCHOOL", "role_name": "Peon / Bell Ringer", "tier": 1},
        {"business_category": "SCHOOL", "role_name": "Bus Attendant", "tier": 1},
        {"business_category": "SCHOOL", "role_name": "Office Clerk", "tier": 2},
        {"business_category": "COLLEGE", "role_name": "Exam Invigilator", "tier": 2},
        {"business_category": "COLLEGE", "role_name": "Library Assistant", "tier": 2},
    ]

    for item in default_roles:
        db.add(models.RoleCatalog(**item))
    db.commit()

# Seed default catalog on startup
with SessionLocal() as db_session:
    seed_role_catalog(db_session)

app = FastAPI(title="Sethu  Platform API Version 2.3")

# --- CORS Configuration ---
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",  # Next.js frontend
        "http://localhost:8081",  # Expo Web
        "http://localhost:8086",  # Admin Expo Web
        "http://127.0.0.1:8087",  # Expo Web via loopback IP
        "http://127.0.0.1:8082",  # zonal admin (Metro Bundler)
        "http://localhost:8083",  # manager (Metro Bundler)
        "http://localhost:8084",  # merchant (Metro Bundler)
        "http://localhost:8085",
        "http://localhost:8000"  # Partner App (Metro Bundler)
    ],
    allow_origin_regex=".*", # 🔥 ADD THIS LINE: Allows mobile device IPs
    allow_credentials=True,
    allow_methods=["*"],  # Allow all HTTP methods (GET, POST, etc.)
    allow_headers=["*"], 
     # Allow all headers
)
# -------------------------

# Uploads save cheyadaniki oka folder create chestunnam
os.makedirs("static/uploads", exist_ok=True)

# ==========================================
# 🚀 B2.5-2: SECURE VIDEO STREAMING ENDPOINT
# ==========================================
@app.get("/static/uploads/{file_name}")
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

# --- Mount static directory so uploaded images (selfies, IDs, etc.) are servable ---
app.mount("/static", StaticFiles(directory="static"), name="static")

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

    async def send_personal_message(self, message: dict, user_id: int):
        # User online lo unte notification vellipothundi
        if user_id in self.active_connections:
            websocket = self.active_connections[user_id]
            await websocket.send_json(message)

manager = ConnectionManager()

# 🔥 Broadcast when a shift is taken (so other partners know it's gone)
async def broadcast_shift_taken(shift_id: int):
    message = {
        "type": "SHIFT_TAKEN",
        "shift_id": shift_id
    }
    for partner_id, ws in list(manager.active_connections.items()):
        try:
            await ws.send_json(message)
        except Exception:
            pass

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

# City-center coordinates used to verify that merchants are physically present
# in their assigned city during onboarding.
CITY_COORDINATES = {
    # Andhra Pradesh
    "Srikakulam": (18.2949, 83.8938),
    "Vizianagaram": (18.1067, 83.4116),
    "Visakhapatnam": (17.6868, 83.2185),
    "Kakinada": (16.9891, 82.2475),
    "Rajahmundry": (17.0005, 81.8040),
    "Eluru": (16.7107, 81.0952),
    "Guntur": (16.3067, 80.4365),
    "Vijayawada": (16.5062, 80.6480),
    "Nellore": (14.4426, 79.9865),
    "Kurnool": (15.8281, 78.0373),
    "Kadapa": (14.4673, 78.8242),
    "Anantapur": (14.6819, 77.6006),
    "Chittoor": (13.2172, 79.1003),
    "Tirupati": (13.6288, 79.4192),

    # Arunachal Pradesh
    "Tawang": (27.5859, 91.8594),
    "West Kameng": (27.2646, 92.4159),
    "Itanagar": (27.0844, 93.6053),
    "Lower Subansiri": (27.5486, 93.8300),
    "West Siang": (28.1667, 94.8000),
    "East Siang": (28.0667, 95.3333),
    "Upper Siang": (28.6500, 95.0500),
    "Lower Siang": (28.4667, 94.8000),
    "Lohit": (27.9167, 96.1667),
    "Anjaw": (28.0667, 96.9167),
    "Tirap": (27.0167, 95.5667),
    "Changlang": (27.1300, 95.7167),
    "Longding": (27.0000, 95.3000),

    # Assam
    "Guwahati": (26.1445, 91.7362),
    "Barpeta": (26.3223, 91.0055),
    "Bongaigaon": (26.4769, 90.5583),
    "Dhubri": (26.0173, 89.9836),
    "Tezpur": (26.6528, 92.7926),
    "Darrang": (26.4500, 92.0333),
    "Udalguri": (26.7500, 92.1000),
    "Nagaon": (26.3475, 92.6842),
    "Morigaon": (26.2500, 92.3333),
    "Karbi Anglong": (25.8333, 93.4333),
    "Jorhat": (26.7509, 94.2037),
    "Dibrugarh": (27.4728, 94.9120),
    "Tinsukia": (27.4922, 95.3550),
    "Sivasagar": (26.9850, 94.6367),
    "Silchar": (24.8333, 92.7789),
    "Karimganj": (24.8697, 92.3576),
    "Hailakandi": (24.6833, 92.5667),

    # Bihar
    "Darbhanga": (26.1542, 85.8918),
    "Madhubani": (26.3547, 86.0725),
    "Samastipur": (25.8624, 85.7794),
    "Muzaffarpur": (26.1225, 85.3906),
    "Sitamarhi": (26.5945, 85.4903),
    "Purnia": (25.7771, 87.4753),
    "Kishanganj": (26.1042, 87.9430),
    "Katihar": (25.5394, 87.5800),
    "Araria": (26.1500, 87.5167),
    "Munger": (25.3757, 86.4735),
    "Bhagalpur": (25.2445, 86.9718),
    "Banka": (24.8833, 86.9167),
    "Lakhisarai": (25.1739, 86.0917),
    "Jamui": (24.9264, 86.2236),
    "Patna": (25.5941, 85.1376),
    "Gaya": (24.7955, 84.9994),
    "Nalanda": (25.1961, 85.5236),
    "Nawada": (24.8858, 85.5386),
    "Jehanabad": (25.2131, 84.9866),
    "Ara": (25.5563, 84.6636),
    "Buxar": (25.5642, 83.9775),
    "Sasaram": (24.9500, 84.0167),
    "Kaimur": (25.0500, 83.6167),

    # Chhattisgarh
    "Raipur": (21.2514, 81.6296),
    "Durg": (21.1904, 81.2849),
    "Bhilai": (21.2093, 81.4285),
    "Rajnandgaon": (21.0974, 81.0389),
    "Bemetara": (21.7167, 81.5333),
    "Balod": (20.7333, 81.2000),
    "Jagdalpur": (19.0748, 82.0286),
    "Bijapur (Chhattisgarh)": (18.8386, 80.8531),
    "Sukma": (18.3833, 81.6667),
    "Dantewada": (18.8958, 81.3517),
    "Narayanpur": (19.7167, 81.2667),
    "Kondagaon": (19.5833, 81.6667),
    "Ambikapur": (23.1200, 83.1950),
    "Koriya": (23.2500, 82.5667),
    "Jashpur": (22.8833, 84.1333),
    "Balrampur": (23.6167, 83.6167),
    "Korba": (22.3595, 82.7501),

    # Goa
    "Panaji": (15.4909, 73.8278),
    "Mapusa": (15.5937, 73.8142),
    "Bicholim": (15.5967, 73.9483),
    "Pernem": (15.7167, 73.7967),
    "Margao": (15.2832, 73.9862),
    "Ponda": (15.4027, 74.0078),
    "Quepem": (15.2167, 74.0833),
    "Canacona": (14.9967, 74.0500),
    "Sanguem": (15.2333, 74.1667),

    # Gujarat
    "Mehsana": (23.5880, 72.3693),
    "Patan": (23.8493, 72.1266),
    "Banaskantha": (24.1722, 72.4383),
    "Sabarkantha": (23.6000, 72.9667),
    "Gandhinagar": (23.2156, 72.6369),
    "Ahmedabad": (23.0225, 72.5714),
    "Vadodara": (22.3072, 73.1812),
    "Anand": (22.5645, 72.9289),
    "Kheda": (22.6939, 72.8615),
    "Panchmahal": (22.7788, 73.6144),
    "Surat": (21.1702, 72.8311),
    "Navsari": (20.9467, 72.9520),
    "Valsad": (20.5992, 72.9342),
    "Bharuch": (21.7051, 72.9959),
    "Tapi": (21.1167, 73.3833),
    "Dang": (20.7500, 73.6833),
    "Rajkot": (22.3039, 70.8022),
    "Jamnagar": (22.4707, 70.0577),
    "Junagadh": (21.5222, 70.4577),
    "Bhavnagar": (21.7645, 72.1519),
    "Porbandar": (21.6417, 69.6293),
    "Amreli": (21.6032, 71.2172),
    "Bhuj": (23.2420, 69.6669),
    "Gandhidham": (23.0833, 70.1333),
    "Mandvi": (22.8333, 69.3500),

    # Haryana
    "Gurugram": (28.4595, 77.0266),
    "Faridabad": (28.4089, 77.3178),
    "Rewari": (28.1994, 76.6198),
    "Mahendragarh": (28.2833, 76.1500),
    "Palwal": (28.1433, 77.3260),
    "Rohtak": (28.8955, 76.6066),
    "Jhajjar": (28.6100, 76.6560),
    "Sonipat": (28.9931, 77.0151),
    "Panipat": (29.3909, 76.9635),
    "Jind": (29.3157, 76.3145),
    "Ambala": (30.3752, 76.7821),
    "Kurukshetra": (29.9695, 76.8783),
    "Kaithal": (29.8025, 76.3986),
    "Panchkula": (30.6942, 76.8606),
    "Yamunanagar": (30.1290, 77.2674),
    "Hisar": (29.1492, 75.7217),
    "Bhiwani": (28.7833, 76.1333),
    "Sirsa": (29.5321, 75.0280),
    "Fatehabad": (29.5150, 75.4520),
    "Charkhi Dadri": (28.5921, 76.2653),

    # Himachal Pradesh
    "Kangra": (32.1010, 76.2673),
    "Una": (31.4685, 76.2708),
    "Hamirpur (HP)": (31.6862, 76.5215),
    "Bilaspur (HP)": (31.3350, 76.7568),
    "Solan": (30.9045, 77.0967),
    "Shimla": (31.1048, 77.1734),
    "Mandi": (31.7079, 76.9317),
    "Sirmaur": (30.5590, 77.2960),
    "Chamba": (32.5560, 76.1260),
    "Kinnaur": (31.5500, 78.2500),
    "Lahaul and Spiti": (32.5667, 76.9833),
    "Kullu": (31.9576, 77.1095),

    # Jharkhand
    "Hazaribagh": (23.9925, 85.3637),
    "Ramgarh": (23.6300, 85.5100),
    "Bokaro": (23.6693, 86.1511),
    "Dhanbad": (23.7957, 86.4304),
    "Giridih": (24.1913, 86.3050),
    "Koderma": (24.4667, 85.6000),
    "Ranchi": (23.3441, 85.3096),
    "Khunti": (23.0714, 85.2778),
    "Gumla": (23.0500, 84.5333),
    "Simdega": (22.6167, 84.5167),
    "Lohardaga": (23.4333, 84.6833),
    "Jamshedpur": (22.8046, 86.2029),
    "West Singhbhum": (22.5500, 85.8000),
    "Saraikela-Kharsawan": (22.7000, 85.9333),
    "Dumka": (24.2676, 87.2497),
    "Deoghar": (24.4823, 86.6942),
    "Godda": (24.8267, 87.2136),
    "Sahibganj": (25.2500, 87.6333),
    "Pakur": (24.6333, 87.8500),
    "Jamtara": (23.9667, 86.8000),

    # Karnataka
    "Mangalore": (12.9141, 74.8560),
    "Udupi": (13.3409, 74.7421),
    "Uttara Kannada": (14.8000, 74.1333),
    "Shimoga": (13.9299, 75.5681),
    "Chikmagalur": (13.3161, 75.7720),
    "Kodagu": (12.4244, 75.7382),
    "Hassan": (13.0072, 76.1004),
    "Mysore": (12.2958, 76.6394),
    "Mandya": (12.5242, 76.8958),
    "Chamarajanagar": (11.9236, 76.9456),
    "Bengaluru Urban": (12.9716, 77.5946),
    "Ramanagara": (12.7217, 77.2812),
    "Tumkur": (13.3379, 77.1173),
    "Kolar": (13.1362, 78.1298),
    "Chikkaballapur": (13.4351, 77.7315),
    "Hubli-Dharwad": (15.3647, 75.1240),
    "Belgaum": (15.8497, 74.4977),
    "Bijapur (Karnataka)": (16.8302, 75.7100),
    "Gulbarga": (17.3297, 76.8343),
    "Bellary": (15.1394, 76.9214),
    "Raichur": (16.2076, 77.3463),

    # Kerala
    "Kasaragod": (12.4996, 74.9869),
    "Kannur": (11.8745, 75.3704),
    "Kozhikode": (11.2588, 75.7804),
    "Wayanad": (11.6854, 76.1320),
    "Malappuram": (11.0510, 76.0711),
    "Thrissur": (10.5276, 76.2144),
    "Palakkad": (10.7867, 76.6548),
    "Ernakulam": (9.9816, 76.2999),
    "Idukki": (9.8494, 76.9681),
    "Kottayam": (9.5916, 76.5222),
    "Alappuzha": (9.4981, 76.3388),
    "Pathanamthitta": (9.2648, 76.7870),
    "Kollam": (8.8932, 76.6141),
    "Thiruvananthapuram": (8.5241, 76.9366),

    # Madhya Pradesh
    "Indore": (22.7196, 75.8577),
    "Ujjain": (23.1765, 75.7885),
    "Dewas": (22.9676, 76.0534),
    "Ratlam": (23.3315, 75.0367),
    "Bhopal": (23.2599, 77.4126),
    "Khandwa": (21.8225, 76.3505),
    "Khargone": (21.8225, 75.6100),
    "Burhanpur": (21.3009, 76.2291),
    "Sagar": (23.8388, 78.7378),
    "Chhatarpur": (24.9180, 79.5941),
    "Tikamgarh": (24.7447, 78.8300),
    "Damoh": (23.8315, 79.4421),
    "Panna": (24.7175, 80.1815),
    "Jabalpur": (23.1815, 79.9864),
    "Narsinghpur": (22.9469, 79.1948),
    "Seoni": (22.0864, 79.5449),
    "Mandla": (22.5978, 80.3711),
    "Balaghat": (21.8064, 80.1836),
    "Rewa": (24.5362, 81.3037),
    "Satna": (24.5734, 80.8322),
    "Sidhi": (24.4167, 81.8833),
    "Singrauli": (24.1994, 82.6753),
    "Shahdol": (23.2955, 81.3572),

    # Maharashtra
    "Nagpur": (21.1458, 79.0882),
    "Amravati": (20.9374, 77.7796),
    "Akola": (20.7002, 77.0082),
    "Yavatmal": (20.3888, 78.1204),
    "Chandrapur": (19.9615, 79.2961),
    "Chhatrapati Sambhajinagar": (19.8762, 75.3433),
    "Nanded": (19.1383, 77.3210),
    "Latur": (18.4088, 76.5604),
    "Beed": (18.9894, 75.7601),
    "Parbhani": (19.2608, 76.7749),
    "Jalgaon": (21.0077, 75.5626),
    "Dhule": (20.9042, 74.7749),
    "Nandurbar": (21.3667, 74.2400),
    "Pune": (18.5204, 73.8567),
    "Satara": (17.6805, 74.0183),
    "Sangli": (16.8524, 74.5815),
    "Kolhapur": (16.7050, 74.2433),
    "Solapur": (17.6599, 75.9064),
    "Mumbai": (19.0760, 72.8777),
    "Thane": (19.2183, 72.9781),
    "Raigad": (18.6414, 72.8722),
    "Ratnagiri": (16.9902, 73.3120),
    "Sindhudurg": (16.0667, 73.6833),

    # Manipur
    "Imphal East": (24.8170, 93.9368),
    "Imphal West": (24.8170, 93.9000),
    "Thoubal": (24.6333, 94.0167),
    "Bishnupur": (24.6300, 93.7600),
    "Kakching": (24.4964, 93.9836),
    "Senapati": (25.2667, 94.0167),
    "Tamenglong": (24.9833, 93.5000),
    "Kangpokpi": (25.1975, 93.9800),
    "Ukhrul": (25.0500, 94.3667),
    "Churachandpur": (24.3333, 93.6833),
    "Chandel": (24.3300, 94.0200),
    "Noney": (24.8000, 93.5000),
    "Pherzawl": (24.2500, 93.3667),
    "Tengnoupal": (24.3333, 94.2667),

    # Meghalaya
    "Shillong": (25.5788, 91.8933),
    "West Khasi Hills": (25.5167, 91.2667),
    "Ri-Bhoi": (25.9000, 91.8833),
    "Jowai": (25.4500, 92.2000),
    "East Jaintia Hills": (25.3667, 92.3333),
    "Tura": (25.5138, 90.2029),
    "East Garo Hills": (25.4833, 90.6167),
    "South Garo Hills": (25.2167, 90.6333),
    "North Garo Hills": (25.7833, 90.5333),

    # Mizoram
    "Aizawl": (23.7271, 92.7176),
    "Kolasib": (24.2245, 92.6785),
    "Mamit": (23.9300, 92.4900),
    "Serchhip": (23.3000, 92.8500),
    "Champhai": (23.4667, 93.3333),
    "Khawzawl": (23.4333, 93.0500),
    "Lunglei": (22.8874, 92.7392),
    "Lawngtlai": (22.5333, 92.9000),
    "Saiha": (22.4833, 92.9667),

    # Nagaland
    "Mokokchung": (26.3236, 94.5153),
    "Wokha": (26.1000, 94.2667),
    "Zunheboto": (26.0000, 94.5167),
    "Longleng": (26.5000, 94.8500),
    "Kohima": (25.6751, 94.1086),
    "Dimapur": (25.9095, 93.7264),
    "Peren": (25.5167, 93.7333),
    "Tuensang": (26.2833, 94.8333),
    "Mon": (26.7500, 95.0500),
    "Kiphire": (25.7500, 94.7833),
    "Noklak": (26.1000, 94.9500),

    # Odisha
    "Bhubaneswar": (20.2961, 85.8245),
    "Cuttack": (20.4625, 85.8830),
    "Puri": (19.8135, 85.8312),
    "Jagatsinghpur": (20.2667, 86.1667),
    "Kendrapara": (20.5000, 86.4167),
    "Balasore": (21.4942, 86.9317),
    "Bhadrak": (21.0543, 86.5153),
    "Mayurbhanj": (21.9333, 86.7167),
    "Keonjhar": (21.6297, 85.5817),
    "Dhenkanal": (20.6591, 85.5983),
    "Angul": (20.8397, 85.1017),
    "Nayagarh": (20.1289, 85.0983),
    "Sambalpur": (21.4669, 83.9756),
    "Bargarh": (21.3300, 83.6200),
    "Bolangir": (20.7100, 83.4900),
    "Sundargarh": (22.1167, 84.0333),
    "Koraput": (18.8111, 82.7108),
    "Malkangiri": (18.3500, 81.9000),
    "Nabarangpur": (19.2333, 82.5500),
    "Rayagada": (19.1667, 83.4167),
    "Kalahandi": (19.9067, 83.1667),

    # Punjab
    "Amritsar": (31.6340, 74.8723),
    "Gurdaspur": (32.0410, 75.4053),
    "Tarn Taran": (31.4500, 74.9167),
    "Pathankot": (32.2643, 75.6421),
    "Ludhiana": (30.9010, 75.8573),
    "Patiala": (30.3398, 76.3869),
    "Bathinda": (30.2110, 74.9455),
    "Ferozepur": (30.9331, 74.6225),
    "Sangrur": (30.2458, 75.8421),
    "Moga": (30.8158, 75.1712),
    "Jalandhar": (31.3260, 75.5762),
    "Hoshiarpur": (31.5322, 75.9114),
    "Kapurthala": (31.3800, 75.3808),
    "Nawanshahr": (31.1250, 76.1150),

    # Rajasthan
    "Jodhpur": (26.2389, 73.0243),
    "Barmer": (25.7521, 71.3967),
    "Jaisalmer": (26.9157, 70.9083),
    "Pali": (25.7714, 73.3234),
    "Udaipur (Rajasthan)": (24.5854, 73.7125),
    "Chittorgarh": (24.8887, 74.6269),
    "Rajsamand": (25.0667, 73.8833),
    "Bhilwara": (25.3407, 74.6313),
    "Sikar": (27.6094, 75.1399),
    "Jhunjhunu": (28.1289, 75.3996),
    "Churu": (28.2917, 74.9633),
    "Jaipur": (26.9124, 75.7873),
    "Ajmer": (26.4499, 74.6399),
    "Tonk": (26.1667, 75.7833),
    "Dausa": (26.8925, 76.3315),
    "Kota": (25.2138, 75.8648),
    "Bundi": (25.4305, 75.6499),
    "Baran": (25.1000, 76.5167),
    "Jhalawar": (24.5980, 76.1630),

    # Sikkim
    "Gangtok": (27.3389, 88.6065),
    "Gyalshing": (27.2833, 88.2667),
    "Mangan": (27.5167, 88.5333),
    "Namchi": (27.1667, 88.3500),

    # Tamil Nadu
    "Chennai": (13.0827, 80.2707),
    "Tiruvallur": (13.1231, 79.9120),
    "Kanchipuram": (12.8342, 79.7036),
    "Vellore": (12.9165, 79.1325),
    "Tiruvannamalai": (12.2253, 79.0747),
    "Coimbatore": (11.0168, 76.9558),
    "Erode": (11.3410, 77.7172),
    "Salem": (11.6643, 78.1460),
    "Tiruppur": (11.1085, 77.3411),
    "Namakkal": (11.2189, 78.1677),
    "Madurai": (9.9252, 78.1198),
    "Tirunelveli": (8.7139, 77.7567),
    "Thoothukudi": (8.7642, 78.1348),
    "Virudhunagar": (9.5850, 77.9624),
    "Tenkasi": (8.9600, 77.3160),
    "Thanjavur": (10.7870, 79.1378),
    "Tiruchirappalli": (10.7905, 78.7047),
    "Nagapattinam": (10.7654, 79.8420),
    "Thiruvarur": (10.7661, 79.6345),
    "Karur": (10.9601, 78.0766),
    "The Nilgiris": (11.4102, 76.6950),
    "Dindigul": (10.3624, 77.9695),
    "Theni": (10.0104, 77.4977),

    # Telangana
    "Hyderabad": (17.3850, 78.4867),
    "Medchal": (17.6294, 78.4808),
    "Rangareddy": (17.3833, 78.3833),
    "Medak": (18.0460, 78.2696),
    "Nizamabad": (18.6725, 78.0941),
    "Karimnagar": (18.4386, 79.1288),
    "Adilabad": (19.6667, 78.5333),
    "Mahabubnagar": (16.7488, 77.9855),
    "Nagarkurnool": (16.4833, 78.3167),
    "Wanaparthy": (16.3667, 78.0667),
    "Warangal": (17.9689, 79.5941),
    "Khammam": (17.2473, 80.1514),
    "Bhadradri Kothagudem": (17.5500, 80.6167),

    # Tripura
    "Agartala": (23.8315, 91.2868),
    "Sepahijala": (23.6500, 91.3500),
    "Khowai": (24.0667, 91.6000),
    "Udaipur (Tripura)": (23.5333, 91.4833),
    "Gomati": (23.5000, 91.4667),
    "Dharmanagar": (24.3667, 92.1667),
    "Unakoti": (24.3333, 92.0000),
    "Kailashahar": (24.3283, 92.0089),

    # Uttar Pradesh
    "Meerut": (28.9845, 77.7064),
    "Ghaziabad": (28.6692, 77.4538),
    "Noida": (28.5355, 77.3910),
    "Agra": (27.1767, 78.0081),
    "Aligarh": (27.8974, 78.0880),
    "Bareilly": (28.3670, 79.4304),
    "Moradabad": (28.8386, 78.7733),
    "Rampur": (28.7983, 79.0250),
    "Pilibhit": (28.6314, 79.8050),
    "Shahjahanpur": (27.8814, 79.9080),
    "Lucknow": (26.8467, 80.9462),
    "Kanpur": (26.4499, 80.3319),
    "Unnao": (26.5464, 80.4879),
    "Sitapur": (27.5666, 80.6820),
    "Barabanki": (26.9270, 81.1830),
    "Varanasi": (25.3176, 82.9739),
    "Gorakhpur": (26.7606, 83.3732),
    "Azamgarh": (26.0685, 83.1836),
    "Ballia": (25.7565, 84.1487),
    "Jaunpur": (25.7479, 82.6825),
    "Jhansi": (25.4484, 78.5685),
    "Lalitpur": (24.6879, 78.4111),
    "Chitrakoot": (25.2000, 80.8333),
    "Banda": (25.4762, 80.3357),
    "Hamirpur (UP)": (25.9550, 80.1500),

    # Uttarakhand
    "Dehradun": (30.3165, 78.0322),
    "Haridwar": (29.9457, 78.1642),
    "Pauri": (30.1462, 78.7803),
    "Tehri": (30.3820, 78.4805),
    "Chamoli": (30.4064, 79.3200),
    "Uttarkashi": (30.7268, 78.4354),
    "Rudraprayag": (30.2846, 78.9822),
    "Haldwani": (29.2183, 79.5130),
    "Almora": (29.5892, 79.6467),
    "Udham Singh Nagar": (28.9700, 79.3980),
    "Pithoragarh": (29.5828, 80.2181),
    "Bageshwar": (29.8339, 79.7714),
    "Champawat": (29.3358, 80.0937),

    # West Bengal
    "Darjeeling": (27.0410, 88.2663),
    "Siliguri": (26.7271, 88.3953),
    "Jalpaiguri": (26.5432, 88.7286),
    "Cooch Behar": (26.3527, 89.4483),
    "Alipurduar": (26.4864, 89.5273),
    "Malda": (25.0079, 88.1417),
    "Murshidabad": (24.0965, 88.2569),
    "Uttar Dinajpur": (25.6167, 88.1167),
    "Dakshin Dinajpur": (25.2167, 88.7667),
    "Kolkata": (22.5726, 88.3639),
    "Howrah": (22.5958, 88.2636),
    "North 24 Parganas": (22.7167, 88.4667),
    "South 24 Parganas": (22.5167, 88.3333),
    "Bankura": (23.2324, 87.0708),
    "Purulia": (23.3320, 86.3616),
    "Bardhaman": (23.2324, 87.8615),
    "Birbhum": (23.9018, 87.5347),
    "Medinipur": (22.4256, 87.3200),
    "Jhargram": (22.4500, 86.9833),

    # Fallback for an unmapped city.
    "Tenali": (16.2375, 80.6475),
    "DEFAULT": (16.2375, 80.6475),
}

# --- 🚀 [v2.2.7] MIDDLEWARE: REVERSE GEOCODING ---
def _zone_for_city(city: str):
    """Finds which macro-zone a city belongs to. Returns None if it can't be matched.
    CITY_COORDINATES and ZONE_MAPPING don't always spell a city identically
    (e.g. 'Guwahati' vs 'Guwahati (Kamrup)', 'Itanagar' vs 'Papum Pare (Itanagar)'),
    so after an exact match we also try the 'Name (District)' style entries."""
    for zone_name, cities in ZONE_MAPPING.items():
        if city in cities:
            return zone_name
    c = city.lower()
    for zone_name, cities in ZONE_MAPPING.items():
        for entry in cities:
            e = entry.lower()
            if e.startswith(c + " ") or ("(" + c + ")") in e:
                return zone_name
    return None

def get_nearest_city_and_zone(lat: float, lng: float):
    # Rank every known city center by distance from the live GPS
    ranked = []
    for city, coords in CITY_COORDINATES.items():
        if city == "DEFAULT":
            continue
        ranked.append((calculate_distance(lat, lng, coords[0], coords[1]), city))
    ranked.sort()

    if not ranked:
        return "Tenali", "Coastal Andhra"

    # Closest city center to their live GPS
    nearest_city = ranked[0][1]

    # Find which macro-zone this city belongs to. If the closest city can't be
    # matched to a zone, fall back to the next-closest one that can.
    for _, city in ranked:
        target_zone = _zone_for_city(city)
        if target_zone:
            return nearest_city, target_zone

    return nearest_city, "Coastal Andhra"

@app.get("/zones")
def get_zones():
    return {"zones": list(ZONE_MAPPING.keys())}

# 🚀 ADD THIS NEW ENDPOINT
@app.get("/cities")
def get_all_cities():
    all_cities = []
    # Extract all cities from the ZONE_MAPPING dictionary
    for city_list in ZONE_MAPPING.values():
        all_cities.extend(city_list)
    
    # Remove duplicates and sort alphabetically for the frontend dropdown
    sorted_cities = sorted(list(set(all_cities)))
    return {"cities": sorted_cities}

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
def get_current_user_token(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    try:
        payload = jwt.decode(token, auth.SECRET_KEY, algorithms=[auth.ALGORITHM])
        user_id = int(payload.get("sub"))

        # 🔒 MTC-1: Verify this token matches the active session in the database
        user = db.query(models.User).filter(models.User.id == user_id).first()
        if not user or user.current_session_token != token:
            raise HTTPException(
                status_code=401,
                detail="Session expired. You logged in on another device."
            )

        return payload
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Invalid token. Please login again.")

@app.get("/")
def read_root():
    return {"message": "Welcome to Tenali Gig Platform API! The backend is live."}

# --- [v1.2-2] SUPER ADMIN AUDIT TRAIL LOGIC ---
def log_manager_action(db: Session, manager_id: int, action_type: str, target_user_id: int, target_role: str):
    log_entry = models.ManagerActionLog(
        manager_id=manager_id,
        action_type=action_type,
        target_user_id=target_user_id,
        target_role=target_role
    )
    db.add(log_entry)

@app.get("/admin/audit-logs")
def get_audit_logs(db: Session = Depends(get_db), current_user: dict = Depends(get_current_user_token)):
    if current_user.get("role") != "ADMIN":
        raise HTTPException(status_code=403, detail="Super Admin access required.")
    
    # Fetches the latest 100 actions taken by any manager across the platform
    logs = db.query(models.ManagerActionLog).order_by(models.ManagerActionLog.id.desc()).limit(100).all()
    return logs

# Database Reset Endpoint (Fresh tables with new columns)
@app.get("/reset-db")
def reset_database(db: Session = Depends(get_db)): # 🚀 FIX: Injected DB dependency
    # Idi patha tables anni delete chesi, kotha columns tho fresh ga create chesthundi
    models.Base.metadata.drop_all(bind=engine)
    models.Base.metadata.create_all(bind=engine)
    
    # 🚀 FIX: Force the catalog to re-seed immediately after wiping the tables!
    seed_role_catalog(db)
    
    return {"message": "Database reset successful! Fresh tables created and roles seeded."}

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

    # 🔒 MTC-1: Save the active session token
    user.current_session_token = access_token
    db.commit()

    return {"access_token": access_token, "token_type": "bearer"}

@app.post("/partner/register")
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

# --- PARTNER OTP AUTHENTICATION ---
# Temporary dictionary to store OTPs during development (Use Redis for production)
mock_otp_store = {}

@app.post("/partner/send-otp")
def send_partner_otp(request: schemas.OTPRequest, db: Session = Depends(get_db)):
    # 1. Check if user exists
    user = db.query(models.User).filter(models.User.phone == request.phone, models.User.role == "PARTNER").first()
    if not user:
        raise HTTPException(status_code=404, detail="Partner account not found. Please register first.")
    
    # 2. Generate a 4-digit OTP
    otp_code = str(random.randint(1000, 9999))
    
    # 3. Store it temporarily (In production, use Redis with an expiration time)
    mock_otp_store[request.phone] = otp_code
    
    # 4. Trigger WhatsApp API Here
    print(f"📲 WHATSAPP MESSAGE SENT TO {request.phone}: 'Your Tenali Gig Partner OTP is {otp_code}'")
    
    return {"message": "OTP sent successfully via WhatsApp"}

@app.post("/partner/verify-otp", response_model=schemas.Token)
def verify_partner_otp(request: schemas.OTPVerify, db: Session = Depends(get_db)):
    # 1. Verify the OTP matches
    stored_otp = mock_otp_store.get(request.phone)
    if not stored_otp or stored_otp != request.otp:
        raise HTTPException(status_code=400, detail="Invalid or expired OTP")
        
    # 2. Fetch the user
    user = db.query(models.User).filter(models.User.phone == request.phone, models.User.role == "PARTNER").first()
    if not user:
        raise HTTPException(status_code=404, detail="Partner account not found.")

    # 3. Check training/activation status
    training_status = False
    partner = db.query(models.PartnerProfile).filter(models.PartnerProfile.user_id == user.id).first()
    
    if partner:
        if partner.verification_status == "REJECTED":
            raise HTTPException(status_code=403, detail="ACCOUNT_TERMINATED")
        # 🔥 DELETED THE "HOLD" BLOCK SO THEY CAN LOG IN TO TAKE THE QUIZ
        # if partner.verification_status == "HOLD":
        #     raise HTTPException(status_code=403, detail="ACCOUNT_ON_HOLD")
        training_status = partner.is_training_completed

    # 4. Generate the JWT Access Token
    access_token = auth.create_access_token(
        data={"sub": str(user.id), "role": user.role, "training_completed": training_status}
    )

    # 🔒 MTC-1: Save the active session token
    user.current_session_token = access_token
    db.commit()

    # Clear the OTP after successful login
    del mock_otp_store[request.phone]
    
    return {"access_token": access_token, "token_type": "bearer"}

# --- 🚀 [v1.2-Bug-3] MERCHANT OTP AUTHENTICATION GATEWAY ---

@app.post("/merchant/send-otp")
def send_merchant_otp(request: schemas.OTPRequest, db: Session = Depends(get_db)):
    # 1. Gatekeeper: Verify the City Manager actually invited this number
    user = db.query(models.User).filter(models.User.phone == request.phone, models.User.role == "MERCHANT").first()
    if not user:
        raise HTTPException(
            status_code=404, 
            detail="Merchant account not found. Please contact your local City Manager for an invite link."
        )
    
    # 2. Generate and store the 4-digit OTP
    otp_code = str(random.randint(1000, 9999))
    mock_otp_store[request.phone] = otp_code
    
    # 3. Trigger WhatsApp API
    print(f"🏪 WHATSAPP MESSAGE SENT TO {request.phone}: 'Your Tenali Gig Merchant Login OTP is {otp_code}'")
    
    return {"message": "OTP sent successfully via WhatsApp"}

@app.post("/merchant/verify-otp", response_model=schemas.Token)
def verify_merchant_otp(request: schemas.OTPVerify, db: Session = Depends(get_db)):
    # 1. Check OTP validity
    stored_otp = mock_otp_store.get(request.phone)
    if not stored_otp or stored_otp != request.otp:
        raise HTTPException(status_code=400, detail="Invalid or expired OTP.")
        
    # 2. Fetch the pre-authorized user
    user = db.query(models.User).filter(models.User.phone == request.phone, models.User.role == "MERCHANT").first()
    if not user:
        raise HTTPException(status_code=404, detail="Merchant account not found.")

    # 3. Security Check: Are they suspended or terminated?
    merchant = db.query(models.MerchantProfile).filter(models.MerchantProfile.user_id == user.id).first()
    if merchant:
        if merchant.verification_status == "REJECTED":
            raise HTTPException(status_code=403, detail="ACCOUNT_TERMINATED: Your access has been revoked.")
        if merchant.verification_status == "HOLD":
            raise HTTPException(status_code=403, detail="ACCOUNT_ON_HOLD: Please clear your dues or contact your City Manager.")

    # 4. Generate the secure JWT token
    access_token = auth.create_access_token(
        data={"sub": str(user.id), "role": user.role}
    )

    # 🔒 MTC-1: Save the active session token to prevent multi-device login
    user.current_session_token = access_token
    db.commit()

    # Clean up the OTP
    del mock_otp_store[request.phone]
    
    return {"access_token": access_token, "token_type": "bearer"}

# Create User API Endpoint
@app.post("/users/", response_model=schemas.UserResponse)
def create_user(user: schemas.UserCreate, db: Session = Depends(get_db)):
    # SQL Loki kotha user ni add chesthunnam
    db_user = models.User(phone=user.phone, role=user.role)
    db.add(db_user)
    db.commit()
    db.refresh(db_user)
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

@app.patch("/users/push-token")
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

@app.get("/users/{user_id}", response_model=schemas.UserResponse)
def get_user(user_id: int, db: Session = Depends(get_db)):
    db_user = db.query(models.User).filter(models.User.id == user_id).first()
    if db_user is None:
        raise HTTPException(status_code=404, detail="User not found")
        
    return db_user

# --- 🚀 [v1.4-4] SMART ACCOUNT DELETION (FINANCIAL GATEKEEPER) ---
@app.post("/users/delete-account")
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

# ==========================================
#      DYNAMIC ROLE CATALOG (v2.2.1)
# ==========================================
@app.get("/roles/catalog", response_model=List[schemas.RoleCatalogResponse])
def get_role_catalog(category: Optional[str] = None, db: Session = Depends(get_db)):
    query = db.query(models.RoleCatalog).filter(models.RoleCatalog.is_active == True)
    if category:
        query = query.filter(models.RoleCatalog.business_category.ilike(f"%{category}%"))
    return query.order_by(models.RoleCatalog.role_name.asc()).all()

@app.post("/admin/roles/catalog", response_model=schemas.RoleCatalogResponse)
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

# 🚀 MTC-5: CLEAN DROPDOWN LIST FOR MOBILE APP
@app.get("/categories")
def get_mobile_job_categories(db: Session = Depends(get_db)):
    # Fetch only active roles
    roles = db.query(models.RoleCatalog.role_name).filter(
        models.RoleCatalog.is_active == True
    ).order_by(models.RoleCatalog.role_name.asc()).all()

    # Extract just the string names from the tuples returned by SQLAlchemy
    # This turns [('Dishwasher',), ('Stock Loader',)] into ['Dishwasher', 'Stock Loader']
    category_list = [role[0] for role in roles]

    return {"categories": category_list}

# --- RAPIDO STYLE DUAL-TIER DISPATCH RADAR (v2.2.2) ---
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

# Create Shift API Endpoint (v2.2.2 & v2.2.6: Dual-tier dispatch & Remote Override)
@app.post("/shifts/", response_model=schemas.ShiftResponse)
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

# --- 🚀 [v2.2.3] DYNAMIC BOOST ENGINE ---
@app.post("/shifts/{shift_id}/boost")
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

# ==========================================
#   🚀 MTC-12: SILENT CANCELLATION ROUTE
# ==========================================
@app.post("/shifts/{shift_id}/silent-cancel")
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

# --- 🚀 MTC-2 & MTC-11: ENHANCED STATUS POLL & ACTIVE LIFECYCLE CLOCK ---
@app.get("/shifts/{shift_id}/status")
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

# Get all shifts (LOCKED TO PARTNER'S CITY)
@app.get("/shifts/", response_model=List[schemas.ShiftResponse])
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

# Partner gig accept chesinappudu hit ayye route (WITH STRICT VALIDATION)
# --- 🚀 [v1.2-1] RAPIDO "FASTEST FINGER FIRST" DB LOCK ---
@app.post("/shifts/{shift_id}/accept")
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

@app.patch("/partner/status")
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
    default_types = ["RESTAURANT", "CLOUD KITCHEN", "SHOPPING MALL", "RETAIL SHOP", "CSC / MEE SEVA", "GROCERY STORE", "PHARMACY", "HOSPITAL", "SCHOOL", "COLLEGE", "EVENT VENUE", "WAREHOUSE", "FACTORY"]
    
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

# --- 🚀 [v1.4-5] ASYNC NOTIFICATION ENGINE ---

async def send_sms_notification(phone: str, message: str):
    """
    Placeholder for Twilio / SMS Gateway.
    In production, this will fire the actual SMS.
    """
    try:
        # NOTE: Uncomment and add credentials when Twilio SMS is live
        # client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
        # message = client.messages.create(
        #     body=message,
        #     from_=TWILIO_PHONE_NUMBER,
        #     to=f"+91{phone}"
        # )
        print(f"✉️ [SMS TO {phone}]: {message}")
    except Exception as e:
        print(f"Failed to send SMS to {phone}: {e}")

def send_expo_push_notifications(
    push_tokens: List[str],
    title: str,
    message: str,
    data: Optional[dict] = None,
):
    """Send push notifications through Expo in batches of at most 100."""
    if not push_tokens:
        return

    # 🚀 B2.5-1 FIX: The Binder Crash Shield
    # Scans the dictionary and strips out any massive Base64 strings
    # so we never exceed Android's 1MB Binder transaction limit.
    safe_data = {}
    if data:
        for k, v in data.items():
            if isinstance(v, str) and len(v) > 1024:
                # If a string is massive (e.g., a raw image), truncate it instantly
                safe_data[k] = v[:100] + "...[REDACTED_LARGE_PAYLOAD]"
            else:
                safe_data[k] = v

    headers = {
        "Accept": "application/json",
        "Accept-encoding": "gzip, deflate",
        "Content-Type": "application/json",
    }

    messages = [
        {
            "to": token,
            "sound": "default",
            "title": title,
            "body": message,
            "data": safe_data, # 🚀 Passes the sanitized, crash-proof data
        }
        for token in push_tokens
        if token.startswith("ExponentPushToken[")
    ]

    if not messages:
        return

    chunk_size = 100
    for offset in range(0, len(messages), chunk_size):
        chunk = messages[offset:offset + chunk_size]
        try:
            response = requests.post(
                "https://exp.host/--/api/v2/push/send",
                headers=headers,
                json=chunk,
                timeout=15,
            )
            response.raise_for_status()
            print(f"📡 Expo Push Response: {response.status_code} - {response.text}")
        except requests.RequestException:
            logger.exception("Expo push request failed for batch starting at token %s", offset)

async def send_status_update_alert(phone: str, role: str, status: str, notes: str = None):
    """
    Generates the appropriate message based on the user's new status.
    """
    if status == "APPROVED":
        msg = f"Great news! Your Tenali Gig {role} profile has been APPROVED. You can now access your dashboard."
    elif status == "REJECTED":
        msg = f"Update from Tenali Gig: Your {role} application was not approved. Please contact support for more details."
    elif status == "HOLD":
        msg = f"Alert: Your Tenali Gig {role} account has been temporarily SUSPENDED. Please check your app."
    elif status == "REQUIRES_CORRECTION":
        msg = f"Action Required: Your Tenali Gig {role} profile needs a fix. Note: {notes}. Please open the app to re-upload your documents."
    else:
        return # Do nothing for standard pending

    # Fire the SMS
    await send_sms_notification(phone, msg)

@app.get("/find-nearby-partners/")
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
@app.get("/partner/active-booking", response_model=schemas.ActiveBookingResponse)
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


# 1. 🔒 SECURE Check-In API Endpoint (MERCHANT ONLY)
# 1. 🔒 SECURE Geofenced Check-In API Endpoint (MERCHANT ONLY)
@app.post("/bookings/{booking_id}/check-in")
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


# 2. 🔒 SECURE Check-Out & Escrow Payout API Endpoint (MERCHANT ONLY)
@app.post("/bookings/{booking_id}/check-out")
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

# --- 🚀 [v1.1-5] POST-GIG RATING ENDPOINT ---
@app.post("/bookings/{booking_id}/rate")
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

# --- EARNINGS & WALLET API (UPGRADED FOR SPRINT 1.7) ---
@app.get("/earnings/")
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

@app.get("/earnings/orders")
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

@app.get("/partner/wallet")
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

# --- 🚀 [v1.2-5] PARTNER WALLET RECHARGE GATEWAY ---
@app.post("/partner/wallet/recharge")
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

# --- 🚀 MERCHANT WALLET & RECHARGE GATEWAY ---
@app.get("/merchant/wallet")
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

@app.post("/merchant/wallet/recharge")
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

# --- 🚀 AUTOMATED PENALTY HEALING ENDPOINTS ---
@app.post("/partner/heal")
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

@app.post("/merchant/heal")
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

# --- MANAGER DASHBOARD API ---
@app.get("/manager/dashboard-data")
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

# --- ADMIN ROUTE: SEARCH ZONAL MANAGER BY ZONE OR PHONE ---
@app.get("/admin/search-zone")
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

# --- ADMIN ROUTE: SEARCH CITY MANAGER BY ZONE ---
@app.get("/admin/search-manager")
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

@app.patch("/admin/city-managers/{manager_id}/verify")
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

# --- SUPER ADMIN MASTER DASHBOARD & FINANCIAL STATS ---
@app.get("/admin/dashboard-stats", response_model=schemas.AdminDashboardResponse)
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

# --- 🚀 SUPER ADMIN: LIVE SHIFT MONITOR ---
@app.get("/admin/shifts/active")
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

@app.post("/admin/broadcast-push")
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

# --- 🚀 [v1.3-4] ACTIVE TERRITORIES ENDPOINT ---
@app.get("/admin/active-territories")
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

# ==========================================
#      VERSION 1.6: DYNAMIC AD ENGINE
# ==========================================

@app.post("/admin/ads", response_model=schemas.CampaignResponse)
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

@app.get("/ads/active")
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

# ==========================================
#      VERSION 1.6: INCIDENT REPORTING
# ==========================================

@app.post("/incidents/report")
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

# ==========================================
#   TASK 1.6.4: ANTI-COLLUSION & CONTAINMENT
# ==========================================

# 1. Manager Route: View assigned incidents
@app.get("/manager/incidents")
def get_manager_incidents(db: Session = Depends(get_db), current_user: dict = Depends(get_current_user_token)):
    if current_user.get("role") != "MANAGER":
        raise HTTPException(status_code=403, detail="Not authorized.")
    
    manager_id = int(current_user.get("sub"))
    incidents = db.query(models.Incident).filter(
        models.Incident.manager_id == manager_id,
        models.Incident.status == "PENDING_MANAGER"
    ).order_by(models.Incident.id.desc()).all()
    
    return incidents

# 2. 🚨 THE INTERCEPTOR HOOK (Manager Action)
@app.patch("/manager/incidents/{incident_id}/action")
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

# 3. Admin Route: View Escalated & All Incidents
@app.get("/admin/incidents")
def get_all_incidents(db: Session = Depends(get_db), current_user: dict = Depends(get_current_user_token)):
    if current_user.get("role") != "ADMIN":
        raise HTTPException(status_code=403, detail="Super Admin access required.")
        
    # Fetch all incidents, but put ESCALATED_ADMIN ones at the very top
    incidents = db.query(models.Incident).order_by(
        (models.Incident.status == 'ESCALATED_ADMIN').desc(), 
        models.Incident.id.desc()
    ).all()
    
    return incidents

# 4. 🛑 ADMIN CONTAINMENT SWITCH (The Kill Switch)
@app.post("/admin/containment/freeze")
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

# --- ZONAL MANAGER ROUTE: SEARCH CITY MANAGERS ---
@app.get("/zonal-manager/search")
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
    
    log_manager_action(db, int(current_user.get("sub")), request.status, manager_id, "MANAGER")
    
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

# --- 🚀 CLOUD TELEPHONY: CITY MANAGER TO PARTNER PROXY ---
@app.post("/manager/trigger-call/{partner_id}")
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

@app.api_route("/twilio/bridge/manager/{partner_id}", methods=["GET", "POST"])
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

# ==========================================
#        CLOUD TELEPHONY (TWILIO PROXY CALLING)
# ==========================================

# ==========================================
#   🚀 MTC-11: ESCROW 3-WAY DISPUTE PROTOCOL
# ==========================================
@app.post("/bookings/{booking_id}/dispute")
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

# NOTE: This route must be registered BEFORE "/twilio/bridge/dispute/{booking_id}" below,
# otherwise "join" gets captured as a booking_id and Twilio receives a 422 error.
@app.post("/twilio/bridge/dispute/join")
@app.get("/twilio/bridge/dispute/join")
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

# --- 🚀 MTC-11: THE TWIML DISPUTE CONFERENCE BRIDGE ---
@app.post("/twilio/bridge/dispute/{booking_id}")
@app.get("/twilio/bridge/dispute/{booking_id}")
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

# --- 🚀 CLOUD TELEPHONY: TRIGGER PROXY CALL ---
@app.post("/bookings/{booking_id}/trigger-call")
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


# --- 🚀 CLOUD TELEPHONY: THE TWIML BRIDGE WEBHOOK (v2.2.8 Upgraded) ---
@app.post("/twilio/bridge/{booking_id}")
@app.get("/twilio/bridge/{booking_id}")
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

# --- 🚀 v2.2.8: TWILIO RECORDING SAVER WEBHOOK ---
@app.post("/twilio/recording-callback/{booking_id}")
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

# --- 🚀 v2.2.8: PLATFORM CHAT LEDGER ---
@app.post("/bookings/{booking_id}/chat", response_model=schemas.ChatMessageResponse)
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

@app.get("/bookings/{booking_id}/chat", response_model=List[schemas.ChatMessageResponse])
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

# ==========================================
#      VERSION 1.1: TRUST & SAFETY ENGINE
# ==========================================
@app.post("/bookings/{booking_id}/cancel")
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


# --- 🚀 [v2.2.3 & MTC-9] 300-SECOND INSTANT MATCH TIMEOUT SWEEP ---
@app.post("/admin/cron/instant-timeout")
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

# --- 🚀 [v2.2.4] SCHEDULED SHIFT EXPIRATION SWEEP ---
@app.post("/admin/cron/expired-shifts-sweep")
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

# --- 🚀 [v1.2-3] THE GHOST PARTNER TIMEOUT SWEEP ---
@app.post("/admin/cron/ghost-timeout")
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

# --- 🚀 [v2.2.5 & MTC-10] 30-MINUTE AUTO-CHECKOUT ESCROW SWEEP ---
@app.post("/admin/cron/auto-checkout")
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

# --- 🚀 [v2.2.7] PARTNER: REQUEST TRANSFER ---
@app.post("/partner/request-zone-transfer", response_model=schemas.ZoneTransferResponse)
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

# --- 🚀 [v2.2.7] ZONAL MANAGER: VIEW PENDING TRANSFERS ---
@app.get("/zonal-manager/transfers/pending")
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

# --- 🚀 [v2.2.7] ZONAL MANAGER: APPROVE TRANSFER ---
@app.patch("/zonal-manager/transfers/{transfer_id}/approve")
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