/**
 * ambiente-seguro: tira as chaves de API do ambiente de todo comando de terminal do agente.
 *
 * O ./iniciar.sh exporta as chaves para o processo do OpenCode, porque os provedores precisam
 * delas. Sem este plugin, qualquer comando do agente (echo $NVIDIA_API_KEY, python -c
 * "import os"...) as lê, sem pedir aprovação: as regras de shell só olham o texto do comando.
 * Aqui, antes de cada comando rodar, as variáveis com nome de credencial (*_API_KEY, *_TOKEN,
 * *_SECRET, *_PASSWORD...) são apagadas do ambiente dele. O OpenCode continua com as chaves.
 *
 * Os scripts do projeto leem as chaves do arquivo em ~/.config/agente-chaves/, então não dependem
 * delas no ambiente.
 *
 * Também isola cada comando pelo bwrap (isolamento.ts): grava só no projeto, não vê as pastas de
 * credenciais e, no modo privado, fica sem rede.
 */
import { Plugin } from "@opencode/plugin"
import { limparAmbiente } from "../../lib/segredos.ts"
import { isolar } from "./isolamento.ts"

export default Plugin.define({
  id: "ambiente-seguro",
  async setup(ctx) {
    await (ctx as any).shell.hook("create.before", (e: any) => {
      // O hook recebe o comando inteiro ({command, cwd, shell, env}) e o OpenCode o executa com o
      // shell e o ambiente que saem daqui (testado no OpenCode 2.5.1 e no 2.6.4).
      if (!e.env) e.env = { ...process.env }
      limparAmbiente(e.env)
      isolar(e, process.env, (ctx as any).location?.directory ?? process.cwd())
    })
  },
})
