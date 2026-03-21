import base64
import logging
import os
import json
import httpx
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv
from google import genai
from google.genai import types
from agent.state import ParkingState
import pytz

load_dotenv()

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
url = "https://routes.googleapis.com/directions/v2:computeRoutes"
IST = pytz.timezone("Asia/Kolkata")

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
        print(raw)
        data = json.loads(raw)

        h = data["hour"]
        m = data["minute"]
        entry_time = datetime.now().replace(hour=h, minute=m, second=0, microsecond=0)
        entry_time = IST.localize(entry_time)
        now_ist = IST.localize(datetime.now())
        if entry_time > now_ist:
            entry_time = entry_time - timedelta(days=1)
        deadline = entry_time + timedelta(hours=12)

        return state.model_copy(update={
            "entry_time": entry_time,
            "deadline": deadline,
        })
    except Exception as e:
        return state.model_copy(update={"error": f"scan_receipt failed: {e}"})

def fetch_metro_step(departure_time: datetime) -> dict | None:
    if departure_time.tzinfo is None:
        departure_time = IST.localize(departure_time)
    departure_utc = departure_time.astimezone(timezone.utc)

    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": os.getenv("GOOGLE_MAPS_API_KEY"),
        "X-Goog-FieldMask": "routes.legs.steps.transitDetails,routes.legs.duration"
    }
    body = {
        "origin": {"location": {"latLng": {"latitude": 17.4422, "longitude": 78.3772}}},
        "destination": {"location": {"latLng": {"latitude": 17.4283, "longitude": 78.5284}}},
        "travelMode": "TRANSIT",
        "transitPreferences": {"allowedTravelModes": ["SUBWAY"]},
        "departureTime": departure_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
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
        max_board = (state.deadline - timedelta(minutes=state.buffer_minutes)).astimezone(timezone.utc)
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


def generate_message(state: ParkingState) -> ParkingState:
    if state.error or not state.must_board_train:
        return state
    try:
        ist = pytz.timezone("Asia/Kolkata")

        def fmt(dt):
            if not dt:
                return "?"
            if dt.tzinfo:
                dt = dt.astimezone(ist)
            return dt.strftime("%I:%M %p")

        prompt = f"""
        You are generating a push notification for a bike parking reminder.

        Goal:
        Alert the user *before* the 12-hour parking deadline and encourage them to plan their work, gym, and commute accordingly.

        Context:
        - Parked at: {fmt(state.entry_time)}
        - Deadline: {fmt(state.deadline)} (cost increases from ₹36 to ₹70 after this)
        - Finish work by: {fmt(state.must_finish_work)}
        - Finish gym by: {fmt(state.must_finish_gym)}
        - Board metro (Raidurg) by: {fmt(state.must_board_train)}
        - Metro line: {state.metro_line}
        - Travel time: {state.journey_minutes} minutes to Tarnaka

        Instructions:
        - Write a friendly but urgent push notification.
        - Maximum 2 sentences.
        - Include the parking deadline and at least one key action time (work/gym/metro).
        - Subtly emphasize the cost increase after the deadline.
        - Keep it concise, natural, and actionable (avoid robotic tone).

        Output:
        Only return the notification text. No explanations.
        """

        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=[prompt]
        )

        return state.model_copy(update={
            "notification_message": response.text.strip()
        })
    except Exception as e:
        return state.model_copy(update={"error": f"generate_message failed: {e}"})