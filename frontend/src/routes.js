// Where the production board lives in the SlaySeason-style interface: Creatives > Production board.
export const productionLink = (batch) => `#/creatives?board=production&batch=${encodeURIComponent(batch)}`;
