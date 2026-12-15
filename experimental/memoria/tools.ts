/**
 * Tools de memória expostas ao agente
 * memory_save, memory_search, memory_get, memory_list, memory_forget, memory_stats
 * memory_session_search, memory_session_read
 */

// Tipos locais para Tool
type Tool = {
  name: string;
  description: string;
  parameters: {
    type: "object";
    properties: Record<string, any>;
    required?: string[];
    additionalProperties?: boolean;
  };
  execute: (params: any) => Promise<ToolResult>;
};

type ToolResult = {
  success: boolean;
  output?: string;
  error?: string;
};

import { getStore } from "./store.js";
import type { PluginConfig, MemoryKind, ProjectScope, MemorySaveParams, MemorySearchParams } from "./types.js";

let pluginConfig: PluginConfig;

export function setPluginConfig(config: PluginConfig): void {
  pluginConfig = config;
}

function getCurrentScope(): ProjectScope {
  try {
    const cwd = process.cwd();
    // Reutilizar lógica do hooks.ts
    let current = cwd;
    while (current !== "/") {
      if (require("node:fs").existsSync(require("node:path").join(current, ".git"))) {
        return current;
      }
      current = require("node:path").dirname(current);
    }
  } catch {}
  return "global";
}

// ========== memory_save ==========

export const memorySaveTool: Tool = {
  name: "memory_save",
  description: "Salva uma memória persistente (fato, lição, preferência, decisão, gotcha). Sobrevive entre sessões.",
  parameters: {
    type: "object",
    properties: {
      content: { type: "string", description: "Conteúdo da memória (obrigatório)" },
      kind: {
        type: "string",
        enum: ["fact", "lesson", "preference", "decision", "gotcha"],
        description: "Tipo de memória",
        default: "fact"
      },
      tags: {
        type: "array",
        items: { type: "string" },
        description: "Tags para categorização",
        default: []
      },
      project_scope: {
        type: "string",
        description: "Escopo do projeto (padrão: projeto atual/global)",
        default: "auto"
      },
      shareable: {
        type: "boolean",
        description: "Se pode ser compartilhada cross-host (futuro)",
        default: false
      },
      pinned: {
        type: "boolean",
        description: "Sempre injetada no prompt (core entry)",
        default: false
      },
      supersedes: {
        type: "array",
        items: { type: "number" },
        description: "IDs de memórias que esta substitui",
        default: []
      }
    },
    required: ["content"],
    additionalProperties: false
  },
  async execute(params: MemorySaveParams): Promise<ToolResult> {
    try {
      const store = getStore(pluginConfig);
      let scope: ProjectScope = params.project_scope || "auto";

      if (scope === "auto") {
        scope = getCurrentScope();
      }

      const id = store.save({
        project_scope: scope,
        kind: params.kind || "fact",
        content: params.content,
        tags: params.tags || [],
        heat: 0,
        pinned: params.pinned || false,
        shareable: params.shareable || false,
        supersedes: params.supersedes || [],
      });

      const kindLabel = kindEmoji(params.kind || "fact");
      const scopeLabel = scope === "global" ? "🌐 Global" : `📁 ${scope}`;

      return {
        success: true,
        output: `${kindLabel} Memória salva (id: ${id}) em ${scopeLabel}\n${params.content.slice(0, 200)}${params.content.length > 200 ? "..." : ""}`
      };
    } catch (error) {
      return { success: false, error: String(error) };
    }
  }
};

// ========== memory_search ==========

