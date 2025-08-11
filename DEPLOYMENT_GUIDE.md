# 🚀 RW.BY Ticket Bot - Telegram Deployment Guide

This guide will walk you through deploying your RW.BY ticket monitoring bot to Telegram and getting it running in production.

## 📋 Prerequisites

- ✅ Telegram account
- ✅ Server or cloud hosting (VPS, AWS, DigitalOcean, etc.)
- ✅ Docker and Docker Compose installed
- ✅ Basic command line knowledge

## Step 1: Create Telegram Bot

### 1.1 Start Conversation with BotFather
1. Open Telegram and search for `@BotFather`
2. Start a conversation and send `/start`

### 1.2 Create New Bot
```
/newbot
```

### 1.3 Set Bot Details
```
Bot Name: RW.BY Ticket Monitor
Bot Username: rwby_ticket_monitor_bot (must end with 'bot')
```

### 1.4 Get Your Bot Token
BotFather will give you a token like: `123456789:ABCdefGHIjklMNOpqrsTUVwxyz`

**🔐 KEEP THIS TOKEN SECRET!**

### 1.5 Configure Bot Settings (Optional)
```
/setdescription - Set bot description
/setabouttext - Set about text
/setuserpic - Upload bot profile picture
/setcommands - Set command menu
```

### 1.6 Set Bot Commands
Send `/setcommands` to BotFather, then send:
```
start - Initialize bot and show welcome
help - Display help information
check - Check tickets for specific date
monitor - Start monitoring tickets
status - Show monitoring status
stop - Stop monitoring
settings - Configure preferences
history - View search history
```

## Step 2: Server Setup

### 2.1 Choose Hosting Provider

#### Option A: DigitalOcean (Recommended)
```bash
# Create $5/month droplet
# Ubuntu 22.04 LTS
# 1GB RAM, 25GB SSD
```

#### Option B: AWS EC2
```bash
# t3.micro instance (free tier)
# Ubuntu 22.04 LTS AMI
```

#### Option C: Local VPS
```bash
# Any Linux server with Docker support
```

### 2.2 Connect to Server
```bash
ssh root@your-server-ip
# or
ssh -i your-key.pem ubuntu@your-server-ip
```

### 2.3 Update System
```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y curl wget git
```

### 2.4 Install Docker
```bash
# Install Docker
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh

# Install Docker Compose
sudo curl -L "https://github.com/docker/compose/releases/latest/download/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose
sudo chmod +x /usr/local/bin/docker-compose

# Add user to docker group
sudo usermod -aG docker $USER
newgrp docker

# Verify installation
docker --version
docker-compose --version
```

## Step 3: Deploy Application

### 3.1 Clone Repository
```bash
# Upload your code or clone from repository
git clone <your-repository-url>
cd rw_by_bot

# Or upload files manually
mkdir rw_by_bot && cd rw_by_bot
# Upload all your Python files here
```

### 3.2 Create Environment File
```bash
cp .env.example .env
nano .env
```

### 3.3 Configure Environment Variables
```env
# === REQUIRED SETTINGS ===
TELEGRAM_BOT_TOKEN=123456789:ABCdefGHIjklMNOpqrsTUVwxyz
DATABASE_URL=postgresql://rw_user:rw_password_2024@db:5432/rw_by_tickets
SECRET_KEY=your-very-secret-key-here-make-it-long-and-random
JWT_SECRET=another-secret-for-jwt-tokens
ENCRYPTION_KEY=your-32-character-encryption-key-12

# === DATABASE (Auto-configured in docker-compose) ===
DB_HOST=db
DB_PORT=5432
DB_NAME=rw_by_tickets
DB_USER=rw_user
DB_PASSWORD=rw_password_2024

# === REDIS (Auto-configured in docker-compose) ===
REDIS_URL=redis://:redis_password_2024@redis:6379
REDIS_HOST=redis
REDIS_PORT=6379
REDIS_PASSWORD=redis_password_2024

# === APPLICATION SETTINGS ===
APP_NAME=RW.BY Ticket Bot
APP_VERSION=1.0.0
ENVIRONMENT=production
LOG_LEVEL=INFO
DEBUG=false

# === MONITORING SETTINGS ===
MONITORING_INTERVAL=300
MAX_CONCURRENT_JOBS=10

# === WEB SCRAPING CONFIGURATION ===
SCRAPING_DELAY_MIN=2
SCRAPING_DELAY_MAX=8
MAX_RETRIES=3
REQUEST_TIMEOUT=30
SELENIUM_HEADLESS=true

# === RATE LIMITING ===
REQUESTS_PER_MINUTE=20
BURST_LIMIT=5

# === OPTIONAL: EMAIL NOTIFICATIONS ===
# Get SendGrid API key from https://sendgrid.com
SENDGRID_API_KEY=your_sendgrid_api_key_here

# === OPTIONAL: SMS NOTIFICATIONS ===
# Get Twilio credentials from https://console.twilio.com
TWILIO_ACCOUNT_SID=your_twilio_account_sid
TWILIO_AUTH_TOKEN=your_twilio_auth_token
TWILIO_PHONE_NUMBER=+1234567890

# === OPTIONAL: ERROR MONITORING ===
# Get Sentry DSN from https://sentry.io
SENTRY_DSN=your_sentry_dsn_here
```

