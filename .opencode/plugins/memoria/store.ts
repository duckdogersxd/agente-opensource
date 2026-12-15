/**
 * Camada de armazenamento: SQLite WAL + FTS5 BM25
 * Com suporte a encryption at rest (AES-256-GCM)
 */

import Database from "better-sqlite3";
import { mkdirSync, existsSync, readFileSync, writeFileSync, cpSync, rmSync } from "node:fs";
import { join } from "node:path";
import { homedir } from "node:os";
import type {
  MemoryEntry,
  TranscriptEntry,
  PluginConfig,
  MemorySearchResult,
  MemoryStatsResult,
  MemorySessionSearchResult,
  MemorySessionReadResult,
  MemoryKind,
  ProjectScope,
} from "./types.js";
import {
  getOrCreateKey,
  loadKey,
  encryptFile,
  decryptFile,
  createSecureTempDir,
  removeSecureTempDir,
  secureCopy,
} from "./crypto.js";

export class MemoryStore {
  private db: Database.Database;
  private config: PluginConfig;
  private tempDir: string | null = null;
  private originalDbPath: string;
  private workingDbPath: string = "";
  private isEncrypted: boolean = false;

  constructor(config: PluginConfig) {
    this.config = config;
    this.originalDbPath = join(config.storage.path, "memory.db");

    // Setup encryption if enabled
    if (config.crypto.enabled) {
      this.setupEncryption();
    } else {
      // No encryption - use original path directly
      this.workingDbPath = this.originalDbPath;
      mkdirSync(config.storage.path, { recursive: true, mode: 0o700 });
    }

    mkdirSync(config.retrieval.dir, { recursive: true, mode: 0o700 });

    this.db = new Database(this.workingDbPath);
    this.db.pragma("journal_mode = WAL");
    this.db.pragma("busy_timeout = 5000");
    this.db.pragma("synchronous = NORMAL");
    this.initSchema();

    // Setup signal handlers for clean shutdown
    this.setupSignalHandlers();
  }

  private setupEncryption(): void {
    const key = loadKey();
    if (!key) {
      // First run - generate key and create new encrypted DB
      getOrCreateKey();
      this.isEncrypted = true;
      this.tempDir = createSecureTempDir();
      this.workingDbPath = join(this.tempDir, "memory.db");
      mkdirSync(this.config.storage.path, { recursive: true, mode: 0o700 });
      return;
    }

    // Key exists - decrypt to temp dir
    this.isEncrypted = true;
    this.tempDir = createSecureTempDir();
    this.workingDbPath = join(this.tempDir, "memory.db");

    try {
      decryptFile(key, this.originalDbPath, this.workingDbPath);
    } catch (error) {
      console.error("[store] Falha ao descriptografar DB, criando novo:", error);
      // If decrypt fails, start fresh
      mkdirSync(this.config.storage.path, { recursive: true, mode: 0o700 });
    }
  }

  private setupSignalHandlers(): void {
    const cleanup = () => this.close();
    process.on("SIGINT", cleanup);
    process.on("SIGTERM", cleanup);
    process.on("exit", cleanup);
  }

