import { useEffect } from "react";

interface HelpPanelProps {
  open: boolean;
  onClose: () => void;
}

const commands = [
  {
    name: "explore",
    syntax: 'explore "topic"',
    description: "Run a web exploration on a topic. Searches, crawls, and extracts structured findings.",
  },
  {
    name: "learn",
    syntax: 'learn "topic"',
    description: "Deep-dive learning mode. Focuses on comprehensive understanding of a subject.",
  },
];

const shortcuts = [
  { keys: "Ctrl+H", description: "Toggle this help panel" },
  { keys: "Up / Down", description: "Navigate command history" },
  { keys: "Enter", description: "Submit command" },
];

export default function HelpPanel({ open, onClose }: HelpPanelProps) {
  useEffect(() => {
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && open) {
        e.preventDefault();
        onClose();
      }
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <>
      <div className="fixed inset-0 bg-black/40 z-40" onClick={onClose} />
      <div className="fixed top-0 right-0 h-full w-80 bg-bg border-l border-[var(--border)] z-50 flex flex-col shadow-2xl animate-slide-in">
        <div className="flex items-center justify-between px-4 py-3 border-b border-[var(--border)]">
          <span className="text-neon font-mono font-bold text-xs uppercase tracking-wider">Help</span>
          <button
            onClick={onClose}
            className="text-[var(--text-muted)] hover:text-[var(--text)] font-mono text-sm"
          >
            Esc
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-4 space-y-6">
          <section>
            <h3 className="text-[var(--text-muted)] text-xs uppercase tracking-wider font-mono mb-3">Commands</h3>
            <div className="space-y-3">
              {commands.map((cmd) => (
                <div key={cmd.name} className="bg-surface rounded-lg p-3 border border-[var(--border)]">
                  <code className="text-neon text-sm font-mono">{cmd.syntax}</code>
                  <p className="text-[var(--text-muted)] text-xs mt-1.5 leading-relaxed">{cmd.description}</p>
                </div>
              ))}
            </div>
          </section>

          <section>
            <h3 className="text-[var(--text-muted)] text-xs uppercase tracking-wider font-mono mb-3">Keyboard Shortcuts</h3>
            <div className="space-y-2">
              {shortcuts.map((s) => (
                <div key={s.keys} className="flex items-center justify-between text-xs">
                  <kbd className="bg-surface border border-[var(--border)] rounded px-2 py-0.5 font-mono text-neon">{s.keys}</kbd>
                  <span className="text-[var(--text-muted)]">{s.description}</span>
                </div>
              ))}
            </div>
          </section>

          <section>
            <h3 className="text-[var(--text-muted)] text-xs uppercase tracking-wider font-mono mb-3">Workflow</h3>
            <ol className="space-y-2 text-xs text-[var(--text-muted)] list-decimal list-inside leading-relaxed">
              <li>Create or select a project from the top bar</li>
              <li>Type a command in the console</li>
              <li>Watch live results stream in as findings are extracted</li>
              <li>Browse accumulated findings in the Knowledge Base</li>
            </ol>
          </section>
        </div>

        <div className="px-4 py-3 border-t border-[var(--border)] text-[var(--text-muted)] text-xs font-mono text-center">
          Press Ctrl+H to close
        </div>
      </div>
    </>
  );
}
