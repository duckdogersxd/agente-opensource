/**
 * Hooks do plugin de memória para OpenCode 2
 * - context: recall automático antes de cada request
 * - compaction: export transcrição + ponteiro lossless
 * - reflection: extrair lições ao final da sessão
 */

// Tipos locais para evitar dependência de @opencode/plugin-api
type HookContext = {
  messages: Array<{ role: string; content: string }>;
};

type HookCompaction = {
  messages: Array<{ role: string; content: string }>;
  model?: string;
  summary: string;
};

import type { PluginConfig, MemoryKind, ProjectScope } from "./types.js";
import { getStore, closeStore } from "./store.js";
import { homedir } from "node:os";
import { join, resolve, dirname } from "node:path";
import { mkdirSync, writeFileSync, readFileSync, existsSync, chmodSync, rmSync } from "node:fs";
import { expandPath } from "./config.js";
import { getOrCreateKey, loadKey, encryptFile, createSecureTempDir, removeSecureTempDir } from "./crypto.js";

// Estado do plugin
let pluginConfig: PluginConfig;
let currentProjectScope: ProjectScope = "global";
let currentSessionId: string = "";
let sessionTranscript: Array<{ role: string; content: string; timestamp: number }> = [];

export function initializePlugin(config: PluginConfig): void {
  pluginConfig = config;
  getStore(config);

  try {
    const cwd = process.cwd();
    const gitDir = findGitRoot(cwd);
    if (gitDir) {
      currentProjectScope = gitDir;
    }
  } catch {
    currentProjectScope = "global";
  }

  currentSessionId = `session_${Date.now()}_${Math.random().toString(36).slice(2, 9)}`;
  sessionTranscript = [];
}

function findGitRoot(dir: string): string | null {
  let current = dir;
  while (current !== "/") {
    if (existsSync(join(current, ".git"))) {
      return current;
    }
    current = dirname(current);
  }
  return null;
}

// ========== Hook: Context (Recall Automático) ==========

export async function hookContext(context: HookContext): Promise<HookContext> {
  if (!pluginConfig.retrieval.enabled) return context;

  try {
    const store = getStore(pluginConfig);
    const memories = await recallMemories(context, store);

    if (memories.length > 0) {
      const memoryBlock = formatMemoryBlock(memories);
      context.messages.unshift({
        role: "system",
        content: `[MEMÓRIA PERSISTENTE - Injetado automaticamente]\n${memoryBlock}\n[FIM DA MEMÓRIA]`
      });
    }
  } catch (error) {
    console.error("[memoria] Erro no hook context:", error);
  }

  return context;
}

async function recallMemories(context: HookContext, store: ReturnType<typeof getStore>): Promise<Array<{
  id: number;
  project_scope: ProjectScope;
  kind: MemoryKind;
  content: string;
  tags: string[];
  heat: number;
  pinned: boolean;
  score: number;
}>> {
  const { maxEntries, maxTokens, includePinned, includeGlobal, includeProject } = pluginConfig.injection;
  const results: Array<any> = [];
  let tokenEstimate = 0;

  if (includePinned) {
    const pinned = store.list({ kind: undefined, scope: undefined, limit: 100 })
      .filter(e => e.pinned);
    for (const entry of pinned) {
      const tokens = estimateTokens(entry.content);
      if (tokenEstimate + tokens <= maxTokens && results.length < maxEntries) {
        results.push({ ...entry, score: 999 });
        tokenEstimate += tokens;
      }
    }
  }

  if (includeGlobal) {
    const global = store.search({ query: "", scope: "global", limit: maxEntries - results.length });
    for (const entry of global) {
      if (!results.find(r => r.id === entry.id)) {
        const tokens = estimateTokens(entry.content);
        if (tokenEstimate + tokens <= maxTokens && results.length < maxEntries) {
          results.push(entry);
          tokenEstimate += tokens;
        }
      }
    }
  }

  if (includeProject && currentProjectScope !== "global") {
    const lastUserMsg = context.messages
      .filter(m => m.role === "user")
      .pop();

    if (lastUserMsg) {
      const project = store.search({
        query: lastUserMsg.content,
        scope: currentProjectScope,
        limit: maxEntries - results.length
      });
      for (const entry of project) {
        if (!results.find(r => r.id === entry.id)) {
          const tokens = estimateTokens(entry.content);
          if (tokenEstimate + tokens <= maxTokens && results.length < maxEntries) {
            results.push(entry);
            tokenEstimate += tokens;
          }
        }
      }
    }
  }

  return results.sort((a, b) => {
    if (a.pinned && !b.pinned) return -1;
    if (!a.pinned && b.pinned) return 1;
    if (b.heat !== a.heat) return b.heat - a.heat;
    return a.score - b.score;
  });
}

function formatMemoryBlock(memories: Array<any>): string {
  const lines: string[] = [];
  lines.push(`## Memórias Relevantes (${memories.length} entradas)`);
  lines.push("");

  for (const mem of memories) {
    const scopeLabel = mem.project_scope === "global" ? "🌐 Global" : `📁 ${mem.project_scope}`;
    const kindLabel = kindEmoji(mem.kind);
    const heatLabel = mem.heat > 1 ? ` 🔥${mem.heat}` : "";
    const pinnedLabel = mem.pinned ? " 📌" : "";

    lines.push(`### ${kindLabel} ${scopeLabel}${heatLabel}${pinnedLabel} (id: ${mem.id})`);
    lines.push("");
    lines.push(mem.content);
    if (mem.tags.length > 0) {
      lines.push(`*Tags: ${mem.tags.join(", ")}*`);
    }
    lines.push("");
  }

  lines.push("---");
  lines.push("*Use as tools \`memory_search\`, \`memory_get\`, \`memory_save\` para gerenciar memórias.*");

  return lines.join("\n");
}

