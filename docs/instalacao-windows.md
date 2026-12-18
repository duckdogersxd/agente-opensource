# Guia de instalação no Windows (passo a passo, sem precisar saber programar)

Este guia leva uns **30 minutos** e você só faz uma vez. No fim, você vai ter um assistente de
programação no terminal: você escreve o que quer em português ("crie uma página com um formulário de
contato", "por que esse código dá erro?") e ele lê, escreve e testa o código para você.

Tudo aqui é **gratuito**. Você vai precisar de:

- Windows 10 (versão 2004 ou mais nova) ou Windows 11;
- uma conta Google ou GitHub (para entrar nos sites dos modelos);
- um celular (a NVIDIA pede para confirmar o número).

> Dica: abra este guia no navegador e vá seguindo com o terminal ao lado.

---

## Parte 1 — Instalar o Ubuntu dentro do Windows (WSL)

O agente roda em Linux. O Windows tem um jeito oficial de rodar um Linux (o Ubuntu) por dentro,
chamado **WSL**. Não apaga nada do seu Windows.

1. Clique no **Menu Iniciar**, digite **PowerShell**, clique com o **botão direito** em
   "Windows PowerShell" e escolha **Executar como administrador**. Confirme com **Sim**.
2. Na janela azul que abriu, digite o comando abaixo e tecle **Enter**:

   ```
   wsl --install
   ```

3. Espere terminar (alguns minutos) e **reinicie o computador**.
4. Depois de reiniciar, uma janela do **Ubuntu** abre sozinha (se não abrir, procure **Ubuntu** no
   Menu Iniciar). Na primeira vez ele pede:
   - um **nome de usuário** (só letras minúsculas, sem espaço; por exemplo `maria`);
   - uma **senha**, duas vezes. **Ao digitar a senha, nada aparece na tela. É normal.** Anote essa
     senha: o instalador vai pedir ela.

Pronto: essa janela preta é o **terminal do Ubuntu**. É nela que você vai usar o agente.

> **Deu erro de "virtualização"?** Alguns computadores vêm com a virtualização desligada. Veja o
> passo a passo da Microsoft: <https://aka.ms/enablevirtualization>.

**Como colar no terminal:** clique com o **botão direito** dentro da janela, ou use
**Ctrl + Shift + V** (só Ctrl + V não funciona no terminal).

---

## Parte 2 — Instalar o agente

No terminal do Ubuntu, cole esta linha e tecle **Enter**:

```
git clone https://github.com/duckdogersxd/agente-opensource.git ~/agente-opensource && ~/agente-opensource/instalar.sh
```

O instalador:

1. pede a **senha do Ubuntu** (aquela da Parte 1; de novo, nada aparece ao digitar) para instalar
   o que falta;
2. baixa o OpenCode (o programa do agente) e confere se o arquivo é o original;
3. cria o comando `agente`;
4. pergunta **"Configurar agora as contas gratuitas?"**. Responda **Enter** (sim) e siga para a
   Parte 3.

> Apareceu `git: command not found`? Rode antes `sudo apt install -y git` e cole a linha de novo.

---

## Parte 3 — Criar as contas e guardar as chaves

O agente usa modelos de inteligência artificial de empresas que oferecem um plano gratuito. Cada uma
dá uma **chave** (um código longo, como uma senha) para o agente se identificar. O assistente de
configuração explica cada uma e pede a chave. Faça assim para cada serviço:

1. o terminal mostra o endereço do site e os passos;
2. abra o endereço no navegador do Windows, entre com Google ou GitHub e crie a chave;
3. copie a chave no site, volte ao terminal, **cole com o botão direito** e tecle **Enter**.
   **A chave não aparece na tela quando você cola. É normal** (é para ninguém ver por cima do seu
   ombro).

| Serviço | É preciso? | Para que serve |
|---|---|---|
| **OpenCode Zen** | **Sim** | O modelo principal, o melhor dos gratuitos nos nossos testes |
| **NVIDIA** | Recomendado | Reserva forte quando o Zen está no limite; pede o celular |
| **Kilo** | Recomendado | Segunda reserva, sem celular |
| Google AI Studio | Opcional | Mais uma reserva |
| Groq | Opcional | Deixa os títulos das conversas mais rápidos |

Para pular um serviço, tecle **Enter** sem colar nada. No fim, o assistente testa cada chave.
"Chave aceita, mas a cota gratuita acabou por agora" não é erro: a chave está certa, só use outro
modelo por um tempo (veja a Parte 5).

Para mudar ou acrescentar chaves depois: `agente configurar`.

**Feche o terminal e abra de novo** (procure **Ubuntu** no Menu Iniciar) para o comando `agente`
funcionar em qualquer pasta.

---

## Parte 4 — Primeiro uso

1. Crie uma pasta para o seu projeto e entre nela:

   ```
   mkdir -p ~/projetos/primeiro && cd ~/projetos/primeiro
   ```

2. Abra o agente:

   ```
   agente
   ```

3. Escreva o que você quer, em português, e tecle **Enter**. Por exemplo:
   - "Crie uma página HTML com um formulário de contato bonito"
   - "Faça um programa em Python que lê uma planilha CSV e mostra a média de cada coluna"
   - "Explique o que esse projeto faz" (numa pasta que já tem código)

4. Às vezes o agente pede **permissão** antes de fazer algo (rodar um comando, mexer fora da pasta).
   Leia e escolha: **Allow once** (permitir só desta vez), **Allow always** (sempre) ou **Reject**
   (recusar).

5. Para sair: digite `/exit` e tecle **Enter**.

**Ver os arquivos no Windows:** dentro da pasta do projeto, rode `explorer.exe .` (com o ponto) e o
Windows Explorer abre nela. Se você usa o VS Code, `code .` abre a pasta nele (instale a extensão
"WSL" quando ele pedir).

### Comandos úteis dentro do agente

| Digite | O que faz |
|---|---|
| `/models` | Troca o modelo (quando um chega no limite gratuito) |
| `/undo` | Desfaz a última resposta, inclusive os arquivos que ela mudou |
| `/new` | Começa uma conversa nova |
| `/sessions` | Volta para uma conversa anterior |
| `/planejar <tarefa>` | Para tarefas grandes: o agente monta um plano e espera seu "ok" antes de mexer |
| `/exit` | Sai |

---

## Parte 5 — Quando algo dá errado

| O que aparece | O que fazer |
|---|---|
| `agente: command not found` | Feche o terminal e abra de novo. |
| `Free usage limit reached` ou `429` | A cota gratuita daquele modelo acabou por enquanto (volta sozinha). Digite `/models`, procure `kilo/kilo-auto/free` (ou um que comece com `nvidia/`) e continue. |
| `Nenhuma chave de provedor` | Rode `agente configurar`. |
| Chave recusada, `401` ou `Invalid credential` | Gere a chave de novo no site e troque com `agente configurar`. |
| `Read-only file system` | O agente só pode mexer na pasta do projeto (proteção). Abra o agente dentro da pasta certa. |
| Qualquer outra coisa | Rode `agente doctor` e mande o resultado para quem te passou o projeto (ele não mostra suas chaves). |

**Atualizar** para a versão mais nova: `agente atualizar`.

---

## Cuidados

- **Nunca cole suas chaves** em sites, conversas ou arquivos. O único lugar é o `agente configurar`.
  Se uma chave vazar, apague-a no site do serviço e crie outra.
- Os planos gratuitos podem guardar o que você envia. **Não use com código ou dados confidenciais**
  (do seu trabalho, de clientes, senhas).
- O agente pode errar. Antes de usar um código em algo importante, peça para ele explicar e testar.
