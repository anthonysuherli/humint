export interface ParsedCommand {
  mode: "explore" | "learn";
  prompt: string;
}

export function parseCommand(input: string): ParsedCommand | null {
  const trimmed = input.trim();

  const exploreMatch = trimmed.match(/^explore\s+["'](.+)["']$/i)
    || trimmed.match(/^explore\s+(.+)$/i);
  if (exploreMatch) {
    return { mode: "explore", prompt: exploreMatch[1] };
  }

  const learnMatch = trimmed.match(/^learn\s+["'](.+)["']$/i)
    || trimmed.match(/^learn\s+(.+)$/i);
  if (learnMatch) {
    return { mode: "learn", prompt: learnMatch[1] };
  }

  return null;
}
