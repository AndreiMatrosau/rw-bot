"""
Notification service for RW.BY ticket monitoring bot
Handles multi-channel notifications (Telegram, Email, SMS)
"""
import asyncio
import logging
from datetime import datetime
from typing import Dict, List, Optional, Any
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import smtplib

import telegram
from sendgrid import SendGridAPIClient
from sendgrid.helpers.mail import Mail
from twilio.rest import Client

from config import settings
from database import DatabaseManager, User, MonitoringJob, Ticket, Notification

logger = logging.getLogger(__name__)


class NotificationService:
    """Multi-channel notification service"""
    
    def __init__(self):
        self.telegram_bot = None
        self.sendgrid_client = None
        self.twilio_client = None
        self._setup_services()
    
    def _setup_services(self):
        """Initialize notification service clients"""
        # Telegram Bot
        if settings.telegram_bot_token:
            self.telegram_bot = telegram.Bot(token=settings.telegram_bot_token)
        
        # SendGrid Email
        if settings.sendgrid_api_key:
            self.sendgrid_client = SendGridAPIClient(api_key=settings.sendgrid_api_key)
        
        # Twilio SMS
        if settings.twilio_account_sid and settings.twilio_auth_token:
            self.twilio_client = Client(
                settings.twilio_account_sid,
                settings.twilio_auth_token
            )
    
    async def send_ticket_alert(self, user: User, ticket: Ticket, 
                              monitoring_job: MonitoringJob) -> bool:
        """Send ticket availability alert to user"""
        try:
            message_data = self._format_ticket_alert(ticket, monitoring_job)
            success = True
            
            # Send via enabled channels
            if user.notification_preferences.get('telegram', True):
                success &= await self._send_telegram_alert(user, message_data, ticket, monitoring_job)
            
            if user.notification_preferences.get('email', False) and user.email:
                success &= await self._send_email_alert(user, message_data, ticket, monitoring_job)
            
            if user.notification_preferences.get('sms', False) and user.phone and user.is_premium:
                success &= await self._send_sms_alert(user, message_data, ticket, monitoring_job)
            
            return success
            
        except Exception as e:
            logger.error(f"Error sending ticket alert: {str(e)}")
            return False
    
    async def send_price_change_alert(self, user: User, ticket: Ticket, 
                                    old_price: float, new_price: float) -> bool:
        """Send price change notification"""
        try:
            message_data = self._format_price_change_alert(ticket, old_price, new_price)
            
            # Send via Telegram (primary channel for price alerts)
            return await self._send_telegram_message(
                user.telegram_id,
                message_data['telegram'],
                notification_type='price_change'
            )
            
        except Exception as e:
            logger.error(f"Error sending price change alert: {str(e)}")
            return False
    
    async def send_monitoring_summary(self, user: User, 
                                    summary_data: Dict[str, Any]) -> bool:
        """Send daily/weekly monitoring summary"""
        try:
            message_data = self._format_monitoring_summary(summary_data)
            
            success = True
            if user.notification_preferences.get('telegram', True):
                success &= await self._send_telegram_message(
                    user.telegram_id,
                    message_data['telegram'],
                    notification_type='summary'
                )
            
            if user.notification_preferences.get('email', False) and user.email:
                success &= await self._send_email_message(
                    user.email,
                    "RW.BY Monitoring Summary",
                    message_data['email_html'],
                    message_data['email_text']
                )
            
            return success
            
        except Exception as e:
            logger.error(f"Error sending monitoring summary: {str(e)}")
            return False
    
    async def _send_telegram_alert(self, user: User, message_data: Dict[str, str], 
                                 ticket: Ticket, monitoring_job: MonitoringJob) -> bool:
        """Send ticket alert via Telegram"""
        try:
            # Create inline keyboard with action buttons
            keyboard = [
                [
                    telegram.InlineKeyboardButton(
                        "🚀 Book Now", 
                        url=self._generate_booking_url(ticket)
                    ),
                    telegram.InlineKeyboardButton(
                        "🔍 Check Route", 
                        callback_data=f"check_{ticket.travel_date.strftime('%Y-%m-%d')}"
                    )
                ],
                [
                    telegram.InlineKeyboardButton(
                        "🛑 Stop Monitoring", 
                        callback_data=f"stop_job_{monitoring_job.id}"
                    ),
                    telegram.InlineKeyboardButton(
                        "⚙️ Settings", 
                        callback_data="settings"
                    )
                ]
            ]
            reply_markup = telegram.InlineKeyboardMarkup(keyboard)
            
            await self.telegram_bot.send_message(
                chat_id=user.telegram_id,
                text=message_data['telegram'],
                parse_mode='Markdown',
                reply_markup=reply_markup
            )
            
            # Log notification
            await self._log_notification(
                user.id, monitoring_job.id, ticket.id,
                'alert', 'telegram', message_data['telegram'], 'sent'
            )
            
            return True
            
        except Exception as e:
            logger.error(f"Error sending Telegram alert: {str(e)}")
            await self._log_notification(
                user.id, monitoring_job.id, ticket.id,
                'alert', 'telegram', message_data['telegram'], 'failed', str(e)
            )
            return False
    
    async def _send_telegram_message(self, chat_id: int, message: str, 
                                   notification_type: str = 'general') -> bool:
        """Send general Telegram message"""
        try:
            await self.telegram_bot.send_message(
                chat_id=chat_id,
                text=message,
                parse_mode='Markdown'
            )
            return True
        except Exception as e:
            logger.error(f"Error sending Telegram message: {str(e)}")
            return False
    
    async def _send_email_alert(self, user: User, message_data: Dict[str, str], 
                              ticket: Ticket, monitoring_job: MonitoringJob) -> bool:
        """Send ticket alert via email"""
        try:
            subject = f"🚂 RW.BY Ticket Alert - {ticket.route_from} → {ticket.route_to}"
            
            success = await self._send_email_message(
                user.email,
                subject,
                message_data['email_html'],
                message_data['email_text']
            )
            
            # Log notification
            status = 'sent' if success else 'failed'
            await self._log_notification(
                user.id, monitoring_job.id, ticket.id,
                'alert', 'email', message_data['email_text'], status
            )
            
            return success
            
        except Exception as e:
            logger.error(f"Error sending email alert: {str(e)}")
            return False
    
    async def _send_email_message(self, to_email: str, subject: str, 
                                html_content: str, text_content: str) -> bool:
        """Send email using SendGrid"""
        try:
            if not self.sendgrid_client:
                logger.warning("SendGrid not configured")
                return False
            
            message = Mail(
                from_email='noreply@rwby-bot.com',
                to_emails=to_email,
                subject=subject,
                html_content=html_content,
                plain_text_content=text_content
            )
            
            response = self.sendgrid_client.send(message)
            success = response.status_code in [200, 201, 202]
            
            if not success:
                logger.error(f"SendGrid error: {response.status_code} - {response.body}")
            
            return success
            
        except Exception as e:
            logger.error(f"Error sending email: {str(e)}")
            return False
    
    async def _send_sms_alert(self, user: User, message_data: Dict[str, str], 
                            ticket: Ticket, monitoring_job: MonitoringJob) -> bool:
        """Send ticket alert via SMS (Premium feature)"""
        try:
            if not self.twilio_client or not user.is_premium:
                return False
            
            message = self.twilio_client.messages.create(
                body=message_data['sms'],
                from_=settings.twilio_phone_number,
                to=user.phone
            )
            
            success = message.status in ['queued', 'sent', 'delivered']
            
            # Log notification
            status = 'sent' if success else 'failed'
            await self._log_notification(
                user.id, monitoring_job.id, ticket.id,
                'alert', 'sms', message_data['sms'], status
            )
            
            return success
            
        except Exception as e:
            logger.error(f"Error sending SMS alert: {str(e)}")
            return False
    
    def _format_ticket_alert(self, ticket: Ticket, 
                           monitoring_job: MonitoringJob) -> Dict[str, str]:
        """Format ticket alert messages for different channels"""
        
        # Get available seat types and prices
        seats_info = []
        for seat_type, count in ticket.available_seats.items():
            if count > 0:
                price = ticket.prices.get(seat_type, 'N/A')
                seats_info.append(f"💺 {seat_type.title()}: {count} seats | 💰 {price} BYN")
        
        seats_text = "\n".join(seats_info) if seats_info else "No seats available"
        
        # Telegram message (with emojis and formatting)
        telegram_message = f"""
🔔 **TICKET ALERT!**

🎯 New tickets available for your monitored route:
📍 {ticket.route_from} → {ticket.route_to}
📅 {ticket.travel_date.strftime('%d.%m.%Y')}

🚆 **Train #{ticket.train_number}**
⏰ {ticket.departure_time} → {ticket.arrival_time}
{f"⌛ Duration: {ticket.duration}" if ticket.duration else ""}

{seats_text}

⚡ Alert sent: {datetime.now().strftime('%H:%M:%S')}
📋 Job ID: #{monitoring_job.id}
        """.strip()
        
        # Email HTML version
        email_html = f"""
        <html>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
            <div style="background: #f4f4f4; padding: 20px;">
                <div style="background: white; padding: 20px; border-radius: 8px; max-width: 600px; margin: 0 auto;">
                    <h1 style="color: #2E86AB; border-bottom: 2px solid #2E86AB; padding-bottom: 10px;">
                        🚂 RW.BY Ticket Alert
                    </h1>
                    
                    <div style="background: #e8f5e8; padding: 15px; border-radius: 5px; margin: 20px 0;">
                        <h2 style="color: #2E7D32; margin-top: 0;">New tickets available!</h2>
                        <p><strong>Route:</strong> {ticket.route_from} → {ticket.route_to}</p>
                        <p><strong>Date:</strong> {ticket.travel_date.strftime('%d.%m.%Y')}</p>
                    </div>
                    
                    <div style="border-left: 4px solid #2E86AB; padding-left: 15px; margin: 20px 0;">
                        <h3>Train #{ticket.train_number}</h3>
                        <p><strong>Departure:</strong> {ticket.departure_time}</p>
                        <p><strong>Arrival:</strong> {ticket.arrival_time}</p>
                        {f"<p><strong>Duration:</strong> {ticket.duration}</p>" if ticket.duration else ""}
                    </div>
                    
                    <div style="background: #f9f9f9; padding: 15px; border-radius: 5px;">
                        <h4>Available Seats:</h4>
                        <ul style="list-style: none; padding: 0;">
                            {chr(10).join([f"<li style='padding: 5px 0;'>💺 {seat_type.title()}: {count} seats | 💰 {ticket.prices.get(seat_type, 'N/A')} BYN</li>" for seat_type, count in ticket.available_seats.items() if count > 0])}
                        </ul>
                    </div>
                    
                    <div style="text-align: center; margin: 30px 0;">
                        <a href="{self._generate_booking_url(ticket)}" 
                           style="background: #2E86AB; color: white; padding: 12px 24px; text-decoration: none; border-radius: 5px; display: inline-block;">
                            🚀 Book Now
                        </a>
                    </div>
                    
                    <p style="color: #666; font-size: 12px; text-align: center;">
                        Alert sent: {datetime.now().strftime('%d.%m.%Y %H:%M:%S')} | Job ID: #{monitoring_job.id}
                    </p>
                </div>
            </div>
        </body>
        </html>
        """
        
        # Email text version
        email_text = f"""
RW.BY TICKET ALERT

New tickets available for your monitored route:
Route: {ticket.route_from} -> {ticket.route_to}
Date: {ticket.travel_date.strftime('%d.%m.%Y')}

Train #{ticket.train_number}
Departure: {ticket.departure_time}
Arrival: {ticket.arrival_time}
{f"Duration: {ticket.duration}" if ticket.duration else ""}

Available Seats:
{chr(10).join([f"- {seat_type.title()}: {count} seats | {ticket.prices.get(seat_type, 'N/A')} BYN" for seat_type, count in ticket.available_seats.items() if count > 0])}

Book now: {self._generate_booking_url(ticket)}

Alert sent: {datetime.now().strftime('%d.%m.%Y %H:%M:%S')}
Job ID: #{monitoring_job.id}
        """.strip()
        
        # SMS version (shorter)
        sms_message = f"""
RW.BY Alert: Train #{ticket.train_number} tickets available!
{ticket.route_from}->{ticket.route_to} on {ticket.travel_date.strftime('%d.%m')}
{ticket.departure_time}->{ticket.arrival_time}
Book: {self._generate_booking_url(ticket)}
        """.strip()
        
        return {
            'telegram': telegram_message,
            'email_html': email_html,
            'email_text': email_text,
            'sms': sms_message
        }
    
    def _format_price_change_alert(self, ticket: Ticket, 
                                 old_price: float, new_price: float) -> Dict[str, str]:
        """Format price change alert"""
        price_change = new_price - old_price
        change_emoji = "📉" if price_change < 0 else "📈"
        change_text = "decreased" if price_change < 0 else "increased"
        
        message = f"""
{change_emoji} **PRICE CHANGE ALERT**

🚆 Train #{ticket.train_number}
📍 {ticket.route_from} → {ticket.route_to}
📅 {ticket.travel_date.strftime('%d.%m.%Y')}

💰 Price {change_text}:
• Old: {old_price:.2f} BYN
• New: {new_price:.2f} BYN
• Change: {price_change:+.2f} BYN

⏰ {ticket.departure_time} → {ticket.arrival_time}
        """.strip()
        
        return {'telegram': message}
    
    def _format_monitoring_summary(self, summary_data: Dict[str, Any]) -> Dict[str, str]:
        """Format monitoring summary message"""
        
        telegram_message = f"""
📊 **Daily Monitoring Summary**

📅 Date: {summary_data['date']}
🔍 Active Jobs: {summary_data['active_jobs']}
🎯 Tickets Found: {summary_data['tickets_found']}
🔔 Alerts Sent: {summary_data['alerts_sent']}

🚂 **Top Routes:**
{chr(10).join([f"• {route}: {count} tickets" for route, count in summary_data.get('top_routes', [])[:3]])}

💡 **Tip:** Use /status to manage your monitoring jobs.
        """.strip()
        
        return {
            'telegram': telegram_message,
            'email_html': telegram_message.replace('**', '<b>').replace('**', '</b>'),
            'email_text': telegram_message.replace('**', '').replace('*', '')
        }
    
    def _generate_booking_url(self, ticket: Ticket) -> str:
        """Generate booking URL for ticket"""
        from urllib.parse import urlencode
        
        params = {
            'date': ticket.travel_date.strftime('%Y-%m-%d'),
            'from': ticket.route_from,
            'to': ticket.route_to,
            'train': ticket.train_number
        }
        
        return f"{settings.rw_by_base_url}?{urlencode(params)}"
    
    async def _log_notification(self, user_id: int, monitoring_job_id: Optional[int], 
                              ticket_id: Optional[int], notification_type: str,
                              channel: str, message: str, status: str,
                              error_message: Optional[str] = None):
        """Log notification to database"""
        try:
            with DatabaseManager() as db:
                db.create_notification(
                    user_id=user_id,
                    monitoring_job_id=monitoring_job_id,
                    ticket_id=ticket_id,
                    notification_type=notification_type,
                    channel=channel,
                    message=message,
                    delivery_status=status,
                    delivered_at=datetime.utcnow() if status == 'sent' else None,
                    error_message=error_message
                )
        except Exception as e:
            logger.error(f"Error logging notification: {str(e)}")
    
    async def send_bulk_notifications(self, notifications: List[Dict[str, Any]]) -> Dict[str, int]:
        """Send multiple notifications efficiently"""
        results = {'sent': 0, 'failed': 0}
        
        # Group notifications by channel for batch processing
        grouped_notifications = {
            'telegram': [],
            'email': [],
            'sms': []
        }
        
        for notification in notifications:
            channel = notification.get('channel', 'telegram')
            if channel in grouped_notifications:
                grouped_notifications[channel].append(notification)
        
        # Process each channel
        for channel, channel_notifications in grouped_notifications.items():
            if not channel_notifications:
                continue
            
            try:
                if channel == 'telegram':
                    success_count = await self._send_bulk_telegram(channel_notifications)
                elif channel == 'email':
                    success_count = await self._send_bulk_email(channel_notifications)
                elif channel == 'sms':
                    success_count = await self._send_bulk_sms(channel_notifications)
                else:
                    success_count = 0
                
                results['sent'] += success_count
                results['failed'] += len(channel_notifications) - success_count
                
            except Exception as e:
                logger.error(f"Error sending bulk {channel} notifications: {str(e)}")
                results['failed'] += len(channel_notifications)
        
        return results
    
    async def _send_bulk_telegram(self, notifications: List[Dict[str, Any]]) -> int:
        """Send bulk Telegram notifications"""
        success_count = 0
        
        for notification in notifications:
            try:
                await self.telegram_bot.send_message(
                    chat_id=notification['chat_id'],
                    text=notification['message'],
                    parse_mode='Markdown'
                )
                success_count += 1
                
                # Add small delay to avoid rate limiting
                await asyncio.sleep(0.1)
                
            except Exception as e:
                logger.error(f"Error sending Telegram notification: {str(e)}")
        
        return success_count
    
    async def _send_bulk_email(self, notifications: List[Dict[str, Any]]) -> int:
        """Send bulk email notifications"""
        if not self.sendgrid_client:
            return 0
        
        success_count = 0
        
        for notification in notifications:
            try:
                success = await self._send_email_message(
                    notification['email'],
                    notification['subject'],
                    notification['html_content'],
                    notification['text_content']
                )
                if success:
                    success_count += 1
                    
            except Exception as e:
                logger.error(f"Error sending email notification: {str(e)}")
        
        return success_count
    
    async def _send_bulk_sms(self, notifications: List[Dict[str, Any]]) -> int:
        """Send bulk SMS notifications"""
        if not self.twilio_client:
            return 0
        
        success_count = 0
        
        for notification in notifications:
            try:
                message = self.twilio_client.messages.create(
                    body=notification['message'],
                    from_=settings.twilio_phone_number,
                    to=notification['phone']
                )
                
                if message.status in ['queued', 'sent', 'delivered']:
                    success_count += 1
                    
            except Exception as e:
                logger.error(f"Error sending SMS notification: {str(e)}")
        
        return success_count