export const memorySearchTool: Tool = {
  name: "memory_search",
  description: "Busca memórias por query semântica (BM25/FTS5). Retorna as mais relevantes.",
  parameters: {
    type: "object",
    properties: {
      query: { type: "string", description: "Termos de busca" },
      scope: {
        type: "string",
        description: "Escopo: 'global', 'auto' (projeto atual), ou path específico",
        default: "auto"
      },
      kind: {
        type: "string",
        enum: ["fact", "lesson", "preference", "decision", "gotcha"],
        description: "Filtrar por tipo"
      },
      limit: { type: "number", description: "Máximo de resultados", default: 10 },
      includePinned: { type: "boolean", description: "Incluir entradas pinned", default: true }
    },
    required: ["query"],
    additionalProperties: false
  },
  async execute(params: MemorySearchParams): Promise<ToolResult> {
    try {
      const store = getStore(pluginConfig);
      let scope: ProjectScope = params.scope || "auto";

      if (scope === "auto") {
        scope = getCurrentScope();
      }

      const results = store.search({
        query: params.query,
        scope: scope === "auto" ? undefined : scope,
        kind: params.kind,
        limit: params.limit || 10,
        includePinned: params.includePinned !== false,
      });

      if (results.length === 0) {
        return { success: true, output: "Nenhuma memória encontrada para esta busca." };
      }

      const lines = [`## Resultados da busca: "${params.query}" (${results.length})`, ""];

      for (const r of results) {
        const scopeLabel = r.project_scope === "global" ? "🌐 Global" : `📁 ${r.project_scope}`;
        const kindLabel = kindEmoji(r.kind);
        const heatLabel = r.heat > 1 ? ` 🔥${r.heat}` : "";
        const pinnedLabel = r.pinned ? " 📌" : "";
        const scoreLabel = r.score > 0 ? ` (score: ${r.score.toFixed(2)})` : "";

        lines.push(`### ${kindLabel} ${scopeLabel}${heatLabel}${pinnedLabel} [id: ${r.id}]${scoreLabel}`);
        lines.push("");
        lines.push(r.content.slice(0, 500) + (r.content.length > 500 ? "..." : ""));
        if (r.tags.length > 0) {
          lines.push(`*Tags: ${r.tags.join(", ")}*`);
        }
        lines.push("");
      }

      lines.push("---");
      lines.push("*Use \`memory_get\` para ver conteúdo completo.*");

      return { success: true, output: lines.join("\n") };
    } catch (error) {
      return { success: false, error: String(error) };
    }
  }
};

// ========== memory_get ==========

export const memoryGetTool: Tool = {
  name: "memory_get",
  description: "Recupera uma memória completa pelo ID.",
  parameters: {
    type: "object",
    properties: {
      id: { type: "number", description: "ID da memória" }
    },
    required: ["id"],
    additionalProperties: false
  },
  async execute(params: { id: number }): Promise<ToolResult> {
    try {
      const store = getStore(pluginConfig);
      const entry = store.get(params.id);

      if (!entry) {
        return { success: false, error: `Memória ${params.id} não encontrada` };
      }

      const scopeLabel = entry.project_scope === "global" ? "🌐 Global" : `📁 ${entry.project_scope}`;
      const kindLabel = kindEmoji(entry.kind);
      const heatLabel = entry.heat > 1 ? ` 🔥${entry.heat}` : "";
      const pinnedLabel = entry.pinned ? " 📌" : "";
      const shareableLabel = entry.shareable ? " 🔗" : "";

      const lines = [
        `## ${kindLabel} Memória ${scopeLabel}${heatLabel}${pinnedLabel}${shareableLabel}`,
        `**ID:** ${entry.id}`,
        `**Criada:** ${new Date(entry.created_at).toLocaleString()}`,
        `**Atualizada:** ${new Date(entry.updated_at).toLocaleString()}`,
        `**Tags:** ${entry.tags.join(", ") || "(nenhuma)"}`,
        `**Supersedes:** ${entry.supersedes.join(", ") || "(nenhum)"}`,
        "",
        "### Conteúdo:",
        "",
        entry.content
      ];

      return { success: true, output: lines.join("\n") };
    } catch (error) {
      return { success: false, error: String(error) };
    }
  }
};

// ========== memory_list ==========

