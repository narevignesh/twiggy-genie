import { useCallback, useState } from "react";
import { normalizeApiError } from "../services/api";

export function useAsyncAction() {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const run = useCallback(async (asyncFn) => {
    setLoading(true);
    setError(null);
    try {
      return await asyncFn();
    } catch (err) {
      const normalized = normalizeApiError(err);
      setError(normalized.message);
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  const clearError = useCallback(() => setError(null), []);

  return { loading, error, run, clearError };
}
