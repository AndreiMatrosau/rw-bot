"""
Main application entry point for RW.BY Ticket Bot
Combines Telegram bot and monitoring service
"""
import asyncio
import logging
import signal
import sys
from pathlib import Path

# Add current directory to path for imports
sys.path.append(str(Path(__file__).parent))

from telegram_bot import RWByTelegramBot
from monitor import TicketMonitor
from database import init_db
from config import settings

# Setup logging
logging.basicConfig(
    level=getattr(logging, settings.log_level.upper()),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('rw_by_bot.log')
    ]
)
logger = logging.getLogger(__name__)

# Initialize Sentry if configured
if settings.sentry_dsn:
    import sentry_sdk
    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.environment,
        traces_sample_rate=0.1 if settings.environment == 'production' else 1.0
    )


class RWByBotApplication:
    """Main application class"""
    
    def __init__(self):
        self.telegram_bot = None
        self.monitor = None
        self.running = False
    
    async def start(self):
        """Start the application"""
        try:
            logger.info(f"Starting {settings.app_name} v{settings.app_version}")
            
            # Initialize database
            logger.info("Initializing database...")
            init_db()
            
            # Create bot and monitor instances
            self.telegram_bot = RWByTelegramBot()
            self.monitor = TicketMonitor()
            
            # Start monitoring service
            logger.info("Starting monitoring service...")
            await self.monitor.start()
            
            # Setup signal handlers for graceful shutdown
            self._setup_signal_handlers()
            
            # Start Telegram bot (this will block)
            logger.info("Starting Telegram bot...")
            self.running = True
            
            # Run bot in a separate task
            bot_task = asyncio.create_task(self._run_telegram_bot())
            
            # Wait for shutdown signal
            await self._wait_for_shutdown()
            
            # Cancel bot task
            bot_task.cancel()
            
        except Exception as e:
            logger.error(f"Error starting application: {str(e)}")
            raise
    
    async def stop(self):
        """Stop the application"""
        if not self.running:
            return
        
        logger.info("Stopping RW.BY Bot Application...")
        self.running = False
        
        # Stop monitoring service
        if self.monitor:
            await self.monitor.stop()
        
        # Stop Telegram bot
        if self.telegram_bot and self.telegram_bot.application:
            await self.telegram_bot.application.stop()
            await self.telegram_bot.application.shutdown()
        
        logger.info("Application stopped successfully")
    
    def _setup_signal_handlers(self):
        """Setup signal handlers for graceful shutdown"""
        def signal_handler(signum, frame):
            logger.info(f"Received signal {signum}, initiating shutdown...")
            asyncio.create_task(self.stop())
        
        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)
    
    async def _run_telegram_bot(self):
        """Run Telegram bot"""
        try:
            # Setup bot commands
            await self.telegram_bot.setup_bot_commands()
            
            # Start polling
            await self.telegram_bot.application.initialize()
            await self.telegram_bot.application.start()
            await self.telegram_bot.application.updater.start_polling()
            
            # Keep running until stopped
            while self.running:
                await asyncio.sleep(1)
                
        except asyncio.CancelledError:
            logger.info("Telegram bot task cancelled")
        except Exception as e:
            logger.error(f"Error running Telegram bot: {str(e)}")
            raise
        finally:
            # Cleanup bot
            try:
                if self.telegram_bot.application:
                    await self.telegram_bot.application.updater.stop()
                    await self.telegram_bot.application.stop()
                    await self.telegram_bot.application.shutdown()
            except Exception as e:
                logger.error(f"Error stopping Telegram bot: {str(e)}")
    
    async def _wait_for_shutdown(self):
        """Wait for shutdown signal"""
        try:
            while self.running:
                await asyncio.sleep(1)
        except KeyboardInterrupt:
            logger.info("Keyboard interrupt received")
            await self.stop()


async def main():
    """Main application entry point"""
    app = RWByBotApplication()
    
    try:
        await app.start()
    except KeyboardInterrupt:
        logger.info("Application interrupted by user")
    except Exception as e:
        logger.error(f"Application error: {str(e)}")
        return 1
    finally:
        await app.stop()
    
    return 0


if __name__ == "__main__":
    # Check if we have required configuration
    if not settings.telegram_bot_token:
        logger.error("TELEGRAM_BOT_TOKEN is required")
        sys.exit(1)
    
    if not settings.database_url:
        logger.error("DATABASE_URL is required")
        sys.exit(1)
    
    # Run the application
    try:
        exit_code = asyncio.run(main())
        sys.exit(exit_code)
    except Exception as e:
        logger.error(f"Fatal error: {str(e)}")
        sys.exit(1)
