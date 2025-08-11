# RW.BY Ticket Monitoring Bot

An intelligent Telegram bot that monitors train ticket availability on the Belarus Railways (rw.by) website for the **Минск-Пассажирский → Могилев** route.

## 🚂 Features

### Core Functionality
- **Real-time Monitoring**: Continuous ticket availability checking every 2-10 minutes
- **Instant Notifications**: Immediate alerts when tickets become available
- **Smart Filtering**: Filter by seat types, price ranges, and time preferences
- **Multi-channel Alerts**: Notifications via Telegram, Email, and SMS (premium)

### Telegram Bot Commands
- `/start` - Initialize bot and show welcome message
- `/check <date>` - Check tickets for specific date (e.g., `/check 2025-02-15`)
- `/monitor <from_date> <to_date>` - Start monitoring date range
- `/status` - Show your active monitoring jobs
- `/stop [job_id]` - Stop monitoring (all or specific job)
- `/settings` - Configure preferences and notifications
- `/history` - View your search history
- `/help` - Display detailed help information

### Advanced Features
- **Intelligent Scheduling**: Randomized intervals to avoid detection
- **Anti-blocking Measures**: Proxy rotation, user-agent switching, CAPTCHA handling
- **Price Tracking**: Monitor price changes and get alerts
- **Seat Preferences**: Filter by сидячий, плацкартный, купейный, СВ
- **Time Filtering**: Set preferred departure/arrival times
- **Daily Summaries**: Get monitoring reports via Telegram/Email

## 🛠️ Technical Stack

- **Backend**: Python 3.11+ with AsyncIO
- **Web Scraping**: Selenium WebDriver + BeautifulSoup
- **Database**: PostgreSQL with SQLAlchemy ORM
- **Caching**: Redis for performance optimization
- **Scheduling**: APScheduler for automated monitoring
- **Notifications**: Telegram Bot API, SendGrid, Twilio
- **Deployment**: Docker & Docker Compose
- **Monitoring**: Prometheus + Grafana (optional)

## 🚀 Quick Start

