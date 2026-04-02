import { useState, useRef, useEffect, useCallback } from "react";

interface ConsoleLine {
  type: "input" | "output" | "status" | "error";
  text: string;
}

interface ConsoleProps {
  onCommand: (input: string) => void;
  status: string | null;
  disabled: boolean;
}

export default function Console({ onCommand, status, disabled }: ConsoleProps) {
  const [lines, setLines] = useState<ConsoleLine[]>([
    { type: "output", text: 'Welcome to Delapan. Type explore "subject" or learn "subject" to begin.' },
  ]);
  const [input, setInput] = useState("");
  const [history, setHistory] = useState<string[]>([]);
  const [historyIndex, setHistoryIndex] = useState(-1);
  const bottomRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [lines]);

  useEffect(() => {
    if (status) {
      setLines((prev) => [...prev, { type: "status", text: `[${status}]` }]);
    }
  }, [status]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim() || disabled) return;

    setLines((prev) => [...prev, { type: "input", text: `> ${input}` }]);
    setHistory((prev) => [input, ...prev]);
    setHistoryIndex(-1);
    onCommand(input);
    setInput("");
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowUp") {
      e.preventDefault();
      if (historyIndex < history.length - 1) {
        const next = historyIndex + 1;
        setHistoryIndex(next);
        setInput(history[next]);
      }
    } else if (e.key === "ArrowDown") {
      e.preventDefault();
      if (historyIndex > 0) {
        const next = historyIndex - 1;
        setHistoryIndex(next);
        setInput(history[next]);
      } else {
        setHistoryIndex(-1);
        setInput("");
      }
    }
  };

  return (
    <div
      className="flex flex-col h-full bg-bg border border-[var(--border)] rounded-lg overflow-hidden font-mono text-sm"
      onClick={() => inputRef.current?.focus()}
    >
      <div className="px-3 py-2 border-b border-[var(--border)] text-[var(--text-muted)] text-xs uppercase tracking-wider">
        Console
      </div>
      <div className="flex-1 overflow-y-auto p-3 space-y-1">
        {lines.map((line, i) => (
          <div
            key={i}
            className={
              line.type === "input" ? "text-neon" :
              line.type === "status" ? "text-neon-muted" :
              line.type === "error" ? "text-red-400" :
              "text-[var(--text-muted)]"
            }
          >
            {line.text}
          </div>
        ))}
        <div ref={bottomRef} />
      </div>
      <form onSubmit={handleSubmit} className="flex items-center border-t border-[var(--border)] px-3 py-2">
        <span className="text-neon mr-2">&gt;</span>
        <input
          ref={inputRef}
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          disabled={disabled}
          className="flex-1 bg-transparent text-neon outline-none placeholder:text-[var(--text-muted)]"
          placeholder={disabled ? "Running..." : 'explore "subject" or learn "subject"'}
          autoFocus
        />
      </form>
    </div>
  );
}
