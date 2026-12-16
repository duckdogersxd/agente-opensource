/**
 * Reconhecimento de credenciais, compartilhado pelos plugins (memoria, uso, ambiente-seguro).
 * Fica fora de .opencode/plugins/ para que nenhum plugin dependa da pasta de outro.
 * Sem dependências do OpenCode; testado em tests/plugins/segredos.test.ts.
 */

// Formatos conhecidos de chaves e tokens no texto. A lista do scripts/diagnosticar.py (Python,
// biblioteca padrão) cobre os mesmos formatos: ao mudar aqui, mude lá e nos exemplos de
// tests/test_diagnosticar.py (EXEMPLOS_DE_SEGREDO).
const PADROES_SEGREDO: RegExp[] = [
  /\bsk-[A-Za-z0-9_-]{16,}/, // OpenAI, OpenRouter, DeepSeek...
  /\bnvapi-[A-Za-z0-9_-]{16,}/, // NVIDIA
  /\bgsk_[A-Za-z0-9]{16,}/, // Groq
  /\bcsk-[A-Za-z0-9]{16,}/, // Cerebras
  /\boc_sk[A-Za-z0-9_-]{8,}/, // OpenCode
  /\bkgl[a-z]*_[A-Za-z0-9]{16,}/i, // Kaggle
  /\bAIza[0-9A-Za-z_-]{30,}/, // Google
  /\bAQ\.Ab[0-9A-Za-z_-]{16,}/, // Google (OAuth)
  /\bAKIA[0-9A-Z]{16}\b/, // AWS
  /\bgh[pousr]_[A-Za-z0-9]{20,}/, // GitHub
  /\bgithub_pat_[A-Za-z0-9_]{20,}/,
  /\bxox[abprs]-[A-Za-z0-9-]{10,}/, // Slack
  /\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\./, // JWT
  /-----BEGIN [A-Z ]*PRIVATE KEY-----/,
  /\b(api[_-]?key|secret|token|senha|password|passwd)\s*[:=]\s*\S{8,}/i,
  /:\/\/[^/\s:@]+:[^/\s@]+@/, // usuário:senha@host em URL
]

export function pareceSegredo(texto: string): boolean {
  return PADROES_SEGREDO.some((p) => p.test(texto))
}

// Nomes de variáveis de ambiente que guardam credenciais.
const NOME_SEGREDO = /(^|_)(API_?KEY|TOKEN|SECRET|SECRET_ACCESS_KEY|PASSWORD|PASSWD|SENHA)$|^KAGGLE_KEY$/i

export function nomeDeSegredo(nome: string): boolean {
  return NOME_SEGREDO.test(nome)
}

/** Apaga do ambiente as variáveis de credencial; devolve os nomes apagados. */
export function limparAmbiente(env: Record<string, string | undefined>): string[] {
  const apagadas = Object.keys(env).filter(nomeDeSegredo)
  for (const nome of apagadas) delete env[nome]
  return apagadas
}
