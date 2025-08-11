"""
Configuration management for RW.BY Ticket Bot
"""
import os
from typing import Optional, List
from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    """Application settings with environment variable support"""
    
    # Telegram Bot Configuration
    telegram_bot_token: str = Field(..., env="TELEGRAM_BOT_TOKEN")
    telegram_webhook_url: Optional[str] = Field(None, env="TELEGRAM_WEBHOOK_URL")
    
    # Database Configuration
    database_url: str = Field(..., env="DATABASE_URL")
    db_host: str = Field("localhost", env="DB_HOST")
    db_port: int = Field(5432, env="DB_PORT")
    db_name: str = Field("rw_by_tickets", env="DB_NAME")
    db_user: str = Field("user", env="DB_USER")
    db_password: str = Field("password", env="DB_PASSWORD")
    
    # Redis Configuration
    redis_url: str = Field("redis://localhost:6379", env="REDIS_URL")
    redis_host: str = Field("localhost", env="REDIS_HOST")
    redis_port: int = Field(6379, env="REDIS_PORT")
    redis_password: Optional[str] = Field(None, env="REDIS_PASSWORD")
    
    # Web Scraping Configuration
    scraping_delay_min: int = Field(1, env="SCRAPING_DELAY_MIN")
    scraping_delay_max: int = Field(5, env="SCRAPING_DELAY_MAX")
    max_retries: int = Field(3, env="MAX_RETRIES")
    request_timeout: int = Field(30, env="REQUEST_TIMEOUT")
    
    # Proxy Configuration
    use_proxy: bool = Field(False, env="USE_PROXY")
    proxy_list_url: Optional[str] = Field(None, env="PROXY_LIST_URL")
    proxy_username: Optional[str] = Field(None, env="PROXY_USERNAME")
    proxy_password: Optional[str] = Field(None, env="PROXY_PASSWORD")
    
    # Notification Services
    sendgrid_api_key: Optional[str] = Field(None, env="SENDGRID_API_KEY")
    twilio_account_sid: Optional[str] = Field(None, env="TWILIO_ACCOUNT_SID")
    twilio_auth_token: Optional[str] = Field(None, env="TWILIO_AUTH_TOKEN")
    twilio_phone_number: Optional[str] = Field(None, env="TWILIO_PHONE_NUMBER")
    
    # Monitoring and Logging
    sentry_dsn: Optional[str] = Field(None, env="SENTRY_DSN")
    log_level: str = Field("INFO", env="LOG_LEVEL")
    environment: str = Field("development", env="ENVIRONMENT")
    
    # Application Settings
    app_name: str = Field("RW.BY Ticket Bot", env="APP_NAME")
    app_version: str = Field("1.0.0", env="APP_VERSION")
    debug: bool = Field(False, env="DEBUG")
    monitoring_interval: int = Field(300, env="MONITORING_INTERVAL")  # seconds
    max_concurrent_jobs: int = Field(10, env="MAX_CONCURRENT_JOBS")
    
    # Rate Limiting
    requests_per_minute: int = Field(30, env="REQUESTS_PER_MINUTE")
    burst_limit: int = Field(10, env="BURST_LIMIT")
    
    # Security
    secret_key: str = Field(..., env="SECRET_KEY")
    jwt_secret: str = Field(..., env="JWT_SECRET")
    encryption_key: str = Field(..., env="ENCRYPTION_KEY")
    
    # RW.BY Specific Configuration
    rw_by_base_url: str = "https://pass.rw.by/ru/route/"
    default_route_from: str = "Минск-Пассажирский"
    default_route_to: str = "Могилев"
    
    # Selenium Configuration
    selenium_headless: bool = Field(True, env="SELENIUM_HEADLESS")
    selenium_timeout: int = Field(10, env="SELENIUM_TIMEOUT")
    chrome_options: List[str] = [
        "--no-sandbox",
        "--disable-dev-shm-usage",
        "--disable-gpu",
        "--disable-extensions",
        "--disable-plugins",
        "--disable-images",
        "--disable-javascript"
    ]
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False


# Global settings instance
settings = Settings()


# Route configurations
ROUTES = {
    "minsk_mogilev": {
        "from": "Минск-Пассажирский",
        "to": "Могилев",
        "code_from": "2100001",
        "code_to": "2100240"
    }
}

# Seat type mappings
SEAT_TYPES = {
    "сидячий": "seated",
    "плацкартный": "platzkart",
    "купейный": "coupe",
    "СВ": "sv",
    "люкс": "luxury"
}

# Command descriptions for Telegram bot
COMMANDS = [
    ("start", "Initialize bot and show welcome message"),
    ("help", "Display help information"),
    ("check", "Check tickets for specific date"),
    ("monitor", "Start monitoring for date range"),
    ("stop", "Stop all monitoring"),
    ("status", "Show current monitoring status"),
    ("notify", "Toggle notifications on/off"),
    ("settings", "Configure preferences"),
    ("history", "View booking history")
]

# User agent strings for web scraping
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:120.0) Gecko/20100101 Firefox/120.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:120.0) Gecko/20100101 Firefox/120.0"
]
