"""
Database models and connection management for RW.BY Ticket Bot
"""
from datetime import datetime, date, time
from typing import List, Optional, Dict, Any
from sqlalchemy import (
    create_engine, Column, Integer, String, Boolean, DateTime, 
    Date, Time, Interval, DECIMAL, ARRAY, JSON, BigInteger, Text,
    ForeignKey, Index
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship, Session
from sqlalchemy.dialects.postgresql import JSONB
from config import settings

Base = declarative_base()

# Database engine and session
engine = create_engine(settings.database_url, echo=settings.debug)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class User(Base):
    """User model for storing Telegram user information"""
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    telegram_id = Column(BigInteger, unique=True, nullable=False, index=True)
    username = Column(String(255), nullable=True)
    first_name = Column(String(255), nullable=True)
    last_name = Column(String(255), nullable=True)
    email = Column(String(255), nullable=True)
    phone = Column(String(20), nullable=True)
    language_code = Column(String(10), default="ru")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    is_active = Column(Boolean, default=True)
    is_premium = Column(Boolean, default=False)
    notification_preferences = Column(
        JSONB, 
        default={"telegram": True, "email": False, "sms": False}
    )
    
    # Relationships
    monitoring_jobs = relationship("MonitoringJob", back_populates="user", cascade="all, delete-orphan")
    notifications = relationship("Notification", back_populates="user", cascade="all, delete-orphan")


class MonitoringJob(Base):
    """Monitoring job model for tracking user ticket monitoring requests"""
    __tablename__ = "monitoring_jobs"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    route_from = Column(String(100), nullable=False, default="Минск-Пассажирский")
    route_to = Column(String(100), nullable=False, default="Могилев")
    date_from = Column(Date, nullable=False)
    date_to = Column(Date, nullable=False)
    preferred_departure_times = Column(ARRAY(Time), nullable=True)
    preferred_arrival_times = Column(ARRAY(Time), nullable=True)
    seat_type_preferences = Column(
        ARRAY(String), 
        default=["сидячий", "плацкартный", "купейный"]
    )
    price_range_min = Column(DECIMAL(10, 2), nullable=True)
    price_range_max = Column(DECIMAL(10, 2), nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    last_checked = Column(DateTime, nullable=True)
    check_interval_minutes = Column(Integer, default=5)
    
    # Relationships
    user = relationship("User", back_populates="monitoring_jobs")
    notifications = relationship("Notification", back_populates="monitoring_job", cascade="all, delete-orphan")
    
    # Indexes
    __table_args__ = (
        Index("idx_monitoring_jobs_user_id", "user_id"),
        Index("idx_monitoring_jobs_active", "is_active", "last_checked"),
        Index("idx_monitoring_jobs_dates", "date_from", "date_to"),
    )


class Ticket(Base):
    """Ticket model for storing scraped ticket information"""
    __tablename__ = "tickets"
    
    id = Column(Integer, primary_key=True, index=True)
    train_number = Column(String(20), nullable=False)
    route_from = Column(String(100), nullable=False)
    route_to = Column(String(100), nullable=False)
    travel_date = Column(Date, nullable=False)
    departure_time = Column(Time, nullable=False)
    arrival_time = Column(Time, nullable=False)
    duration = Column(Interval, nullable=True)
    available_seats = Column(JSONB, nullable=False)
    prices = Column(JSONB, nullable=False)
    scraped_at = Column(DateTime, default=datetime.utcnow)
    data_source = Column(String(50), default="rw.by")
    
    # Relationships
    notifications = relationship("Notification", back_populates="ticket")
    
    # Indexes
    __table_args__ = (
        Index("idx_tickets_route_date", "route_from", "route_to", "travel_date"),
        Index("idx_tickets_scraped_at", "scraped_at"),
        Index("idx_tickets_train_date", "train_number", "travel_date"),
    )


class Notification(Base):
    """Notification model for tracking sent notifications"""
    __tablename__ = "notifications"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    monitoring_job_id = Column(Integer, ForeignKey("monitoring_jobs.id", ondelete="CASCADE"), nullable=True)
    ticket_id = Column(Integer, ForeignKey("tickets.id"), nullable=True)
    notification_type = Column(String(50), nullable=False)  # alert, reminder, summary
    channel = Column(String(20), nullable=False)  # telegram, email, sms
    message = Column(Text, nullable=False)
    sent_at = Column(DateTime, default=datetime.utcnow)
    delivery_status = Column(String(20), default="pending")  # pending, sent, failed
    delivery_attempts = Column(Integer, default=0)
    delivered_at = Column(DateTime, nullable=True)
    error_message = Column(Text, nullable=True)
    
    # Relationships
    user = relationship("User", back_populates="notifications")
    monitoring_job = relationship("MonitoringJob", back_populates="notifications")
    ticket = relationship("Ticket", back_populates="notifications")
    
    # Indexes
    __table_args__ = (
        Index("idx_notifications_user_id", "user_id"),
        Index("idx_notifications_sent_at", "sent_at"),
        Index("idx_notifications_status", "delivery_status"),
    )


class SystemLog(Base):
    """System log model for tracking application events"""
    __tablename__ = "system_logs"
    
    id = Column(Integer, primary_key=True, index=True)
    level = Column(String(20), nullable=False)  # DEBUG, INFO, WARNING, ERROR, CRITICAL
    message = Column(Text, nullable=False)
    module = Column(String(100), nullable=True)
    function_name = Column(String(100), nullable=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    metadata = Column(JSONB, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Indexes
    __table_args__ = (
        Index("idx_system_logs_level", "level"),
        Index("idx_system_logs_created_at", "created_at"),
        Index("idx_system_logs_module", "module"),
    )


# Database utility functions
def get_db() -> Session:
    """Get database session"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def create_tables():
    """Create all database tables"""
    Base.metadata.create_all(bind=engine)


def drop_tables():
    """Drop all database tables"""
    Base.metadata.drop_all(bind=engine)


class DatabaseManager:
    """Database manager class for common operations"""
    
    def __init__(self):
        self.session = SessionLocal()
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.session.close()
    
    def get_user_by_telegram_id(self, telegram_id: int) -> Optional[User]:
        """Get user by Telegram ID"""
        return self.session.query(User).filter(User.telegram_id == telegram_id).first()
    
    def create_user(self, telegram_id: int, **kwargs) -> User:
        """Create new user"""
        user = User(telegram_id=telegram_id, **kwargs)
        self.session.add(user)
        self.session.commit()
        self.session.refresh(user)
        return user
    
    def update_user(self, user: User, **kwargs) -> User:
        """Update user information"""
        for key, value in kwargs.items():
            setattr(user, key, value)
        user.updated_at = datetime.utcnow()
        self.session.commit()
        self.session.refresh(user)
        return user
    
    def create_monitoring_job(self, user_id: int, **kwargs) -> MonitoringJob:
        """Create new monitoring job"""
        job = MonitoringJob(user_id=user_id, **kwargs)
        self.session.add(job)
        self.session.commit()
        self.session.refresh(job)
        return job
    
    def get_active_monitoring_jobs(self) -> List[MonitoringJob]:
        """Get all active monitoring jobs"""
        return self.session.query(MonitoringJob).filter(MonitoringJob.is_active == True).all()
    
    def get_user_monitoring_jobs(self, user_id: int) -> List[MonitoringJob]:
        """Get user's monitoring jobs"""
        return self.session.query(MonitoringJob).filter(
            MonitoringJob.user_id == user_id,
            MonitoringJob.is_active == True
        ).all()
    
    def deactivate_monitoring_job(self, job_id: int) -> bool:
        """Deactivate monitoring job"""
        job = self.session.query(MonitoringJob).filter(MonitoringJob.id == job_id).first()
        if job:
            job.is_active = False
            job.updated_at = datetime.utcnow()
            self.session.commit()
            return True
        return False
    
    def save_ticket_data(self, ticket_data: Dict[str, Any]) -> Ticket:
        """Save ticket data to database"""
        ticket = Ticket(**ticket_data)
        self.session.add(ticket)
        self.session.commit()
        self.session.refresh(ticket)
        return ticket
    
    def create_notification(self, **kwargs) -> Notification:
        """Create new notification record"""
        notification = Notification(**kwargs)
        self.session.add(notification)
        self.session.commit()
        self.session.refresh(notification)
        return notification
    
    def log_event(self, level: str, message: str, **kwargs) -> SystemLog:
        """Log system event"""
        log = SystemLog(level=level, message=message, **kwargs)
        self.session.add(log)
        self.session.commit()
        self.session.refresh(log)
        return log
    
    def get_recent_tickets(self, route_from: str, route_to: str, 
                          travel_date: date, limit: int = 10) -> List[Ticket]:
        """Get recent tickets for route and date"""
        return self.session.query(Ticket).filter(
            Ticket.route_from == route_from,
            Ticket.route_to == route_to,
            Ticket.travel_date == travel_date
        ).order_by(Ticket.scraped_at.desc()).limit(limit).all()


# Initialize database
def init_db():
    """Initialize database with tables"""
    create_tables()
    print("Database tables created successfully!")


if __name__ == "__main__":
    init_db()
