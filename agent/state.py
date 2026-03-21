from pydantic import BaseModel
from typing import Optional
from datetime import datetime

class ParkingState(BaseModel):
    session_id: str

    # receipt scan
    image_base64: Optional[str] = None
    entry_time: Optional[datetime] = None
    deadline: Optional[datetime] = None

    # user config
    buffer_minutes: Optional[int] = 10

    # google maps
    journey_minutes: Optional[int] = None
    max_board_train_time: Optional[datetime] = None
    must_board_train: Optional[datetime] = None
    metro_line: Optional[str] = None

    # calculated schedule
    must_finish_gym: Optional[datetime] = None
    must_finish_work: Optional[datetime] = None

    # control
    error: Optional[str] = None
    notification_message: Optional[str] = None