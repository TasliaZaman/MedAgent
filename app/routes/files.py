from fastapi import APIRouter, UploadFile, File, HTTPException, Depends
from sqlalchemy.orm import Session
from ..database import get_db
from ..auth import get_current_patient
from ..models import Patient
from fastapi.responses import FileResponse
import shutil
import os
import uuid
from datetime import datetime

router = APIRouter()

# Use an absolute uploads directory under backend/uploads
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

@router.post("/upload")
async def upload_file(
    file: UploadFile = File(...),
    current_patient: Patient = Depends(get_current_patient),
    db: Session = Depends(get_db)
):
    try:
        # Generate unique, safe filename
        original_name = file.filename or "upload"
        file_extension = os.path.splitext(original_name)[1]
        safe_prefix = current_patient.unique_patient_id or "patient"
        unique_filename = f"{safe_prefix}_{uuid.uuid4()}{file_extension}"
        file_path = os.path.join(UPLOAD_DIR, unique_filename)

        # Read and persist the uploaded bytes (avoids issues with closed file handles)
        contents = await file.read()
        with open(file_path, "wb") as buffer:
            buffer.write(contents)

        # Get absolute path for AI analysis
        absolute_path = os.path.abspath(file_path)
            
        # Return file info
        return {
            "filename": file.filename,
            "stored_filename": unique_filename,
            "file_path": absolute_path,
            "content_type": file.content_type,
            "uploaded_at": datetime.now().isoformat()
        }
    except Exception as e:
        # Give the exact reason to the client for debugging
        raise HTTPException(status_code=500, detail=f"File upload failed: {type(e).__name__}: {str(e)}")


@router.get("/view")
async def view_file(path: str):
    """
    Serve an uploaded file safely from the uploads folder.
    """
    abs_path = os.path.abspath(path)
    # Only allow serving files from the uploads directory
    if not abs_path.startswith(os.path.abspath(UPLOAD_DIR)):
        raise HTTPException(status_code=400, detail="Invalid file path")

    if not os.path.exists(abs_path):
        raise HTTPException(status_code=404, detail="File not found")

    return FileResponse(abs_path)
