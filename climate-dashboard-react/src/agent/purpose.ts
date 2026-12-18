/** Said in the analysis bar on a wide screen and, on a phone, here under the heading. The two start years come from the API (/coverage, the same
 * figures the agent's tools answer from); until they load, or if one is missing, that "since" is left out rather than guessed. */
export function purposeFor(emissionsStart: number | null | undefined, temperatureStart: number | null | undefined) {
  const since = (year: number | null | undefined) => (year == null ? '' : ` since ${year}`);
  return `Answers from country emissions${since(emissionsStart)}, warming${since(temperatureStart)}, atmospheric CO₂ and the platform's forecasts, and how they connect. Every chart shows its source.`;
}
