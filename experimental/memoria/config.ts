/**
 * Configuração do plugin de memória
 * Mescla config padrão com opções do opencode.jsonc
 */

import { PluginConfig, DEFAULT_CONFIG } from "./types.js";
import { homedir } from "node:os";
import { join, resolve } from "node:path";

export function expandPath(path: string): string {
  if (path.startsWith("~/")) {
    return join(homedir(), path.slice(2));
  }
  return resolve(path);
}

export function mergeConfig(userConfig: Partial<PluginConfig>): PluginConfig {
  const merged: PluginConfig = {
    retrieval: { ...DEFAULT_CONFIG.retrieval, ...userConfig.retrieval },
    reflection: { ...DEFAULT_CONFIG.reflection, ...userConfig.reflection },
    injection: { ...DEFAULT_CONFIG.injection, ...userConfig.injection },
    storage: { ...DEFAULT_CONFIG.storage, ...userConfig.storage },
    crypto: { ...DEFAULT_CONFIG.crypto, ...userConfig.crypto },
  };

  // Expandir paths
  merged.retrieval.dir = expandPath(merged.retrieval.dir);
  merged.storage.path = expandPath(merged.storage.path);
  merged.crypto.keyPath = expandPath(merged.crypto.keyPath);

  return merged;
}

export function getConfigFromOpencode(opencodeConfig: Record<string, any>): Partial<PluginConfig> {
  const plugins = opencodeConfig.plugins as Record<string, any> || {};
  const pluginConfig = plugins["@opencode/plugin-memoria"] || plugins["@local/memoria"] || {};
  return pluginConfig as Partial<PluginConfig>;
}
