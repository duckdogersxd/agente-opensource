/**
 * verificar-edicao: depois de cada edit/write em Python ou shell, roda o linter do arquivo (ruff,
 * shellcheck) e anexa os problemas ao resultado da ferramenta. O modelo vê o erro no mesmo passo,
 * sem gastar outro rodando o lint. Arquivo limpo ou linter ausente: o resultado não muda.
 */
import { Plugin } from "@opencode/plugin"
import { anexar } from "../../lib/resultado.ts"
import { verificar } from "./verificacao.ts"

const FERRAMENTAS_DE_EDICAO = new Set(["edit", "write"])

export default Plugin.define({
  id: "verificar-edicao",
  async setup(ctx) {
    const raiz: string = (ctx as any).location?.directory ?? process.cwd()
    await (ctx as any).tool.hook("execute.after", (e: any) => {
      if (e.status !== "completed" || !FERRAMENTAS_DE_EDICAO.has(e.tool) || !e.result) return
      const caminho = e.input?.path ?? e.input?.filePath
      if (typeof caminho !== "string") return
      const problemas = verificar(caminho, raiz)
      if (problemas) e.result = anexar(e.result, problemas)
    })
  },
})
