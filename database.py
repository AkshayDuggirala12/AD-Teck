from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker

# This is the exact key to connect to your isolated startup database
SQLALCHEMY_DATABASE_URL = "postgresql://postgres:Akshay#1012@localhost:5444/tenali_gig_db"

# Create the SQLAlchemy Engine
engine = create_engine(SQLALCHEMY_DATABASE_URL)

# Create a SessionLocal class for database sessions
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Base class to create database models later
Base = declarative_base()