  private initSchema(): void {
    // Tabela principal de memórias
    this.db.exec(`
      CREATE TABLE IF NOT EXISTS entries (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_scope TEXT NOT NULL,
        kind TEXT NOT NULL CHECK(kind IN ('fact','lesson','preference','decision','gotcha')),
        content TEXT NOT NULL,
        tags TEXT NOT NULL DEFAULT '[]',
        heat INTEGER NOT NULL DEFAULT 0,
        pinned INTEGER NOT NULL DEFAULT 0,
        shareable INTEGER NOT NULL DEFAULT 0,
        created_at INTEGER NOT NULL,
        updated_at INTEGER NOT NULL,
        supersedes TEXT NOT NULL DEFAULT '[]'
      );

      CREATE INDEX IF NOT EXISTS idx_entries_scope ON entries(project_scope);
      CREATE INDEX IF NOT EXISTS idx_entries_kind ON entries(kind);
      CREATE INDEX IF NOT EXISTS idx_entries_pinned ON entries(pinned);
      CREATE INDEX IF NOT EXISTS idx_entries_heat ON entries(heat DESC);
      CREATE INDEX IF NOT EXISTS idx_entries_created ON entries(created_at DESC);
    `);

    // FTS5 virtual table para busca BM25
    this.db.exec(`
      CREATE VIRTUAL TABLE IF NOT EXISTS entries_fts USING fts5(
        content,
        tags,
        project_scope,
        kind,
        content='entries',
        content_rowid='id',
        tokenize='porter unicode61'
      );

      CREATE TRIGGER IF NOT EXISTS entries_ai AFTER INSERT ON entries BEGIN
        INSERT INTO entries_fts(rowid, content, tags, project_scope, kind)
        VALUES (new.id, new.content, new.tags, new.project_scope, new.kind);
      END;

      CREATE TRIGGER IF NOT EXISTS entries_ad AFTER DELETE ON entries BEGIN
        INSERT INTO entries_fts(entries_fts, rowid, content, tags, project_scope, kind)
        VALUES ('delete', old.id, old.content, old.tags, old.project_scope, old.kind);
      END;

      CREATE TRIGGER IF NOT EXISTS entries_au AFTER UPDATE ON entries BEGIN
        INSERT INTO entries_fts(entries_fts, rowid, content, tags, project_scope, kind)
        VALUES ('delete', old.id, old.content, old.tags, old.project_scope, old.kind);
        INSERT INTO entries_fts(rowid, content, tags, project_scope, kind)
        VALUES (new.id, new.content, new.tags, new.project_scope, new.kind);
      END;
    `);

    // Tabela de transcrições exportadas
    this.db.exec(`
      CREATE TABLE IF NOT EXISTS transcripts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id TEXT NOT NULL UNIQUE,
        project_scope TEXT NOT NULL,
        path TEXT NOT NULL,
        created_at INTEGER NOT NULL
      );

      CREATE INDEX IF NOT EXISTS idx_transcripts_scope ON transcripts(project_scope);
      CREATE INDEX IF NOT EXISTS idx_transcripts_session ON transcripts(session_id);
      CREATE INDEX IF NOT EXISTS idx_transcripts_created ON transcripts(created_at DESC);
    `);

    // Tabela de lixeira (soft delete)
    this.db.exec(`
      CREATE TABLE IF NOT EXISTS trash (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        original_id INTEGER NOT NULL,
        project_scope TEXT NOT NULL,
        kind TEXT NOT NULL,
        content TEXT NOT NULL,
        tags TEXT NOT NULL,
        heat INTEGER NOT NULL,
        pinned INTEGER NOT NULL,
        shareable INTEGER NOT NULL,
        created_at INTEGER NOT NULL,
        updated_at INTEGER NOT NULL,
        supersedes TEXT NOT NULL,
        deleted_at INTEGER NOT NULL
      );

      CREATE INDEX IF NOT EXISTS idx_trash_deleted ON trash(deleted_at DESC);
    `);
  }

  // ========== CRUD Básico ==========

  save(entry: Omit<MemoryEntry, "id" | "created_at" | "updated_at">): number {
    const now = Date.now();
    const stmt = this.db.prepare(`
      INSERT INTO entries (project_scope, kind, content, tags, heat, pinned, shareable, created_at, updated_at, supersedes)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    `);
    const result = stmt.run(
      entry.project_scope,
      entry.kind,
      entry.content,
      JSON.stringify(entry.tags),
      entry.heat,
      entry.pinned ? 1 : 0,
      entry.shareable ? 1 : 0,
      now,
      now,
      JSON.stringify(entry.supersedes || [])
    );

    if (entry.supersedes && entry.supersedes.length > 0) {
      for (const oldId of entry.supersedes) {
        this.moveToTrash(oldId);
      }
    }

    return result.lastInsertRowid as number;
  }

