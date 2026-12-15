/**
 * Tipos do plugin de memória para OpenCode
 */

export type MemoryKind = "fact" | "lesson" | "preference" | "decision" | "gotcha";

export type ProjectScope = "global" | string; // "global" ou path do worktree

export interface MemoryEntry {
  id: number;
  project_scope: ProjectScope;
  kind: MemoryKind;
  content: string;
  tags: string[]; // JSON array as string
  heat: number; // para lessons: quantas vezes revisitado
  pinned: boolean; // core entries sempre injetadas
  shareable: boolean; // para sync cross-host (futuro)
  created_at: number; // unix ms
  updated_at: number; // unix ms
  supersedes: number[]; // IDs que esta entrada substitui (JSON array as string)
}

export interface TranscriptEntry {
  id: number;
  session_id: string;
  project_scope: ProjectScope;
  path: string; // caminho do arquivo de transcrição exportado
  created_at: number; // unix ms
}

export interface CryptoConfig {
  enabled: boolean;
  keyPath: string; // caminho do arquivo de chave (padrão: ~/.config/opencode-memory/key.bin)
}

export interface PluginConfig {
  retrieval: {
    enabled: boolean;
    dir: string; // onde exportar transcrições
    inlineOutputMaxBytes: number;
    retentionDays: number; // 0 = disabled
    keepRecent: number; // safety floor
    maxSessions: number; // 0 = unlimited
    autoSweep: boolean;
  };
  reflection: {
    enabled: boolean;
    model?: string; // modelo para extrair lições (default: modelo atual)
    maxLessonsPerSession: number;
  };
  injection: {
    maxEntries: number; // máximo de entradas injetadas por request
    maxTokens: number; // budget aproximado de tokens para injeção
    includePinned: boolean;
    includeGlobal: boolean;
    includeProject: boolean;
  };
  storage: {
    path: string; // diretório do SQLite (default: ~/.local/share/opencode-memory)
  };
  crypto: CryptoConfig;
}

export const DEFAULT_CONFIG: PluginConfig = {
  retrieval: {
    enabled: true,
    dir: "~/.local/share/opencode-memory/transcripts",
    inlineOutputMaxBytes: 50000,
    retentionDays: 0,
    keepRecent: 10,
    maxSessions: 0,
    autoSweep: true,
  },
  reflection: {
    enabled: true,
    maxLessonsPerSession: 5,
  },
  injection: {
    maxEntries: 20,
    maxTokens: 8000,
    includePinned: true,
    includeGlobal: true,
    includeProject: true,
  },
  storage: {
    path: "~/.local/share/opencode-memory",
  },
  crypto: {
    enabled: true,
    keyPath: "~/.config/opencode-memory/key.bin",
  },
};

export interface MemorySaveParams {
  content: string;
  kind: MemoryKind;
  tags?: string[];
  project_scope?: ProjectScope;
  shareable?: boolean;
  pinned?: boolean;
  supersedes?: number[];
}

export interface MemorySearchParams {
  query: string;
  scope?: ProjectScope;
  kind?: MemoryKind;
  limit?: number;
  includePinned?: boolean;
}

export interface MemorySearchResult {
  id: number;
  project_scope: ProjectScope;
  kind: MemoryKind;
  content: string;
  tags: string[];
  heat: number;
  pinned: boolean;
  created_at: number;
  updated_at: number;
  score: number; // BM25 score
}

export interface MemoryGetParams {
  id: number;
}

export interface MemoryListParams {
  scope?: ProjectScope;
  kind?: MemoryKind;
  limit?: number;
  offset?: number;
}

export interface MemoryForgetParams {
  id: number;
  hard?: boolean; // default false = soft delete (trash)
}

export interface MemoryStatsParams {
  scope?: ProjectScope;
}

export interface MemoryStatsResult {
  total: number;
  byKind: Record<MemoryKind, number>;
  byScope: Record<string, number>;
  pinned: number;
}

export interface MemorySessionSearchParams {
  query: string;
  scope?: ProjectScope;
  sessionId?: string;
  limit?: number;
  contextLines?: number;
}

export interface MemorySessionSearchResult {
  session_id: string;
  project_scope: ProjectScope;
  path: string;
  line: number;
  match: string;
  context: string;
}

export interface MemorySessionReadParams {
  sessionId: string;
  startLine: number;
  endLine: number;
}

export interface MemorySessionReadResult {
  session_id: string;
  project_scope: ProjectScope;
  lines: string[];
  startLine: number;
  endLine: number;
}