### Prerequisites
- Docker and Docker Compose
- Telegram Bot Token (from [@BotFather](https://t.me/botfather))
- PostgreSQL and Redis (or use Docker Compose)

### 1. Clone Repository
```bash
git clone <repository-url>
cd rw_by_bot
```

### 2. Environment Configuration
```bash
# Copy environment template
cp .env.example .env

# Edit configuration
nano .env
```

Required environment variables:
```env
TELEGRAM_BOT_TOKEN=your_telegram_bot_token_here
DATABASE_URL=postgresql://user:password@localhost:5432/rw_by_tickets
SECRET_KEY=your_secret_key_here
JWT_SECRET=your_jwt_secret_here
ENCRYPTION_KEY=your_32_byte_encryption_key_here
```

### 3. Docker Deployment
```bash
# Build and start all services
docker-compose up -d

# View logs
docker-compose logs -f bot

# Check status
docker-compose ps
```

### 4. Manual Installation
```bash
# Install dependencies
pip install -r requirements.txt

# Initialize database
python database.py

# Run bot
python main.py
```

## 📋 Configuration

### Environment Variables

#### Required
- `TELEGRAM_BOT_TOKEN` - Your Telegram bot token
- `DATABASE_URL` - PostgreSQL connection string
- `SECRET_KEY` - Application secret key
- `JWT_SECRET` - JWT token secret
- `ENCRYPTION_KEY` - 32-byte encryption key

#### Database
- `DB_HOST` - Database host (default: localhost)
- `DB_PORT` - Database port (default: 5432)
- `DB_NAME` - Database name (default: rw_by_tickets)
- `DB_USER` - Database user
- `DB_PASSWORD` - Database password

#### Web Scraping
- `SCRAPING_DELAY_MIN` - Minimum delay between requests (default: 1)
- `SCRAPING_DELAY_MAX` - Maximum delay between requests (default: 5)
- `MAX_RETRIES` - Maximum retry attempts (default: 3)
- `REQUEST_TIMEOUT` - Request timeout in seconds (default: 30)
- `SELENIUM_HEADLESS` - Run Chrome in headless mode (default: true)

#### Notifications (Optional)
- `SENDGRID_API_KEY` - SendGrid API key for email notifications
- `TWILIO_ACCOUNT_SID` - Twilio Account SID for SMS
- `TWILIO_AUTH_TOKEN` - Twilio Auth Token
- `TWILIO_PHONE_NUMBER` - Twilio phone number

#### Monitoring (Optional)
- `SENTRY_DSN` - Sentry DSN for error tracking
- `LOG_LEVEL` - Logging level (DEBUG, INFO, WARNING, ERROR)

### Bot Configuration

#### Seat Types
- **сидячий** - Seated coach
- **плацкартный** - Open sleeping coach  
- **купейный** - Compartment coach
- **СВ** - First class sleeping
- **люкс** - Luxury class

#### Notification Channels
- **Telegram** - Primary notification channel (always enabled)
- **Email** - Secondary channel (requires user email)
- **SMS** - Premium feature (requires Twilio setup)

## 🔧 Usage Examples

### Check Tickets for Specific Date
```
/check 2025-02-15
/check tomorrow
/check today
```

### Start Monitoring
```
# Quick monitoring (specific dates)
/monitor 2025-02-15 2025-02-20

# Interactive setup
/monitor
```

### Configure Preferences
```
/settings
→ 🔔 Notifications (Enable/disable channels)
→ 🚂 Seat Types (Select preferred types)
→ 💰 Price Range (Set min/max prices)
→ ⏰ Time Preferences (Set preferred times)
```

### Example Bot Interaction
```
User: /check 2025-02-15

Bot: 🔍 Searching tickets for 15.02.2025...
📍 Route: Минск-Пассажирский → Могилев

🚂 Ticket Availability: Минск-Пассажирский → Могилев
📅 Date: 15.02.2025

🚆 Train #645 "Минск-Гомель"
⏰ Departure: 08:15 | Arrival: 10:45 | Duration: 2h 30m
💺 Available Seats:
├─ Сидячий: 45 seats | 💰 8.50 BYN
├─ Плацкартный: 12 seats | 💰 15.80 BYN
└─ Купейный: 6 seats | 💰 24.30 BYN

🔄 Last updated: 12:34:56
[📋 Monitor This Date] [🔄 Refresh]
```

## 🏗️ Architecture

### System Components

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Telegram Bot  │────│  Main App       │────│   Monitoring    │
│   (Commands)    │    │  (Coordinator)  │    │   Service       │
└─────────────────┘    └─────────────────┘    └─────────────────┘
         │                       │                       │
         │              ┌─────────────────┐              │
         └──────────────│   Database      │──────────────┘
                        │  (PostgreSQL)   │
                        └─────────────────┘
                                 │
         ┌─────────────────┐    │    ┌─────────────────┐
         │  Web Scraper    │────┼────│  Notifications │
         │  (Selenium)     │    │    │   (Multi-ch)    │
         └─────────────────┘    │    └─────────────────┘
                                │
                        ┌─────────────────┐
                        │     Redis       │
                        │    (Cache)      │
                        └─────────────────┘
```

### Database Schema

```sql
-- Users table
users (
    id, telegram_id, username, email, phone,
    notification_preferences, is_premium, ...
)

-- Monitoring Jobs
monitoring_jobs (
    id, user_id, route_from, route_to,
    date_from, date_to, preferences, ...
)

-- Tickets Data
tickets (
    id, train_number, travel_date, 
    departure_time, available_seats, prices, ...
)

-- Notifications Log
notifications (
    id, user_id, ticket_id, channel,
    message, delivery_status, ...
)
```

## 🔒 Security & Privacy

### Data Protection
- **Encryption**: Sensitive data encrypted with AES-256
- **GDPR Compliance**: User consent and data deletion rights
- **Minimal Collection**: Only necessary data collected
- **Secure Storage**: Passwords hashed, tokens encrypted

### Web Scraping Ethics
- **Rate Limiting**: Respectful request frequency
- **User-Agent Rotation**: Appear as regular browser
- **Random Delays**: Human-like behavior patterns
- **Terms Compliance**: Respect website terms of service

### Security Measures
- **Input Validation**: All user inputs sanitized
- **SQL Injection Protection**: Parameterized queries
- **Access Controls**: Role-based permissions
- **Audit Logging**: Comprehensive activity logs

## 📊 Monitoring & Analytics

### Application Metrics
- Active monitoring jobs
- Ticket searches per hour
- Notification delivery rates
- System performance metrics

### Error Tracking
- Sentry integration for error monitoring
- Structured logging with correlation IDs
- Health checks and alerting

### Performance Monitoring
- Response time tracking
- Database query optimization
- Memory and CPU usage
- Scraping success rates

## 🚨 Troubleshooting

### Common Issues

#### Bot Not Responding
```bash
# Check bot status
docker-compose logs bot

# Restart bot service
docker-compose restart bot

# Check Telegram token
echo $TELEGRAM_BOT_TOKEN
```

#### Database Connection Errors
```bash
# Check database status
docker-compose logs db

# Test connection
docker-compose exec db psql -U rw_user -d rw_by_tickets -c "SELECT 1;"

# Reset database
docker-compose down -v
docker-compose up -d
```

#### Scraping Issues
```bash
# Check Chrome/ChromeDriver
docker-compose exec bot google-chrome --version
docker-compose exec bot chromedriver --version

# Test scraping manually
docker-compose exec bot python -c "from scraper import quick_ticket_check; import asyncio; print(asyncio.run(quick_ticket_check('2025-02-15')))"
```

#### Notification Failures
```bash
# Check notification logs
docker-compose logs bot | grep notification

# Test Telegram connection
curl "https://api.telegram.org/bot$TELEGRAM_BOT_TOKEN/getMe"

# Check email configuration
docker-compose exec bot python -c "from notifications import send_test_notification; import asyncio; print(asyncio.run(send_test_notification(USER_ID)))"
```

### Log Levels
- **DEBUG**: Detailed debugging information
- **INFO**: General operational messages
- **WARNING**: Warning messages for potential issues
- **ERROR**: Error messages for failures
- **CRITICAL**: Critical errors requiring immediate attention

## 🤝 Contributing

### Development Setup
```bash
# Clone repository
git clone <repository-url>
cd rw_by_bot

# Create virtual environment
python -m venv venv
source venv/bin/activate  # Linux/Mac
# venv\Scripts\activate   # Windows

# Install dependencies
pip install -r requirements.txt
pip install -r requirements-dev.txt

# Setup pre-commit hooks
pre-commit install

# Run tests
pytest
```

### Code Style
- **Formatter**: Black
- **Linter**: Flake8
- **Type Hints**: mypy
- **Import Sorting**: isort

### Testing
```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=.

# Run specific test
pytest tests/test_scraper.py
```

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🙋‍♂️ Support

### Getting Help
- 📚 Check this README for common issues
- 🐛 Report bugs via GitHub Issues
- 💬 Join our Telegram support group: [@rw_by_bot_support](https://t.me/rw_by_bot_support)
- 📧 Email support: support@rwby-bot.com

### Feature Requests
We welcome feature requests! Please create a GitHub issue with:
- Clear description of the feature
- Use case and benefits
- Implementation suggestions (optional)

### Roadmap
- [ ] Multiple route support
- [ ] Mobile app (React Native)
- [ ] Price prediction ML model
- [ ] Integration with booking platforms
- [ ] Multi-language support
- [ ] Advanced analytics dashboard

---

**Made with ❤️ for Belarus Railways travelers**

*Disclaimer: This bot is an unofficial tool and is not affiliated with Belarus Railways. Use responsibly and respect the website's terms of service.*
