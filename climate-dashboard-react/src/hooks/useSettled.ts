import { useEffect, useState } from 'react';

/**
 * A value once it has stopped changing for `delay` ms; the first value at once. For a request that is costly to make or to draw: a slider reports every step of a
 * drag, and each step would otherwise be its own request.
 */
export function useSettled<T>(value: T, delay: number): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    if (Object.is(value, settled)) return undefined;
    const timer = setTimeout(() => setSettled(value), delay);
    return () => clearTimeout(timer);
  }, [value, settled, delay]);
  return settled;
}
