"""Project constants. The dashboard and the Telegram monitor both use this file,
so a threshold changed here changes everywhere."""

# Tank (cylindrical, ultrasonic sensor at the top pointing down)
TANK_HEIGHT_CM = 16.5
TANK_DIAMETER_CM = 16.0

# Water level alerts (%)
HIGH_LEVEL = 80.0  # alert when level >= 80
LOW_LEVEL = 30.0  # alert when level <= 30
# After an alert, the level must move this far back past the threshold before the
# same alert can be sent again. Without it, a reading wobbling between 79.9 and
# 80.1 would send a message each time. Set to 0 to re-arm at the exact threshold.
LEVEL_REARM_MARGIN = 2.0

# Analog water sensor (same values as the ESP32 sketch)
WATER_THRESHOLD = 50.0  # possible leak when value > 50
DRY_THRESHOLD = 10.0  # dry when value <= 10; also re-arms the leak alert

# Connection
SEND_INTERVAL_S = 20  # how often the ESP32 sends data
STALE_AFTER_S = 120  # default: connection considered lost after 2 minutes

# Physically possible sensor ranges; anything outside is treated as invalid
TEMPERATURE_RANGE = (-40.0, 80.0)  # DHT22
HUMIDITY_RANGE = (0.0, 100.0)  # DHT22
WATER_SENSOR_RANGE = (0.0, 4095.0)  # ESP32 12-bit ADC

# ThingSpeak field mapping
FIELD_TEMPERATURE = "field1"
FIELD_HUMIDITY = "field2"
FIELD_WATER_SENSOR = "field3"
FIELD_DISTANCE = "field4"
FIELD_LEVEL = "field5"
