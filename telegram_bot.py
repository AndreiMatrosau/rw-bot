"""
Telegram bot implementation for RW.BY ticket monitoring
"""
import asyncio
import logging
from datetime import datetime, date, timedelta
from typing import Dict, List, Optional

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, BotCommand
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler, MessageHandler,
    filters, ContextTypes, ConversationHandler
)
from telegram.constants import ParseMode

from config import settings, COMMANDS
from database import DatabaseManager, User, MonitoringJob
from scraper import quick_ticket_check, format_ticket_info
from notifications import NotificationService

# Setup logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Conversation states
(
    WAITING_FOR_DATE,
    WAITING_FOR_DATE_RANGE,
    WAITING_FOR_PREFERENCES,
    SELECTING_SEAT_TYPES,
    SETTING_PRICE_RANGE
) = range(5)


class RWByTelegramBot:
    """Main Telegram bot class"""
    
    def __init__(self):
        self.application = Application.builder().token(settings.telegram_bot_token).build()
        self.notification_service = NotificationService()
        self._setup_handlers()
    
    def _setup_handlers(self):
        """Setup command and callback handlers"""
        # Command handlers
        self.application.add_handler(CommandHandler("start", self.start_command))
        self.application.add_handler(CommandHandler("help", self.help_command))
        self.application.add_handler(CommandHandler("check", self.check_command))
        self.application.add_handler(CommandHandler("monitor", self.monitor_command))
        self.application.add_handler(CommandHandler("stop", self.stop_monitoring_command))
        self.application.add_handler(CommandHandler("status", self.status_command))
        self.application.add_handler(CommandHandler("history", self.history_command))
        self.application.add_handler(CommandHandler("settings", self.settings_command))
        
        # Callback query handler for inline keyboards
        self.application.add_handler(CallbackQueryHandler(self.button_callback))
        
        # Conversation handler for monitoring setup
        monitor_conv_handler = ConversationHandler(
            entry_points=[CommandHandler("monitor_setup", self.start_monitor_setup)],
            states={
                WAITING_FOR_DATE_RANGE: [MessageHandler(filters.TEXT, self.receive_date_range)],
                SELECTING_SEAT_TYPES: [CallbackQueryHandler(self.select_seat_types)],
                SETTING_PRICE_RANGE: [MessageHandler(filters.TEXT, self.receive_price_range)],
            },
            fallbacks=[CommandHandler("cancel", self.cancel_setup)]
        )
        self.application.add_handler(monitor_conv_handler)
        
        # Error handler
        self.application.add_error_handler(self.error_handler)
    
    async def start_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /start command"""
        user = update.effective_user
        
        # Create or get user from database
        with DatabaseManager() as db:
            db_user = db.get_user_by_telegram_id(user.id)
            if not db_user:
                db_user = db.create_user(
                    telegram_id=user.id,
                    username=user.username,
                    first_name=user.first_name,
                    last_name=user.last_name,
                    language_code=user.language_code
                )
                logger.info(f"New user registered: {user.id} ({user.username})")
            else:
                # Update user info
                db.update_user(
                    db_user,
                    username=user.username,
                    first_name=user.first_name,
                    last_name=user.last_name
                )
        
        welcome_message = f"""
🚂 Welcome to RW.BY Ticket Monitor Bot!

Hello {user.first_name}! I help you monitor train tickets for Belarus Railways.

📍 **Default Route:** Минск-Пассажирский → Могилев

🔧 **Available Commands:**
/check <date> - Check tickets for specific date
/monitor - Start monitoring tickets
/status - Show your monitoring status  
/stop - Stop all monitoring
/settings - Configure preferences
/history - View your search history
/help - Show detailed help

💡 **Quick Start:**
Try `/check {(date.today() + timedelta(days=1)).strftime('%Y-%m-%d')}` to check tomorrow's tickets!

