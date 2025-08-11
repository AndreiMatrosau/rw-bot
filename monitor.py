"""
Monitoring and scheduling service for RW.BY ticket bot
Handles automated ticket checking and alert sending
"""
import asyncio
import logging
from datetime import datetime, date, timedelta
from typing import List, Dict, Set, Any, Optional
import random

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.triggers.cron import CronTrigger

from config import settings
from database import DatabaseManager, MonitoringJob, User, Ticket
from scraper import RWByTicketScraper, format_ticket_info
from notifications import NotificationService

logger = logging.getLogger(__name__)


class TicketMonitor:
    """Main monitoring service for ticket availability"""
    
    def __init__(self):
        self.scheduler = AsyncIOScheduler()
        self.scraper = RWByTicketScraper()
        self.notification_service = NotificationService()
        self.active_jobs: Dict[int, Dict] = {}
        self.last_seen_tickets: Dict[str, Set[str]] = {}
        self.running = False
    
    async def start(self):
        """Start the monitoring service"""
        if self.running:
            return
        
        logger.info("Starting RW.BY Ticket Monitor...")
        
        # Initialize scheduler jobs
        await self._setup_scheduler_jobs()
        
        # Start scheduler
        self.scheduler.start()
        self.running = True
        
        logger.info("Ticket Monitor started successfully")
    
    async def stop(self):
        """Stop the monitoring service"""
        if not self.running:
            return
        
        logger.info("Stopping RW.BY Ticket Monitor...")
        
        # Stop scheduler
        self.scheduler.shutdown(wait=False)
        
        # Cleanup scraper
        self.scraper.close()
        
        self.running = False
        logger.info("Ticket Monitor stopped")
    
    async def _setup_scheduler_jobs(self):
        """Setup scheduled jobs"""
        
        # Main monitoring job - runs every 2-10 minutes with randomization
        self.scheduler.add_job(
            self._run_monitoring_cycle,
            IntervalTrigger(minutes=5),
            id='main_monitoring',
            max_instances=1,
            coalesce=True,
            jitter=120  # Add randomness ±2 minutes
        )
        
        # Job cleanup - runs every hour
        self.scheduler.add_job(
            self._cleanup_expired_jobs,
            IntervalTrigger(hours=1),
            id='job_cleanup',
            max_instances=1
        )
        
        # Daily summary - runs at 20:00
        self.scheduler.add_job(
            self._send_daily_summaries,
            CronTrigger(hour=20, minute=0),
            id='daily_summary',
            max_instances=1
        )
        
        # Database maintenance - runs at 02:00
        self.scheduler.add_job(
            self._database_maintenance,
            CronTrigger(hour=2, minute=0),
            id='db_maintenance',
            max_instances=1
        )
        
        # Health check - runs every 30 minutes
        self.scheduler.add_job(
            self._health_check,
            IntervalTrigger(minutes=30),
            id='health_check',
            max_instances=1
        )
    
    async def _run_monitoring_cycle(self):
        """Run a complete monitoring cycle"""
        try:
            logger.info("Starting monitoring cycle...")
            
            # Get active monitoring jobs
            with DatabaseManager() as db:
                active_jobs = db.get_active_monitoring_jobs()
            
            if not active_jobs:
                logger.debug("No active monitoring jobs found")
                return
            
            # Group jobs by date and route for efficient processing
            job_groups = self._group_monitoring_jobs(active_jobs)
            
            # Process each group
            tickets_found = 0
            alerts_sent = 0
            
            for group_key, jobs in job_groups.items():
                route_from, route_to, check_date = group_key
                
                try:
                    # Check tickets for this route and date
                    tickets = await self._check_route_tickets(route_from, route_to, check_date)
                    tickets_found += len(tickets)
                    
                    if tickets:
                        # Process alerts for matching jobs
                        sent_count = await self._process_ticket_alerts(jobs, tickets)
                        alerts_sent += sent_count
                    
                    # Update job check times
                    await self._update_job_check_times(jobs)
                    
                    # Add delay between route checks to avoid overwhelming server
                    await asyncio.sleep(random.uniform(2, 5))
                    
                except Exception as e:
                    logger.error(f"Error checking route {route_from} → {route_to} on {check_date}: {str(e)}")
                    continue
            
            logger.info(f"Monitoring cycle completed: {tickets_found} tickets found, {alerts_sent} alerts sent")
            
        except Exception as e:
            logger.error(f"Error in monitoring cycle: {str(e)}")
    
    def _group_monitoring_jobs(self, jobs: List[MonitoringJob]) -> Dict[tuple, List[MonitoringJob]]:
        """Group monitoring jobs by route and date for efficient processing"""
        groups = {}
        today = date.today()
        
        for job in jobs:
            # Skip jobs that need checking based on their interval
            if job.last_checked:
                time_since_check = datetime.utcnow() - job.last_checked
                if time_since_check.total_seconds() < (job.check_interval_minutes * 60):
                    continue
            
            # Generate dates to check for this job
            current_date = max(job.date_from, today)
            end_date = min(job.date_to, today + timedelta(days=30))  # Limit to 30 days ahead
            
            while current_date <= end_date:
                group_key = (job.route_from, job.route_to, current_date)
                
                if group_key not in groups:
                    groups[group_key] = []
                
                groups[group_key].append(job)
                current_date += timedelta(days=1)
        
        return groups
    
    async def _check_route_tickets(self, route_from: str, route_to: str, 
                                 check_date: date) -> List[Dict[str, Any]]:
        """Check tickets for specific route and date"""
        try:
            logger.debug(f"Checking tickets: {route_from} → {route_to} on {check_date}")
            
            # Get tickets from scraper
            tickets = await self.scraper.search_tickets(check_date, route_from, route_to)
            
            if tickets:
                # Save tickets to database
                saved_tickets = await self.scraper.save_tickets_to_db(tickets)
                logger.debug(f"Found and saved {len(saved_tickets)} tickets")
                
                # Check for new tickets (compare with last seen)
                new_tickets = self._filter_new_tickets(tickets, route_from, route_to, check_date)
                logger.debug(f"Found {len(new_tickets)} new tickets")
                
                return new_tickets
            
            return []
            
        except Exception as e:
            logger.error(f"Error checking route tickets: {str(e)}")
            return []
    
    def _filter_new_tickets(self, tickets: List[Dict[str, Any]], 
                          route_from: str, route_to: str, check_date: date) -> List[Dict[str, Any]]:
        """Filter out tickets we've already seen"""
        route_key = f"{route_from}_{route_to}_{check_date}"
        
        if route_key not in self.last_seen_tickets:
            self.last_seen_tickets[route_key] = set()
        
        new_tickets = []
        current_ticket_ids = set()
        
        for ticket in tickets:
            # Create unique ticket identifier
            ticket_id = f"{ticket['train_number']}_{ticket['departure_time']}_{ticket['available_seats']}"
            current_ticket_ids.add(ticket_id)
            
            # Check if this is a new ticket or has new availability
            if ticket_id not in self.last_seen_tickets[route_key]:
                new_tickets.append(ticket)
        
        # Update last seen tickets
        self.last_seen_tickets[route_key] = current_ticket_ids
        
        # Clean up old entries (keep only last 7 days)
        self._cleanup_last_seen_tickets()
        
        return new_tickets
    
    def _cleanup_last_seen_tickets(self):
        """Clean up old last_seen_tickets entries"""
        cutoff_date = date.today() - timedelta(days=7)
        keys_to_remove = []
        
        for key in self.last_seen_tickets.keys():
            try:
                # Extract date from key (format: route_from_route_to_YYYY-MM-DD)
                date_str = key.split('_')[-1]
                ticket_date = datetime.strptime(date_str, '%Y-%m-%d').date()
                
                if ticket_date < cutoff_date:
                    keys_to_remove.append(key)
            except:
                # If we can't parse the date, remove the key
                keys_to_remove.append(key)
        
        for key in keys_to_remove:
            del self.last_seen_tickets[key]
    
    async def _process_ticket_alerts(self, jobs: List[MonitoringJob], 
                                   tickets: List[Dict[str, Any]]) -> int:
        """Process ticket alerts for matching jobs"""
        alerts_sent = 0
        
        with DatabaseManager() as db:
            for job in jobs:
                try:
                    # Get user for this job
                    user = db.session.query(User).filter(User.id == job.user_id).first()
                    if not user or not user.is_active:
                        continue
                    
                    # Filter tickets based on job preferences
                    matching_tickets = self._filter_tickets_for_job(tickets, job)
                    
                    if not matching_tickets:
                        continue
                    
                    # Send alerts for each matching ticket
                    for ticket_data in matching_tickets:
                        try:
                            # Convert dict to Ticket object for notification
                            ticket_obj = self._dict_to_ticket_obj(ticket_data)
                            
                            # Send alert
                            success = await self.notification_service.send_ticket_alert(
                                user, ticket_obj, job
                            )
                            
                            if success:
                                alerts_sent += 1
                                logger.info(f"Alert sent to user {user.telegram_id} for train {ticket_data['train_number']}")
                            
                            # Add small delay between alerts
                            await asyncio.sleep(0.5)
                            
                        except Exception as e:
                            logger.error(f"Error sending alert to user {user.telegram_id}: {str(e)}")
                            continue
                
                except Exception as e:
                    logger.error(f"Error processing job {job.id}: {str(e)}")
                    continue
        
        return alerts_sent
    
    def _filter_tickets_for_job(self, tickets: List[Dict[str, Any]], 
                              job: MonitoringJob) -> List[Dict[str, Any]]:
        """Filter tickets based on job preferences"""
        matching_tickets = []
        
        for ticket in tickets:
            # Check if ticket matches job criteria
            if not self._ticket_matches_job(ticket, job):
                continue
            
            # Check if ticket has available seats in preferred types
            has_preferred_seats = False
            for seat_type in job.seat_type_preferences or ['сидячий', 'плацкартный', 'купейный']:
                if ticket.get('available_seats', {}).get(seat_type, 0) > 0:
                    has_preferred_seats = True
                    break
            
            if not has_preferred_seats:
                continue
            
            # Check price range if specified
            if job.price_range_min or job.price_range_max:
                ticket_prices = ticket.get('prices', {})
                price_in_range = False
                
                for seat_type, price in ticket_prices.items():
                    if seat_type in (job.seat_type_preferences or ['сидячий', 'плацкартный', 'купейный']):
                        if self._price_in_range(price, job.price_range_min, job.price_range_max):
                            price_in_range = True
                            break
                
                if not price_in_range:
                    continue
            
            # Check time preferences if specified
            if job.preferred_departure_times:
                departure_time = ticket.get('departure_time')
                if departure_time and not self._time_in_preferences(departure_time, job.preferred_departure_times):
                    continue
            
            matching_tickets.append(ticket)
        
        return matching_tickets
    
    def _ticket_matches_job(self, ticket: Dict[str, Any], job: MonitoringJob) -> bool:
        """Check if ticket matches basic job criteria"""
        # Check route
        if ticket.get('route_from') != job.route_from or ticket.get('route_to') != job.route_to:
            return False
        
        # Check date range
        travel_date = ticket.get('travel_date')
        if not travel_date:
            return False
        
        if isinstance(travel_date, str):
            try:
                travel_date = datetime.strptime(travel_date, '%Y-%m-%d').date()
            except:
                return False
        
        if travel_date < job.date_from or travel_date > job.date_to:
            return False
        
        return True
    
    def _price_in_range(self, price: float, min_price: Optional[float], 
                       max_price: Optional[float]) -> bool:
        """Check if price is in specified range"""
        if min_price is not None and price < min_price:
            return False
        if max_price is not None and price > max_price:
            return False
        return True
    
    def _time_in_preferences(self, time_obj, preferred_times: List) -> bool:
        """Check if time matches preferences"""
        if not preferred_times:
            return True
        
        # Convert time to minutes for comparison
        if hasattr(time_obj, 'hour'):
            time_minutes = time_obj.hour * 60 + time_obj.minute
        else:
            return True
        
        # Check if time is within any preferred time window (±30 minutes)
        for pref_time in preferred_times:
            if hasattr(pref_time, 'hour'):
                pref_minutes = pref_time.hour * 60 + pref_time.minute
                if abs(time_minutes - pref_minutes) <= 30:
                    return True
        
        return False
    
    def _dict_to_ticket_obj(self, ticket_data: Dict[str, Any]) -> object:
        """Convert ticket dictionary to Ticket-like object for notifications"""
        class TicketObj:
            def __init__(self, data):
                self.train_number = data.get('train_number', '')
                self.route_from = data.get('route_from', '')
                self.route_to = data.get('route_to', '')
                self.travel_date = data.get('travel_date')
                self.departure_time = data.get('departure_time')
                self.arrival_time = data.get('arrival_time')
                self.duration = data.get('duration')
                self.available_seats = data.get('available_seats', {})
                self.prices = data.get('prices', {})
                self.scraped_at = data.get('scraped_at', datetime.utcnow())
        
        return TicketObj(ticket_data)
    
    async def _update_job_check_times(self, jobs: List[MonitoringJob]):
        """Update last checked time for monitoring jobs"""
        try:
            with DatabaseManager() as db:
                for job in jobs:
                    job.last_checked = datetime.utcnow()
                    db.session.commit()
        except Exception as e:
            logger.error(f"Error updating job check times: {str(e)}")
    
    async def _cleanup_expired_jobs(self):
        """Remove expired monitoring jobs"""
        try:
            logger.info("Running job cleanup...")
            
            with DatabaseManager() as db:
                today = date.today()
                expired_jobs = db.session.query(MonitoringJob).filter(
                    MonitoringJob.date_to < today,
                    MonitoringJob.is_active == True
                ).all()
                
                for job in expired_jobs:
                    job.is_active = False
                
                db.session.commit()
                
                if expired_jobs:
                    logger.info(f"Deactivated {len(expired_jobs)} expired monitoring jobs")
                
        except Exception as e:
            logger.error(f"Error in job cleanup: {str(e)}")
    
    async def _send_daily_summaries(self):
        """Send daily monitoring summaries to users"""
        try:
            logger.info("Sending daily summaries...")
            
            with DatabaseManager() as db:
                # Get users with active monitoring jobs
                active_users = db.session.query(User).join(MonitoringJob).filter(
                    MonitoringJob.is_active == True,
                    User.is_active == True
                ).distinct().all()
                
                for user in active_users:
                    try:
                        # Generate summary data
                        summary_data = await self._generate_user_summary(user)
                        
                        # Send summary
                        await self.notification_service.send_monitoring_summary(user, summary_data)
                        
                        # Add delay between summaries
                        await asyncio.sleep(1)
                        
                    except Exception as e:
                        logger.error(f"Error sending summary to user {user.telegram_id}: {str(e)}")
            
        except Exception as e:
            logger.error(f"Error sending daily summaries: {str(e)}")
    
    async def _generate_user_summary(self, user: User) -> Dict[str, Any]:
        """Generate summary data for user"""
        with DatabaseManager() as db:
            today = date.today()
            
            # Get user's active jobs
            active_jobs = db.get_user_monitoring_jobs(user.id)
            
            # Get notifications sent today
            today_notifications = db.session.query(Notification).filter(
                Notification.user_id == user.id,
                Notification.sent_at >= datetime.combine(today, datetime.min.time()),
                Notification.delivery_status == 'sent'
            ).count()
            
            # Get tickets found today (simplified)
            tickets_found = len(active_jobs) * 5  # Placeholder
            
            return {
                'date': today.strftime('%d.%m.%Y'),
                'active_jobs': len(active_jobs),
                'tickets_found': tickets_found,
                'alerts_sent': today_notifications,
                'top_routes': [('Минск-Пассажирский → Могилев', tickets_found)]
            }
    
    async def _database_maintenance(self):
        """Perform database maintenance tasks"""
        try:
            logger.info("Running database maintenance...")
            
            with DatabaseManager() as db:
                # Clean up old tickets (older than 30 days)
                cutoff_date = datetime.utcnow() - timedelta(days=30)
                
                old_tickets = db.session.query(Ticket).filter(
                    Ticket.scraped_at < cutoff_date
                ).delete()
                
                # Clean up old notifications (older than 90 days)
                notification_cutoff = datetime.utcnow() - timedelta(days=90)
                
                old_notifications = db.session.query(Notification).filter(
                    Notification.sent_at < notification_cutoff
                ).delete()
                
                db.session.commit()
                
                logger.info(f"Database maintenance completed: removed {old_tickets} old tickets, {old_notifications} old notifications")
                
        except Exception as e:
            logger.error(f"Error in database maintenance: {str(e)}")
    
    async def _health_check(self):
        """Perform health check on monitoring service"""
        try:
            # Check scheduler status
            if not self.scheduler.running:
                logger.error("Scheduler is not running!")
                return
            
            # Check database connection
            with DatabaseManager() as db:
                db.session.execute("SELECT 1")
            
            # Check scraper health
            if not self.scraper:
                logger.error("Scraper is not initialized!")
                return
            
            # Log health status
            active_job_count = len(self.scheduler.get_jobs())
            logger.debug(f"Health check passed - {active_job_count} scheduler jobs active")
            
        except Exception as e:
            logger.error(f"Health check failed: {str(e)}")
    
    async def add_monitoring_job(self, job: MonitoringJob):
        """Add new monitoring job to active monitoring"""
        # Job will be picked up in next monitoring cycle
        logger.info(f"New monitoring job added: {job.id}")
    
    async def remove_monitoring_job(self, job_id: int):
        """Remove monitoring job from active monitoring"""
        # Job will be filtered out in next monitoring cycle
        logger.info(f"Monitoring job removed: {job_id}")
    
    def get_monitoring_stats(self) -> Dict[str, Any]:
        """Get current monitoring statistics"""
        with DatabaseManager() as db:
            active_jobs = db.get_active_monitoring_jobs()
            
            return {
                'active_jobs': len(active_jobs),
                'scheduler_running': self.scheduler.running if self.scheduler else False,
                'next_run': self.scheduler.get_job('main_monitoring').next_run_time if self.scheduler else None,
                'last_seen_routes': len(self.last_seen_tickets)
            }


# Global monitor instance
monitor = TicketMonitor()


async def start_monitoring():
    """Start the monitoring service"""
    await monitor.start()


async def stop_monitoring():
    """Stop the monitoring service"""
    await monitor.stop()


def get_monitor_stats():
    """Get monitoring statistics"""
    return monitor.get_monitoring_stats()


if __name__ == "__main__":
    # Test monitoring service
    import signal
    
    async def main():
        # Setup signal handlers for graceful shutdown
        def signal_handler(signum, frame):
            logger.info(f"Received signal {signum}, stopping monitor...")
            asyncio.create_task(monitor.stop())
        
        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)
        
        # Start monitoring
        await monitor.start()
        
        try:
            # Keep running
            while monitor.running:
                await asyncio.sleep(1)
        except KeyboardInterrupt:
            pass
        finally:
            await monitor.stop()
    
    asyncio.run(main())
