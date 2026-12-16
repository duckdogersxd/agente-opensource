---
description: Executa um plano aprovado de .opencode/plans/, passo a passo, verificando cada um
agent: build
---
Execute o plano aprovado: $ARGUMENTS

**Antes de começar**
- Se nenhum plano foi indicado, liste os arquivos de `.opencode/plans/` e pergunte qual executar.
- Leia o plano inteiro. Rodar este comando é a aprovação do plano **como está escrito**: nada fora
  dos passos e do objetivo está aprovado.
- Descubra o comando de verificação do projeto (o que o `AGENTS.md` mandar; aqui é `make check`) e
  rode-o uma vez. Se já estiver falhando antes de você mudar algo, pare e mostre a falha.

**Para cada passo marcado com `[ ]`, em ordem**
1. Faça a menor mudança que cumpre o passo, seguindo o `AGENTS.md`.
2. Rode a verificação do passo (se o plano indicar uma) e depois o comando de verificação do projeto.
3. Se falhar, corrija a causa e rode de novo. **Até 3 tentativas por passo**; na terceira falha,
   pare e mostre o erro, o que você tentou e a sua hipótese.
4. Com tudo verde, marque o passo como `[x]` no arquivo do plano, com uma nota curta do que foi
   feito se algo diferiu do previsto.

**Pare e pergunte, sem tentar contornar, quando**
- o passo estiver ambíguo, o plano estiver errado ou precisar de um passo que não está nele;
- a mudança precisar de arquivos ou comportamentos fora do escopo do plano;
- for preciso apagar arquivos, instalar dependências, mexer em configuração de segurança,
  migrar dados, usar a rede de forma nova ou tocar em credenciais;
- você já tiver feito 15 passos de ferramenta num mesmo passo do plano sem concluí-lo.

**Nunca** faça commit, push, merge ou publique nada neste comando; isso é o `/entregar`.

**No fim**, responda com: passos concluídos e pendentes, a saída final da verificação (só o resumo),
desvios do plano e riscos. Sugira `/revisar` e depois `/entregar`.
