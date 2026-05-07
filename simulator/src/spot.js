import { arrivalProbability, departureProbability } from './traffic.js';

export class Spot {
  constructor(spotId, sectorId) {
    this.spotId = spotId;
    this.sectorId = sectorId;
    this.state = 'FREE';
    // duração planejada (em minutos sim) que o veículo vai permanecer
    this.plannedStaySimMin = 0;
    this.staySoFarSimMin = 0;
    // falha injetada: { type, untilTickAbs? } | null
    this.fault = null;
  }

  applyFault(fault) {
    this.fault = fault;
  }

  clearFault() {
    this.fault = null;
  }

  /**
   * Avança um tick (1 min sim) e devolve { changed, newState } ou null se sem evento.
   * `simNow` é Date com a hora simulada; `tickIndex` é incremental.
   */
  tick(simNow, tickIndex) {
    const hour = simNow.getUTCHours();

    // 1) Falhas têm prioridade
    if (this.fault) {
      if (this.fault.expiresAtTick != null && tickIndex >= this.fault.expiresAtTick) {
        this.fault = null;
      }
    }
    if (this.fault) {
      switch (this.fault.type) {
        case 'stuck_occupied':
          if (this.state !== 'OCCUPIED') {
            this.state = 'OCCUPIED';
            return { changed: true, newState: 'OCCUPIED' };
          }
          return null;
        case 'stuck_free':
          if (this.state !== 'FREE') {
            this.state = 'FREE';
            return { changed: true, newState: 'FREE' };
          }
          return null;
        case 'flapping': {
          // alterna a cada tick (1 min sim = 1s real)
          this.state = this.state === 'FREE' ? 'OCCUPIED' : 'FREE';
          return { changed: true, newState: this.state };
        }
      }
    }

    // 2) Comportamento normal
    if (this.state === 'FREE') {
      const p = arrivalProbability(hour);
      if (Math.random() < p) {
        this.state = 'OCCUPIED';
        this.plannedStaySimMin = 30 + Math.floor(Math.random() * (360 - 30));
        this.staySoFarSimMin = 0;
        return { changed: true, newState: 'OCCUPIED' };
      }
      return null;
    }

    // OCCUPIED
    this.staySoFarSimMin += 1;
    const departureBase = departureProbability(hour);
    // termo extra que cresce conforme atinge a permanência planejada
    const overstay = Math.max(0, this.staySoFarSimMin - this.plannedStaySimMin);
    const pDep = departureBase + Math.min(0.6, overstay * 0.05);
    if (Math.random() < pDep) {
      this.state = 'FREE';
      return { changed: true, newState: 'FREE' };
    }
    return null;
  }
}
