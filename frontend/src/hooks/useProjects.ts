import { useState, useEffect, useCallback } from "react";
import { fetchProjects, createProject, type Project } from "../lib/api";

export function useProjects() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setProjects(await fetchProjects());
    } catch {
      /* ignore */
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const create = useCallback(async (name: string, description?: string) => {
    const project = await createProject(name, description);
    setProjects((prev) => [...prev, project]);
    return project;
  }, []);

  return { projects, loading, create, reload: load };
}
