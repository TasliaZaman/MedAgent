from openai import OpenAI
from sqlalchemy.orm import Session
from typing import List
from ..models import ConversationHistory, Patient, PatientRecord
import os
from dotenv import load_dotenv

load_dotenv()

DEFAULT_LLM_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o")
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

def get_patient_context(db: Session, patient_id: int, limit: int = 10) -> str:
    recent_conversations = db.query(ConversationHistory).filter(
        ConversationHistory.patient_id == patient_id
    ).order_by(ConversationHistory.timestamp.desc()).limit(limit).all()

    if not recent_conversations:
        return ""

    context = "Previous conversation history:\n"
    for conv in reversed(recent_conversations):
        context += f"Patient: {conv.message}\n"
        context += f"Assistant: {conv.response}\n\n"

    return context

def get_patient_medical_records(db: Session, patient_id: int, limit: int = 5) -> str:
    """Get recent patient medical records for AI context"""
    recent_records = db.query(PatientRecord).filter(
        PatientRecord.patient_id == patient_id
    ).order_by(PatientRecord.visit_date.desc()).limit(limit).all()

    if not recent_records:
        return ""

    records_context = "Medical Records:\n"
    for record in reversed(recent_records):
        records_context += f"\n--- Visit on {record.visit_date.strftime('%Y-%m-%d %H:%M')} ---\n"
        
        if record.chief_complaint:
            records_context += f"Chief Complaint: {record.chief_complaint}\n"
        if record.diagnosis:
            records_context += f"Diagnosis: {record.diagnosis}\n"
        if record.treatment:
            records_context += f"Treatment: {record.treatment}\n"
        if record.vital_signs:
            records_context += f"Vital Signs: {record.vital_signs}\n"
        if record.prescriptions:
            records_context += f"Prescriptions: {record.prescriptions}\n"
        if record.lab_results:
            records_context += f"Lab Results: {record.lab_results}\n"
        if record.notes:
            records_context += f"Notes: {record.notes}\n"
    
    return records_context

def get_medical_response(message: str, patient: Patient, db: Session, image_path: str = None) -> str:
    patient_info = f"""
Patient Information:
- Name: {patient.name}
- Age: {patient.age}
- Medical Condition: {patient.condition or 'Not specified'}
- Height: {patient.height or 'Not specified'}
"""

    # Get conversation history
    context = get_patient_context(db, patient.id)
    
    # Get medical records including prescriptions
    medical_records = get_patient_medical_records(db, patient.id)

    system_prompt = f"""You are a compassionate and knowledgeable medical assistant AI. Reply in crisp, patient-friendly bullet points with bolded headings, and keep paragraphs short. Avoid long walls of text.

{patient_info}

{medical_records}

{context}

Guidelines:
1) Be empathetic and supportive.
2) Use bullets; bold key terms at the start of each bullet.
3) Reference the patient's history and prescriptions when relevant.
4) Encourage professional care for serious symptoms.
5) Keep responses concise and readable.
6) If an image is provided, analyze it carefully and provide relevant medical insights.
7) Always remind them to follow their doctor's instructions and that you are not a replacement for professional medical advice.
"""

    try:
        # If image is provided, use vision model
        if image_path and os.path.exists(image_path):
            import base64
            
            # Read and encode image
            with open(image_path, "rb") as image_file:
                base64_image = base64.b64encode(image_file.read()).decode('utf-8')
            
            response = client.chat.completions.create(
                model=DEFAULT_LLM_MODEL,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": message},
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:image/jpeg;base64,{base64_image}"
                                }
                            }
                        ]
                    }
                ],
                max_tokens=500,
                temperature=0.7
            )
        else:
            # Text-only response
            response = client.chat.completions.create(
                model=DEFAULT_LLM_MODEL,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": message}
                ],
                max_tokens=500,
                temperature=0.7
            )

        return response.choices[0].message.content

    except Exception as e:
        return f"I apologize, but I'm having trouble processing your request right now. Please try again in a moment. Error: {str(e)}"