### 3.4 Generate Secure Keys
```bash
# Generate SECRET_KEY (32+ characters)
openssl rand -base64 32

# Generate JWT_SECRET (32+ characters)
openssl rand -base64 32

# Generate ENCRYPTION_KEY (exactly 32 characters)
openssl rand -base64 24
```

## Step 4: Deploy with Docker

### 4.1 Build and Start Services
```bash
# Build and start all services
docker-compose up -d

# Check if services are running
docker-compose ps
```

### 4.2 Verify Deployment
```bash
# Check logs
docker-compose logs -f bot

# You should see:
# "Starting RW.BY Ticket Monitor Bot..."
# "Starting monitoring service..."
# "Telegram bot started successfully"
```

### 4.3 Test Bot
1. Open Telegram
2. Search for your bot: `@rwby_ticket_monitor_bot`
3. Send `/start` command
4. Bot should respond with welcome message

## Step 5: Configure Firewall (Security)

### 5.1 Setup UFW Firewall
```bash
sudo ufw allow ssh
sudo ufw allow 80/tcp    # HTTP
sudo ufw allow 443/tcp   # HTTPS
sudo ufw --force enable
```

### 5.2 Secure Docker Ports
```bash
# Edit docker-compose.yml to remove exposed ports for production
nano docker-compose.yml

# Comment out these lines:
# ports:
#   - "5432:5432"  # PostgreSQL
#   - "6379:6379"  # Redis
```

## Step 6: Setup Monitoring (Optional)

### 6.1 Enable Monitoring Stack
```bash
# Start with monitoring services
docker-compose --profile monitoring up -d

# Access Grafana dashboard
# http://your-server-ip:3000
# Login: admin / admin_password_2024
```

### 6.2 Setup Nginx (Optional)
```bash
# Start with production profile
docker-compose --profile production up -d

# Configure SSL certificate (Let's Encrypt)
sudo apt install certbot
sudo certbot certonly --standalone -d your-domain.com
```

## Step 7: Maintenance & Updates

### 7.1 View Logs
```bash
# View all logs
docker-compose logs

# Follow specific service logs
docker-compose logs -f bot
docker-compose logs -f db
```

### 7.2 Backup Database
```bash
# Create backup
docker-compose exec db pg_dump -U rw_user rw_by_tickets > backup_$(date +%Y%m%d).sql

# Restore backup
docker-compose exec -T db psql -U rw_user rw_by_tickets < backup_20250115.sql
```

### 7.3 Update Bot
```bash
# Pull latest changes
git pull origin main

# Rebuild and restart
docker-compose down
docker-compose up -d --build
```

### 7.4 Monitor Resources
```bash
# Check resource usage
docker stats

# Check disk space
df -h

# Check memory usage
free -h
```

## Step 8: Advanced Configuration

### 8.1 Domain Setup (Optional)
```bash
# 1. Point domain to your server IP
# 2. Update docker-compose.yml with your domain
# 3. Setup SSL certificate
# 4. Configure Nginx reverse proxy
```

### 8.2 Load Balancing (High Traffic)
```bash
# For high traffic, scale the bot service
docker-compose up -d --scale bot=3
```

### 8.3 Webhook Mode (Advanced)
```bash
# Instead of polling, use webhooks for better performance
# Set TELEGRAM_WEBHOOK_URL in .env
# Configure Nginx to proxy webhook requests
```

## 🚨 Troubleshooting

### Bot Not Starting
```bash
# Check logs
docker-compose logs bot

# Common issues:
# - Invalid TELEGRAM_BOT_TOKEN
# - Database connection failed
# - Missing environment variables
```