🔔 You'll receive instant notifications when tickets become available for your monitored dates.
        """
        
        # Create inline keyboard for quick actions
        keyboard = [
            [
                InlineKeyboardButton("🔍 Check Tickets", callback_data="quick_check"),
                InlineKeyboardButton("📋 Start Monitoring", callback_data="start_monitoring")
            ],
            [
                InlineKeyboardButton("⚙️ Settings", callback_data="settings"),
                InlineKeyboardButton("❓ Help", callback_data="help")
            ]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await update.message.reply_text(
            welcome_message,
            reply_markup=reply_markup,
            parse_mode=ParseMode.MARKDOWN
        )
    
    async def help_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /help command"""
        help_message = """
🚂 **RW.BY Ticket Monitor Bot - Help**

**🔍 Checking Tickets:**
• `/check 2025-02-15` - Check tickets for specific date
• `/check tomorrow` - Check tomorrow's tickets
• `/check today` - Check today's tickets

**📋 Monitoring:**
• `/monitor` - Start interactive monitoring setup
• `/monitor 2025-02-15 2025-02-20` - Monitor date range
• `/status` - View your active monitoring jobs
• `/stop` - Stop all monitoring
• `/stop 123` - Stop specific monitoring job

**⚙️ Settings:**
• `/settings` - Configure your preferences
• Notification preferences (Telegram/Email/SMS)
• Seat type preferences
• Price range filters
• Time preferences

**📊 History:**
• `/history` - View your search history
• See past ticket availability
• Track price changes

**🔔 Notifications:**
You'll receive instant alerts when:
• Tickets become available for monitored dates
• Prices change for your preferred routes
• New trains are added to the schedule

**💡 Tips:**
• Use date format: YYYY-MM-DD (e.g., 2025-02-15)
• Set up monitoring for multiple date ranges
• Enable notifications for best experience
• Check your status regularly

**🆘 Support:**
If you encounter any issues, contact @admin
        """
        
        await update.message.reply_text(help_message, parse_mode=ParseMode.MARKDOWN)
    
    async def check_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /check command"""
        if not context.args:
            await update.message.reply_text(
                "Please specify a date!\n\n"
                "Examples:\n"
                "• `/check 2025-02-15`\n"
                "• `/check tomorrow`\n"
                "• `/check today`",
                parse_mode=ParseMode.MARKDOWN
            )
            return
        
        date_str = context.args[0].lower()
        
        # Parse date
        try:
            if date_str == "today":
                check_date = date.today()
            elif date_str == "tomorrow":
                check_date = date.today() + timedelta(days=1)
            else:
                check_date = datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError:
            await update.message.reply_text(
                "❌ Invalid date format!\n\n"
                "Please use YYYY-MM-DD format (e.g., 2025-02-15) or 'today'/'tomorrow'"
            )
            return
        
        # Check if date is not in the past
        if check_date < date.today():
            await update.message.reply_text(
                "❌ Cannot check tickets for past dates!\n"
                "Please select today or a future date."
            )
            return
        
        # Send "searching" message
        searching_msg = await update.message.reply_text(
            f"🔍 Searching tickets for {check_date.strftime('%d.%m.%Y')}...\n"
            f"📍 Route: {settings.default_route_from} → {settings.default_route_to}\n\n"
            "⏳ This may take a few seconds..."
        )
        
        try:
            # Search for tickets
            tickets = await quick_ticket_check(check_date)
            
            if not tickets:
                await searching_msg.edit_text(
                    f"😔 No tickets found for {check_date.strftime('%d.%m.%Y')}\n\n"
                    "This could mean:\n"
                    "• No trains on this route for this date\n"
                    "• All tickets are sold out\n"
                    "• Technical issue with the railway website\n\n"
                    "💡 Try checking a different date or set up monitoring!"
                )
                return
            
            # Format response
            response_lines = [
                f"🚂 **Ticket Availability: {settings.default_route_from} → {settings.default_route_to}**",
                f"📅 **Date:** {check_date.strftime('%d.%m.%Y')}",
                f"🕐 **Last updated:** {datetime.now().strftime('%H:%M:%S')}",
                "",
            ]
            
            for i, ticket in enumerate(tickets[:5], 1):  # Limit to 5 tickets
                response_lines.append(f"**{i}. {format_ticket_info(ticket)}**")
                response_lines.append("")
            
            if len(tickets) > 5:
                response_lines.append(f"... and {len(tickets) - 5} more trains")
                response_lines.append("")
            
            response_lines.extend([
                "🔔 Want to monitor this route? Use `/monitor`",
                "⚙️ Customize preferences with `/settings`"
            ])
            
            response_text = "\n".join(response_lines)
            
            # Create action buttons
            keyboard = [
                [
                    InlineKeyboardButton("📋 Monitor This Date", 
                                       callback_data=f"monitor_{check_date.strftime('%Y-%m-%d')}"),
                    InlineKeyboardButton("🔄 Refresh", 
                                       callback_data=f"refresh_{check_date.strftime('%Y-%m-%d')}")
                ],
                [InlineKeyboardButton("📊 View History", callback_data="history")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await searching_msg.edit_text(
                response_text,
                reply_markup=reply_markup,
                parse_mode=ParseMode.MARKDOWN
            )
            
        except Exception as e:
            logger.error(f"Error checking tickets: {str(e)}")
            await searching_msg.edit_text(
                "❌ Sorry, there was an error checking tickets.\n\n"
                "This could be due to:\n"
                "• Railway website maintenance\n"
                "• Network connectivity issues\n"
                "• High server load\n\n"
                "Please try again in a few minutes."
            )
    
    async def monitor_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /monitor command"""
        user_id = update.effective_user.id
        
        if len(context.args) == 2:
            # Quick monitoring setup with date range
            try:
                date_from = datetime.strptime(context.args[0], "%Y-%m-%d").date()
                date_to = datetime.strptime(context.args[1], "%Y-%m-%d").date()
                
                if date_from < date.today():
                    await update.message.reply_text(
                        "❌ Start date cannot be in the past!"
                    )
                    return
                
                if date_to < date_from:
                    await update.message.reply_text(
                        "❌ End date must be after start date!"
                    )
                    return
                
                # Create monitoring job
                with DatabaseManager() as db:
                    user = db.get_user_by_telegram_id(user_id)
                    if user:
                        job = db.create_monitoring_job(
                            user_id=user.id,
                            date_from=date_from,
                            date_to=date_to
                        )
                        
                        await update.message.reply_text(
                            f"✅ **Monitoring Started!**\n\n"
                            f"📍 Route: {settings.default_route_from} → {settings.default_route_to}\n"
                            f"📅 Dates: {date_from.strftime('%d.%m.%Y')} - {date_to.strftime('%d.%m.%Y')}\n"
                            f"🔔 You'll receive notifications when tickets become available!\n\n"
                            f"📋 Job ID: #{job.id}\n"
                            f"Use `/status` to view all your monitoring jobs.",
                            parse_mode=ParseMode.MARKDOWN
                        )
                        
                        logger.info(f"Monitoring job created for user {user_id}: {job.id}")
            
            except ValueError:
                await update.message.reply_text(
                    "❌ Invalid date format!\n\n"
                    "Use: `/monitor YYYY-MM-DD YYYY-MM-DD`\n"
                    "Example: `/monitor 2025-02-15 2025-02-20`"
                )
        else:
            # Interactive monitoring setup
            keyboard = [
                [
                    InlineKeyboardButton("📅 Quick Setup (7 days)", callback_data="quick_monitor_7"),
                    InlineKeyboardButton("📅 Quick Setup (14 days)", callback_data="quick_monitor_14")
                ],
                [
                    InlineKeyboardButton("⚙️ Custom Setup", callback_data="custom_monitor"),
                    InlineKeyboardButton("📋 View Current Jobs", callback_data="view_jobs")
                ]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await update.message.reply_text(
                "🎯 **Set up ticket monitoring**\n\n"
                f"📍 Route: {settings.default_route_from} → {settings.default_route_to}\n\n"
                "Choose your monitoring option:",
                reply_markup=reply_markup,
                parse_mode=ParseMode.MARKDOWN
            )
    
    async def status_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /status command"""
        user_id = update.effective_user.id
        
        with DatabaseManager() as db:
            user = db.get_user_by_telegram_id(user_id)
            if not user:
                await update.message.reply_text("❌ User not found. Please use /start first.")
                return
            
            jobs = db.get_user_monitoring_jobs(user.id)
            
            if not jobs:
                await update.message.reply_text(
                    "📋 **No active monitoring jobs**\n\n"
                    "Use `/monitor` to start monitoring tickets!\n"
                    "Or `/check <date>` to search for specific dates.",
                    parse_mode=ParseMode.MARKDOWN
                )
                return
            
            status_lines = [
                "📋 **Your Active Monitoring Jobs:**\n"
            ]
            
            for job in jobs:
                days_left = (job.date_to - date.today()).days
                status_emoji = "🟢" if days_left > 0 else "🔴"
                
                status_lines.append(
                    f"{status_emoji} **Job #{job.id}**\n"
                    f"📅 {job.date_from.strftime('%d.%m.%Y')} - {job.date_to.strftime('%d.%m.%Y')}\n"
                    f"📍 {job.route_from} → {job.route_to}\n"
                    f"⏱️ Last checked: {job.last_checked.strftime('%d.%m %H:%M') if job.last_checked else 'Never'}\n"
                    f"🎯 Days left: {max(0, days_left)}\n"
                )
            
            status_lines.extend([
                "\n💡 **Tips:**",
                "• Use `/stop <job_id>` to stop specific job",
                "• Use `/stop` to stop all monitoring",
                "• Jobs automatically stop after end date"
            ])
            
            # Add action buttons
            keyboard = [
                [
                    InlineKeyboardButton("🛑 Stop All", callback_data="stop_all_jobs"),
                    InlineKeyboardButton("🔄 Refresh", callback_data="refresh_status")
                ],
                [InlineKeyboardButton("➕ Add New Job", callback_data="start_monitoring")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await update.message.reply_text(
                "\n".join(status_lines),
                reply_markup=reply_markup,
                parse_mode=ParseMode.MARKDOWN
            )
    
    async def stop_monitoring_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /stop command"""
        user_id = update.effective_user.id
        
        with DatabaseManager() as db:
            user = db.get_user_by_telegram_id(user_id)
            if not user:
                await update.message.reply_text("❌ User not found. Please use /start first.")
                return
            
            if context.args:
                # Stop specific job
                try:
                    job_id = int(context.args[0])
                    success = db.deactivate_monitoring_job(job_id)
                    
                    if success:
                        await update.message.reply_text(
                            f"✅ Monitoring job #{job_id} has been stopped."
                        )
                    else:
                        await update.message.reply_text(
                            f"❌ Job #{job_id} not found or already stopped."
                        )
                except ValueError:
                    await update.message.reply_text(
                        "❌ Invalid job ID. Use `/status` to see your jobs."
                    )
            else:
                # Stop all jobs
                jobs = db.get_user_monitoring_jobs(user.id)
                stopped_count = 0
                
                for job in jobs:
                    if db.deactivate_monitoring_job(job.id):
                        stopped_count += 1
                
                if stopped_count > 0:
                    await update.message.reply_text(
                        f"✅ Stopped {stopped_count} monitoring job(s).\n\n"
                        "Use `/monitor` to start monitoring again."
                    )
                else:
                    await update.message.reply_text(
                        "📋 No active monitoring jobs to stop.\n\n"
                        "Use `/monitor` to start monitoring tickets!"
                    )
    
    async def settings_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /settings command"""
        keyboard = [
            [
                InlineKeyboardButton("🔔 Notifications", callback_data="settings_notifications"),
                InlineKeyboardButton("🚂 Seat Types", callback_data="settings_seats")
            ],
            [
                InlineKeyboardButton("💰 Price Range", callback_data="settings_price"),
                InlineKeyboardButton("⏰ Time Preferences", callback_data="settings_time")
            ],
            [
                InlineKeyboardButton("🌐 Language", callback_data="settings_language"),
                InlineKeyboardButton("👤 Profile", callback_data="settings_profile")
            ]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await update.message.reply_text(
            "⚙️ **Settings**\n\n"
            "Configure your preferences:",
            reply_markup=reply_markup,
            parse_mode=ParseMode.MARKDOWN
        )
    
    async def history_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /history command"""
        user_id = update.effective_user.id
        
        with DatabaseManager() as db:
            user = db.get_user_by_telegram_id(user_id)
            if not user:
                await update.message.reply_text("❌ User not found. Please use /start first.")
                return
            
            # Get recent tickets for user's searches
            recent_tickets = db.get_recent_tickets(
                settings.default_route_from,
                settings.default_route_to,
                date.today(),
                limit=5
            )
            
            if not recent_tickets:
                await update.message.reply_text(
                    "📊 **No search history**\n\n"
                    "Start checking tickets with `/check <date>` to build your history!",
                    parse_mode=ParseMode.MARKDOWN
                )
                return
            
            history_lines = [
                "📊 **Recent Ticket Searches:**\n"
            ]
            
            for i, ticket in enumerate(recent_tickets, 1):
                history_lines.append(
                    f"**{i}. Train #{ticket.train_number}**\n"
                    f"📅 {ticket.travel_date.strftime('%d.%m.%Y')}\n"
                    f"⏰ {ticket.departure_time} → {ticket.arrival_time}\n"
                    f"🔍 Checked: {ticket.scraped_at.strftime('%d.%m %H:%M')}\n"
                )
            
            keyboard = [
                [InlineKeyboardButton("🔄 Refresh", callback_data="refresh_history")],
                [InlineKeyboardButton("🔍 Check New Date", callback_data="quick_check")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await update.message.reply_text(
                "\n".join(history_lines),
                reply_markup=reply_markup,
                parse_mode=ParseMode.MARKDOWN
            )
    
    async def button_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle callback queries from inline keyboards"""
        query = update.callback_query
        await query.answer()
        
        data = query.data
        
        if data == "quick_check":
            # Quick check for tomorrow
            tomorrow = date.today() + timedelta(days=1)
            context.args = [tomorrow.strftime("%Y-%m-%d")]
            await self.check_command(update, context)
        
        elif data == "start_monitoring":
            await self.monitor_command(update, context)
        
        elif data == "settings":
            await self.settings_command(update, context)
        
        elif data == "help":
            await self.help_command(update, context)
        
        elif data.startswith("monitor_"):
            # Monitor specific date
            date_str = data.split("_")[1]
            context.args = [date_str, date_str]
            await self.monitor_command(update, context)
        
        elif data.startswith("refresh_"):
            # Refresh ticket check
            date_str = data.split("_")[1]
            context.args = [date_str]
            await self.check_command(update, context)
        
        elif data.startswith("quick_monitor_"):
            # Quick monitoring setup
            days = int(data.split("_")[2])
            start_date = date.today() + timedelta(days=1)
            end_date = start_date + timedelta(days=days-1)
            
            context.args = [start_date.strftime("%Y-%m-%d"), end_date.strftime("%Y-%m-%d")]
            await self.monitor_command(update, context)
        
        elif data == "stop_all_jobs":
            await self.stop_monitoring_command(update, context)
        
        elif data == "refresh_status":
            await self.status_command(update, context)
        
        # Add more callback handlers as needed
        
    async def error_handler(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle errors"""
        logger.error(f"Update {update} caused error {context.error}")
        
        if update and update.effective_message:
            await update.effective_message.reply_text(
                "❌ An unexpected error occurred. Please try again later.\n\n"
                "If the problem persists, please contact support."
            )
    
    async def setup_bot_commands(self):
        """Setup bot commands menu"""
        commands = [BotCommand(command, description) for command, description in COMMANDS]
        await self.application.bot.set_my_commands(commands)
    
    def run(self):
        """Run the bot"""
        logger.info("Starting RW.BY Ticket Monitor Bot...")
        
        # Setup commands
        asyncio.create_task(self.setup_bot_commands())
        
        # Start polling
        self.application.run_polling()


# Conversation handlers for complex interactions
async def start_monitor_setup(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Start monitoring setup conversation"""
    await update.message.reply_text(
        "📅 **Custom Monitoring Setup**\n\n"
        "Please enter the date range you want to monitor.\n"
        "Format: YYYY-MM-DD YYYY-MM-DD\n\n"
        "Example: 2025-02-15 2025-02-25\n\n"
        "Or type /cancel to stop.",
        parse_mode=ParseMode.MARKDOWN
    )
    return WAITING_FOR_DATE_RANGE


async def receive_date_range(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Receive date range from user"""
    try:
        dates = update.message.text.split()
        if len(dates) != 2:
            raise ValueError("Two dates required")
        
        date_from = datetime.strptime(dates[0], "%Y-%m-%d").date()
        date_to = datetime.strptime(dates[1], "%Y-%m-%d").date()
        
        if date_from < date.today() or date_to < date_from:
            raise ValueError("Invalid date range")
        
        # Store dates in context
        context.user_data['date_from'] = date_from
        context.user_data['date_to'] = date_to
        
        # Ask for seat preferences
        keyboard = [
            [
                InlineKeyboardButton("🪑 Сидячий", callback_data="seat_сидячий"),
                InlineKeyboardButton("🛏️ Плацкартный", callback_data="seat_плацкартный")
            ],
            [
                InlineKeyboardButton("🚪 Купейный", callback_data="seat_купейный"),
                InlineKeyboardButton("⭐ СВ", callback_data="seat_СВ")
            ],
            [InlineKeyboardButton("✅ All Types", callback_data="seat_all")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await update.message.reply_text(
            f"✅ Date range: {date_from.strftime('%d.%m.%Y')} - {date_to.strftime('%d.%m.%Y')}\n\n"
            "🚂 Select preferred seat types:",
            reply_markup=reply_markup,
            parse_mode=ParseMode.MARKDOWN
        )
        
        return SELECTING_SEAT_TYPES
        
    except ValueError:
        await update.message.reply_text(
            "❌ Invalid format! Please use: YYYY-MM-DD YYYY-MM-DD\n"
            "Example: 2025-02-15 2025-02-25\n\n"
            "Or type /cancel to stop."
        )
        return WAITING_FOR_DATE_RANGE


async def select_seat_types(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle seat type selection"""
    query = update.callback_query
    await query.answer()
    
    # Process seat selection and create monitoring job
    # Implementation continues...
    
    return ConversationHandler.END


async def cancel_setup(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Cancel setup conversation"""
    await update.message.reply_text(
        "❌ Setup cancelled.\n\n"
        "Use `/monitor` to try again or `/help` for assistance."
    )
    return ConversationHandler.END


if __name__ == "__main__":
    bot = RWByTelegramBot()
    bot.run()