function kindEmoji(kind: MemoryKind): string {
  switch (kind) {
    case "fact": return "📝";
    case "lesson": return "🎓";
    case "preference": return "⚙️";
    case "decision": return "✅";
    case "gotcha": return "⚠️";
  }
}

function estimateTokens(text: string): number {
  return Math.ceil(text.length / 4);
}

// ========== Hook: Compaction (Lossless) ==========

export async function hookCompaction(compaction: HookCompaction): Promise<HookCompaction> {
  if (!pluginConfig.retrieval.enabled) return compaction;

  try {
    const store = getStore(pluginConfig);
    const transcriptPath = await exportTranscript(compaction);
    store.saveTranscript(currentSessionId, currentProjectScope, transcriptPath);
    const pointer = createCompactionPointer(transcriptPath, compaction);
    compaction.summary = pointer;
    compaction.summary += "\n\n[INSTRUÇÃO: Salve lições duráveis desta sessão usando memory_save com kind=lesson]";
  } catch (error) {
    console.error("[memoria] Erro no hook compaction:", error);
  }

  return compaction;
}

async function exportTranscript(compaction: HookCompaction): Promise<string> {
  const transcriptDir = join(pluginConfig.retrieval.dir, currentProjectScope === "global" ? "global" : sanitizePath(currentProjectScope));
  mkdirSync(transcriptDir, { recursive: true, mode: 0o700 });

  const timestamp = new Date().toISOString().replace(/[:.]/g, "-");
  const filename = `${timestamp}_${currentSessionId}.md`;
  const filepath = join(transcriptDir, filename);
  const encryptedPath = filepath + ".enc";

  // Escrever transcrição em arquivo temporário
  const tempDir = createSecureTempDir();
  const tempPath = join(tempDir, filename);

  const lines: string[] = [];
  lines.push(`# Transcrição da Sessão: ${currentSessionId}`);
  lines.push(`**Projeto:** ${currentProjectScope}`);
  lines.push(`**Data:** ${new Date().toISOString()}`);
  lines.push(`**Modelo:** ${compaction.model || "desconhecido"}`);
  lines.push("");
  lines.push("---");
  lines.push("");

  for (const msg of compaction.messages) {
    const roleLabel = msg.role === "user" ? "## 👤 Usuário" : msg.role === "assistant" ? "## 🤖 Assistente" : `## ${msg.role}`;
    lines.push(roleLabel);
    lines.push("");
    lines.push(msg.content || "");
    lines.push("");
  }

  writeFileSync(tempPath, lines.join("\n"), { mode: 0o600 });

  // Criptografar se habilitado
  if (pluginConfig.crypto.enabled) {
    const key = getOrCreateKey();
    encryptFile(key, tempPath, encryptedPath);
    removeSecureTempDir(tempDir);
    return encryptedPath;
  } else {
    // Mover para local final sem criptografia
    writeFileSync(filepath, lines.join("\n"), { mode: 0o600 });
    removeSecureTempDir(tempDir);
    return filepath;
  }
}

function createCompactionPointer(transcriptPath: string, compaction: HookCompaction): string {
  const lastUserMsg = compaction.messages.filter(m => m.role === "user").pop();
  const lastUserContent = lastUserMsg?.content?.slice(0, 200) || "(sem mensagem do usuário)";

  return `## Ponteiro de Compaction (Lossless)

**Transcrição completa:** \`${transcriptPath}\`
**Última solicitação do usuário:** ${lastUserContent}
**Regra de recuperação:** Use \`memory_session_search\` ou \`memory_session_read\` para buscar detalhes exatos na transcrição acima. Não tente adivinhar - recupere o que precisar.
**Sessão:** ${currentSessionId}
**Projeto:** ${currentProjectScope}`;
}

function sanitizePath(path: string): string {
  return path.replace(/[^a-zA-Z0-9._-]/g, "_").slice(0, 100);
}

// ========== Hook: Reflection (Extrair Lições) ==========

export async function hookReflection(messages: Array<{ role: string; content: string }>): Promise<void> {
  if (!pluginConfig.reflection.enabled) return;

  try {
    const conversation = messages
      .map(m => `${m.role}: ${m.content}`)
      .join("\n\n");

    const prompt = `Analise esta conversa e extraia até ${pluginConfig.reflection.maxLessonsPerSession} lições duráveis (erros cometidos, decisões importantes, gotchas, padrões úteis).

Cada lição deve ser:
- Específica e acionável
- Generalizável para situações futuras
- Curta (1-3 frases)

Formato de saída (JSON array):
[
  {"content": "texto da lição", "tags": ["tag1", "tag2"], "kind": "lesson"},
  ...
]

Conversa:
${conversation.slice(-15000)}`;

    console.log("[memoria] Reflection trigger - agente deve extrair lições via memory_save");
  } catch (error) {
    console.error("[memoria] Erro no hook reflection:", error);
  }
}

export function captureMessage(role: string, content: string): void {
  sessionTranscript.push({
    role,
    content,
    timestamp: Date.now()
  });
}

export function shutdownPlugin(): void {
  closeStore();
}
