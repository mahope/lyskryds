// Regioner til hop-knapperne (#12). [[vest, syd], [øst, nord]] i grader.
export type Bounds = [[number, number], [number, number]];

export const REGIONS: Record<string, { name: string; bounds: Bounds }> = {
  // Bornholm er udeladt i rammen om hele landet; ellers bliver resten for småt
  danmark: { name: "Hele landet", bounds: [[8.0, 54.55], [12.7, 57.76]] },
  jylland: { name: "Jylland", bounds: [[8.0, 54.8], [11.0, 57.76]] },
  fyn: { name: "Fyn", bounds: [[9.68, 54.73], [10.98, 55.62]] },
  sjaelland: { name: "Sjælland og øerne", bounds: [[10.85, 54.55], [12.7, 56.15]] },
  bornholm: { name: "Bornholm", bounds: [[14.65, 54.98], [15.2, 55.31]] },
};
