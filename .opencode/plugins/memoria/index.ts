/**
 * Plugin de Memória para OpenCode 2
 *
 * Funcionalidades:
 * - Memória persistente entre sessões (SQLite + FTS5 BM25)
 * - Recall automático no prompt (hook context)
 * - Compaction lossless com ponteiro para transcrição (hook compaction)
 * - Extração automática de lições (hook reflection)
 * - Scoping por projeto/worktree
 * - Tools: memory_save, memory_search, memory_get, memory_list, memory_forget, memory_stats, memory_session_search, memory_session_read
 */

// Tipos locais para evitar dependência de @opencode/plugin-api
type PluginConfig = {
  schema?: any;
};

type OpencodePluginConfig = {
  plugins?: Record<string, any>;
  [key: string]: any;
};

import { mergeConfig, getConfigFromOpencode } from "./config.js";
import { initializePlugin, hookContext, hookCompaction, hookReflection, captureMessage, shutdownPlugin } from "./hooks.js";
import { setPluginConfig, memoriaTools } from "./tools.js";
import { DEFAULT_CONFIG } from "./types.js";

// Configuração mesclada
let pluginConfig = DEFAULT_CONFIG;

// Plugin definition
const plugin = {
  name: "memoria",
  version: "0.1.0",
  description: "Persistent memory with automatic recall, lesson extraction, and project scoping",

  // Configuração do plugin
  config: {
    schema: {
      type: "object",
      properties: {
        retrieval: {
          type: "object",
          properties: {
            enabled: { type: "boolean", default: true },
            dir: { type: "string", default: "~/.local/share/opencode-memory/transcripts" },
            inlineOutputMaxBytes: { type: "number", default: 50000 },
            retentionDays: { type: "number", default: 0 },
            keepRecent: { type: "number", default: 10 },
            maxSessions: { type: "number", default: 0 },
            autoSweep: { type: "boolean", default: true },
          }
        },
        reflection: {
          type: "object",
          properties: {
            enabled: { type: "boolean", default: true },
            model: { type: "string" },
            maxLessonsPerSession: { type: "number", default: 5 },
          }
        },
        injection: {
          type: "object",
          properties: {
            maxEntries: { type: "number", default: 20 },
            maxTokens: { type: "number", default: 8000 },
            includePinned: { type: "boolean", default: true },
            includeGlobal: { type: "boolean", default: true },
            includeProject: { type: "boolean", default: true },
          }
        },
        storage: {
          type: "object",
          properties: {
            path: { type: "string", default: "~/.local/share/opencode-memory" },
          }
        }
      }
    }
  },

  // Inicialização
  async setup(opencodeConfig: OpencodePluginConfig): Promise<void> {
    // Mesclar config do opencode.jsonc com defaults
    const userConfig = getConfigFromOpencode(opencodeConfig);
    pluginConfig = mergeConfig(userConfig);

    // Configurar tools
    setPluginConfig(pluginConfig);

    // Inicializar plugin
    initializePlugin(pluginConfig);

    console.log("[memoria] Plugin carregado com sucesso");
  },

  // Hook: Context - Recall automático antes de cada request
  async context(context: any): Promise<any> {
    return hookContext(context);
  },

  // Hook: Compaction - Lossless compaction com ponteiro
  async compaction(compaction: any): Promise<any> {
    return hookCompaction(compaction);
  },

  // Hook: Reflection - Extrair lições ao final
  async reflection(messages: any[]): Promise<void> {
    return hookReflection(messages);
  },

  // Tools de memória
  tools: memoriaTools,

  // Cleanup
  async shutdown(): Promise<void> {
    shutdownPlugin();
    console.log("[memoria] Plugin finalizado");
  },
};

export default plugin;

// Para compatibilidade com require/import
export { plugin as memoriaPlugin };
