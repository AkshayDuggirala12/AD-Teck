from sqlalchemy import Column, Integer, String, Boolean, Numeric, ForeignKey, DateTime
from sqlalchemy.sql import func
from database import Base

# 1. Users Table
class User(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    phone = Column(String(15), unique=True, nullable=False)
    role = Column(String(20), nullable=False) # 'MERCHANT', 'PARTNER', 'ADMIN'
    zone = Column(String, default="TENALI", index=True)
    created_at = Column(DateTime, server_default=func.now())

# 2. Partner Profiles Table
class PartnerProfile(Base):
    __tablename__ = "partner_profiles"

    user_id = Column(Integer, primary_key=True, index=True)

    # Personal & Contact Info
    full_name = Column(String(100), nullable=True)
    email = Column(String(255), nullable=True)
    mobile = Column(String(15), nullable=True)
    city = Column(String(100), nullable=True)

    # Aadhaar Details
    aadhaar_no = Column(String(12), nullable=True)
    aadhaar_front_image = Column(String, nullable=True)
    aadhaar_back_image = Column(String, nullable=True)

    # Student Details
    is_student = Column(Boolean, default=False)
    college_name = Column(String(150), nullable=True)
    college_id_image = Column(String, nullable=True)

    # Verification & Status
    is_verified = Column(Boolean, default=False)
    verification_status = Column(String(50), default="PENDING")
    is_training_completed = Column(Boolean, default=False)

    # App Operations
    is_online = Column(Boolean, default=False)
    rating_avg = Column(Numeric(2, 1), default=0.0)
    lat = Column(Numeric(10, 8), nullable=True)
    lng = Column(Numeric(11, 8), nullable=True)


# 3. Shifts Table
class Shift(Base):
    __tablename__ = "shifts"
    
    id = Column(Integer, primary_key=True, index=True)
    merchant_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"))
    role_category = Column(String(50))
    pay_rate = Column(Numeric(10, 2))
    start_time = Column(DateTime)
    end_time = Column(DateTime)
    status = Column(String(20), default="OPEN")
    is_campus_only = Column(Boolean, default=False)
    target_college = Column(String(100), nullable=True)
    zone = Column(String, default="TENALI", index=True)
    
    # KOTHA COLUMNS (Gig acceptance kosam):
    partner_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)  # Gig evaru theeskunnaro valla ID

# 4. Shift Bookings Table
class ShiftBooking(Base):
    __tablename__ = "shift_bookings"
    
    id = Column(Integer, primary_key=True, index=True)
    shift_id = Column(Integer, ForeignKey("shifts.id", ondelete="CASCADE"))
    partner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"))
    check_in_time = Column(DateTime)
    check_out_time = Column(DateTime)
    payout_status = Column(String(20), default="PENDING")

# 5. Transactions Table
class Transaction(Base):
    __tablename__ = "transactions"
    
    id = Column(Integer, primary_key=True, index=True)
    booking_id = Column(Integer, ForeignKey("shift_bookings.id"))
    total_amount = Column(Numeric(10, 2))
    platform_commission = Column(Numeric(10, 2))
    partner_payout = Column(Numeric(10, 2))
    utr_no = Column(String(100))

# 6. Merchant Profiles Table
class MerchantProfile(Base):
    __tablename__ = "merchant_profiles"
    
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    business_name = Column(String(150))
    address = Column(String(255))

    
    # --- KOTHA COLUMNS ---
    business_type = Column(String(50)) # e.g., CLOTHING, RESTAURANT, DAIRY, EDUCATION
    shop_size = Column(String(50), nullable=True) # e.g., "1000 sqft"
    
    # Document Links (Server lo save ayyaka vache path ikkada untundi)
    shop_license_url = Column(String(255), nullable=True)
    labor_license_url = Column(String(255), nullable=True)

