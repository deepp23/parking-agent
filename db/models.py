from sqlalchemy import Column, String, Integer, TIMESTAMP, JSON, Boolean
from sqlalchemy.orm import DeclarativeBase
from datetime import datetime
import uuid

class Base(DeclarativeBase):
    pass

class ParkingSession(Base):
    __tablename__ = "parking_sessions"

    id         = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    created_at = Column(TIMESTAMP(timezone=True), default=datetime.utcnow)

    entry_time            = Column(TIMESTAMP(timezone=True))
    deadline              = Column(TIMESTAMP(timezone=True))
    buffer_minutes        = Column(Integer)
    journey_minutes       = Column(Integer)
    max_board_train_time  = Column(TIMESTAMP(timezone=True))
    must_board_train      = Column(TIMESTAMP(timezone=True))
    metro_line            = Column(String)
    must_finish_gym       = Column(TIMESTAMP(timezone=True))
    must_finish_work      = Column(TIMESTAMP(timezone=True))
    push_subscription     = Column(JSON)
    notified              = Column(Boolean)
    agent_status          = Column(String)
    error_message         = Column(String)
    notification_message = Column(String)