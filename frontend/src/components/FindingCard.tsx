import { useState } from "react";
import type { Finding } from "../lib/api";
import CategoryBadge from "./CategoryBadge";

export default function FindingCard({ finding }: { finding: Finding }) {
  const [expanded, setExpanded] = useState(false);

  return (
    <div
      className="bg-surface border border-[var(--border)] rounded-lg p-3 cursor-pointer hover:border-neon/40 transition-colors"
      onClick={() => setExpanded(!expanded)}
    >
      <div className="flex items-start justify-between gap-2 mb-2">
        <CategoryBadge category={finding.category} />
        <span className="text-xs text-[var(--text-muted)] font-mono">
          {(finding.confidence * 100).toFixed(0)}%
        </span>
      </div>
      <h4 className="text-sm font-medium text-[var(--text)] mb-1 line-clamp-2">{finding.title}</h4>
      {finding.provenance.length > 0 && (
        <a
          href={finding.provenance[0].url}
          target="_blank"
          rel="noopener noreferrer"
          className="text-xs text-neon-muted hover:text-neon truncate block"
          onClick={(e) => e.stopPropagation()}
        >
          {new URL(finding.provenance[0].url).hostname}
        </a>
      )}
      {expanded && (
        <pre className="mt-3 p-2 bg-bg rounded text-xs text-[var(--text-muted)] overflow-x-auto font-mono">
          {JSON.stringify(finding.content, null, 2)}
        </pre>
      )}
    </div>
  );
}
