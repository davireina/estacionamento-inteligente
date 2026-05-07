// Calcula probabilidades de chegada/partida com base na hora do dia simulada.
// Picos: manhã 08-10h (chegadas) e fim de tarde 17-19h (partidas).

export function arrivalProbability(simHour) {
  // base diurna ~0.05, picos de manhã e meio do dia, baixa de madrugada
  if (simHour >= 8 && simHour < 10) return 0.30;
  if (simHour >= 10 && simHour < 12) return 0.18;
  if (simHour >= 12 && simHour < 14) return 0.20;
  if (simHour >= 14 && simHour < 17) return 0.12;
  if (simHour >= 17 && simHour < 19) return 0.08;
  if (simHour >= 19 && simHour < 22) return 0.04;
  return 0.01; // 22-08
}

export function departureProbability(simHour) {
  if (simHour >= 11 && simHour < 13) return 0.10;
  if (simHour >= 17 && simHour < 19) return 0.30;
  if (simHour >= 19 && simHour < 22) return 0.18;
  if (simHour >= 22 || simHour < 6) return 0.05;
  if (simHour >= 6 && simHour < 8) return 0.08;
  return 0.06;
}
