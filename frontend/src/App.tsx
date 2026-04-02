import { useState, useCallback, useEffect } from "react";
import TopBar from "./components/TopBar";
import Console from "./components/Console";
import LiveResults from "./components/LiveResults";
import KBBrowser from "./components/KBBrowser";
import HelpPanel from "./components/HelpPanel";
import { useWebSocket } from "./hooks/useWebSocket";
import { startExploration } from "./lib/api";
import { parseCommand } from "./lib/parseCommand";

export default function App() {
  const [project, setProject] = useState<string | null>(
    localStorage.getItem("delapan-project"),
  );
  const [running, setRunning] = useState(false);
  const [refreshTrigger, setRefreshTrigger] = useState(0);
  const [helpOpen, setHelpOpen] = useState(false);
  const { connect, status, liveFindings, done } = useWebSocket();

  useEffect(() => {
    const handleKey = (e: KeyboardEvent) => {
      if (e.ctrlKey && e.key === "h") {
        e.preventDefault();
        setHelpOpen((prev) => !prev);
      }
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, []);

  const handleSelectProject = useCallback((name: string) => {
    setProject(name);
    localStorage.setItem("delapan-project", name);
  }, []);

  const handleCommand = useCallback(async (input: string) => {
    if (!project) return;

    const parsed = parseCommand(input);
    if (!parsed) return;

    setRunning(true);
    try {
      const { exploration_id } = await startExploration(project, parsed.prompt, parsed.mode);
      connect(exploration_id);
    } catch {
      setRunning(false);
    }
  }, [project, connect]);

  // When exploration completes, refresh KB and unlock console
  if (done && running) {
    setRunning(false);
    setRefreshTrigger((n) => n + 1);
  }

  return (
    <div className="min-h-screen bg-bg text-[var(--text)] flex flex-col">
      <TopBar selectedProject={project} onSelectProject={handleSelectProject} />

      <div className="flex-1 grid grid-cols-2 gap-3 p-3" style={{ minHeight: "50vh" }}>
        <Console onCommand={handleCommand} status={status} disabled={running || !project} />
        <LiveResults findings={liveFindings} status={status} />
      </div>

      <div className="px-3 pb-3">
        <KBBrowser projectName={project} refreshTrigger={refreshTrigger} />
      </div>

      <HelpPanel open={helpOpen} onClose={() => setHelpOpen(false)} />
    </div>
  );
}
