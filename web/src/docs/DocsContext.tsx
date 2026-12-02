import { createContext, useContext } from "react";

export type LauncherId = "uvx" | "uv-tool" | "npx" | "pipx";

export interface LauncherOption {
  id: LauncherId;
  label: string;
  note: string;
  installCmd: string | null;
  runPrefix: string;
  mcpCommand: string;
  mcpArgs: string[];
}

export const LAUNCHER_OPTIONS: LauncherOption[] = [
  {
    id: "uvx",
    label: "uvx",
    note: "Zero global install · fetches Python 3.11+ automatically",
    installCmd: null,
    runPrefix: "uvx warmknock",
    mcpCommand: "uvx",
    mcpArgs: ["--from", "warmknock", "warmknock-mcp"],
  },
  {
    id: "uv-tool",
    label: "uv tool",
    note: "Puts warmknock and warmknock-mcp permanently on PATH",
    installCmd: "uv tool install warmknock",
    runPrefix: "warmknock",
    mcpCommand: "warmknock-mcp",
    mcpArgs: [],
  },
  {
    id: "npx",
    label: "npx",
    note: "Node 18+ launcher delegating to uvx or pipx",
    installCmd: null,
    runPrefix: "npx warmknock",
    mcpCommand: "npx",
    mcpArgs: ["-y", "--package", "warmknock", "warmknock-mcp"],
  },
  {
    id: "pipx",
    label: "pipx",
    note: "Isolated Python 3.11+ CLI virtualenv",
    installCmd: "pipx install warmknock",
    runPrefix: "warmknock",
    mcpCommand: "warmknock-mcp",
    mcpArgs: [],
  },
];

export interface DocsContextValue {
  launcherId: LauncherId;
  launcher: LauncherOption;
  setLauncherId: (id: LauncherId) => void;
  formatCli: (subcommand: string) => string;
  repoSlug: string;
  authorName: string;
  navigateChapter: (slug: string, hash?: string) => void;
}

export const DocsContext = createContext<DocsContextValue>({
  launcherId: "uvx",
  launcher: LAUNCHER_OPTIONS[0],
  setLauncherId: () => {},
  formatCli: (sub) => `uvx warmknock ${sub}`,
  repoSlug: "warmknock/warmknock",
  authorName: "WarmKnock Contributors",
  navigateChapter: () => {},
});

export function useDocs(): DocsContextValue {
  return useContext(DocsContext);
}