  get(id: number): MemoryEntry | null {
    const row = this.db.prepare("SELECT * FROM entries WHERE id = ?").get(id) as any;
    return row ? this.rowToEntry(row) : null;
  }

  update(id: number, updates: Partial<Omit<MemoryEntry, "id" | "created_at">>): boolean {
    const fields: string[] = [];
    const values: any[] = [];
    for (const [key, value] of Object.entries(updates)) {
      if (key === "tags" || key === "supersedes") {
        fields.push(`${key} = ?`);
        values.push(JSON.stringify(value));
      } else if (key === "pinned" || key === "shareable") {
        fields.push(`${key} = ?`);
        values.push(value ? 1 : 0);
      } else {
        fields.push(`${key} = ?`);
        values.push(value);
      }
    }
    if (fields.length === 0) return false;
    fields.push("updated_at = ?");
    values.push(Date.now());
    values.push(id);
    const result = this.db.prepare(`UPDATE entries SET ${fields.join(", ")} WHERE id = ?`).run(...values);
    return result.changes > 0;
  }

  delete(id: number, hard = false): boolean {
    if (hard) {
      const result = this.db.prepare("DELETE FROM entries WHERE id = ?").run(id);
      return result.changes > 0;
    } else {
      return this.moveToTrash(id);
    }
  }

  private moveToTrash(id: number): boolean {
    const entry = this.get(id);
    if (!entry) return false;
    const stmt = this.db.prepare(`
      INSERT INTO trash (original_id, project_scope, kind, content, tags, heat, pinned, shareable, created_at, updated_at, supersedes, deleted_at)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    `);
    stmt.run(
      entry.id,
      entry.project_scope,
      entry.kind,
      entry.content,
      JSON.stringify(entry.tags),
      entry.heat,
      entry.pinned ? 1 : 0,
      entry.shareable ? 1 : 0,
      entry.created_at,
      entry.updated_at,
      JSON.stringify(entry.supersedes),
      Date.now()
    );
    this.db.prepare("DELETE FROM entries WHERE id = ?").run(id);
    return true;
  }

  restoreFromTrash(trashId: number): number | null {
    const row = this.db.prepare("SELECT * FROM trash WHERE id = ?").get(trashId) as any;
    if (!row) return null;
    const newId = this.save({
      project_scope: row.project_scope,
      kind: row.kind as MemoryKind,
      content: row.content,
      tags: JSON.parse(row.tags),
      heat: row.heat,
      pinned: Boolean(row.pinned),
      shareable: Boolean(row.shareable),
      supersedes: JSON.parse(row.supersedes),
    });
    this.db.prepare("DELETE FROM trash WHERE id = ?").run(trashId);
    return newId;
  }

  // ========== Busca ==========

  search(params: {
    query: string;
    scope?: ProjectScope;
    kind?: MemoryKind;
    limit?: number;
    includePinned?: boolean;
  }): MemorySearchResult[] {
    const { query, scope, kind, limit = 20, includePinned = true } = params;
    const scopes: ProjectScope[] = [];
    if (scope) {
      scopes.push(scope);
    } else {
      scopes.push("global");
    }

    const scopePlaceholders = scopes.map(() => "?").join(",");
    const kindClause = kind ? "AND kind = ?" : "";
    const kindParams = kind ? [kind] : [];

    const ftsQuery = query.split(/\s+/).map(t => `"${t}"*`).join(" ");

    const sql = `
      SELECT
        e.id, e.project_scope, e.kind, e.content, e.tags, e.heat, e.pinned, e.created_at, e.updated_at,
        bm25(entries_fts) as score
      FROM entries_fts
      JOIN entries e ON e.id = entries_fts.rowid
      WHERE entries_fts MATCH ?
        AND e.project_scope IN (${scopePlaceholders})
        ${kindClause}
        ${includePinned ? "" : "AND e.pinned = 0"}
      ORDER BY score ASC, e.heat DESC, e.created_at DESC
      LIMIT ?
    `;

    const stmt = this.db.prepare(sql);
    const rows = stmt.all(ftsQuery, ...scopes, ...kindParams, limit) as any[];
    return rows.map(r => ({
      ...this.rowToEntry(r),
      score: r.score,
      tags: JSON.parse(r.tags),
    }));
  }

