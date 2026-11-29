from sqlalchemy.orm import Session

import models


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
