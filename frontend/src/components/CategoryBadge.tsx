export default function CategoryBadge({ category }: { category: string }) {
  return (
    <span className="inline-block px-2 py-0.5 text-xs font-mono font-medium bg-neon/10 text-neon border border-neon/20 rounded">
      {category}
    </span>
  );
}