  searchLexical(params: {
    query: string;
    scope?: ProjectScope;
    kind?: MemoryKind;
    limit?: number;
  }): MemorySearchResult[] {
    const { query, scope, kind, limit = 20 } = params;
    const scopes: ProjectScope[] = scope ? [scope] : ["global"];
    const scopePlaceholders = scopes.map(() => "?").join(",");
    const kindClause = kind ? "AND kind = ?" : "";
    const kindParams = kind ? [kind] : [];

    const sql = `
      SELECT *, 0 as score FROM entries
      WHERE (content LIKE ? OR tags LIKE ?)
        AND project_scope IN (${scopePlaceholders})
        ${kindClause}
      ORDER BY heat DESC, created_at DESC
      LIMIT ?
    `;
    const like = `%${query}%`;
    const stmt = this.db.prepare(sql);
    const rows = stmt.all(like, like, ...scopes, ...kindParams, limit) as any[];
    return rows.map(r => ({ ...this.rowToEntry(r), score: 0, tags: JSON.parse(r.tags) }));
  }

  // ========== Listagem ==========

  list(params: { scope?: ProjectScope; kind?: MemoryKind; limit?: number; offset?: number }): MemoryEntry[] {
    const { scope, kind, limit = 50, offset = 0 } = params;
    const where: string[] = [];
    const values: any[] = [];
    if (scope) {
      where.push("project_scope = ?");
      values.push(scope);
    }
    if (kind) {
      where.push("kind = ?");
      values.push(kind);
    }
    const whereClause = where.length ? `WHERE ${where.join(" AND ")}` : "";
    const sql = `SELECT * FROM entries ${whereClause} ORDER BY pinned DESC, heat DESC, created_at DESC LIMIT ? OFFSET ?`;
    const stmt = this.db.prepare(sql);
    const rows = stmt.all(...values, limit, offset) as any[];
    return rows.map(r => this.rowToEntry(r));
  }

  // ========== Stats ==========

  stats(scope?: ProjectScope): MemoryStatsResult {
    const where = scope ? "WHERE project_scope = ?" : "";
    const values = scope ? [scope] : [];
    const total = this.db.prepare(`SELECT COUNT(*) as c FROM entries ${where}`).get(...values) as any;
    const byKind = this.db.prepare(`SELECT kind, COUNT(*) as c FROM entries ${where} GROUP BY kind`).all(...values) as any[];
    const byScope = this.db.prepare(`SELECT project_scope, COUNT(*) as c FROM entries GROUP BY project_scope`).all() as any[];
    const pinned = this.db.prepare(`SELECT COUNT(*) as c FROM entries ${where} AND pinned = 1`).get(...values) as any;

    const kinds: MemoryKind[] = ["fact", "lesson", "preference", "decision", "gotcha"];
    return {
      total: total.c,
      byKind: Object.fromEntries(kinds.map(k => [k, byKind.find(r => r.kind === k)?.c || 0])) as Record<MemoryKind, number>,
      byScope: Object.fromEntries(byScope.map(r => [r.project_scope, r.c])),
      pinned: pinned.c,
    };
  }

  // ========== Transcripts ==========

  saveTranscript(sessionId: string, projectScope: ProjectScope, path: string): void {
    const stmt = this.db.prepare(`
      INSERT OR REPLACE INTO transcripts (session_id, project_scope, path, created_at)
      VALUES (?, ?, ?, ?)
    `);
    stmt.run(sessionId, projectScope, path, Date.now());
  }

