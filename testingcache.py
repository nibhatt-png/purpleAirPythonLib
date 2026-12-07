"""
test_cache.py - Check that both caches work with real PurpleAir data.

Run:  python test_cache.py
Needs your .env file with PURPLEAIR_API_KEY, in the same folder as client.py.
"""

import time
from datetime import datetime, timedelta

from dotenv import load_dotenv

from purpleair_lilaq.client import PurpleAirClient

load_dotenv()
pa = PurpleAirClient(cache_dir="cache")

SENSOR = 29229   # Piedmond Mesa Claremont

# Count every request that actually goes to PurpleAir
requests_sent = 0
real_get = pa._get

def counting_get(path, params=None):
    global requests_sent
    requests_sent += 1
    return real_get(path, params)

pa._get = counting_get


def check(name, expected):
    global requests_sent
    result = "PASS" if requests_sent == expected else "FAIL"
    print(f"  {result}: {name} -> {requests_sent} request(s) (expected {expected})")
    requests_sent = 0


print("\nStarting with an empty cache")
pa.clear_cache()


print("\n--- Test A: memory cache (current readings) ---")
first = pa.get_sensor(SENSOR, fields=["name", "pm2.5"])
check("first get_sensor", 1)
second = pa.get_sensor(SENSOR, fields=["name", "pm2.5"])
check("same get_sensor right away", 0)
print("  Same answer both times:", first == second)


print("\n--- Test B: history saved to disk ---")
end = datetime.now()
start = end - timedelta(days=10)

t = time.time()
h1 = pa.get_history(SENSOR, start, end, fields=["pm2.5_atm", "humidity"])
check(f"10 days, first time ({time.time() - t:.1f}s)", 1)

t = time.time()
h2 = pa.get_history(SENSOR, start, end, fields=["pm2.5_atm", "humidity"])
# Yesterday and today are never saved, so 1 small request is still expected
check(f"same 10 days again ({time.time() - t:.1f}s)", 1)
print("  Same number of rows:", len(h1["data"]), "and", len(h2["data"]))
pa.cache_info()   # should say about 9 sensor-days


print("\n--- Test C: only missing days are downloaded ---")
t = time.time()
h3 = pa.get_history(SENSOR, end - timedelta(days=15), end,
                    fields=["pm2.5_atm", "humidity"])
# 5 new older days + the recent days = 2 requests
check(f"15 days, 10 of them already saved ({time.time() - t:.1f}s)", 2)
pa.cache_info()   # should say about 14 sensor-days


print("\n--- Test D: caching turned off ---")
no_cache = PurpleAirClient(cache=False)
no_cache._get = counting_get
no_cache.get_sensor(SENSOR, fields=["name", "pm2.5"])
no_cache.get_sensor(SENSOR, fields=["name", "pm2.5"])
check("2x get_sensor with cache=False", 2)


print("\nDone! Your saved history is in:", pa.cache_dir)