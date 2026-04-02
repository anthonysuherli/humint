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

  const handleCreate = async () => {
    if (!newName.trim()) return;
    const project = await create(newName.trim());
    onSelectProject(project.name);
    setNewName("");
    setShowCreate(false);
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
              onChange={(e) => setNewName(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleCreate()}
              placeholder="project-name"
              className="bg-surface border border-[var(--border)] rounded px-2 py-1.5 text-xs text-[var(--text)] font-mono w-40"
              autoFocus
            />
            <button onClick={handleCreate} className="px-2 py-1.5 text-xs bg-neon/10 text-neon border border-neon/20 rounded hover:bg-neon/20 font-mono">Go</button>
            <button onClick={() => setShowCreate(false)} className="px-2 py-1.5 text-xs text-[var(--text-muted)] font-mono">x</button>
          </div>
        )}
      </div>
    </div>
  );
}
