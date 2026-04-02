import { useState, useEffect } from "react";
import type { Finding } from "../lib/api";
import { useFindings } from "../hooks/useFindings";
import FindingCard from "./FindingCard";

interface KBBrowserProps {
  projectName: string | null;
  refreshTrigger: number;
}

export default function KBBrowser({ projectName, refreshTrigger }: KBBrowserProps) {
  const { findings, loading, load } = useFindings(projectName);
  const [categoryFilter, setCategoryFilter] = useState("");
  const [searchQuery, setSearchQuery] = useState("");

  useEffect(() => {
    load();
  }, [load, refreshTrigger]);

  const handleSearch = () => {
    load({
      category: categoryFilter || undefined,
      query: searchQuery || undefined,
    });
  };

  const categories = [...new Set(findings.map((f) => f.category))];

  return (
    <div className="border border-[var(--border)] rounded-lg overflow-hidden">
      <div className="px-3 py-2 border-b border-[var(--border)] flex items-center gap-3">
        <span className="text-[var(--text-muted)] text-xs uppercase tracking-wider">Knowledge Base</span>
        <span className="text-xs text-neon-muted font-mono">{findings.length} findings</span>
        <div className="flex-1" />
        <select
          value={categoryFilter}
          onChange={(e) => { setCategoryFilter(e.target.value); }}
          className="bg-surface border border-[var(--border)] rounded px-2 py-1 text-xs text-[var(--text)] font-mono"
        >
          <option value="">All categories</option>
          {categories.map((c) => (
            <option key={c} value={c}>{c}</option>
          ))}
        </select>
        <input
          type="text"
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && handleSearch()}
          placeholder="Search findings..."
          className="bg-surface border border-[var(--border)] rounded px-2 py-1 text-xs text-[var(--text)] font-mono w-48 placeholder:text-[var(--text-muted)]"
        />
        <button
          onClick={handleSearch}
          className="px-2 py-1 text-xs bg-neon/10 text-neon border border-neon/20 rounded hover:bg-neon/20 font-mono"
        >
          Filter
        </button>
      </div>
      <div className="p-3 max-h-80 overflow-y-auto">
        {loading && <p className="text-neon-muted text-sm animate-pulse">Loading...</p>}
        {!loading && findings.length === 0 && (
          <p className="text-[var(--text-muted)] text-sm text-center py-4">No findings yet</p>
        )}
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-2">
          {findings.map((f) => (
            <FindingCard key={f.id} finding={f} />
          ))}
        </div>
      </div>
    </div>
  );
}
