import http from 'node:http';

/**
 * Mini HTTP server para injetar/remover falhas e forçar enchimento de setor.
 * Endpoints:
 *   POST /fault            body: { spotId? | sectorId?, type, durationSec? }
 *   DELETE /fault/:spotId
 *   GET  /faults
 *   GET  /health
 */
export function startControlServer({ port, spots, getTickIndex, scaleSecToTicks, log }) {
  const server = http.createServer(async (req, res) => {
    res.setHeader('content-type', 'application/json');
    // CORS: frontend (servido pelo backend em :8000) chama este server em :4000
    res.setHeader('access-control-allow-origin', '*');
    res.setHeader('access-control-allow-methods', 'GET,POST,DELETE,OPTIONS');
    res.setHeader('access-control-allow-headers', 'content-type');
    if (req.method === 'OPTIONS') {
      res.statusCode = 204;
      return res.end();
    }

    try {
      if (req.method === 'GET' && req.url === '/health') {
        res.statusCode = 200;
        return res.end(JSON.stringify({ status: 'ok', tick: getTickIndex() }));
      }

      if (req.method === 'GET' && req.url === '/faults') {
        const out = spots
          .filter(s => s.fault)
          .map(s => ({ spotId: s.spotId, fault: s.fault }));
        res.statusCode = 200;
        return res.end(JSON.stringify(out));
      }

      if (req.method === 'POST' && req.url === '/fault') {
        const body = await readBody(req);
        const { spotId, sectorId, type, durationSec } = body;

        if (!type || !['stuck_occupied', 'stuck_free', 'flapping'].includes(type)) {
          res.statusCode = 400;
          return res.end(JSON.stringify({ error: 'invalid type' }));
        }

        const expiresAtTick = durationSec
          ? getTickIndex() + scaleSecToTicks(Number(durationSec))
          : null;

        let targets;
        if (spotId) {
          targets = spots.filter(s => s.spotId === spotId);
        } else if (sectorId) {
          targets = spots.filter(s => s.sectorId === sectorId);
        } else {
          res.statusCode = 400;
          return res.end(JSON.stringify({ error: 'spotId or sectorId required' }));
        }

        if (targets.length === 0) {
          res.statusCode = 404;
          return res.end(JSON.stringify({ error: 'no spots matched' }));
        }

        for (const s of targets) {
          s.applyFault({ type, expiresAtTick });
        }
        log(`fault injected: type=${type} on ${targets.length} spot(s)`);
        res.statusCode = 200;
        return res.end(JSON.stringify({ injected: targets.map(s => s.spotId), type, expiresAtTick }));
      }

      if (req.method === 'DELETE' && req.url?.startsWith('/fault/')) {
        const spotId = decodeURIComponent(req.url.slice('/fault/'.length));
        const target = spots.find(s => s.spotId === spotId);
        if (!target) {
          res.statusCode = 404;
          return res.end(JSON.stringify({ error: 'spot not found' }));
        }
        target.clearFault();
        res.statusCode = 200;
        return res.end(JSON.stringify({ cleared: spotId }));
      }

      res.statusCode = 404;
      return res.end(JSON.stringify({ error: 'not found' }));
    } catch (e) {
      res.statusCode = 500;
      return res.end(JSON.stringify({ error: String(e) }));
    }
  });

  server.listen(port, () => {
    log(`control server listening on :${port}`);
  });

  return server;
}

function readBody(req) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    req.on('data', c => chunks.push(c));
    req.on('end', () => {
      try {
        const raw = Buffer.concat(chunks).toString('utf8');
        resolve(raw ? JSON.parse(raw) : {});
      } catch (e) {
        reject(e);
      }
    });
    req.on('error', reject);
  });
}