  getTranscript(sessionId: string): TranscriptEntry | null {
    const row = this.db.prepare("SELECT * FROM transcripts WHERE session_id = ?").get(sessionId) as any;
    return row || null;
  }

  listTranscripts(scope?: ProjectScope, limit = 50): TranscriptEntry[] {
    const where = scope ? "WHERE project_scope = ?" : "";
    const values = scope ? [scope] : [];
    const sql = `SELECT * FROM transcripts ${where} ORDER BY created_at DESC LIMIT ?`;
    return this.db.prepare(sql).all(...values, limit) as any[];
  }

  // Busca em transcrições (grep) - descriptografa on-the-fly
  searchTranscripts(params: {
    query: string;
    scope?: ProjectScope;
    sessionId?: string;
    limit?: number;
    contextLines?: number;
  }): MemorySessionSearchResult[] {
    const { query, scope, sessionId, limit = 20, contextLines = 3 } = params;
    const transcripts = sessionId
      ? [this.getTranscript(sessionId)].filter(Boolean) as TranscriptEntry[]
      : this.listTranscripts(scope, 100);

    const results: MemorySessionSearchResult[] = [];
    const regex = new RegExp(query.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "i");
    const key = this.config.crypto.enabled ? loadKey() : null;

    for (const t of transcripts) {
      try {
        let content: string;
        if (key && t.path.endsWith(".enc")) {
          // Descriptografar para temp
          const tempPath = join("/tmp", `transcript-${Date.now()}-${Math.random().toString(36).slice(2)}.md`);
          decryptFile(key, t.path, tempPath);
          content = readFileSync(tempPath, "utf-8");
          try { rmSync(tempPath); } catch {}
        } else {
          content = readFileSync(t.path, "utf-8");
        }

        const lines = content.split("\n");
        for (let i = 0; i < lines.length; i++) {
          if (regex.test(lines[i])) {
            const start = Math.max(0, i - contextLines);
            const end = Math.min(lines.length, i + contextLines + 1);
            results.push({
              session_id: t.session_id,
              project_scope: t.project_scope,
              path: t.path,
              line: i + 1,
              match: lines[i],
              context: lines.slice(start, end).join("\n"),
            });
            if (results.length >= limit) break;
          }
        }
        if (results.length >= limit) break;
      } catch (error) {
        console.error("[store] Erro ao ler transcrição:", error);
      }
    }
    return results;
  }

  // Ler janela de transcrição - descriptografa on-the-fly
  readTranscript(sessionId: string, startLine: number, endLine: number): MemorySessionReadResult | null {
    const t = this.getTranscript(sessionId);
    if (!t) return null;
    try {
      let content: string;
      const key = this.config.crypto.enabled ? loadKey() : null;
      if (key && t.path.endsWith(".enc")) {
        const tempPath = join("/tmp", `transcript-${Date.now()}-${Math.random().toString(36).slice(2)}.md`);
        decryptFile(key, t.path, tempPath);
        content = readFileSync(tempPath, "utf-8");
        try { rmSync(tempPath); } catch {}
      } else {
        content = readFileSync(t.path, "utf-8");
      }

      const lines = content.split("\n");
      const start = Math.max(0, startLine - 1);
      const end = Math.min(lines.length, endLine);
      return {
        session_id: t.session_id,
        project_scope: t.project_scope,
        lines: lines.slice(start, end),
        startLine: start + 1,
        endLine: end,
      };
    } catch {
      return null;
    }
  }

  // ========== Sweep / Maintenance ==========

