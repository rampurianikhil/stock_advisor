"""
Persistent watchlist — stocks identified at demand zones from evening scan.
Monitored every 2 minutes during market hours for entry confirmation.
"""
import json, os

_WATCHLIST_FILE = os.path.join(os.path.dirname(__file__), "watchlist.json")

# In-memory store
_watchlist: list[dict] = []
# Track which symbols we've already alerted today so we don't spam
_alerted_today: set = set()


def save_watchlist(stocks: list[dict]):
    """Save tonight's watchlist to disk + memory."""
    global _watchlist, _alerted_today
    _watchlist    = stocks
    _alerted_today = set()   # reset for new day
    data = [
        {
            "symbol":      s["symbol"],
            "entry":       s["entry"],
            "sl":          s["sl"],
            "target":      s["target"],
            "rr_ratio":    s["rr_ratio"],
            "score":       s["score"],
            "zone_type":   s.get("zone_type", ""),
            "yearly_zone": s.get("yearly_zone", {}),
            "quarterly_zone": s.get("quarterly_zone", {}),
            "signals":     s.get("signals", []),
        }
        for s in stocks
    ]
    with open(_WATCHLIST_FILE, "w") as f:
        json.dump(data, f, indent=2)


def load_watchlist() -> list[dict]:
    """Load watchlist from disk on startup."""
    global _watchlist
    if os.path.exists(_WATCHLIST_FILE):
        try:
            with open(_WATCHLIST_FILE) as f:
                _watchlist = json.load(f)
        except Exception:
            _watchlist = []
    return _watchlist


def get_watchlist() -> list[dict]:
    return _watchlist


def mark_alerted(symbol: str):
    _alerted_today.add(symbol)


def already_alerted(symbol: str) -> bool:
    return symbol in _alerted_today


def clear_alerts():
    """Call at start of each trading day."""
    global _alerted_today
    _alerted_today = set()
