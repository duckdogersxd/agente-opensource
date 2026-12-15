/**
 * Criptografia em repouso (AES-256-GCM) para plugin memoria
 * Chave armazenada em arquivo separado: ~/.config/opencode-memory/key.bin
 */

import { randomBytes, createCipheriv, createDecipheriv, scryptSync } from "node:crypto";
import { mkdirSync, writeFileSync, readFileSync, existsSync, chmodSync, mkdtempSync, rmSync, cpSync } from "node:fs";
import { join } from "node:path";
import { homedir } from "node:os";

const KEY_DIR = join(homedir(), ".config", "opencode-memory");
const KEY_FILE = join(KEY_DIR, "key.bin");
const KEY_LENGTH = 32; // 256 bits
const IV_LENGTH = 12;  // 96 bits para GCM
const TAG_LENGTH = 16; // 128 bits auth tag
const SALT_LENGTH = 16;

/**
 * Garante que o diretório de chaves existe com permissões 0700
 */
function ensureKeyDir(): void {
  if (!existsSync(KEY_DIR)) {
    mkdirSync(KEY_DIR, { recursive: true, mode: 0o700 });
  } else {
    // Garantir permissões corretas
    try { chmodSync(KEY_DIR, 0o700); } catch {}
  }
}

/**
 * Gera nova chave mestra (32 bytes) e salva em key.bin
 */
export function generateKey(): Buffer {
  ensureKeyDir();
  const key = randomBytes(KEY_LENGTH);
  writeFileSync(KEY_FILE, key, { mode: 0o600 });
  return key;
}

/**
 * Carrega chave do arquivo key.bin
 * Retorna null se não existir
 */
export function loadKey(): Buffer | null {
  if (!existsSync(KEY_FILE)) return null;
  try {
    const key = readFileSync(KEY_FILE);
    if (key.length !== KEY_LENGTH) {
      console.error("[crypto] Chave com tamanho inválido");
      return null;
    }
    return key;
  } catch {
    return null;
  }
}

/**
 * Obtém ou cria chave mestra
 */
export function getOrCreateKey(): Buffer {
  const existing = loadKey();
  if (existing) return existing;
  return generateKey();
}

/**
 * Deriva chave de criptografia a partir da chave mestra + salt
 * Usa scrypt (KDF) para resistência a brute-force
 */
function deriveKey(masterKey: Buffer, salt: Buffer): Buffer {
  return scryptSync(masterKey, salt, KEY_LENGTH, { N: 16384, r: 8, p: 1 });
}

/**
 * Criptografa buffer (AES-256-GCM)
 * Retorna: salt (16) + iv (12) + ciphertext + authTag (16)
 */
export function encryptBuffer(masterKey: Buffer, plaintext: Buffer): Buffer {
  const salt = randomBytes(SALT_LENGTH);
  const iv = randomBytes(IV_LENGTH);
  const key = deriveKey(masterKey, salt);

  const cipher = createCipheriv("aes-256-gcm", key, iv);
  const ciphertext = Buffer.concat([cipher.update(plaintext), cipher.final()]);
  const authTag = cipher.getAuthTag();

  // Formato: salt + iv + ciphertext + authTag
  return Buffer.concat([salt, iv, ciphertext, authTag]);
}

/**
 * Descriptografa buffer (AES-256-GCM)
 * Espera formato: salt + iv + ciphertext + authTag
 */
export function decryptBuffer(masterKey: Buffer, encrypted: Buffer): Buffer {
  if (encrypted.length < SALT_LENGTH + IV_LENGTH + TAG_LENGTH) {
    throw new Error("Dados criptografados muito curtos");
  }

  const salt = encrypted.subarray(0, SALT_LENGTH);
  const iv = encrypted.subarray(SALT_LENGTH, SALT_LENGTH + IV_LENGTH);
  const authTag = encrypted.subarray(encrypted.length - TAG_LENGTH);
  const ciphertext = encrypted.subarray(SALT_LENGTH + IV_LENGTH, encrypted.length - TAG_LENGTH);

  const key = deriveKey(masterKey, salt);
  const decipher = createDecipheriv("aes-256-gcm", key, iv);
  decipher.setAuthTag(authTag);

  return Buffer.concat([decipher.update(ciphertext), decipher.final()]);
}

/**
 * Criptografa arquivo inteiro
 */
export function encryptFile(masterKey: Buffer, srcPath: string, destPath: string): void {
  const plaintext = readFileSync(srcPath);
  const encrypted = encryptBuffer(masterKey, plaintext);
  writeFileSync(destPath, encrypted, { mode: 0o600 });
}

/**
 * Descriptografa arquivo inteiro
 */
export function decryptFile(masterKey: Buffer, srcPath: string, destPath: string): void {
  const encrypted = readFileSync(srcPath);
  const plaintext = decryptBuffer(masterKey, encrypted);
  writeFileSync(destPath, plaintext, { mode: 0o600 });
}

/**
 * Cria diretório temporário seguro para DB descriptografado
 */
export function createSecureTempDir(): string {
  const tempDir = mkdtempSync(join("/tmp", "opencode-memory-"));
  chmodSync(tempDir, 0o700);
  return tempDir;
}

/**
 * Remove diretório temporário de forma segura
 */
export function removeSecureTempDir(tempDir: string): void {
  try {
    rmSync(tempDir, { recursive: true, force: true });
  } catch {}
}

/**
 * Copia arquivo com permissões seguras
 */
export function secureCopy(src: string, dest: string): void {
  cpSync(src, dest, { mode: 0o600 });
}
