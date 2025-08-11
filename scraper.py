"""
Web scraping engine for RW.BY ticket monitoring
"""
import asyncio
import random
import time
from datetime import datetime, date
from typing import Dict, List, Optional, Any
from urllib.parse import urlencode

import aiohttp
import requests
from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, WebDriverException
from fake_useragent import UserAgent

from config import settings, USER_AGENTS, SEAT_TYPES
from database import DatabaseManager, Ticket
import logging

logger = logging.getLogger(__name__)


class RWByTicketScraper:
    """Main scraper class for RW.BY website"""
    
    def __init__(self):
        self.base_url = settings.rw_by_base_url
        self.user_agent = UserAgent()
        self.session = requests.Session()
        self.driver = None
        self._setup_session()
    
    def _setup_session(self):
        """Setup requests session with headers"""
        self.session.headers.update({
            'User-Agent': random.choice(USER_AGENTS),
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'ru-RU,ru;q=0.9,en;q=0.8',
            'Accept-Encoding': 'gzip, deflate, br',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
        })
    
    def _setup_webdriver(self) -> webdriver.Chrome:
        """Setup Selenium WebDriver with anti-detection measures"""
        chrome_options = Options()
        
        if settings.selenium_headless:
            chrome_options.add_argument('--headless')
        
        # Add anti-detection options
        for option in settings.chrome_options:
            chrome_options.add_argument(option)
        
        # Additional anti-detection measures
        chrome_options.add_argument(f'--user-agent={random.choice(USER_AGENTS)}')
        chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
        chrome_options.add_experimental_option('useAutomationExtension', False)
        
        driver = webdriver.Chrome(options=chrome_options)
        driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        
        return driver
    
    def _random_delay(self):
        """Add random delay between requests"""
        delay = random.uniform(settings.scraping_delay_min, settings.scraping_delay_max)
        time.sleep(delay)
    
    async def search_tickets(self, travel_date: date, route_from: str = None, 
                           route_to: str = None) -> List[Dict[str, Any]]:
        """
        Search for available tickets on specified date and route
        
        Args:
            travel_date: Date to search tickets for
            route_from: Departure station (default: Минск-Пассажирский)
            route_to: Arrival station (default: Могилев)
            
        Returns:
            List of ticket information dictionaries
        """
        if not route_from:
            route_from = settings.default_route_from
        if not route_to:
            route_to = settings.default_route_to
        
        logger.info(f"Searching tickets for {route_from} → {route_to} on {travel_date}")
        
        try:
            # Try requests-based approach first (faster)
            tickets = await self._search_with_requests(travel_date, route_from, route_to)
            if tickets:
                return tickets
            
            # Fallback to Selenium if requests fail
            logger.info("Requests approach failed, falling back to Selenium")
            return await self._search_with_selenium(travel_date, route_from, route_to)
            
        except Exception as e:
            logger.error(f"Error searching tickets: {str(e)}")
            return []
    
    async def _search_with_requests(self, travel_date: date, route_from: str, 
                                  route_to: str) -> List[Dict[str, Any]]:
        """Search tickets using requests library"""
        search_params = {
            'date': travel_date.strftime('%Y-%m-%d'),
            'from': route_from,
            'to': route_to
        }
        
        search_url = f"{self.base_url}?{urlencode(search_params)}"
        
        for attempt in range(settings.max_retries):
            try:
                self._random_delay()
                
                response = self.session.get(
                    search_url,
                    timeout=settings.request_timeout
                )
                response.raise_for_status()
                
                # Parse the response
                tickets = self._parse_ticket_data(response.text, travel_date, route_from, route_to)
                if tickets:
                    logger.info(f"Found {len(tickets)} tickets using requests")
                    return tickets
                
            except Exception as e:
                logger.warning(f"Requests attempt {attempt + 1} failed: {str(e)}")
                if attempt < settings.max_retries - 1:
                    await asyncio.sleep(2 ** attempt)  # Exponential backoff
        
        return []
    
    async def _search_with_selenium(self, travel_date: date, route_from: str, 
                                  route_to: str) -> List[Dict[str, Any]]:
        """Search tickets using Selenium WebDriver"""
        if not self.driver:
            self.driver = self._setup_webdriver()
        
        search_params = {
            'date': travel_date.strftime('%Y-%m-%d'),
            'from': route_from,
            'to': route_to
        }
        
        search_url = f"{self.base_url}?{urlencode(search_params)}"
        
        try:
            self.driver.get(search_url)
            
            # Wait for train items to load
            wait = WebDriverWait(self.driver, settings.selenium_timeout)
            wait.until(
                EC.presence_of_element_located((By.CLASS_NAME, "train-item"))
            )
            
            # Add random delay to appear more human-like
            await asyncio.sleep(random.uniform(1, 3))
            
            # Get page source and parse
            page_source = self.driver.page_source
            tickets = self._parse_ticket_data(page_source, travel_date, route_from, route_to)
            
            logger.info(f"Found {len(tickets)} tickets using Selenium")
            return tickets
            
        except TimeoutException:
            logger.warning("Timeout waiting for train items to load")
            return []
        except WebDriverException as e:
            logger.error(f"Selenium error: {str(e)}")
            return []
    
    def _parse_ticket_data(self, html: str, travel_date: date, route_from: str, 
                          route_to: str) -> List[Dict[str, Any]]:
        """Parse ticket data from HTML response"""
        soup = BeautifulSoup(html, 'html.parser')
        tickets = []
        
        # Find train items - these selectors need to be updated based on actual website structure
        train_items = soup.find_all('div', class_='train-item') or soup.find_all('tr', class_='train')
        
        if not train_items:
            # Try alternative selectors
            train_items = soup.find_all('div', attrs={'data-train': True}) or soup.select('.route-item')
        
        for train_element in train_items:
            try:
                ticket_data = self._extract_single_ticket(train_element, travel_date, route_from, route_to)
                if ticket_data:
                    tickets.append(ticket_data)
            except Exception as e:
                logger.warning(f"Error parsing train item: {str(e)}")
                continue
        
        return tickets
    
    def _extract_single_ticket(self, train_element, travel_date: date, 
                              route_from: str, route_to: str) -> Optional[Dict[str, Any]]:
        """Extract ticket data from a single train element"""
        try:
            # Extract train number
            train_number = self._extract_text(train_element, [
                '.train-number', '.train_number', '[data-train-number]',
                '.route-train-number', '.number'
            ])
            
            # Extract departure time
            departure_time = self._extract_text(train_element, [
                '.departure-time', '.departure_time', '.dep-time',
                '.time-departure', '.from-time'
            ])
            
            # Extract arrival time
            arrival_time = self._extract_text(train_element, [
                '.arrival-time', '.arrival_time', '.arr-time',
                '.time-arrival', '.to-time'
            ])
            
            # Extract duration
            duration = self._extract_text(train_element, [
                '.duration', '.travel-duration', '.route-duration',
                '.time-duration', '.travel-time'
            ])
            
            # Extract seat availability and prices
            available_seats = self._extract_seats_and_prices(train_element)
            
            if not all([train_number, departure_time, arrival_time]):
                return None
            
            ticket_data = {
                'train_number': train_number,
                'route_from': route_from,
                'route_to': route_to,
                'travel_date': travel_date,
                'departure_time': self._parse_time(departure_time),
                'arrival_time': self._parse_time(arrival_time),
                'duration': self._parse_duration(duration) if duration else None,
                'available_seats': available_seats.get('seats', {}),
                'prices': available_seats.get('prices', {}),
                'scraped_at': datetime.utcnow(),
                'data_source': 'rw.by'
            }
            
            return ticket_data
            
        except Exception as e:
            logger.warning(f"Error extracting ticket data: {str(e)}")
            return None
    
    def _extract_text(self, element, selectors: List[str]) -> Optional[str]:
        """Extract text using multiple selector fallbacks"""
        for selector in selectors:
            try:
                found = element.select_one(selector)
                if found and found.get_text(strip=True):
                    return found.get_text(strip=True)
            except:
                continue
        return None
    
    def _extract_seats_and_prices(self, train_element) -> Dict[str, Dict]:
        """Extract seat availability and pricing information"""
        seats = {}
        prices = {}
        
        # Look for seat type containers
        seat_selectors = [
            '.seat-availability', '.seats', '.places',
            '.wagon-types', '.car-types', '.seat-types'
        ]
        
        for selector in seat_selectors:
            seat_containers = train_element.select(selector)
            for container in seat_containers:
                seat_data = self._parse_seat_container(container)
                seats.update(seat_data.get('seats', {}))
                prices.update(seat_data.get('prices', {}))
        
        # If no structured data found, try to extract from table rows or divs
        if not seats:
            seats, prices = self._extract_seats_fallback(train_element)
        
        return {'seats': seats, 'prices': prices}
    
    def _parse_seat_container(self, container) -> Dict[str, Dict]:
        """Parse seat availability from container element"""
        seats = {}
        prices = {}
        
        # Look for seat type rows or items
        seat_items = container.select('tr, .seat-item, .wagon-item, .car-item')
        
        for item in seat_items:
            seat_type = self._extract_text(item, [
                '.seat-type', '.wagon-type', '.car-type',
                '.type-name', '.class-name'
            ])
            
            seat_count = self._extract_text(item, [
                '.seat-count', '.available', '.places-count',
                '.count', '.available-places'
            ])
            
            price = self._extract_text(item, [
                '.price', '.cost', '.ticket-price',
                '.amount', '.fare'
            ])
            
            if seat_type:
                # Normalize seat type
                normalized_type = self._normalize_seat_type(seat_type)
                if normalized_type:
                    seats[normalized_type] = self._parse_seat_count(seat_count)
                    if price:
                        prices[normalized_type] = self._parse_price(price)
        
        return {'seats': seats, 'prices': prices}
    
    def _extract_seats_fallback(self, train_element) -> tuple:
        """Fallback method to extract seats from any text content"""
        seats = {}
        prices = {}
        
        # Get all text and look for patterns
        text_content = train_element.get_text()
        
        # Look for common seat type patterns in Russian
        patterns = {
            'сидячий': r'сидячий.*?(\d+).*?(\d+[.,]\d+)',
            'плацкартный': r'плацкартный.*?(\d+).*?(\d+[.,]\d+)',
            'купейный': r'купейный.*?(\d+).*?(\d+[.,]\d+)',
            'СВ': r'СВ.*?(\d+).*?(\d+[.,]\d+)',
            'люкс': r'люкс.*?(\d+).*?(\d+[.,]\d+)'
        }
        
        import re
        for seat_type, pattern in patterns.items():
            match = re.search(pattern, text_content, re.IGNORECASE)
            if match:
                count = int(match.group(1))
                price = float(match.group(2).replace(',', '.'))
                seats[seat_type] = count
                prices[seat_type] = price
        
        return seats, prices
    
    def _normalize_seat_type(self, seat_type: str) -> Optional[str]:
        """Normalize seat type to standard format"""
        seat_type_lower = seat_type.lower().strip()
        
        # Mapping common variations
        type_mapping = {
            'сидячий': 'сидячий',
            'сид': 'сидячий',
            'плацкартный': 'плацкартный',
            'плацкарт': 'плацкартный',
            'плк': 'плацкартный',
            'купейный': 'купейный',
            'купе': 'купейный',
            'кп': 'купейный',
            'св': 'СВ',
            'спальный': 'СВ',
            'люкс': 'люкс',
            'lux': 'люкс'
        }
        
        for key, value in type_mapping.items():
            if key in seat_type_lower:
                return value
        
        return seat_type if seat_type else None
    
    def _parse_seat_count(self, count_str: str) -> int:
        """Parse seat count from string"""
        if not count_str:
            return 0
        
        # Extract numbers from string
        import re
        numbers = re.findall(r'\d+', count_str)
        return int(numbers[0]) if numbers else 0
    
    def _parse_price(self, price_str: str) -> float:
        """Parse price from string"""
        if not price_str:
            return 0.0
        
        # Extract price with decimal support
        import re
        price_match = re.search(r'(\d+[.,]\d+|\d+)', price_str.replace(' ', ''))
        if price_match:
            return float(price_match.group(1).replace(',', '.'))
        return 0.0
    
    def _parse_time(self, time_str: str) -> Optional[object]:
        """Parse time from string"""
        if not time_str:
            return None
        
        # Extract time in HH:MM format
        import re
        time_match = re.search(r'(\d{1,2}):(\d{2})', time_str)
        if time_match:
            hours = int(time_match.group(1))
            minutes = int(time_match.group(2))
            from datetime import time
            return time(hours, minutes)
        return None
    
    def _parse_duration(self, duration_str: str) -> Optional[object]:
        """Parse duration from string"""
        if not duration_str:
            return None
        
        # Extract duration in various formats
        import re
        from datetime import timedelta
        
        # Try HH:MM format
        time_match = re.search(r'(\d{1,2}):(\d{2})', duration_str)
        if time_match:
            hours = int(time_match.group(1))
            minutes = int(time_match.group(2))
            return timedelta(hours=hours, minutes=minutes)
        
        # Try "X hours Y minutes" format
        hour_match = re.search(r'(\d+)\s*[чh]', duration_str, re.IGNORECASE)
        minute_match = re.search(r'(\d+)\s*[мm]', duration_str, re.IGNORECASE)
        
        hours = int(hour_match.group(1)) if hour_match else 0
        minutes = int(minute_match.group(1)) if minute_match else 0
        
        if hours or minutes:
            return timedelta(hours=hours, minutes=minutes)
        
        return None
    
    async def save_tickets_to_db(self, tickets: List[Dict[str, Any]]) -> List[Ticket]:
        """Save ticket data to database"""
        saved_tickets = []
        
        with DatabaseManager() as db:
            for ticket_data in tickets:
                try:
                    ticket = db.save_ticket_data(ticket_data)
                    saved_tickets.append(ticket)
                except Exception as e:
                    logger.error(f"Error saving ticket to database: {str(e)}")
        
        return saved_tickets
    
    def close(self):
        """Clean up resources"""
        if self.driver:
            self.driver.quit()
            self.driver = None
        if self.session:
            self.session.close()
    
    def __del__(self):
        """Destructor to ensure cleanup"""
        self.close()