  sweep(): { deletedTranscripts: number; deletedTrash: number } {
    let deletedTranscripts = 0;
    let deletedTrash = 0;

    const { retentionDays, keepRecent, maxSessions, autoSweep } = this.config.retrieval;
    if (!autoSweep && retentionDays === 0 && maxSessions === 0) {
      return { deletedTranscripts: 0, deletedTrash: 0 };
    }

    if (retentionDays > 0) {
      const cutoff = Date.now() - retentionDays * 24 * 60 * 60 * 1000;
      const scopes = this.db.prepare("SELECT DISTINCT project_scope FROM transcripts").all() as any[];
      for (const s of scopes) {
        const old = this.db.prepare(`
          SELECT path FROM transcripts
          WHERE project_scope = ? AND created_at < ?
          ORDER BY created_at DESC LIMIT -1 OFFSET ?
        `).all(s.project_scope, cutoff, keepRecent) as any[];
        for (const row of old) {
          try { rmSync(row.path); } catch {}
          deletedTranscripts++;
        }
        this.db.prepare(`
          DELETE FROM transcripts
          WHERE project_scope = ? AND created_at < ?
          AND id NOT IN (
            SELECT id FROM transcripts WHERE project_scope = ? ORDER BY created_at DESC LIMIT ?
          )
        `).run(s.project_scope, cutoff, s.project_scope, keepRecent);
      }
    }

    if (maxSessions > 0) {
      const scopes = this.db.prepare("SELECT DISTINCT project_scope FROM transcripts").all() as any[];
      for (const s of scopes) {
        const excess = this.db.prepare(`
          SELECT path FROM transcripts
          WHERE project_scope = ?
          ORDER BY created_at DESC LIMIT -1 OFFSET ?
        `).all(s.project_scope, maxSessions) as any[];
        for (const row of excess) {
          try { rmSync(row.path); } catch {}
          deletedTranscripts++;
        }
        this.db.prepare(`
          DELETE FROM transcripts
          WHERE project_scope = ?
          AND id NOT IN (
            SELECT id FROM transcripts WHERE project_scope = ? ORDER BY created_at DESC LIMIT ?
          )
        `).run(s.project_scope, s.project_scope, maxSessions);
      }
    }

    const trashCutoff = Date.now() - 30 * 24 * 60 * 60 * 1000;
    const oldTrash = this.db.prepare("SELECT id FROM trash WHERE deleted_at < ?").all(trashCutoff) as any[];
    for (const row of oldTrash) {
      this.db.prepare("DELETE FROM trash WHERE id = ?").run(row.id);
      deletedTrash++;
    }

    return { deletedTranscripts, deletedTrash };
  }

  // ========== Encryption & Close ==========

  /**
   * Criptografa DB de volta para local original (chamado no shutdown)
   */
  encryptAndClose(): void {
    if (!this.isEncrypted || !this.tempDir) {
      this.db.close();
      return;
    }

    try {
      this.db.close();

      const key = getOrCreateKey();
      encryptFile(key, this.workingDbPath, this.originalDbPath);

    } catch (error) {
      console.error("[store] Falha ao criptografar DB no shutdown:", error);
      // Fallback: copiar sem criptografia (não ideal, mas evita perda)
      try {
        secureCopy(this.workingDbPath, this.originalDbPath);
      } catch {}
    } finally {
      removeSecureTempDir(this.tempDir);
      this.tempDir = null;
    }
  }

  close(): void {
    this.encryptAndClose();

    // Remove signal handlers
    process.off("SIGINT", this.close);
    process.off("SIGTERM", this.close);
    process.off("exit", this.close);
  }

  // ========== Utils ==========

  private rowToEntry(row: any): MemoryEntry {
    return {
      id: row.id,
      project_scope: row.project_scope,
      kind: row.kind,
      content: row.content,
      tags: JSON.parse(row.tags),
      heat: row.heat,
      pinned: Boolean(row.pinned),
      shareable: Boolean(row.shareable),
      created_at: row.created_at,
      updated_at: row.updated_at,
      supersedes: JSON.parse(row.supersedes),
    };
  }
}

// Singleton getter
let storeInstance: MemoryStore | null = null;

export function getStore(config: PluginConfig): MemoryStore {
  if (!storeInstance) {
    storeInstance = new MemoryStore(config);
  }
  return storeInstance;
}

export function closeStore(): void {
  if (storeInstance) {
    storeInstance.close();
    storeInstance = null;
  }
}
