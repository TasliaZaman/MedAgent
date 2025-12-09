# app/main.py

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import models
from .database import engine
from .routes import patients, chat, doctors, records, appointments, files, conversations
# If you later fix LiveKit, you can import voice routes like this:
# from .routes import voice

# ---------- CREATE TABLES ----------
models.Base.metadata.create_all(bind=engine)

# ---------- APP INSTANCE ----------
app = FastAPI(
    title="Medical Agent",
    description="Medical chatbot + patient records + doctor feedback",
    version="1.0.0",
)

# ---------- CORS (FOR REACT FRONTEND) ----------
origins = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------- INCLUDE ROUTES ----------
# ---------- INCLUDE ROUTES ----------
# Patients: /api/register, /api/login, /api/profile
app.include_router(patients.router, prefix="/api", tags=["Patients"])

# Doctors: /api/doctors/register, /api/doctors/login, etc.
app.include_router(doctors.router, prefix="/api/doctors", tags=["Doctors"])

# Chat: /api/chat/...
app.include_router(chat.router, prefix="/api", tags=["Chat"])

# Conversations: /api/conversations/...
app.include_router(conversations.router, prefix="/api/conversations", tags=["Conversations"])

# Records: /api/records/...
app.include_router(records.router, prefix="/api", tags=["Records"])

# Appointments: /api/appointments/...
app.include_router(appointments.router, prefix="/api", tags=["Appointments"])

# Files: /api/files/upload
app.include_router(files.router, prefix="/api/files", tags=["Files"])

# If you enable voice later:
# app.include_router(voice.router)


# ---------- ROOT ENDPOINT ----------
@app.get("/")
def read_root():
    return {
        "message": "Medical Agent backend is running",
        "docs": "/docs",
        "redoc": "/redoc",
    }

    