export const memoryListTool: Tool = {
  name: "memory_list",
  description: "Lista memórias com filtros opcionais.",
  parameters: {
    type: "object",
    properties: {
      scope: {
        type: "string",
        description: "Escopo: 'global', 'auto', ou path",
        default: "auto"
      },
      kind: {
        type: "string",
        enum: ["fact", "lesson", "preference", "decision", "gotcha"],
        description: "Filtrar por tipo"
      },
      limit: { type: "number", description: "Máximo de resultados", default: 50 },
      offset: { type: "number", description: "Offset para paginação", default: 0 }
    },
    additionalProperties: false
  },
  async execute(params: { scope?: string; kind?: MemoryKind; limit?: number; offset?: number }): Promise<ToolResult> {
    try {
      const store = getStore(pluginConfig);
      let scope: ProjectScope = params.scope || "auto";

      if (scope === "auto") {
        scope = getCurrentScope();
      }

      const entries = store.list({
        scope: scope === "auto" ? undefined : scope,
        kind: params.kind,
        limit: params.limit || 50,
        offset: params.offset || 0,
      });

      if (entries.length === 0) {
        return { success: true, output: "Nenhuma memória encontrada." };
      }

      const lines = [`## Memórias (${entries.length})`, ""];

      for (const e of entries) {
        const scopeLabel = e.project_scope === "global" ? "🌐 Global" : `📁 ${e.project_scope}`;
        const kindLabel = kindEmoji(e.kind);
        const heatLabel = e.heat > 1 ? ` 🔥${e.heat}` : "";
        const pinnedLabel = e.pinned ? " 📌" : "";

        lines.push(`${kindLabel} [${e.id}] ${scopeLabel}${heatLabel}${pinnedLabel} - ${e.content.slice(0, 100)}${e.content.length > 100 ? "..." : ""}`);
        if (e.tags.length > 0) {
          lines.push(`  Tags: ${e.tags.join(", ")}`);
        }
      }

      return { success: true, output: lines.join("\n") };
    } catch (error) {
      return { success: false, error: String(error) };
    }
  }
};

// ========== memory_forget ==========

export const memoryForgetTool: Tool = {
  name: "memory_forget",
  description: "Remove uma memória (soft delete para lixeira, recuperável). Use hard=true para deletar permanentemente.",
  parameters: {
    type: "object",
    properties: {
      id: { type: "number", description: "ID da memória" },
      hard: { type: "boolean", description: "Deletar permanentemente (padrão: false = lixeira)", default: false }
    },
    required: ["id"],
    additionalProperties: false
  },
  async execute(params: { id: number; hard?: boolean }): Promise<ToolResult> {
    try {
      const store = getStore(pluginConfig);
      const entry = store.get(params.id);

      if (!entry) {
        return { success: false, error: `Memória ${params.id} não encontrada` };
      }

      const success = store.delete(params.id, params.hard || false);

      if (!success) {
        return { success: false, error: "Falha ao remover memória" };
      }

      const action = params.hard ? "deletada permanentemente" : "movida para lixeira";
      return {
        success: true,
        output: `Memória ${params.id} ${action}.\nConteúdo: ${entry.content.slice(0, 200)}`
      };
    } catch (error) {
      return { success: false, error: String(error) };
    }
  }
};

// ========== memory_stats ==========

export const memoryStatsTool: Tool = {
  name: "memory_stats",
  description: "Estatísticas do armazenamento de memórias.",
  parameters: {
    type: "object",
    properties: {
      scope: {
        type: "string",
        description: "Escopo para filtrar (padrão: todos)",
        default: "all"
      }
    },
    additionalProperties: false
  },
  async execute(params: { scope?: string }): Promise<ToolResult> {
    try {
      const store = getStore(pluginConfig);
      let scope: ProjectScope | undefined = params.scope;

      if (scope === "auto") {
        scope = getCurrentScope();
      } else if (scope === "all" || !scope) {
        scope = undefined;
      }

      const stats = store.stats(scope);

      const lines = [
        "## Estatísticas de Memória",
        "",
        `**Total:** ${stats.total}`,
        `**Pinned:** ${stats.pinned}`,
        "",
        "**Por tipo:**"
      ];

      for (const [kind, count] of Object.entries(stats.byKind)) {
        if (count > 0) {
          lines.push(`  ${kindEmoji(kind as MemoryKind)} ${kind}: ${count}`);
        }
      }

      lines.push("", "**Por escopo:**");
      for (const [scopeName, count] of Object.entries(stats.byScope)) {
        const label = scopeName === "global" ? "🌐 Global" : `📁 ${scopeName}`;
        lines.push(`  ${label}: ${count}`);
      }

      return { success: true, output: lines.join("\n") };
    } catch (error) {
      return { success: false, error: String(error) };
    }
  }
};

