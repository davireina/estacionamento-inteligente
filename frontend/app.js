// Smart Parking — frontend SPA (vanilla JS)
// Polling para mapa/setores/incidentes/recomendações; chama o simulator (:4000) para falhas.

const API = ""; // mesmo origin do backend
const SIMULATOR = `http://${location.hostname}:4000`;
const POLL_MS = 1500;

const SECTORS = ["A", "B", "C"];
const SPOTS_PER_SECTOR = 30;

const state = {
  spots: new Map(), // spotId -> { state, lastChangeTs, sectorId }
  incidents: [],
  faults: new Set(), // spotIds com falha ativa
  recommendations: {}, // sectorId -> {recommendedSector, reason, ts}
  online: false,
};

// ---------- helpers ----------
const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => document.querySelectorAll(sel);

function fmtTime(ts) {
  if (!ts) return "—";
  try {
    return new Date(ts).toLocaleTimeString("pt-BR", { hour12: false });
  } catch {
    return ts;
  }
}

function toast(msg, kind = "info") {
  const el = document.createElement("div");
  el.className = `toast ${kind}`;
  el.textContent = msg;
  $("#toasts").appendChild(el);
  setTimeout(() => {
    el.style.opacity = "0";
    el.style.transform = "translateY(8px)";
    el.style.transition = "all 200ms";
    setTimeout(() => el.remove(), 220);
  }, 2500);
}

function setOnline(ok) {
  if (state.online === ok) return;
  state.online = ok;
  const badge = $("#conn-badge");
  if (ok) {
    badge.textContent = "online";
    badge.className =
      "text-xs px-2.5 py-1 rounded-full bg-emerald-500/10 text-emerald-300 border border-emerald-500/30";
  } else {
    badge.textContent = "offline";
    badge.className =
      "text-xs px-2.5 py-1 rounded-full bg-red-500/10 text-red-300 border border-red-500/30";
  }
}

// ---------- render: setores ----------
function buildSectorCards() {
  const container = $("#sectors");
  container.innerHTML = "";
  for (const sec of SECTORS) {
    const card = document.createElement("div");
    card.className =
      "sector-card rounded-2xl bg-slate-900/60 border border-white/5 p-5 shadow-xl";
    card.id = `sector-${sec}`;
    card.innerHTML = `
      <div class="flex items-center justify-between mb-3">
        <div>
          <div class="text-xs uppercase tracking-widest text-slate-400">Setor</div>
          <div class="text-3xl font-bold">${sec}</div>
        </div>
        <div class="text-right">
          <div class="text-2xl font-semibold tabular-nums" id="rate-${sec}">0%</div>
          <div class="text-xs text-slate-400">
            <span id="occ-${sec}">0</span>/${SPOTS_PER_SECTOR} ocupadas
          </div>
        </div>
      </div>
      <div class="occ-bar mb-4"><span id="bar-${sec}" style="width:0%; background:#22c55e"></span></div>
      <div class="grid grid-cols-6 gap-1.5" id="grid-${sec}"></div>
      <div class="mt-3 text-xs flex items-center justify-between">
        <span class="text-slate-400" id="last-${sec}">—</span>
        <span class="hidden text-amber-300 font-medium" id="rec-${sec}"></span>
      </div>
    `;
    container.appendChild(card);

    const grid = card.querySelector(`#grid-${sec}`);
    for (let i = 1; i <= SPOTS_PER_SECTOR; i++) {
      const spotId = `${sec}-${String(i).padStart(2, "0")}`;
      const tile = document.createElement("div");
      tile.className = "spot unknown";
      tile.id = `tile-${spotId}`;
      tile.dataset.spotId = spotId;
      tile.title = spotId;
      tile.textContent = String(i).padStart(2, "0");
      tile.addEventListener("click", () => onSpotClick(spotId));
      grid.appendChild(tile);
    }
  }
}

function renderMap(map) {
  for (const sector of map.sectors) {
    let occ = 0;
    let lastUpdate = null;
    for (const spot of sector.spots) {
      state.spots.set(spot.spotId, {
        state: spot.state,
        lastChangeTs: spot.lastChangeTs,
        sectorId: sector.sectorId,
      });
      const tile = document.getElementById(`tile-${spot.spotId}`);
      if (!tile) continue;
      const prev = tile.dataset.state;
      const next = spot.state.toLowerCase();
      if (prev !== next) {
        tile.classList.remove("free", "occupied", "unknown");
        tile.classList.add(next);
        tile.dataset.state = next;
        tile.classList.remove("animate-flash");
        // forçar reflow para reanimar
        void tile.offsetWidth;
        tile.classList.add("animate-flash");
      }
      if (spot.state === "OCCUPIED") occ++;
      if (spot.lastChangeTs && (!lastUpdate || spot.lastChangeTs > lastUpdate)) {
        lastUpdate = spot.lastChangeTs;
      }
    }
    const rate = occ / SPOTS_PER_SECTOR;
    const pct = Math.round(rate * 100);
    $(`#rate-${sector.sectorId}`).textContent = `${pct}%`;
    $(`#occ-${sector.sectorId}`).textContent = occ;
    const bar = $(`#bar-${sector.sectorId}`);
    bar.style.width = `${pct}%`;
    bar.style.background =
      rate >= 0.9 ? "#ef4444" : rate >= 0.7 ? "#f59e0b" : "#22c55e";
    $(`#last-${sector.sectorId}`).textContent = `atualizado ${fmtTime(lastUpdate)}`;
  }
  $("#last-update").textContent = `última sincronização ${fmtTime(new Date().toISOString())}`;
}

