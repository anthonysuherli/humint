import { useState, useCallback } from "react";
import { fetchFindings, type Finding } from "../lib/api";

export function useFindings(projectName: string | null) {
  const [findings, setFindings] = useState<Finding[]>([]);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async (params?: { category?: string; query?: string }) => {
    if (!projectName) return;
    setLoading(true);
    try {
      setFindings(await fetchFindings(projectName, params));
    } catch {
      /* ignore */
    } finally {
      setLoading(false);
    }
  }, [projectName]);

  return { findings, loading, load };
}
