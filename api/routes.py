from fastapi import APIRouter, UploadFile, File, Form, Depends, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from db.session import get_db
from db.models import ParkingSession
from agent.graph import parking_agent
from agent.state import ParkingState
import base64, json
import pytz

IST = pytz.timezone("Asia/Kolkata")

router = APIRouter()

async def run_agent(session_id: str, img_b64: str, db: AsyncSession):
    # 1. invoke agent
    initial = ParkingState(session_id=session_id, image_base64=img_b64)
    result = parking_agent.invoke(initial)

    # 2. save results to DB
    async with db.begin():
        row = await db.get(ParkingSession, session_id)
        row.entry_time = to_ist(result.get("entry_time"))
        row.deadline = to_ist(result.get("deadline"))
        row.must_board_train = to_ist(result.get("must_board_train"))
        row.must_finish_gym = to_ist(result.get("must_finish_gym"))
        row.must_finish_work = to_ist(result.get("must_finish_work"))
        row.metro_line       = result.get("metro_line")
        row.journey_minutes  = result.get("journey_minutes")
        row.agent_status     = "error" if result.get("error") else "done"
        row.error_message    = result.get("error")
        row.notification_message = result.get("notification_message")

@router.post("/sessions")
async def create_session(
    background_tasks: BackgroundTasks,
    image: UploadFile = File(...),
    subscription: str = Form(...),
    db: AsyncSession = Depends(get_db),
):
    img_bytes = await image.read()
    img_b64   = base64.b64encode(img_bytes).decode()

    session = ParkingSession(
        push_subscription=json.loads(subscription),
        agent_status="pending",
    )
    async with db.begin():
        db.add(session)

    # kick off agent in background
    background_tasks.add_task(run_agent, session.id, img_b64, db)

    return {"session_id": session.id, "status": "pending"}

@router.get("/sessions/{session_id}")
async def get_session(session_id: str, db: AsyncSession = Depends(get_db)):
    row = await db.get(ParkingSession, session_id)
    if not row:
        return {"error": "not found"}

    def fmt(dt):
        if not dt:
            return "?"
        if dt.tzinfo:
            dt = dt.astimezone(IST)
        return dt.strftime("%I:%M %p")

    return {
        "status":          row.agent_status,
        "entry_time":      fmt(row.entry_time),
        "deadline":        fmt(row.deadline),
        "must_board_train": fmt(row.must_board_train),
        "must_finish_gym": fmt(row.must_finish_gym),
        "must_finish_work": fmt(row.must_finish_work),
        "metro_line":      row.metro_line,
        "error":           row.error_message,
        "notification_message": row.notification_message
    }

def to_ist(dt):
    if dt is None:
        return None
    return dt.astimezone(IST)