# Utility functions
async def send_test_notification(user_id: int, channel: str = 'telegram') -> bool:
    """Send test notification to user"""
    service = NotificationService()
    
    with DatabaseManager() as db:
        user = db.get_user_by_telegram_id(user_id)
        if not user:
            return False
        
        test_message = f"""
🧪 **Test Notification**

This is a test message from RW.BY Ticket Bot.

✅ Your {channel} notifications are working correctly!
📅 Sent: {datetime.now().strftime('%d.%m.%Y %H:%M:%S')}

Use /settings to configure your notification preferences.
        """.strip()
        
        if channel == 'telegram':
            return await service._send_telegram_message(user.telegram_id, test_message, 'test')
        elif channel == 'email' and user.email:
            return await service._send_email_message(
                user.email,
                "RW.BY Bot - Test Notification",
                f"<p>{test_message.replace(chr(10), '<br>')}</p>",
                test_message
            )
        
        return False


if __name__ == "__main__":
    # Test notification service
    import asyncio
    
    async def test_notifications():
        service = NotificationService()
        
        # Test formatting
        from datetime import date, time, timedelta
        
        test_ticket = {
            'train_number': '645',
            'route_from': 'Минск-Пассажирский',
            'route_to': 'Могилев', 
            'travel_date': date.today() + timedelta(days=1),
            'departure_time': time(8, 15),
            'arrival_time': time(10, 45),
            'duration': timedelta(hours=2, minutes=30),
            'available_seats': {'сидячий': 45, 'плацкартный': 12, 'купейный': 6},
            'prices': {'сидячий': 8.50, 'плацкартный': 15.80, 'купейный': 24.30}
        }
        
        class MockTicket:
            def __init__(self, data):
                for key, value in data.items():
                    setattr(self, key, value)
        
        class MockJob:
            id = 123
        
        ticket = MockTicket(test_ticket)
        job = MockJob()
        
        message_data = service._format_ticket_alert(ticket, job)
        print("Formatted Telegram message:")
        print(message_data['telegram'])
        print("\n" + "="*50 + "\n")
        print("Formatted Email HTML:")
        print(message_data['email_html'])
    
    asyncio.run(test_notifications())
