from fastapi import FastAPI, APIRouter, UploadFile, File, HTTPException
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional
import uuid
from datetime import datetime, timezone
from emergentintegrations.llm.openai import OpenAISpeechToText
from openai import AsyncOpenAI
import io
import base64

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# OpenAI clients
stt_client = OpenAISpeechToText(api_key=os.getenv("EMERGENT_LLM_KEY"))
openai_client = AsyncOpenAI(api_key=os.getenv("EMERGENT_LLM_KEY"))

# Create the main app
app = FastAPI()
api_router = APIRouter(prefix="/api")

# Models
class Device(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    type: str  # bulb, fan, ac, door
    status: bool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class DeviceControl(BaseModel):
    device_id: str
    action: str  # on, off

class VoiceCommand(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    command_text: str
    device_affected: Optional[str] = None
    action: Optional[str] = None
    success: bool
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class User(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    voice_profile: Optional[str] = None  # base64 encoded voice sample
    is_authenticated: bool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class UserCreate(BaseModel):
    name: str

# Voice processing helper
async def process_voice_command(text: str) -> dict:
    """Process voice command using GPT to extract intent"""
    try:
        response = await openai_client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a smart home assistant. Extract device name and action from user commands. Respond ONLY in JSON format with 'device' (bulb/fan/ac/door) and 'action' (on/off/open/close). If unclear, set both to null."},
                {"role": "user", "content": text}
            ],
            response_format={"type": "json_object"}
        )
        
        result = eval(response.choices[0].message.content)
        
        # Normalize actions
        action = result.get('action', '').lower()
        if action in ['open', 'unlock']:
            action = 'on'
        elif action in ['close', 'lock']:
            action = 'off'
            
        return {
            'device': result.get('device', '').lower(),
            'action': action,
            'success': True
        }
    except Exception as e:
        logging.error(f"Error processing command: {e}")
        return {'device': None, 'action': None, 'success': False}

# Routes
@api_router.get("/")
async def root():
    return {"message": "Voice Control Smart Home API"}

# User management
@api_router.post("/users", response_model=User)
async def create_user(input: UserCreate):
    user = User(name=input.name)
    doc = user.model_dump()
    doc['created_at'] = doc['created_at'].isoformat()
    await db.users.insert_one(doc)
    return user

@api_router.get("/users", response_model=List[User])
async def get_users():
    users = await db.users.find({}, {"_id": 0}).to_list(1000)
    for user in users:
        if isinstance(user.get('created_at'), str):
            user['created_at'] = datetime.fromisoformat(user['created_at'])
    return users

@api_router.post("/users/{user_id}/voice-profile")
async def upload_voice_profile(user_id: str, audio: UploadFile = File(...)):
    """Upload voice sample for authentication"""
    try:
        audio_data = await audio.read()
        encoded = base64.b64encode(audio_data).decode('utf-8')
        
        result = await db.users.update_one(
            {"id": user_id},
            {"$set": {"voice_profile": encoded, "is_authenticated": True}}
        )
        
        if result.modified_count == 0:
            raise HTTPException(status_code=404, detail="User not found")
            
        return {"success": True, "message": "Voice profile uploaded"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# Device management
@api_router.get("/devices", response_model=List[Device])
async def get_devices():
    devices = await db.devices.find({}, {"_id": 0}).to_list(1000)
    for device in devices:
        if isinstance(device.get('created_at'), str):
            device['created_at'] = datetime.fromisoformat(device['created_at'])
    return devices

@api_router.post("/devices/init")
async def init_devices():
    """Initialize default devices - idempotent operation"""
    # Check if exactly 4 devices exist
    existing_count = await db.devices.count_documents({})
    if existing_count == 4:
        return {"success": True, "message": "Devices already initialized", "count": 4}
    
    # Clear all and create fresh set
    await db.devices.delete_many({})
    
    devices = [
        Device(name="Living Room Bulb", type="bulb"),
        Device(name="Bedroom Fan", type="fan"),
        Device(name="AC Unit", type="ac"),
        Device(name="Main Door Lock", type="door")
    ]
    
    docs_to_insert = []
    for device in devices:
        doc = device.model_dump()
        doc['created_at'] = doc['created_at'].isoformat()
        docs_to_insert.append(doc)
    
    if docs_to_insert:
        await db.devices.insert_many(docs_to_insert)
    
    return {"success": True, "message": "Devices initialized", "count": len(docs_to_insert)}

@api_router.post("/devices/control")
async def control_device(control: DeviceControl):
    """Control a device"""
    new_status = control.action.lower() == "on"
    
    result = await db.devices.update_one(
        {"id": control.device_id},
        {"$set": {"status": new_status}}
    )
    
    if result.modified_count == 0:
        raise HTTPException(status_code=404, detail="Device not found")
    
    return {"success": True, "status": new_status}

# Voice command processing
@api_router.post("/voice/transcribe")
async def transcribe_voice(audio: UploadFile = File(...)):
    """Transcribe voice to text using Whisper"""
    try:
        audio_data = await audio.read()
        audio_file = io.BytesIO(audio_data)
        audio_file.name = "audio.wav"
        
        response = await stt_client.transcribe(
            file=audio_file,
            model="whisper-1",
            response_format="json"
        )
        
        return {"success": True, "text": response.text}
    except Exception as e:
        logging.error(f"Transcription error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@api_router.post("/voice/command")
async def process_voice_command_endpoint(user_id: str, audio: UploadFile = File(...)):
    """Process voice command with authentication"""
    try:
        # Check if user exists and is authenticated
        user = await db.users.find_one({"id": user_id}, {"_id": 0})
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        
        if not user.get('is_authenticated'):
            raise HTTPException(status_code=403, detail="Voice profile not set up")
        
        # Transcribe audio
        audio_data = await audio.read()
        audio_file = io.BytesIO(audio_data)
        audio_file.name = "audio.wav"
        
        response = await stt_client.transcribe(
            file=audio_file,
            model="whisper-1",
            response_format="json"
        )
        
        command_text = response.text
        
        # Process command
        result = await process_voice_command(command_text)
        
        if result['success'] and result['device'] and result['action']:
            # Find device by type
            device = await db.devices.find_one({"type": result['device']}, {"_id": 0})
            
            if device:
                # Update device status
                new_status = result['action'] == 'on'
                await db.devices.update_one(
                    {"id": device['id']},
                    {"$set": {"status": new_status}}
                )
                
                # Log command
                command = VoiceCommand(
                    user_id=user_id,
                    command_text=command_text,
                    device_affected=device['id'],
                    action=result['action'],
                    success=True
                )
                cmd_doc = command.model_dump()
                cmd_doc['timestamp'] = cmd_doc['timestamp'].isoformat()
                await db.commands.insert_one(cmd_doc)
                
                return {
                    "success": True,
                    "command": command_text,
                    "device": device['name'],
                    "action": result['action'],
                    "new_status": new_status
                }
        
        # Log failed command
        command = VoiceCommand(
            user_id=user_id,
            command_text=command_text,
            success=False
        )
        cmd_doc = command.model_dump()
        cmd_doc['timestamp'] = cmd_doc['timestamp'].isoformat()
        await db.commands.insert_one(cmd_doc)
        
        return {
            "success": False,
            "command": command_text,
            "message": "Could not understand command"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logging.error(f"Command processing error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@api_router.get("/commands", response_model=List[VoiceCommand])
async def get_commands():
    """Get command history"""
    commands = await db.commands.find({}, {"_id": 0}).sort("timestamp", -1).to_list(100)
    for cmd in commands:
        if isinstance(cmd.get('timestamp'), str):
            cmd['timestamp'] = datetime.fromisoformat(cmd['timestamp'])
    return commands

# ESP32 simulation
@api_router.get("/esp32/status")
async def esp32_status():
    """Get ESP32 connection status and device states"""
    devices = await db.devices.find({}, {"_id": 0}).to_list(1000)
    return {
        "connected": True,
        "wifi_strength": 85,
        "devices": devices
    }

# Include router
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
