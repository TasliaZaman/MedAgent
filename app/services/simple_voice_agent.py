import asyncio
import logging
import os
from livekit.agents import AutoSubscribe, JobContext, WorkerOptions, cli, llm
from livekit import rtc
from livekit.agents.voice import Agent, AgentSession
from livekit.agents.voice.events import *
from livekit.plugins import openai, silero
from dotenv import load_dotenv
from sqlalchemy.orm import Session
from ..database import SessionLocal
from ..models import Patient, ConversationHistory

load_dotenv()

LLM_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o")

logger = logging.getLogger("medical-voice-agent")
logger.setLevel(logging.INFO)

# Medical assistant instructions
MEDICAL_INSTRUCTIONS = """You are a compassionate and knowledgeable medical assistant AI.
You provide helpful, empathetic, and informative responses to patients' health-related questions and concerns.

Guidelines:
1. Be empathetic and supportive in your responses
2. Provide helpful medical information while emphasizing that you're not a replacement for professional medical advice
3. If the patient asks about serious symptoms, encourage them to seek professional medical help
4. Keep responses conversational and caring
5. Ask follow-up questions to better understand their concerns
6. Keep responses concise but informative (≤ 3 short sentences)
7. Reply in a natural, conversational tone as if speaking to someone in person

Always remember: You are an AI assistant providing general health information. For serious medical concerns, always encourage consulting with healthcare professionals."""

class MedicalAssistant(Agent):
    def __init__(self, patient_context: str = "", patient_id: int = None, session_id: str = None) -> None:
        # Combine medical instructions with patient context
        full_instructions = MEDICAL_INSTRUCTIONS
        if patient_context:
            full_instructions += f"\n\nPatient Context:\n{patient_context}"

        self.patient_id = patient_id
        self.session_id = session_id
        super().__init__(instructions=full_instructions)

