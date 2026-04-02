import type { Finding } from "../lib/api";
import FindingCard from "./FindingCard";

interface LiveResultsProps {
  findings: Finding[];
  status: string | null;
}

export default function LiveResults({ findings, status }: LiveResultsProps) {
  return (
    <div className="flex flex-col h-full border border-[var(--border)] rounded-lg overflow-hidden">
      <div className="px-3 py-2 border-b border-[var(--border)] text-[var(--text-muted)] text-xs uppercase tracking-wider flex items-center justify-between">
        <span>Live Results</span>
        {status && status !== "complete" && (
          <span className="text-neon animate-pulse">{status}...</span>
        )}
      </div>
      <div className="flex-1 overflow-y-auto p-3 space-y-2">
        {findings.length === 0 && !status && (
          <p className="text-[var(--text-muted)] text-sm text-center mt-8">
            Run an exploration to see results here
          </p>
        )}
        {findings.map((f) => (
          <FindingCard key={f.id} finding={f} />
        ))}
      </div>
    </div>
  );
}
