import { useCallback } from 'react';
import { apiRequest } from '../services/api';

export function useRoadwiseApi() {
  return useCallback(<T,>(path: string, options?: RequestInit) => apiRequest<T>(path, options), []);
}