// ---------- render: incidentes ----------
function renderIncidents(items) {
  state.incidents = items;
  // marca tiles com incidente
  $$(".spot.has-incident").forEach((el) => el.classList.remove("has-incident"));
  for (const inc of items) {
    if (inc.spotId) {
      const t = document.getElementById(`tile-${inc.spotId}`);
      if (t) t.classList.add("has-incident");
    }
  }

  const list = $("#incidents");
  $("#incident-count").textContent = items.length ? `${items.length} item(s)` : "";
  if (!items.length) {
    list.innerHTML = `<p class="text-slate-500 text-sm">nenhum incidente</p>`;
    return;
  }
  list.innerHTML = items
    .map((inc) => {
      const sev =
        inc.type === "FLAPPING"
          ? "from-amber-500/20 to-amber-500/5 border-amber-500/30"
          : inc.type === "STUCK_OCCUPIED"
          ? "from-red-500/20 to-red-500/5 border-red-500/30"
          : "from-sky-500/20 to-sky-500/5 border-sky-500/30";
      const ev = inc.evidence ? JSON.stringify(inc.evidence) : "";
      const closed =
        inc.status === "closed"
          ? `<span class="text-xs text-slate-500 ml-2">fechado em ${fmtTime(inc.tsClose)}</span>`
          : "";
      return `
        <div class="rounded-lg border bg-gradient-to-r ${sev} p-3 flex items-start justify-between gap-3">
          <div class="min-w-0">
            <div class="flex items-center gap-2 flex-wrap">
              <span class="font-semibold text-sm">${inc.type}</span>
              <span class="text-xs px-2 py-0.5 rounded bg-slate-900/70 border border-white/5">${inc.spotId ?? inc.sectorId ?? "—"}</span>
              <span class="text-xs text-slate-400">aberto ${fmtTime(inc.tsOpen)}</span>
              ${closed}
            </div>
            <p class="text-xs text-slate-400 mt-1 truncate">${ev}</p>
          </div>
          <span class="text-xs px-2 py-0.5 rounded-full ${
            inc.status === "open"
              ? "bg-red-500/20 text-red-200 border border-red-500/30"
              : "bg-slate-700 text-slate-300"
          }">${inc.status}</span>
        </div>`;
    })
    .join("");
}

// ---------- render: recomendações ----------
async function refreshRecommendations(sectors) {
  const list = $("#recommendations");
  const overflowing = sectors.filter((s) => s.occupancyRate >= 0.9);

  // limpa tags rec-* que não estão mais lotados
  for (const sec of SECTORS) {
    const el = $(`#rec-${sec}`);
    if (el) {
      el.classList.add("hidden");
      el.textContent = "";
    }
  }

  if (!overflowing.length) {
    list.innerHTML = `<p class="text-slate-500 text-sm">nenhum setor lotado no momento</p>`;
    return;
  }

  const cards = [];
  for (const sec of overflowing) {
    try {
      const r = await fetch(`${API}/api/v1/recommendation?fromSector=${sec.sectorId}`);
      if (!r.ok) continue;
      const rec = await r.json();
      state.recommendations[sec.sectorId] = rec;
      const tag = $(`#rec-${sec.sectorId}`);
      if (tag) {
        tag.classList.remove("hidden");
        tag.textContent = `→ ir p/ Setor ${rec.recommendedSector}`;
      }
      cards.push(`
        <div class="rounded-lg border border-amber-500/30 bg-amber-500/10 p-3">
          <div class="flex items-center gap-2 text-sm">
            <span class="font-semibold">Setor ${rec.fromSector}</span>
            <span class="text-amber-300">lotado →</span>
            <span class="font-semibold">Setor ${rec.recommendedSector}</span>
          </div>
          <p class="text-xs text-slate-400 mt-1">${rec.reason}</p>
          <p class="text-[10px] text-slate-500 mt-1">${fmtTime(rec.ts)}</p>
        </div>
      `);
    } catch (_) {}
  }
  list.innerHTML =
    cards.join("") ||
    `<p class="text-slate-500 text-sm">aguardando recomendação…</p>`;
}

