import asyncio
import json
import logging
from datetime import datetime, timezone

import aiomqtt
from pydantic import ValidationError

from .config import (
    MQTT_URL,
    MQTT_TOPIC_EVENTS,
    MQTT_TOPIC_RECOMMENDATIONS,
    parse_mqtt_url,
)
from .db import get_db
from .models import SpotEvent
from .services import incident_detector, recommender

log = logging.getLogger("mqtt")


_publish_queue: asyncio.Queue[tuple[str, str, bool]] = asyncio.Queue()


async def publish_recommendation(payload: dict) -> None:
    """Enfileira publicação. O loop do client MQTT consome a fila."""
    await _publish_queue.put((MQTT_TOPIC_RECOMMENDATIONS, json.dumps(payload), True))


async def _persist_event(evt: SpotEvent, raw: str) -> bool:
    """Retorna True se foi novo (idempotência: ignora eventId duplicado)."""
    db = await get_db()
    cur = await db.execute(
        "INSERT OR IGNORE INTO spot_events (eventId, ts, sectorId, spotId, state, rawPayloadJson) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (evt.eventId, evt.ts.isoformat(), evt.sectorId, evt.spotId, evt.state, raw),
    )
    await db.commit()
    if cur.rowcount == 0:
        return False

    # atualiza spots se evento for mais recente
    cur = await db.execute("SELECT lastChangeTs FROM spots WHERE spotId=?", (evt.spotId,))
    row = await cur.fetchone()
    new_ts = evt.ts.isoformat()
    if row is None:
        # vaga não estava no seed (defensivo)
        await db.execute(
            "INSERT INTO spots (spotId, sectorId, currentState, lastChangeTs, lastEventId) "
            "VALUES (?, ?, ?, ?, ?)",
            (evt.spotId, evt.sectorId, evt.state, new_ts, evt.eventId),
        )
    else:
        last = row["lastChangeTs"]
        if last is None or new_ts >= last:
            await db.execute(
                "UPDATE spots SET currentState=?, lastChangeTs=?, lastEventId=? WHERE spotId=?",
                (evt.state, new_ts, evt.eventId, evt.spotId),
            )
    await db.commit()
    return True


async def _handle_message(topic: str, payload: bytes) -> None:
    raw = payload.decode("utf-8", errors="replace")
    try:
        data = json.loads(raw)
        evt = SpotEvent.model_validate(data)
    except (json.JSONDecodeError, ValidationError) as e:
        log.warning("invalid event payload on %s: %s", topic, e)
        return

    is_new = await _persist_event(evt, raw)
    if not is_new:
        return

    incident_detector.record_event(evt.spotId, evt.state, evt.ts, datetime.now(timezone.utc))
    await recommender.maybe_recommend(evt.sectorId, mqtt_publisher=publish_recommendation)


async def run_client() -> None:
    """Loop resiliente: reconecta em caso de erro de rede."""
    host, port = parse_mqtt_url(MQTT_URL)
    while True:
        try:
            async with aiomqtt.Client(hostname=host, port=port) as client:
                log.info("MQTT connected to %s:%s", host, port)
                # producer para publicações enfileiradas
                publisher_task = asyncio.create_task(_publisher_loop(client))
                try:
                    await client.subscribe(MQTT_TOPIC_EVENTS, qos=1)
                    async for message in client.messages:
                        await _handle_message(str(message.topic), message.payload)
                finally:
                    publisher_task.cancel()
        except aiomqtt.MqttError as e:
            log.warning("MQTT connection error: %s. Reconnecting in 3s", e)
            await asyncio.sleep(3)
        except Exception:
            log.exception("MQTT loop crashed; restarting in 3s")
            await asyncio.sleep(3)


async def _publisher_loop(client: aiomqtt.Client) -> None:
    while True:
        topic, payload, retain = await _publish_queue.get()
        try:
            await client.publish(topic, payload=payload, qos=1, retain=retain)
        except Exception:
            log.exception("publish failed for %s", topic)
