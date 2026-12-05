from dotenv import load_dotenv

load_dotenv()

import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

import models
from app.core.database import SessionLocal, engine
from app.core.seed import seed_role_catalog
from app.routers.admin import router as admin_router
from app.routers.auth import router as auth_router
from app.routers.communications import router as communications_router
from app.routers.management import router as management_router
from app.routers.merchants import router as merchants_router
from app.routers.partners import router as partners_router
from app.routers.platform import router as platform_router

models.Base.metadata.create_all(bind=engine)

with SessionLocal() as db_session:
    seed_role_catalog(db_session)

app = FastAPI(title="Sethu  Platform API Version 2.3")
app.include_router(auth_router)
app.include_router(partners_router)
app.include_router(merchants_router)
app.include_router(platform_router)
app.include_router(admin_router)
app.include_router(management_router)
app.include_router(communications_router)

ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "ALLOWED_ORIGINS",
        "http://localhost:3000,http://localhost:8081,http://localhost:8082,"
        "http://localhost:8083,http://localhost:8084,http://localhost:8085,"
        "http://localhost:8086,http://localhost:8000,http://127.0.0.1:8082,"
        "http://127.0.0.1:8087,http://100.85.124.71:3000",
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

os.makedirs("static/uploads", exist_ok=True)
app.mount("/static", StaticFiles(directory="static"), name="static")