# Utility functions
async def quick_ticket_check(travel_date: date, route_from: str = None, 
                           route_to: str = None) -> List[Dict[str, Any]]:
    """Quick function to check tickets for a specific date"""
    scraper = RWByTicketScraper()
    try:
        tickets = await scraper.search_tickets(travel_date, route_from, route_to)
        await scraper.save_tickets_to_db(tickets)
        return tickets
    finally:
        scraper.close()


def format_ticket_info(ticket: Dict[str, Any]) -> str:
    """Format ticket information for display"""
    lines = [
        f"🚆 Train #{ticket['train_number']}",
        f"⏰ {ticket['departure_time']} → {ticket['arrival_time']}",
    ]
    
    if ticket.get('duration'):
        lines.append(f"⌛ Duration: {ticket['duration']}")
    
    lines.append("💺 Available Seats:")
    
    seats = ticket.get('available_seats', {})
    prices = ticket.get('prices', {})
    
    for seat_type, count in seats.items():
        price_info = f" | 💰 {prices.get(seat_type, 'N/A')} BYN" if seat_type in prices else ""
        status = "❌ Sold out" if count == 0 else f"{count} seats"
        lines.append(f"├─ {seat_type.title()}: {status}{price_info}")
    
    return "\n".join(lines)


if __name__ == "__main__":
    # Test the scraper
    import asyncio
    from datetime import date, timedelta
    
    async def test_scraper():
        tomorrow = date.today() + timedelta(days=1)
        tickets = await quick_ticket_check(tomorrow)
        
        print(f"Found {len(tickets)} tickets:")
        for ticket in tickets:
            print(format_ticket_info(ticket))
            print("-" * 50)
    
    asyncio.run(test_scraper())
