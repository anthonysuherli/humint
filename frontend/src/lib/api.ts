const BASE = "";

export async function fetchProjects(): Promise<Project[]> {
  const res = await fetch(`${BASE}/projects`);
  if (!res.ok) throw new Error("Failed to fetch projects");
  return res.json();
}

export async function createProject(name: string, description?: string): Promise<Project> {
  const res = await fetch(`${BASE}/projects`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, description }),
  });
  if (!res.ok) throw new Error("Failed to create project");
  return res.json();
}

export async function startExploration(
  projectName: string,
  prompt: string,
  mode: "explore" | "learn",
): Promise<{ exploration_id: string; status: string }> {
  const res = await fetch(`${BASE}/projects/${projectName}/explore`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ prompt, mode }),
  });
  if (!res.ok) throw new Error("Failed to start exploration");
  return res.json();
}

export async function fetchFindings(
  projectName: string,
  params?: { category?: string; query?: string },
): Promise<Finding[]> {
  const url = new URL(`${BASE}/projects/${projectName}/findings`, window.location.origin);
  if (params?.category) url.searchParams.set("category", params.category);
  if (params?.query) url.searchParams.set("query", params.query);
  const res = await fetch(url.toString());
  if (!res.ok) throw new Error("Failed to fetch findings");
  return res.json();
}

export async function fetchExplorations(projectName: string): Promise<Exploration[]> {
  const res = await fetch(`${BASE}/projects/${projectName}/explorations`);
  if (!res.ok) throw new Error("Failed to fetch explorations");
  return res.json();
}

export interface Project {
  id: string;
  name: string;
  description: string | null;
  created_at: string;
  settings: Record<string, unknown>;
}

export interface Finding {
  id: string;
  exploration_id: string;
  project_id: string;
  category: string;
  title: string;
  content: Record<string, unknown>;
  confidence: number;
  provenance: { url: string; query: string }[];
  extraction_model: string;
  created_at: string;
  tags: string[];
}

export interface Exploration {
  id: string;
  project_id: string;
  prompt: string;
  mode: string;
  status: string;
  finding_count: number;
  created_at: string;
}