### Database Connection Error
```bash
# Check database status
docker-compose logs db

# Reset database
docker-compose down -v
docker-compose up -d
```

### Scraping Issues
```bash
# Check Chrome installation
docker-compose exec bot google-chrome --version

# Test scraping manually
docker-compose exec bot python -c "
from scraper import quick_ticket_check
import asyncio
from datetime import date, timedelta
result = asyncio.run(quick_ticket_check(date.today() + timedelta(days=1)))
print(f'Found {len(result)} tickets')
"
```

### Memory Issues
```bash
# Check memory usage
docker stats

# Reduce Chrome memory usage
# Edit docker-compose.yml and add:
# environment:
#   - CHROME_OPTIONS=--memory-pressure-off --max_old_space_size=512
```

### High CPU Usage
```bash
# Reduce monitoring frequency
# Edit .env:
# MONITORING_INTERVAL=600  # Check every 10 minutes instead of 5
# SCRAPING_DELAY_MIN=5     # Increase delays
# SCRAPING_DELAY_MAX=15
```

## 🔒 Security Best Practices

### 1. Regular Updates
```bash
# Update system packages
sudo apt update && sudo apt upgrade -y

# Update Docker images
docker-compose pull
docker-compose up -d
```

### 2. Backup Strategy
```bash
# Automated backup script
cat > backup.sh << 'EOF'
#!/bin/bash
DATE=$(date +%Y%m%d_%H%M%S)
docker-compose exec -T db pg_dump -U rw_user rw_by_tickets > backup_$DATE.sql
# Upload to cloud storage (AWS S3, Google Drive, etc.)
EOF

chmod +x backup.sh

# Add to crontab for daily backups
crontab -e
# Add: 0 2 * * * /path/to/backup.sh
```

### 3. Monitor Logs
```bash
# Setup log rotation
sudo nano /etc/logrotate.d/rw_by_bot

# Add:
/home/user/rw_by_bot/logs/*.log {
    daily
    rotate 30
    compress
    delaycompress
    missingok
    notifempty
}
```

## 📊 Performance Optimization

### 1. Database Optimization
```sql
-- Connect to database and run these optimizations
docker-compose exec db psql -U rw_user rw_by_tickets

-- Create additional indexes for better performance
CREATE INDEX CONCURRENTLY idx_tickets_route_date_scraped 
ON tickets(route_from, route_to, travel_date, scraped_at DESC);

CREATE INDEX CONCURRENTLY idx_monitoring_jobs_active_check 
ON monitoring_jobs(is_active, last_checked) 
WHERE is_active = true;

-- Analyze tables for query optimization
ANALYZE;
```

### 2. Redis Optimization
```bash
# Increase Redis memory limit if needed
# Edit docker-compose.yml:
# command: redis-server --appendonly yes --maxmemory 256mb --maxmemory-policy allkeys-lru
```

### 3. Application Optimization
```bash
# Reduce resource usage in .env
SELENIUM_HEADLESS=true
MAX_CONCURRENT_JOBS=5
SCRAPING_DELAY_MIN=3
SCRAPING_DELAY_MAX=10
```

## 🎉 Success Checklist

- [ ] ✅ Telegram bot responds to `/start`
- [ ] ✅ `/check tomorrow` returns ticket data
- [ ] ✅ `/monitor` creates monitoring jobs
- [ ] ✅ Database stores user data correctly
- [ ] ✅ Monitoring service runs automatically
- [ ] ✅ Notifications are sent successfully
- [ ] ✅ Logs show no critical errors
- [ ] ✅ Bot handles multiple users
- [ ] ✅ Backup system is configured
- [ ] ✅ Monitoring dashboard is accessible

## 🆘 Support

If you encounter issues during deployment:

1. **Check Logs**: Always start with `docker-compose logs bot`
2. **Verify Configuration**: Ensure all environment variables are set correctly
3. **Test Components**: Test database, scraper, and notifications separately
4. **Resource Check**: Ensure server has enough memory and CPU
5. **Network Check**: Verify internet connectivity and DNS resolution

## 🚀 Going Live

Once everything is working:

1. **Announce Your Bot**: Share with friends or communities
2. **Monitor Usage**: Keep an eye on performance and user feedback
3. **Scale as Needed**: Add more resources if user base grows
4. **Keep Updated**: Regular maintenance and feature updates

**Congratulations! Your RW.BY Ticket Monitoring Bot is now live on Telegram! 🎉**