// ---------- turnover ----------
async function refreshTurnover() {
  const from = "2020-01-01T00:00:00Z";
  const to = "2099-01-01T00:00:00Z";
  const out = $("#turnover");
  out.innerHTML = "";
  for (const sec of SECTORS) {
    try {
      const r = await fetch(
        `${API}/api/v1/reports/turnover?sectorId=${sec}&from=${from}&to=${to}`
      );
      const data = await r.json();
      out.innerHTML += `
        <div class="rounded-xl bg-slate-800/60 border border-white/5 p-4">
          <div class="text-xs uppercase tracking-wider text-slate-400">Setor ${sec}</div>
          <div class="text-3xl font-bold tabular-nums mt-1">${data.turnover ?? 0}</div>
          <div class="text-[11px] text-slate-500 mt-1">transições FREE→OCCUPIED</div>
        </div>`;
    } catch (e) {
      out.innerHTML += `<div class="rounded-xl bg-slate-800/60 p-4 text-slate-500 text-sm">erro</div>`;
    }
  }
}

// ---------- falhas ----------
function buildFaultTargets() {
  const kind = $("#fault-target-kind").value;
  const sel = $("#fault-target-id");
  sel.innerHTML = "";
  if (kind === "spot") {
    for (const sec of SECTORS) {
      for (let i = 1; i <= SPOTS_PER_SECTOR; i++) {
        const id = `${sec}-${String(i).padStart(2, "0")}`;
        const opt = document.createElement("option");
        opt.value = id;
        opt.textContent = id;
        sel.appendChild(opt);
      }
    }
  } else {
    for (const sec of SECTORS) {
      const opt = document.createElement("option");
      opt.value = sec;
      opt.textContent = `Setor ${sec}`;
      sel.appendChild(opt);
    }
  }
}

async function refreshFaults() {
  try {
    const r = await fetch(`${SIMULATOR}/faults`);
    if (!r.ok) return;
    const items = await r.json();
    state.faults.clear();
    for (const it of items) state.faults.add(it.spotId);
    $$(".spot.has-fault").forEach((el) => el.classList.remove("has-fault"));
    for (const id of state.faults) {
      const t = document.getElementById(`tile-${id}`);
      if (t) t.classList.add("has-fault");
    }
  } catch {
    /* simulator pode estar offline; ignore */
  }
}

async function submitFault(ev) {
  ev.preventDefault();
  const kind = $("#fault-target-kind").value;
  const id = $("#fault-target-id").value;
  const type = $("#fault-type").value;
  const dur = $("#fault-duration").value;
  const body = { type };
  if (kind === "spot") body.spotId = id;
  else body.sectorId = id;
  if (dur) body.durationSec = Number(dur);
  try {
    const r = await fetch(`${SIMULATOR}/fault`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await r.json();
    if (!r.ok) throw new Error(data.error || "erro");
    $("#fault-msg").textContent = `injetado em ${data.injected.length} vaga(s)`;
    toast(`Falha ${type} injetada (${data.injected.length} vaga(s))`, "success");
    refreshFaults();
  } catch (e) {
    $("#fault-msg").textContent = `erro: ${e.message}`;
    toast(`Erro ao injetar falha: ${e.message}`, "error");
  }
}

async function clearFault() {
  const kind = $("#fault-target-kind").value;
  const id = $("#fault-target-id").value;
  if (kind !== "spot") {
    toast("Use 'Vaga' como alvo para limpar (uma por vez)", "error");
    return;
  }
  try {
    const r = await fetch(`${SIMULATOR}/fault/${encodeURIComponent(id)}`, {
      method: "DELETE",
    });
    if (!r.ok) {
      const data = await r.json().catch(() => ({}));
      throw new Error(data.error || "erro");
    }
    toast(`Falha removida em ${id}`, "success");
    refreshFaults();
  } catch (e) {
    toast(`Erro: ${e.message}`, "error");
  }
}

function onSpotClick(spotId) {
  $("#fault-target-kind").value = "spot";
  buildFaultTargets();
  $("#fault-target-id").value = spotId;
  $("#fault-target-id").scrollIntoView({ behavior: "smooth", block: "center" });
  toast(`Vaga ${spotId} selecionada no painel de falhas`);
}

// ---------- polling ----------
async function pollOnce() {
  try {
    const [mapR, secR, incR] = await Promise.all([
      fetch(`${API}/api/v1/map`),
      fetch(`${API}/api/v1/sectors`),
      fetch(`${API}/api/v1/incidents?status=${$("#incident-filter").value}`),
    ]);
    if (!mapR.ok || !secR.ok || !incR.ok) throw new Error("backend não respondeu");
    const map = await mapR.json();
    const sectors = await secR.json();
    const incidents = await incR.json();
    renderMap(map);
    renderIncidents(incidents);
    await refreshRecommendations(sectors);
    setOnline(true);
  } catch (e) {
    setOnline(false);
  }
}

// ---------- bootstrap ----------
window.addEventListener("DOMContentLoaded", async () => {
  buildSectorCards();
  buildFaultTargets();
  $("#fault-target-kind").addEventListener("change", buildFaultTargets);
  $("#fault-form").addEventListener("submit", submitFault);
  $("#fault-clear").addEventListener("click", clearFault);
  $("#refresh-turnover").addEventListener("click", refreshTurnover);
  $("#incident-filter").addEventListener("change", pollOnce);

  await pollOnce();
  await refreshFaults();
  await refreshTurnover();

  setInterval(pollOnce, POLL_MS);
  setInterval(refreshFaults, 3000);
});
