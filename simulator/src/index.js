import mqtt from 'mqtt';
import { v4 as uuidv4 } from 'uuid';

import { Spot } from './spot.js';
import { startControlServer } from './control.js';

const MQTT_URL = process.env.MQTT_URL || 'mqtt://localhost:1883';
const TIME_SCALE = parseInt(process.env.TIME_SCALE || '60', 10); // 1s real = TIME_SCALE min sim
const CONTROL_PORT = parseInt(process.env.CONTROL_PORT || '4000', 10);
const SECTORS = ['A', 'B', 'C'];
const SPOTS_PER_SECTOR = 30;

const log = (...args) => console.log(new Date().toISOString(), '[sim]', ...args);

function buildSpots() {
  const spots = [];
  for (const sector of SECTORS) {
    for (let i = 1; i <= SPOTS_PER_SECTOR; i++) {
      const spotId = `${sector}-${String(i).padStart(2, '0')}`;
      spots.push(new Spot(spotId, sector));
    }
  }
  return spots;
}

function connectMqtt() {
  log(`connecting to MQTT at ${MQTT_URL}`);
  const client = mqtt.connect(MQTT_URL, {
    reconnectPeriod: 2000,
    clientId: `sim-${uuidv4().slice(0, 8)}`,
  });
  client.on('connect', () => log('MQTT connected'));
  client.on('error', err => log('MQTT error:', err.message));
  client.on('reconnect', () => log('MQTT reconnecting...'));
  return client;
}

function publishEvent(client, spot, simNow) {
  const payload = {
    eventId: uuidv4(),
    ts: simNow.toISOString(),
    sectorId: spot.sectorId,
    spotId: spot.spotId,
    state: spot.state,
    source: 'gateway',
  };
  const topic = `campus/parking/sectors/${spot.sectorId}/spots/${spot.spotId}/events`;
  client.publish(topic, JSON.stringify(payload), { qos: 1 });
}

function publishGatewayStatus(client, sectorId, simNow, spotsReporting) {
  const topic = `campus/parking/sectors/${sectorId}/gateway/status`;
  const payload = {
    ts: simNow.toISOString(),
    sectorId,
    online: true,
    spotsReporting,
  };
  client.publish(topic, JSON.stringify(payload), { qos: 0, retain: true });
}

async function main() {
  const spots = buildSpots();
  const client = connectMqtt();

  // tempo simulado: começa às 07:30 do dia atual UTC
  const startReal = Date.now();
  const startSim = new Date();
  startSim.setUTCHours(7, 30, 0, 0);

  let tickIndex = 0;

  // server de controle
  startControlServer({
    port: CONTROL_PORT,
    spots,
    getTickIndex: () => tickIndex,
    scaleSecToTicks: (sec) => sec, // 1 tick = 1s real
    log,
  });

  await new Promise(resolve => {
    if (client.connected) return resolve();
    client.once('connect', resolve);
  });

  // emite estado inicial de todas as vagas (FREE)
  for (const s of spots) {
    publishEvent(client, s, startSim);
  }
  for (const sec of SECTORS) {
    publishGatewayStatus(client, sec, startSim, SPOTS_PER_SECTOR);
  }

  // tick a cada 1s real = TIME_SCALE min sim
  const tickHandler = () => {
    tickIndex++;
    const simNow = new Date(startSim.getTime() + tickIndex * TIME_SCALE * 60 * 1000);

    let changes = 0;
    for (const s of spots) {
      const r = s.tick(simNow, tickIndex);
      if (r && r.changed) {
        publishEvent(client, s, simNow);
        changes++;
      }
    }

    // gateway status a cada 10 ticks
    if (tickIndex % 10 === 0) {
      for (const sec of SECTORS) {
        publishGatewayStatus(client, sec, simNow, SPOTS_PER_SECTOR);
      }
    }

    if (tickIndex % 30 === 0) {
      const occByS = SECTORS.map(sec => {
        const occ = spots.filter(s => s.sectorId === sec && s.state === 'OCCUPIED').length;
        return `${sec}=${occ}/30`;
      }).join(' ');
      log(`tick=${tickIndex} simNow=${simNow.toISOString()} changes=${changes} | ${occByS}`);
    }
  };

  setInterval(tickHandler, 1000);
}

main().catch(err => {
  console.error('fatal:', err);
  process.exit(1);
});
