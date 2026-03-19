from sqlalchemy import Column, String, Integer, DateTime, JSON, Boolean
from sqlalchemy.orm import DeclarativeBase
from datetime import datetime
import uuid

class Base(DeclarativeBase):
    pass

class ParkingSession(Base):
    __tablename__ = "parking_sessions"

    id         = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    created_at = Column(DateTime, default=datetime.utcnow)

    # from receipt scan
    entry_time            = Column(DateTime)
    deadline              = Column(DateTime)

    # your buffer (user configurable)
    buffer_minutes        = Column(Integer)

    # from Google Maps
    journey_minutes       = Column(Integer)
    max_board_train_time  = Column(DateTime)
    must_board_train      = Column(DateTime)
    metro_line            = Column(String)

    # calculated schedule
    must_finish_gym       = Column(DateTime)
    must_finish_work      = Column(DateTime)

    # push notification
    push_subscription     = Column(JSON)
    notified              = Column(Boolean)

    # agent
    agent_status          = Column(String)
    error_message         = Column(String)