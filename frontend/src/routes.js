// Where the production board lives in this interface. The SlaySeason-style branch has its own version of this file.
export const productionLink = (batch) => `#/production?batch=${encodeURIComponent(batch)}`;
