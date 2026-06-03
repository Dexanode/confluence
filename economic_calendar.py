"""Economic calendar — scheduled XAU-relevant events generator."""
from datetime import datetime, timedelta
import threading
import calendar as cal_mod

_instance = None
_lock = threading.Lock()


class EconomicCalendar:
    def __init__(self):
        self._events: list = []
        self._last_fetch: datetime | None = None
        self._thread = threading.Thread(target=self._start_background_fetch, daemon=True)
        self._thread.start()

    def _start_background_fetch(self):
        import time
        while True:
            self.fetch_events()
            time.sleep(1800)  # refresh every 30 min

    def fetch_events(self):
        events = self._generate_scheduled_events()
        self._events = self._filter_xau_events(events)
        self._last_fetch = datetime.now()

    def _generate_scheduled_events(self) -> list:
        """Generate known recurring macro events for the next 7 days."""
        now = datetime.now()
        events = []

        # US Non-Farm Payrolls — first Friday of each month
        nfp_date = self._get_first_friday(now.year, now.month)
        nfp_dt = nfp_date.replace(hour=13, minute=30)
        events.append({
            'time': nfp_dt,
            'country': 'US', 'name': 'Non-Farm Payrolls',
            'importance': 'high', 'impact': 3,
            'forecast': 'N/A', 'previous': 'N/A',
        })

        # US CPI — ~second week of month
        cpi_dt = now.replace(day=12, hour=13, minute=30)
        if cpi_dt < now:
            month = now.month % 12 + 1
            year = now.year + (1 if now.month == 12 else 0)
            cpi_dt = cpi_dt.replace(year=year, month=month)
        events.append({
            'time': cpi_dt,
            'country': 'US', 'name': 'CPI (YoY)',
            'importance': 'high', 'impact': 3,
            'forecast': 'N/A', 'previous': 'N/A',
        })

        # FOMC — placeholder every ~6 weeks
        fomc_dt = now + timedelta(weeks=3)
        fomc_dt = fomc_dt.replace(hour=19, minute=0)
        events.append({
            'time': fomc_dt,
            'country': 'US', 'name': 'FOMC Interest Rate Decision',
            'importance': 'high', 'impact': 3,
            'forecast': 'N/A', 'previous': 'N/A',
        })

        return events

    def _filter_xau_events(self, events: list) -> list:
        """Keep only USD/EUR/GBP events (XAU correlates)."""
        relevant = {'US', 'EU', 'GB', 'EUR', 'USD', 'GBP'}
        return [e for e in events if e.get('country', '') in relevant]

    def get_upcoming_events(self, hours_ahead: int = 24) -> list:
        cutoff = datetime.now() + timedelta(hours=hours_ahead)
        result = []
        for ev in self._events:
            t = ev.get('time')
            if isinstance(t, datetime) and datetime.now() <= t <= cutoff:
                ev_copy = ev.copy()
                result.append(ev_copy)
        return sorted(result, key=lambda e: e['time'])

    def is_high_impact_soon(self, minutes_before: int = 60) -> bool:
        cutoff = datetime.now() + timedelta(minutes=minutes_before)
        for ev in self._events:
            t = ev.get('time')
            if isinstance(t, datetime) and ev.get('impact', 0) >= 3:
                if datetime.now() <= t <= cutoff:
                    return True
        return False

    def get_high_impact_event_info(self) -> dict | None:
        upcoming = [e for e in self.get_upcoming_events(hours_ahead=24) if e.get('impact', 0) >= 3]
        if not upcoming:
            return None
        ev = upcoming[0]
        t = ev['time']
        delta = t - datetime.now()
        minutes = int(delta.total_seconds() / 60)
        return {
            'name': ev['name'],
            'time': t.isoformat(),
            'minutes_away': minutes,
            'country': ev.get('country'),
        }

    def get_events_json(self) -> list:
        result = []
        for ev in self._events:
            ec = ev.copy()
            if isinstance(ec.get('time'), datetime):
                ec['time'] = ec['time'].isoformat()
            result.append(ec)
        return result

    def _get_first_friday(self, year: int, month: int) -> datetime:
        for day in range(1, 8):
            d = datetime(year, month, day)
            if d.weekday() == 4:  # Friday
                return d
        return datetime(year, month, 7)

    def __repr__(self):
        return f"<EconomicCalendar events={len(self._events)}>"


def get_calendar() -> EconomicCalendar:
    global _instance
    with _lock:
        if _instance is None:
            _instance = EconomicCalendar()
    return _instance
