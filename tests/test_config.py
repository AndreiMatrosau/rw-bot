"""Tests for configuration module."""

import pytest
import os
from unittest.mock import patch

from config import Settings


class TestSettings:
    """Test Settings configuration."""

    def test_settings_with_env_vars(self):
        """Test settings load from environment variables."""
        with patch.dict(os.environ, {
            'TELEGRAM_BOT_TOKEN': 'test_token_123',
            'DATABASE_URL': 'postgresql://test:test@localhost:5432/test',
            'SECRET_KEY': 'test_secret_key',
            'JWT_SECRET': 'test_jwt_secret',
            'ENCRYPTION_KEY': 'test_encryption_key_32_characters'
        }):
            settings = Settings()
            assert settings.TELEGRAM_BOT_TOKEN == 'test_token_123'
            assert settings.DATABASE_URL == 'postgresql://test:test@localhost:5432/test'
            assert settings.SECRET_KEY == 'test_secret_key'

    def test_default_values(self):
        """Test default configuration values."""
        with patch.dict(os.environ, {
            'TELEGRAM_BOT_TOKEN': 'test_token',
            'DATABASE_URL': 'postgresql://test:test@localhost:5432/test',
            'SECRET_KEY': 'test_secret',
            'JWT_SECRET': 'test_jwt',
            'ENCRYPTION_KEY': 'test_key_32_characters'
        }):
            settings = Settings()
            assert settings.REDIS_URL == "redis://localhost:6379"
            assert settings.EMAIL_HOST == "smtp.example.com"
            assert settings.EMAIL_PORT == 587
            assert settings.LOG_LEVEL == "INFO"
            assert settings.ENVIRONMENT == "development"

    def test_optional_settings(self):
        """Test optional settings are properly handled."""
        with patch.dict(os.environ, {
            'TELEGRAM_BOT_TOKEN': 'test_token',
            'DATABASE_URL': 'postgresql://test:test@localhost:5432/test',
            'SECRET_KEY': 'test_secret',
            'JWT_SECRET': 'test_jwt',
            'ENCRYPTION_KEY': 'test_key_32_characters',
            'SENDGRID_API_KEY': 'test_sendgrid_key',
            'TWILIO_ACCOUNT_SID': 'test_twilio_sid'
        }):
            settings = Settings()
            assert settings.SENDGRID_API_KEY == 'test_sendgrid_key'
            assert settings.TWILIO_ACCOUNT_SID == 'test_twilio_sid'

    def test_missing_required_env_vars(self):
        """Test that missing required environment variables raise errors."""
        with patch.dict(os.environ, {}, clear=True):
            with pytest.raises(Exception):  # Should raise validation error
                Settings()
