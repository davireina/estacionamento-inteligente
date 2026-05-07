# Estacionamento Inteligente — Campus (MQTT + HTTP)

MVP de estacionamento inteligente para um campus com 3 setores (A, B, C) × 30 vagas.

- **Frontend**: SPA interativa em <http://localhost:8000> (mapa em tempo real, incidentes, recomendações, injeção de falhas)
- **Eventos em tempo real**: MQTT (Mosquitto)
- **Consultas / relatórios**: HTTP REST (FastAPI)
- **Persistência**: SQLite
- **Simulador**: Node.js (90 sensores + 3 gateways)
- IA fica **fora de escopo** desta entrega.

## Arquitetura

```
┌────────────┐  publish events  ┌───────────┐  subscribe  ┌──────────┐
│ Simulator  │ ───────────────▶ │ Mosquitto │ ──────────▶ │ Backend  │
│  (Node.js) │                  │   :1883   │             │ FastAPI  │
└────────────┘                  └───────────┘ ◀────retain ┤  :8000   │
       ▲ control :4000                                    └────┬─────┘
       │ POST /fault                                           │
       │                                                       ▼
       │                                                 ┌──────────┐
       │                                                 │  SQLite  │
       │                                                 │ /data/.. │
       └─── HTTP injection of faults                     └──────────┘
```

## Subir tudo

```bash
docker compose up --build
```

Três containers ficam de pé:
- `parking-mosquitto` (porta 1883)
- `parking-backend` (porta 8000)
- `parking-simulator` (porta 4000 — control HTTP)

Tempo simulado padrão: **1s real = 1min simulado** (variável `TIME_SCALE=60`).

## Tópicos MQTT

| Tópico | Direção | Descrição |
|---|---|---|
| `campus/parking/sectors/<sec>/spots/<spot>/events` | sim → backend | evento de vaga |
| `campus/parking/sectors/<sec>/gateway/status` | sim → backend | heartbeat de gateway |
| `campus/parking/recommendations` | backend (retained) | recomendação R-OP1 |

Payload de evento de vaga:

```json
{
  "eventId": "uuid",
  "ts": "2026-04-29T10:15:30.000Z",
  "sectorId": "A",
  "spotId": "A-07",
  "state": "OCCUPIED",
  "source": "gateway"
}
```

## HTTP API (todos sob `/api/v1`)

| Método | Rota | Descrição |
|---|---|---|
| GET | `/map` | mapa atual (todos os setores e vagas) |
| GET | `/sectors` | resumo por setor (occupied/free/rate) |
| GET | `/sectors/{id}/spots` | vagas do setor |
| GET | `/sectors/{id}/free-spots?limit=10` | vagas livres do setor |
| GET | `/reports/turnover?sectorId=A&from=...&to=...` | rotatividade FREE→OCCUPIED |
| GET | `/incidents?status=open` | incidentes (open/closed/all) |
| GET | `/recommendation?fromSector=A` | última recomendação para o setor |

Doc interativa: <http://localhost:8000/docs>.

## Frontend

Abra <http://localhost:8000> no navegador. Recursos:

- **Mapa em tempo real** dos 3 setores × 30 vagas (polling a cada 1.5s).
- **Barra de ocupação** por setor — vira amarela em ≥70%, vermelha em ≥90%.
- **Painel de incidentes** (filtro open/closed/all) com indicador amarelo nas vagas afetadas.
- **Recomendações** geradas pela regra R-OP1 quando algum setor lota.
- **Injeção de falhas** direto da UI (clique numa vaga para selecioná-la, escolha o tipo e dispare).
- **Turnover** total por setor.

## Checklist da demo

### 1. Subir serviços
```bash
docker compose up --build
```

### 2. Ver eventos fluindo via MQTT
```bash
mosquitto_sub -h localhost -t 'campus/parking/#' -v
```

### 3. Mapa e ocupação atualizando
```bash
curl -s localhost:8000/api/v1/map | jq '.sectors[0].spots[:3]'
watch -n 2 'curl -s localhost:8000/api/v1/sectors | jq'
```

### 4. Injetar falha e ver incidente
```bash
# stuck_occupied em A-07
curl -X POST localhost:4000/fault \
  -H 'content-type: application/json' \
  -d '{"spotId":"A-07","type":"stuck_occupied"}'

# aguardar ~6s reais (= 6min simulados, limite STUCK_OCCUPIED)
sleep 8
curl -s 'localhost:8000/api/v1/incidents?status=open' | jq

# limpar
curl -X DELETE localhost:4000/fault/A-07
```

Tipos disponíveis:
- `stuck_occupied`
- `stuck_free`
- `flapping` (alterna a cada tick → dispara FLAPPING)

### 5. Lotar setor → recomendação
```bash
# força todas as vagas do setor A para OCCUPIED
curl -X POST localhost:4000/fault \
  -H 'content-type: application/json' \
  -d '{"sectorId":"A","type":"stuck_occupied"}'

sleep 3
curl -s 'localhost:8000/api/v1/recommendation?fromSector=A' | jq
# também publicado em MQTT (retained):
mosquitto_sub -h localhost -t 'campus/parking/recommendations' -v -C 1
```

### 6. Idempotência
```bash
EID=$(uuidgen)
mosquitto_pub -h localhost \
  -t campus/parking/sectors/B/spots/B-05/events \
  -m "{\"eventId\":\"$EID\",\"ts\":\"2026-05-05T10:00:00Z\",\"sectorId\":\"B\",\"spotId\":\"B-05\",\"state\":\"OCCUPIED\",\"source\":\"sensor\"}"
# publicar de novo o mesmo eventId
mosquitto_pub -h localhost \
  -t campus/parking/sectors/B/spots/B-05/events \
  -m "{\"eventId\":\"$EID\",\"ts\":\"2026-05-05T10:00:00Z\",\"sectorId\":\"B\",\"spotId\":\"B-05\",\"state\":\"OCCUPIED\",\"source\":\"sensor\"}"
# verificar contagem (deve ser 1)
docker exec parking-backend sqlite3 /data/parking.db \
  "SELECT COUNT(*) FROM spot_events WHERE eventId='$EID';"
```

### 7. Turnover
```bash
curl -s "localhost:8000/api/v1/reports/turnover?sectorId=A&from=2026-01-01T00:00:00Z&to=2099-01-01T00:00:00Z" | jq
```

## Endpoints de controle do simulador (porta 4000)

| Método | Rota | Descrição |
|---|---|---|
| POST | `/fault` | injeta falha (`spotId` ou `sectorId`, `type`, `durationSec?`) |
| DELETE | `/fault/:spotId` | remove falha |
| GET | `/faults` | lista falhas ativas |
| GET | `/health` | health + tick atual |

## Configuração

Variáveis de ambiente importantes (todas com defaults sensatos):

| Var | Default | Onde |
|---|---|---|
| `MQTT_URL` | `mqtt://mosquitto:1883` | backend, simulator |
| `DB_PATH` | `/data/parking.db` | backend |
| `TIME_SCALE` | `60` | simulator (e backend, p/ janelas de incidente) |
| `LOG_LEVEL` | `INFO` | backend |
| `CONTROL_PORT` | `4000` | simulator |

## Notas

- Sem auth, sem TLS no MQTT (apenas dev: `allow_anonymous true`).
- Backend é idempotente por `eventId` (PK em `spot_events`).
- Recomendação registrada em `recommendations_log` e publicada em MQTT com retain.
- Tabelas: `spots`, `spot_events`, `sector_snapshots`, `incidents`, `recommendations_log`.
