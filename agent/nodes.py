import base64
import os
import json
import httpx
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv
from google import genai
from google.genai import types
from agent.state import ParkingState

load_dotenv()

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
url = "https://routes.googleapis.com/directions/v2:computeRoutes"

def scan_receipt(state: ParkingState) -> ParkingState:
    try:
        image_bytes = base64.b64decode(state.image_base64)
        prompt = 'Extract the parking entry time from this receipt. Return ONLY valid JSON, no markdown, no explanation: {"hour": 9, "minute": 30}'
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=[
                types.Part.from_bytes(data=image_bytes, mime_type="image/jpeg"),
                prompt
            ]
        )
        raw = response.text.strip()
        data = json.loads(raw)
        h = data["hour"]
        m = data["minute"]
        entry_time = datetime.now().replace(hour=h, minute=m, second=0, microsecond=0)
        if entry_time > datetime.now():
            entry_time = entry_time - timedelta(days=1)
        deadline = entry_time + timedelta(hours=12)
        return state.model_copy(update={
            "entry_time": entry_time,
            "deadline": deadline,
        })
    except Exception as e:
        return state.model_copy(update={"error": f"scan_receipt failed: {e}"})

def fetch_metro_step(departure_time: datetime) -> dict | None:
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": os.getenv("GOOGLE_MAPS_API_KEY"),
        "X-Goog-FieldMask": "routes.legs.steps.transitDetails,routes.legs.duration"
    }
    body = {
        "origin": {"location": {"latLng": {"latitude": 17.4239, "longitude": 78.3310}}},
        "destination": {"location": {"latLng": {"latitude": 17.4376, "longitude": 78.5439}}},
        "travelMode": "TRANSIT",
        "transitPreferences": {"allowedTravelModes": ["SUBWAY"]},
        "departureTime": departure_time.strftime("%Y-%m-%dT%H:%M:%SZ")
    }
    response = httpx.post(url, headers=headers, json=body)
    data = response.json()
    steps = data["routes"][0]["legs"][0]["steps"]
    for step in steps:
        if step.get("transitDetails"):
            vehicle_type = step["transitDetails"]["transitLine"]["vehicle"]["type"]
            if vehicle_type == "SUBWAY":
                return step
    return None


def get_next_train(state: ParkingState) -> ParkingState:
    if state.error or not state.deadline:
        return state
    try:
        max_board = (state.deadline - timedelta(minutes=state.buffer_minutes)).replace(tzinfo=timezone.utc)
        candidates = []
        for offset in [30, 15, 0]:
            dept_time = max_board - timedelta(minutes=offset)
            step = fetch_metro_step(dept_time)
            if step:
                candidates.append(step)

        valid = [
            c for c in candidates
            if datetime.fromisoformat(c["transitDetails"]["stopDetails"]["departureTime"]) <= max_board
        ]
        if not valid:
            return state

        best = max(valid, key=lambda c: c["transitDetails"]["stopDetails"]["departureTime"])

        departs = datetime.fromisoformat(best["transitDetails"]["stopDetails"]["departureTime"])
        arrives = datetime.fromisoformat(best["transitDetails"]["stopDetails"]["arrivalTime"])
        line    = best["transitDetails"]["transitLine"]["nameShort"]
        journey = int((arrives - departs).total_seconds() / 60)

        return state.model_copy(update={
            "must_board_train": departs,
            "journey_minutes": journey,
            "metro_line": line,
            "max_board_train_time": max_board,
        })
    except Exception as e:
        return state.model_copy(update={"error": f"get_next_train failed: {e}"})


def calculate_schedule(state: ParkingState) -> ParkingState:
    if state.error or not state.must_board_train:
        return state
    try:
        must_finish_gym = state.must_board_train - timedelta(minutes=20)
        must_finish_work = must_finish_gym - timedelta(minutes=90)
        return state.model_copy(update={
            "must_finish_work": must_finish_work,
            "must_finish_gym": must_finish_gym,
        })
    except Exception as e:
        return state.model_copy(update={"error": f"calculate_schedule failed: {e}"})