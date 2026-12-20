/**
 * repeticao: avisa o modelo quando ele repete a mesma ferramenta com os mesmos argumentos.
 *
 * Na 3ª chamada idêntica seguida, anexa ao resultado um lembrete curto (analise o resultado
 * anterior); na 5ª e na 8ª, um lembrete detalhado com a ferramenta e os argumentos. Só lembra, não
 * bloqueia: uma chamada diferente zera a contagem. Ideia do repeat-tool-reminder do DeepSeek
 * Harness; o resultado alterado é o que o modelo recebe (testado no OpenCode 2.6.4 com o
 * bench/provedor_falso.py, cenário "repeticao" do bench/resiliencia.py).
 */
import { Plugin } from "@opencode/plugin"
import { anexar } from "../../lib/resultado.ts"
import { Contador, lembrete } from "./logica.ts"

export default Plugin.define({
  id: "repeticao",
  async setup(ctx) {
    const contador = new Contador()
    await (ctx as any).tool.hook("execute.after", (e: any) => {
      if (typeof e.tool !== "string") return
      const vezes = contador.registrar(String(e.sessionID ?? "?"), e.tool, e.input)
      const texto = lembrete(e.tool, e.input, vezes)
      if (texto && e.result) e.result = anexar(e.result, texto)
    })
  },
})