// ========== memory_session_search ==========

export const memorySessionSearchTool: Tool = {
  name: "memory_session_search",
  description: "Busca em transcrições de sessões passadas (grep com contexto).",
  parameters: {
    type: "object",
    properties: {
      query: { type: "string", description: "Termo de busca" },
      scope: {
        type: "string",
        description: "Escopo: 'global', 'auto', ou path",
        default: "auto"
      },
      session_id: { type: "string", description: "ID da sessão específica (opcional)" },
      limit: { type: "number", description: "Máximo de resultados", default: 10 },
      context_lines: { type: "number", description: "Linhas de contexto antes/depois", default: 3 }
    },
    required: ["query"],
    additionalProperties: false
  },
  async execute(params: { query: string; scope?: string; session_id?: string; limit?: number; context_lines?: number }): Promise<ToolResult> {
    try {
      const store = getStore(pluginConfig);
      let scope: ProjectScope = params.scope || "auto";

      if (scope === "auto") {
        scope = getCurrentScope();
      }

      const results = store.searchTranscripts({
        query: params.query,
        scope: scope === "auto" ? undefined : scope,
        sessionId: params.session_id,
        limit: params.limit || 10,
        contextLines: params.context_lines || 3,
      });

      if (results.length === 0) {
        return { success: true, output: `Nenhum resultado para "${params.query}" nas transcrições.` };
      }

      const lines = [`## Busca em transcrições: "${params.query}" (${results.length} resultados)`, ""];

      for (const r of results) {
        const scopeLabel = r.project_scope === "global" ? "🌐 Global" : `📁 ${r.project_scope}`;
        lines.push(`### 📄 Sessão ${r.session_id} ${scopeLabel} (linha ${r.line})`);
        lines.push("");
        lines.push("```");
        lines.push(r.context);
        lines.push("```");
        lines.push("");
      }

      lines.push("---");
      lines.push("*Use \`memory_session_read\` para ler mais linhas.*");

      return { success: true, output: lines.join("\n") };
    } catch (error) {
      return { success: false, error: String(error) };
    }
  }
};

// ========== memory_session_read ==========

export const memorySessionReadTool: Tool = {
  name: "memory_session_read",
  description: "Lê uma janela de linhas de uma transcrição de sessão passada.",
  parameters: {
    type: "object",
    properties: {
      session_id: { type: "string", description: "ID da sessão" },
      start_line: { type: "number", description: "Linha inicial (1-based)", default: 1 },
      end_line: { type: "number", description: "Linha final (inclusive)" }
    },
    required: ["session_id", "end_line"],
    additionalProperties: false
  },
  async execute(params: { session_id: string; start_line?: number; end_line: number }): Promise<ToolResult> {
    try {
      const store = getStore(pluginConfig);
      const result = store.readTranscript(params.session_id, params.start_line || 1, params.end_line);

      if (!result) {
        return { success: false, error: `Sessão ${params.session_id} não encontrada ou arquivo inacessível` };
      }

      const scopeLabel = result.project_scope === "global" ? "🌐 Global" : `📁 ${result.project_scope}`;
      const lines = [
        `## Transcrição: ${result.session_id} ${scopeLabel}`,
        `**Linhas:** ${result.startLine} - ${result.endLine}`,
        "",
        "```",
        ...result.lines,
        "```"
      ];

      return { success: true, output: lines.join("\n") };
    } catch (error) {
      return { success: false, error: String(error) };
    }
  }
};

// ========== Export all tools ==========

export const memoriaTools: Tool[] = [
  memorySaveTool,
  memorySearchTool,
  memoryGetTool,
  memoryListTool,
  memoryForgetTool,
  memoryStatsTool,
  memorySessionSearchTool,
  memorySessionReadTool,
];

function kindEmoji(kind: MemoryKind): string {
  switch (kind) {
    case "fact": return "📝";
    case "lesson": return "🎓";
    case "preference": return "⚙️";
    case "decision": return "✅";
    case "gotcha": return "⚠️";
  }
}
