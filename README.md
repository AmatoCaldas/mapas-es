# MAPAS — Arquitetura e Qualidade de Software

> Repositório da entrega do trabalho prático da disciplina **DCC061 – Engenharia de Software** (UFJF,
> Prof. Fabrício Martins Mendonça), com os temas **Arquitetura de Software** e **Qualidade de Software**.
> Contém o documento, os slides, as decisões de arquitetura, **o jogo executável e todos os seus testes**.

## Rodar todos os testes

```bash
bash testar_tudo.sh
```

| Etapa | O que roda | Precisa de |
|---|---|---|
| 1 | Cliente: checagem de tipos, testes, regras de arquitetura e cobertura com patamar | Node 22+ |
| 2 | Servidor: regras de arquitetura (grafo de importações, migrações imutáveis, `RNxx`) | Python 3.9+ |
| 3 | Demonstração: a regra "só o `api.ts` faz HTTP" na v3 (falha) e no código atual (passa) | Node 22+ |
| 4 | Servidor: todos os testes contra um PostgreSQL criado do zero | PostgreSQL 14 no `PATH` ou em `PGBIN` |

Sem PostgreSQL na máquina: `bash testar_tudo.sh --sem-banco` roda as etapas 1 a 3. As quatro etapas também
rodam a cada alteração na integração contínua deste repositório (aba **Actions**,
[`.github/workflows/ci.yml`](.github/workflows/ci.yml)).

## Jogar localmente

```bash
# 1. banco (cria o cluster na primeira vez; macOS/Linux: defina PGBIN com a pasta bin do PostgreSQL 14)
python3 projeto/jogo/servidor/banco_dev.py iniciar
# 2. servidor, na porta 8001 (use o Python do .venv criado pelo testar_tudo.sh)
.venv/bin/python projeto/jogo/servidor/main.py
# 3. cliente, noutro terminal, na porta 5173
npm --prefix projeto/jogo/cliente install && npm --prefix projeto/jogo/cliente run dev
```

Abra http://localhost:5173. A tela de login tem botões de contas de teste; para jogar em dupla no mesmo
computador, abra uma janela anônima com outra conta.

## O que está aqui

| Pasta / arquivo | O que é |
|---|---|
| [`entrega/`](entrega/) | **Os PDFs entregues**: documento-texto e slides |
| [`engsoft/`](engsoft/LEIAME.md) | Fontes do documento e dos slides, figuras, gerador de PDF, script de medição e demonstração |
| [`projeto/jogo/docs/arquitetura/`](projeto/jogo/docs/arquitetura/ARQUITETURA.md) | Visão de arquitetura (modelo C4) e as 8 decisões registradas como ADRs |
| [`projeto/jogo/docs/qualidade/`](projeto/jogo/docs/qualidade/QUALIDADE.md) | Plano de qualidade: o que é verificado, onde e com qual ferramenta |
| [`projeto/jogo/servidor/`](projeto/jogo/servidor/) | O servidor do jogo: `main.py` (REST), `motor/` (casos de uso, domínio e WebSocket), `sql/` (migrações) e `testes/` |
| [`projeto/jogo/cliente/`](projeto/jogo/cliente/) | O cliente do jogo (TypeScript + Phaser) e seus testes (`src/**/*.teste.mjs`) |
| [`projeto/jogo/servidor/sql/21_golpes.sql`](projeto/jogo/servidor/sql/21_golpes.sql) | **Decisão 1**: a jogada validada num gatilho do PostgreSQL (`fn_processar_jogada`, recusas `RNxx`) |
| [`projeto/jogo/servidor/motor/banco.py`](projeto/jogo/servidor/motor/banco.py) | **Decisão 2**: o adaptador único de acesso ao PostgreSQL |
| [`projeto/jogo/servidor/testes/test_arquitetura.py`](projeto/jogo/servidor/testes/test_arquitetura.py) | Regras de arquitetura do servidor escritas como teste |
| [`projeto/jogo/cliente/src/api.ts`](projeto/jogo/cliente/src/api.ts) | O único ponto do cliente que faz HTTP |
| [`projeto/jogo/cliente/src/arquitetura.teste.mjs`](projeto/jogo/cliente/src/arquitetura.teste.mjs) | Regras de arquitetura do cliente escritas como teste (**a evidência principal**) |
| [`engsoft/demo/erosao.sh`](engsoft/demo/erosao.sh) | A demonstração: a mesma regra antes e depois da correção |
| [`engsoft/demo/correcao.diff`](engsoft/demo/correcao.diff) | A correção da erosão: os dois arquivos que faziam HTTP por conta própria |
| [`engsoft/demo/saida_erosao.txt`](engsoft/demo/saida_erosao.txt) | Saída registrada da demonstração |
| [`engsoft/demo/antes_v3/`](engsoft/demo/antes_v3/) | Cópia do `cliente/src` da v3 publicada, usada pela demonstração |
| [`projeto/sql/`](projeto/sql/) | Esquema e regras entregues na disciplina de Banco de Dados (base das migrações do jogo) |

## O que não está aqui

| Fora | Motivo |
|---|---|
| Infraestrutura de publicação (servidor, domínio, imagem Docker, scripts de implantação) | Informação sensível de operação |
| Histórico do Git das versões v1, v2 e v3 | Fica no repositório de desenvolvimento; os números medidos estão em [`engsoft/evolucao/evolucao.md`](engsoft/evolucao/evolucao.md) e a demonstração usa a cópia em `engsoft/demo/antes_v3/` |
| Arte-fonte e notas internas de planejamento | Não são objeto do trabalho |

O script [`engsoft/evolucao/medir.py`](engsoft/evolucao/medir.py) é o único que depende do histórico completo:
ele extrai cada versão do Git para medir. O acesso ao repositório de desenvolvimento pode ser concedido ao
professor, se solicitado.

Este repositório é gerado por [`engsoft/publico/montar.py`](engsoft/publico/montar.py), a partir de uma lista
explícita de pastas, e passa por uma varredura de dados sensíveis antes de cada publicação.