def get_patient_context(participant_identity: str) -> str:
    """Get patient information and recent conversation history."""
    try:
        logger.info(f"Loading patient context for participant: {participant_identity}")

        # Extract patient ID from participant identity (format: patient_123456)
        if not participant_identity.startswith("patient_"):
            logger.warning(f"Invalid participant identity format: {participant_identity}")
            return ""

        unique_patient_id = participant_identity.replace("patient_", "")
        logger.info(f"Extracted unique_patient_id: {unique_patient_id}")

        db = SessionLocal()
        try:
            # Get patient information
            patient = db.query(Patient).filter(Patient.unique_patient_id == unique_patient_id).first()
            if not patient:
                logger.warning(f"No patient found with unique_patient_id: {unique_patient_id}")
                # Let's also check what patients exist
                all_patients = db.query(Patient).all()
                logger.info(f"Available patients: {[p.unique_patient_id for p in all_patients]}")
                return ""

            logger.info(f"Found patient: {patient.name}")

            context = f"Patient Name: {patient.name}\n"
            context += f"Age: {patient.age}\n"
            if patient.condition:
                context += f"Primary Condition: {patient.condition}\n"
            if patient.height:
                context += f"Height: {patient.height}\n"

            # Get recent conversation history (last 10 messages)
            recent_conversations = (
                db.query(ConversationHistory)
                .filter(ConversationHistory.patient_id == patient.id)
                .order_by(ConversationHistory.timestamp.desc())
                .limit(10)
                .all()
            )

            if recent_conversations:
                context += "\nRecent Conversation History:\n"
                # Reverse to show chronological order
                for conv in reversed(recent_conversations):
                    context += f"- {conv.message[:100]}{'...' if len(conv.message) > 100 else ''}\n"
                    if conv.response:
                        context += f"  Response: {conv.response[:100]}{'...' if len(conv.response) > 100 else ''}\n"
            else:
                logger.info("No recent conversations found")

            logger.info(f"Patient context loaded successfully. Context length: {len(context)} characters")
            logger.debug(f"Context content:\n{context}")
            return context

        finally:
            db.close()

    except Exception as e:
        logger.error(f"Error getting patient context: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return ""

def get_patient_id_from_identity(participant_identity: str) -> int:
    """Extract patient database ID from participant identity."""
    try:
        if not participant_identity.startswith("patient_"):
            return None

        unique_patient_id = participant_identity.replace("patient_", "")
        db = SessionLocal()
        try:
            patient = db.query(Patient).filter(Patient.unique_patient_id == unique_patient_id).first()
            return patient.id if patient else None
        finally:
            db.close()
    except Exception as e:
        logger.error(f"Error getting patient ID: {e}")
        return None

def save_voice_conversation(patient_id: int, session_id: str, user_message: str, agent_response: str):
    """Save voice conversation to database."""
    try:
        db = SessionLocal()
        try:
            conversation = ConversationHistory(
                patient_id=patient_id,
                session_id=session_id,
                message=user_message,
                response=agent_response,
                message_type="voice"
            )
            db.add(conversation)
            db.commit()
            logger.info(f"Saved voice conversation for patient {patient_id}")
        finally:
            db.close()
    except Exception as e:
        logger.error(f"Error saving voice conversation: {e}")

async def entrypoint(ctx: JobContext):
    logger.info("Starting Medical Voice Agent")

    # Connect to the room
    await ctx.connect(auto_subscribe=AutoSubscribe.AUDIO_ONLY)
    logger.info("Connected to LiveKit room")

    # Wait for the first participant to join
    participant = await ctx.wait_for_participant()
    logger.info(f"Participant {participant.identity} joined the room")

    try:
        # Get patient context and ID for personalization
        patient_context = get_patient_context(participant.identity)
        patient_id = get_patient_id_from_identity(participant.identity)
        session_id = f"voice_session_{participant.identity}_{ctx.room.name}"

        if patient_context and patient_id:
            logger.info(f"Patient context loaded successfully for patient ID: {patient_id}")
        else:
            logger.warning("No patient context found - using generic assistant")

        # Create an agent session with all components
        session = AgentSession(
            stt=openai.STT(),       # Speech-to-Text
            llm=openai.LLM(         # Large Language Model
                model=LLM_MODEL,
                temperature=0.7,
            ),
            tts=openai.TTS(         # Text-to-Speech
                voice="alloy"
            ),
            vad=silero.VAD.load(),  # Voice Activity Detection
        )

        logger.info("Voice agent session initialized")

        # Create medical assistant with patient context and IDs
        medical_assistant = MedicalAssistant(
            patient_context=patient_context,
            patient_id=patient_id,
            session_id=session_id
        )

        # Add event handlers for conversation tracking
        @session.on("user_input_transcribed")
        def on_user_input(event):
            async def handle_user_input():
                try:
                    if event.is_final and event.transcript.strip():
                        user_message = event.transcript
                        logger.info(f"User said (final): {user_message}")
                        if patient_id:
                            # Store the user message temporarily for when we get the agent response
                            session._last_user_message = user_message
                except Exception as e:
                    logger.error(f"Error handling user input: {e}")

            asyncio.create_task(handle_user_input())

        @session.on("conversation_item_added")
        def on_conversation_item(event):
            async def handle_conversation_item():
                try:
                    if event.item.role == "assistant" and event.item.text_content:
                        agent_message = event.item.text_content
                        logger.info(f"Agent said: {agent_message}")
                        if patient_id and agent_message.strip():
                            # Get the last user message
                            user_message = getattr(session, '_last_user_message', '')
                            if user_message:
                                # Save the conversation pair
                                save_voice_conversation(patient_id, session_id, user_message, agent_message)
                                # Clear the stored user message
                                session._last_user_message = None
                except Exception as e:
                    logger.error(f"Error handling conversation item: {e}")

            asyncio.create_task(handle_conversation_item())

        # Start the session with our medical assistant agent
        await session.start(
            room=ctx.room,
            agent=medical_assistant,
        )

        # Enable chat publishing
        chat = rtc.ChatManager(ctx.room)

        async def answer_from_text(text: str):
            """Helper to send text response to chat"""
            await chat.send_message(text)

        @session.on("agent_speech_committed")
        def on_agent_speech_committed(msg: llm.ChatContext):
            # Log the speech
            pass

        @session.on("agent_speech_stopped")
        def on_agent_speech_stopped(msg: llm.ChatContext):
            # Send the text to the chat when speech stops (or starts, depending on preference)
            # For better UX, we can try to send it as it's generated or after
            pass
            
        # We need to hook into the LLM stream to get the text and send it to chat
        # The standard AgentSession doesn't make this super easy for text-only output alongside voice
        # But we can use the conversation item added event we already have!
        
        @session.on("conversation_item_added")
        def on_conversation_item_for_chat(event):
            async def handle_chat_item():
                if event.item.role == "assistant" and event.item.text_content:
                    # Send to LiveKit Chat
                    await chat.send_message(event.item.text_content)
            
            asyncio.create_task(handle_chat_item())

        logger.info("Voice agent running with conversation tracking enabled")

        logger.info(f"Medical voice agent session started for participant: {participant.identity}")

        # Generate personalized initial greeting
        if patient_context and "Patient Name:" in patient_context:
            greeting_instruction = "Greet the patient by name warmly and reference their condition if appropriate. Ask how they're feeling today and how you can help."
        else:
            greeting_instruction = "Greet the user warmly and introduce yourself as their AI medical assistant. Ask how you can help with their health questions today."

        greeting_response = await session.generate_reply(
            instructions=greeting_instruction
        )

        # Save the initial greeting as a conversation entry
        if patient_id:
            save_voice_conversation(patient_id, session_id, "[Session started - Initial connection]", greeting_response or "Hello! I'm your AI medical assistant. How can I help you today?")

        logger.info("Initial greeting generated and saved")
        logger.info("Medical voice agent is now active and listening...")

    except Exception as e:
        logger.error(f"Error initializing voice agent: {e}")
        import traceback
        logger.error(traceback.format_exc())
        raise

if __name__ == "__main__":
    cli.run_app(WorkerOptions(entrypoint_fnc=entrypoint))
