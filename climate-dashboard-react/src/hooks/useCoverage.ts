import { api } from '../api/client';
import { useAsync } from './useAsync';

/** The first years the agent's tools answer from (emissions and temperature), for copy that names them: read from the API, never typed in. */
export function useCoverage() {
  return useAsync(() => api.coverage(), []);
}
