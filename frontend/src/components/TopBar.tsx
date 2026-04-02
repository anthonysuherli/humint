import { useProjects } from "../hooks/useProjects";
import { useState } from "react";

interface TopBarProps {
  selectedProject: string | null;
  onSelectProject: (name: string) => void;
}

export default function TopBar({ selectedProject, onSelectProject }: TopBarProps) {
  const { projects, create } = useProjects();
  const [showCreate, setShowCreate] = useState(false);
  const [newName, setNewName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);

  const handleCreate = async () => {
    if (!newName.trim()) return;
    setError(null);
    setCreating(true);
    try {
      const project = await create(newName.trim());
      onSelectProject(project.name);
      setNewName("");
      setShowCreate(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create project");
    } finally {
      setCreating(false);
    }
  };

  return (
    <div className="flex items-center gap-4 px-4 py-3 border-b border-[var(--border)]">
      <h1 className="text-neon font-mono font-bold text-lg tracking-wider">DELAPAN</h1>
      <div className="flex items-center gap-2">
        <select
          value={selectedProject ?? ""}
          onChange={(e) => onSelectProject(e.target.value)}
          className="bg-surface border border-[var(--border)] rounded px-3 py-1.5 text-sm text-[var(--text)] font-mono"
        >
          <option value="" disabled>Select project...</option>
          {projects.map((p) => (
            <option key={p.id} value={p.name}>{p.name}</option>
          ))}
        </select>
        {!showCreate ? (
          <button
            onClick={() => setShowCreate(true)}
            className="px-2 py-1.5 text-xs bg-neon/10 text-neon border border-neon/20 rounded hover:bg-neon/20 font-mono"
          >
            + New
          </button>
        ) : (
          <div className="flex items-center gap-1">
            <input
              type="text"
              value={newName}
              onChange={(e) => { setNewName(e.target.value); setError(null); }}
              onKeyDown={(e) => e.key === "Enter" && handleCreate()}
              placeholder="project-name"
              className="bg-surface border border-[var(--border)] rounded px-2 py-1.5 text-xs text-[var(--text)] font-mono w-40"
              autoFocus
              disabled={creating}
            />
            <button onClick={handleCreate} disabled={creating} className="px-2 py-1.5 text-xs bg-neon/10 text-neon border border-neon/20 rounded hover:bg-neon/20 font-mono disabled:opacity-50">
              {creating ? "..." : "Go"}
            </button>
            <button onClick={() => { setShowCreate(false); setError(null); }} className="px-2 py-1.5 text-xs text-[var(--text-muted)] font-mono">x</button>
            {error && <span className="text-xs text-red-400 font-mono">{error}</span>}
          </div>
        )}
      </div>
    </div>
  );
}
