import os
from urllib.parse import urlparse

DB_PATH = os.environ.get("DB_PATH", "./data/parking.db")
MQTT_URL = os.environ.get("MQTT_URL", "mqtt://localhost:1883")
LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO")

SECTORS = ["A", "B", "C"]
SPOTS_PER_SECTOR = 30

# Tempo simulado: 1s real = TIME_SCALE min simulados (default 60).
# Backend usa o valor para dimensionar janelas de detecção de incidentes.
TIME_SCALE = int(os.environ.get("TIME_SCALE", "60"))

# Janelas (em segundos REAIS) baseadas em tempo simulado:
#   STUCK_OCCUPIED: 6h sim    => 6 * 60 / TIME_SCALE = 360s real (com TIME_SCALE=60 => 6s real)
#   STUCK_FREE:     12h sim
#   FLAPPING:       6 trocas em 2 min sim
STUCK_OCCUPIED_REAL_S = 6 * 60 * 60 / TIME_SCALE
STUCK_FREE_REAL_S = 12 * 60 * 60 / TIME_SCALE
FLAPPING_WINDOW_REAL_S = 2 * 60 / TIME_SCALE
FLAPPING_MIN_TRANSITIONS = 6

OCCUPANCY_THRESHOLD = 0.90

MQTT_TOPIC_EVENTS = "campus/parking/sectors/+/spots/+/events"
MQTT_TOPIC_RECOMMENDATIONS = "campus/parking/recommendations"


def parse_mqtt_url(url: str) -> tuple[str, int]:
    p = urlparse(url)
    host = p.hostname or "localhost"
    port = p.port or 1883
    return host, port
