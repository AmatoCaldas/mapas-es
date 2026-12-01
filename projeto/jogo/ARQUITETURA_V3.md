# MAPAS v3 — contrato de arquitetura (agentes em paralelo)

Leia junto com PLANO_V3.md *(repositório completo)* (decisões na seção 0) e, para o contexto da v2,
ARQUITETURA_V2.md *(repositório completo)* e PENDENCIAS_V2.md *(repositório completo)*.
Mesmas regras de convivência da v2 (seção 0 do contrato da v2): só os seus arquivos, seu banco e suas portas,
commit no seu branch, sem push/merge, sem produção, Python 3.9 + 3.12, sem downloads, arte em código.

## 0. Regras novas da v3

| Regra | Detalhe |
|---|---|
| **Produção já tem 11–18** | **Nunca edite `servidor/sql/11–18`** (o `migrar.py` não reaplica arquivo já aplicado). Toda mudança de banco vai em arquivo novo `19+`. Para mudar uma função existente, `CREATE OR REPLACE` no seu arquivo **preservando todos os ramos** (CLASSICO/MASMORRA/PVPVE, PvP, cura até `vida_max`, chefe vulnerável/enterrado, munição, efeitos…) |
| Numeração de regras | RN50+ (até RN45 já existem) |
| Migrações da v3 | `19_sessao.sql` (S1) · `20_formas.sql` (S2) · `21_golpes.sql` (N) · `22_magias.sql` (onda 2) · `23_conteudo.sql` (onda 2) — a ordem importa |
| Banco por pacote | `MAPAS_PG_BANCO=<seu_banco> python banco_dev.py recriar` aplica 01–07 + 10–(o que existir) no seu banco |
| Celular | Tudo que for interface precisa funcionar com toque e em 360×740, 390×844 e 768×1024 além do desktop |

### Pacotes da onda 1, portas e donos de arquivo

| Pacote | Banco / API / Vite / Teste | Arquivos |
|---|---|---|
| **S1 · sessão** | `mapas_s1` 8201/5301/8211 | `servidor/sql/19_sessao.sql`, `servidor/motor/sessao.py` (novo), `salas.py` (ação `desistir`, marcar desconexão/reconexão), `turno.py` (só o que a penalidade/fim precisar), `partidas.py` (só ganchos de desistir/fim), `mochila.py` (**só `passar`** com quantidade), `main.py` (rotas `/api/sessao`, `/api/partidas/{id}/desistir`, bloqueio ao criar/entrar), `perfil.py` + visão de abandonos, cliente: `src/main.ts` (volta obrigatória), `src/telas/menu.ts` (bloqueio), `src/telas/perfil.ts` (taxa de abandono), `src/api.ts` (adicionar), `testes/test_sessao.py` |
| **S2 · formas (servidor)** | `mapas_s2` 8202/5302/8212 | `servidor/sql/20_formas.sql`, `servidor/motor/formas.py` (novo, puro), `mochila.py` (tudo **menos** `passar`), `main.py` (rotas da mochila: `rotacao`), `salas.py` (só `mochila_mover`/`pegar` com `rotacao`), `testes/test_formas.py`, ajustes em `testes/test_mochila.py` |
| **N · golpes (servidor + TS)** | `mapas_n` 8203/5303/8213 | `servidor/sql/21_golpes.sql`, `servidor/motor/padroes.py` (novo, puro), `servidor/motor/golpes.py` (novo), `partidas.py` (só o `lancar`), `servidor/testes/vetores_padroes.json`, `testes/test_padroes.py`, `testes/test_golpes.py`, `cliente/src/jogo/padroes.ts` (novo, espelho), `cliente/src/jogo/padroes.teste.mjs` |
| **K · mochila no cliente (formas + toque)** | `mapas_k` 8204/5304/8214 | `cliente/src/mochila/**` **menos `barra.ts`**, `cliente/src/estilos/mochila.css`, `cliente/src/telas/acampamento.ts` |
| **M · celular e mira** | `mapas_mm` 8205/5305/8215 | `cliente/src/jogo/entrada.ts` (novo), `cliente/src/jogo/mira.ts` (novo), `cliente/src/jogo/previa.ts` (novo), `cliente/src/jogo/cena.ts` (entrada, retícula), `cliente/src/jogo/hud.ts` (layout responsivo), `cliente/src/jogo/partida.ts` (ligações), `cliente/src/mochila/barra.ts`, CSS do HUD (`cliente/src/estilos/` arquivos da partida, não o `mochila.css`), `cliente/index.html` (meta/manifesto), `cliente/public/manifest.webmanifest` |
| **R · arte** | — | `arte/**`, `cliente/public/assets/{itens,vfx,estados,ui,pwa}/**` |

Ninguém na onda 1 edita: `cliente/src/tipos.ts` (já tem os tipos da v3, abaixo), `servidor/sql/11–18`.

## 1. Sessão (S1)

- `participacao.resultado` aceita também **`DESISTIU`** e **`ABANDONOU`** (constraint nova em 19).
- `participacao.desconectado_desde timestamptz` (preenchido quando a última conexão do jogador cai; limpo ao reconectar). O estado manda `jogadores[].desconectado_desde` (ISO) — o cliente mostra o ícone e o tempo fora.
- **Desistir**: WS `{acao:'desistir'}` (e `POST /api/partidas/{id}/desistir` para a tela de volta obrigatória). Loot em risco vira **saco** no tile (mesma lógica da morte na masmorra), o que trouxe fica com ele, resultado `DESISTIU`, sai do mapa (vaga fora do mapa, como quem extrai). Se ninguém mais está `EM_JOGO`, a partida termina (VITORIA se alguém extraiu, DERROTA senão). No CLASSICO a partida segue para os outros. Sem penalidade.
- **Abandono**: quando a partida termina (ou o jogador é resolvido) com ele `EM_JOGO` e `desconectado_desde` não nulo → resultado `ABANDONOU`, **loot em risco apagado** (mesmo em VITORIA), linha em `abandono (jogador_id, partida_id, em)`.
- **Bloqueio**: 3 abandonos em 24 h (janela móvel) → 10 min sem criar/entrar em partida (**RN50**, mensagem com o tempo que falta). Função SQL `fn_bloqueado_ate(jogador)`.
- **Volta obrigatória**: `GET /api/sessao` → `{partida_atual, bloqueado_ate, abandonos_24h}`; o roteador do cliente leva direto para a partida em andamento (sem menu/lobby/acampamento/mercador) — a única saída é jogar ou **Desistir**. Login e `/api/lobby` continuam trazendo `partida_atual`.
- **Passar**: WS `{acao:'passar', item, para, quantidade?}` (padrão: a pilha toda). Divide a pilha; recusa clara se não couber.
- Perfil: `abandonos` e `taxa_abandono` nas estatísticas.

## 2. Formas na mochila (S2)

- `carta.forma varchar(40)`: linhas de cima para baixo separadas por `/`, `#` = célula ocupada, `.` = vazia, na **rotação 0**.
  Ex.: L de 3 = `#./##`; T de 4 = `###/.#.`; I de 4 = `#/#/#/#`. `largura`/`altura` passam a ser **derivados** da forma (gatilho).
- `item.rotacao smallint` (0–3, 90° no sentido horário por passo) substitui `girado` (migrar `girado=true → 1`).
  Girar 90° horário: célula (x, y) numa caixa L×A vira (A−1−y, x).
- **RN19 nova**: tabela `item_celula (jogador_id, x, y, item_id)` com **PRIMARY KEY (jogador_id, x, y)** para itens na MOCHILA,
  mantida por gatilho a partir de x, y, rotação e forma — duas peças nunca ocupam a mesma célula. Sai o `EXCLUDE` de caixa.
  **RN20**: toda célula dentro da grade. O BOLSO continua 1 célula (só itens de 1 célula).
- Encaixe automático tenta as 4 rotações. WS `mochila_mover` e `pegar` aceitam `rotacao` (e `girado` por compatibilidade: true=1).
- JSON do `Item` ganha `forma`, `rotacao` e `celulas` (células absolutas ocupadas, já giradas; vazio fora da mochila).

## 3. Golpes e padrões (N)

**Geometria** (uma fonte de verdade em `motor/padroes.py`; espelho exato em `cliente/src/jogo/padroes.ts`;
os dois passam os mesmos casos de `servidor/testes/vetores_padroes.json`). Origem O = herói, alvo T = tile escolhido,
direção d = eixo dominante de O→T (empate: eixo x). Distâncias em Manhattan.

| Padrão | Tiles afetados | Parâmetros |
|---|---|---|
| `UNICO` | T | — |
| `VARREDURA` | T (adjacente a O) + vizinhos de T perpendiculares a d | `largura` 3 ou 5 |
| `ESTOCADA` | O+d·1 … O+d·n | `comprimento` n |
| `GIRO` | os 8 vizinhos de O | — |
| `CRUZ` | T + 4 vizinhos ortogonais de T | — |
| `PROJETIL` | linha (Bresenham) de O a T; para na 1ª unidade ou terreno que bloqueia projétil | — |
| `PERFURANTE` | linha de O passando por T até o alcance; atinge todos; para em terreno que bloqueia | — |
| `RICOCHETE` | como PROJETIL, depois salta para o inimigo mais próximo ainda não atingido a ≤ `distancia`, `saltos` vezes | `saltos`, `distancia`; fator 1.0 / 0.6 / 0.4 |
| `CORRENTE` | como RICOCHETE, mas começa em T (sem trajetória) | `saltos`, `distancia` |
| `CONE` | à distância i = 1…n na direção d, largura 2i−1 centrada no eixo | `comprimento` n |
| `AREA` | losango de raio r em volta de T | `raio` (é o `area` da v2) |
| `DOMO` | losango de raio r em volta de T, **só aliados** | `raio` |
| `PROPRIO` | O | — |
| `PONTO` | T, que precisa estar vazio e transitável | — |
| `MURALHA` | `comprimento` tiles centrados em T, perpendiculares a d | `comprimento` |
| `CHUVA` | `impactos` tiles distintos sorteados (semente determinística da jogada) no quadrado 3×3 em volta de T | `impactos` |

Modificadores: `empurra` n (para longe de O; em GIRO/CRUZ, para longe do centro) e `puxa` n (em direção a O).
Colisão com unidade, parede ou borda: para no último tile livre e leva **+2 de dano de impacto**.
Terreno que **bloqueia projétil**: Pedra (6), Parede (8) e obstáculos temporários (muralha/fumaça, onda 2). Água não bloqueia.
Quem é atingido: ATAQUE → inimigos (e, no PvPvE, jogadores de outro grupo); DEFESA/SUPORTE → aliados (DOMO só aliados).

**Aplicação no banco (N, 21_golpes.sql)**: a jogada continua validando posse, ações, alcance até T e munição;
os alvos calculados pelo Python viram linhas em **`jogada_alvo (jogada_id, alvo_tipo, alvo_id, x, y, fator)`**, e um gatilho
nessa tabela aplica dano/cura/escudo × fator com toda a lógica atual (escudo, TANQUE, vulnerável/enterrado, PvP ×2, efeito da carta e da munição, morto_por).
`jogada.efeito` passa a ser a soma real. A mensagem `jogada` ganha `alvos: [{tipo, id, x, y, efeito}]`, `tiles: Pos[]`
(área desenhada) e `movimentos: [{tipo, id, de, para, impacto}]`. Na onda 1 só as **armas** usam os padrões novos;
os pergaminhos continuam como na v2 até a onda 2.

## 4. Tipos novos (já em `cliente/src/tipos.ts`)

`Item` ganha `forma`, `rotacao`, `celulas`, `padrao`, `padrao_params`; `Efeito` ganha `PRESO | INVISIVEL | ACELERADO | FORTE | REFLETIR | MOLHADO | ARMA_FOGO`;
`TipoItem` ganha `AMULETO | MATERIAL`; `Jogador` ganha `desconectado_desde` e `resultado` aceita `DESISTIU | ABANDONOU`;
`Sessao` = resposta de `/api/sessao`; `AlvoJogada`, `MovimentoJogada`.

## 5. Catálogo v3 (S2 grava `forma` dos 1–47; N grava `padrao` das armas; onda 2 grava o resto)

Formas na notação da seção 2 (rotação 0). **Raridade pesa no espaço**: comum compacto; épico/lendário grande e desajeitado.

### Armas (padrões entram na onda 1)

| id | Nome | Raridade | Forma | Padrão | Alc. | Valor | Extra |
|---|---|---|---|---|---|---|---|
| 3 | Golpe de Espada | COMUM | `#/#/#` | VARREDURA largura 3 | 1 | 3 | |
| 7 | Adaga Rápida | COMUM | `#/#` | UNICO | 1 | 2 | +50% se o alvo estiver ao lado de outro aliado (flanco); SANGRAMENTO 2 |
| 31 | Lança | INCOMUM | `#/#/#/#` | ESTOCADA comprimento 2 | 2 | 5 | |
| 32 | Machado de Guerra | RARO | `#./##` | GIRO | 1 | 6 | SANGRAMENTO 2 |
| 5 | Martelo Sísmico | RARO | `###/.#.` | CRUZ | 1 | 7 | empurra 1, ATORDOADO 1 |
| 23 | Arco Curto | COMUM | `#/#/#` | PROJETIL | 4 | 3 | FLECHA |
| 27 | Besta | RARO | `###/.#.` | PERFURANTE | 5 | 6 | VIROTE |
| 29 | Cajado Arcano | RARO | `#/#/#/#` | RICOCHETE saltos 2 distância 2 | 4 | 5 | MANA |
| 10 | Lâmina Sombria | EPICO | `#./##/#.` | ESTOCADA comprimento 2 | 2 | 7 | VENENO 3 |
| 34 | Lâmina do Rei | LENDARIO | `###/.#./.#.` | VARREDURA largura 5 | 1 | 10 | SANGRAMENTO 2 |
| 43 | Garra do Dragão | LENDARIO | `#.#/###` | GIRO | 1 | 12 | QUEIMADURA 3 |
| 48 | Mangual | INCOMUM | `#./##/.#` | UNICO | 2 | 4 | **puxa 1** |
| 49 | Chicote | COMUM | `##/.#` | UNICO | 3 | 2 | puxa 1, SANGRAMENTO 1 |
| 50 | Foice | RARO | `##/#./#.` | VARREDURA largura 5 | 1 | 5 | |
| 51 | Arco Longo | RARO | `#/#/#/#` | PROJETIL | 6 | 5 | FLECHA |
| 53 | Tridente | EPICO | `#.#/###/.#.` | CONE comprimento 2 | 2 | 7 | puxa 1 |
| 54 | Maça Estrela | INCOMUM | `##/.#` | UNICO | 1 | 5 | ATORDOADO 1 |
| 11 | Escudo de Carvalho | COMUM | `##/##` | PROPRIO | 0 | (atual) | bloqueio até a próxima rodada |
| 14 | Armadura de Ferro | RARO | `##/##/##` | PROPRIO | 0 | (atual) | |
| 33 | Escudo Torre | EPICO | `##/##/##` | PROPRIO | 0 | 9 | |
| 16 | Égide | LENDARIO | `.#./###/.#.` | DOMO raio 1 | 0 | (atual) | escudo também nos aliados ao lado |

### Pergaminhos e consumíveis de magia (mecânica na onda 2; formas na onda 1)

| id | Nome | Raridade | Forma | Padrão | Alc. | Valor | Mecânica |
|---|---|---|---|---|---|---|---|
| 1 | Lança de Gelo | INCOMUM | `#` | PROJETIL | 4 | 4 | CONGELADO 1 no 1º + **gelo** no tile (LENTO 2, 3 rodadas) |
| 2 | Bola de Fogo | RARO | `#` | AREA raio 1 | 4 | 6 | **chão em chamas** (QUEIMADURA, 2 rodadas) |
| 6 | Raio | RARO | `#` | CORRENTE saltos 2 distância 2 | 3 | 5 | **dobro em MOLHADO** (em água/poça) |
| 8 | Chuva de Pedras | INCOMUM | `#` | CHUVA impactos 3 | 3 | 4 | |
| 9 | Sopro Gélido | RARO | `#` | CONE comprimento 3 | 0 | 3 | LENTO 2 |
| 12 | Muralha de Pedra | INCOMUM | `#` | MURALHA comprimento 3 | 3 | — | **cria parede** por 3 rodadas (bloqueia caminho e projétil) |
| 13 | Barreira Arcana | RARO | `#` | DOMO raio 1 | 3 | (atual) | escudo em todos os aliados dentro |
| 15 | Manto de Névoa | INCOMUM | `#/#` | PROPRIO | 0 | — | INVISIVEL 1 (inimigos não miram; PvPvE some da visão) |
| 18 | Bênção | INCOMUM | `#` | DOMO raio 1 | 2 | (atual) | cura + remove 1 efeito negativo |
| 22 | Canto Revigorante | RARO | `#` | DOMO raio 2 | 0 | — | ACELERADO 1 (+1 ação e +2 passos na próxima rodada) |
| 55 | Pergaminho de Teleporte | RARO | `#` | PONTO | 4 | — | o herói pisca até T |
| 56 | Pergaminho de Raízes | INCOMUM | `#` | AREA raio 1 | 3 | 1 | PRESO 2 (não anda) |
| 57 | Pergaminho do Lobo Espiritual | EPICO | `#/#` | PONTO | 1 | — | invoca um **lobo aliado** (IA, 3 rodadas, vida 12, dano 4) |
| 58 | Pergaminho do Tremor | INCOMUM | `#` | GIRO | 0 | 3 | empurra 1 todos ao redor |
| 59 | Pergaminho de Ressurgir | EPICO | `#/#` | UNICO (aliado caído) | 1 | 30% | levanta aliado caído |
| 60 | Pergaminho de Revelar | COMUM | `#` | DOMO raio 4 (centro O) | 0 | — | revela ocultos; PvPvE +3 de visão por 2 rodadas |
| 61 | Bomba de Fumaça | INCOMUM | `#` | AREA raio 1 | 3 | — | fumaça 2 rodadas (bloqueia projétil e visão) |
| 62 | Pergaminho do Espelho | RARO | `#` | PROPRIO | 0 | — | REFLETIR: o próximo projétil/magia de dano volta |
| 39 | Bomba | INCOMUM | `#` | AREA raio 1 | 3 | 9 | |
| 40 | Pólvora | COMUM | `#` | UNICO | 2 | 2 | |
| 52 | Adagas de Arremesso | INCOMUM | `#` (pilha 4) | PROJETIL | 3 | 3 | |
| 63 | Poção de Velocidade | INCOMUM | `#/#` | PROPRIO | 0 | — | ACELERADO 1 |
| 64 | Poção de Força | RARO | `#/#` | PROPRIO | 0 | — | FORTE 2 (+3 de dano) |
| 65 | Óleo de Fogo | INCOMUM | `#` | PROPRIO | 0 | — | ARMA_FOGO 3 (os próximos 3 ataques queimam) |
| 17 / 42 / 21 | Poção de Vida / Poção Grande / Elixir | INC / RARO / LEND | `#/#` / `#/#` / `##/#.` | PROPRIO | 0 | (atual) | |
| 19, 20, 35–38, 41 | Chá, Orvalho, ervas, misturas, Antídoto | — | `#` | (atual) | | | sem mudança de mecânica |

### Munição, materiais, amuletos e tesouros

| id | Nome | Tipo | Raridade | Forma | Efeito |
|---|---|---|---|---|---|
| 4, 24–26, 28, 30 | munições atuais | MUNICAO | — | `#` | (atual) |
| 66 | Veneno de Aranha | MATERIAL | COMUM | `#` | só para receita/venda (drop da aranha) |
| 67 | Flecha Venenosa | MUNICAO FLECHA | INCOMUM | `#` | +1, VENENO 2 |
| 68 | Amuleto do Vento | AMULETO | RARO | `#` | +1 passo enquanto estiver na mochila |
| 69 | Anel da Vida | AMULETO | RARO | `#` | +15 de vida máxima |
| 70 | Amuleto do Curandeiro | AMULETO | INCOMUM | `#` | +3 em toda cura que você faz |
| 71 | Pedra do Caçador | AMULETO | EPICO | `##/.#` | +1 de alcance em PROJETIL/PERFURANTE |
| 72 | Talismã da Sorte | AMULETO | LENDARIO | `#.#/.#.` | drops com uma raridade a mais (chance 25%) |
| 44 / 45 | Moedas Antigas / Rubi | TESOURO | COMUM / RARO | `#` / `#` | |
| 46 | Cálice de Ouro | TESOURO | EPICO | `###/.#.` | |
| 47 | Coroa do Rei Goblin | TESOURO | LENDARIO | `#.#/###` | |
| 73 | Ídolo de Jade | TESOURO | RARO | `#/#` | preço 150 |
| 74 | Tapeçaria Antiga | TESOURO | EPICO | `####` | preço 280 |
| 75 | Ovo de Dragão | TESOURO | LENDARIO | `##/##` | preço 900 (drop do Dragão) |

Receitas novas: Flecha + Veneno de Aranha → Flecha Venenosa; Poção de Vida + Erva Vermelha → Poção Grande.
Amuletos só valem **na mochila** (não no baú) e não empilham entre si do mesmo tipo.

## 6. Arte (R)

| Arquivo | Formato |
|---|---|
| `itens/<icone>.png` | **refazer no formato da forma**: 16 px por célula da caixa da forma, células vazias transparentes (todos os 47 + os novos 48–75; ícone = nome em minúsculas sem acento, com `_`) |
| `vfx/<nome>.png` | faixas de quadros 32×32 (ou 64×64 quando indicado): `explosao` (8), `chamas_chao` (4, loop), `gelo_chao` (1), `raio` (6), `corrente` (4), `muralha` (1, tile isométrico alto), `fumaca` (4, loop), `domo` (6, 64×64), `teleporte` (8), `raizes` (4), `cura_area` (6), `espelho` (4), `varredura` (5, 64×64), `giro` (6, 64×64), `impacto` (4), `estocada` (4), `projetil_flecha` (1), `projetil_magico` (4) |
| `personagens/lobo_espiritual.png` | 256×32, 8 quadros, lobo translúcido azul |
| `estados/<efeito>.png` | 12×12: `preso`, `invisivel`, `acelerado`, `forte`, `refletir`, `molhado`, `arma_fogo`, `desconectado`, `desistiu` |
| `ui/botoes_toque.png` | faixa 32×32: girar, lançar, cancelar, mochila, ping, centralizar, zoom+, zoom− |
| `pwa/icone_192.png`, `pwa/icone_512.png`, `pwa/icone_maskable_512.png` | ícone do app |

---

# Onda 2 (base: main depois da onda 1 — 608 testes no servidor, 140 no cliente)

Leia V3_ONDA1_NOTAS.md *(repositório completo)* (o que a onda 1 entregou, pedidos e pendências).
**Migrações renumeradas**: `22_itens_v3.sql` (C) · `23_magias_ataque.sql` (Ia) · `24_magias_suporte.sql` (Ib).
Ponto de encaixe das magias já na main: `motor/magias.py` (registro `MECANICAS` carta_id → função, `SEM_ALVO`, `Contexto`),
chamado por `golpes.golpear` depois do dano; Ia preenche `motor/magias_ataque.py`, Ib preenche `motor/magias_suporte.py`.

## Donos de arquivo da onda 2

| Pacote | Banco / API / Vite / Teste | Arquivos |
|---|---|---|
| **C · conteúdo base** (primeiro) | `mapas_c3` 8221/5321/8231 | `servidor/sql/22_itens_v3.sql` (itens 48–75 completos; `padrao`/parâmetros dos consumíveis de magia 1–22, 39, 40; tipos AMULETO/MATERIAL — não lançáveis; efeitos novos aceitos em todas as CHECKs; receitas; drops/baús/estoque do Mercador com os itens novos), `motor/spawn.py` e `motor/mercador.py` (só dados/tabelas), `servidor/testes/test_itens_v3.py` |
| **Ia · magias de ataque e terreno** (depois do C) | `mapas_ia` 8222/5322/8232 | `servidor/sql/23_magias_ataque.sql`, `motor/magias_ataque.py`, `motor/golpes.py` (obstáculos no mapa do golpe), `motor/partidas.py` (andar respeita obstáculos; estado com `obstaculos`), `motor/ia.py` e `motor/expedicao.py`/`pvpve.py` (só obstáculos no caminho/visão), `motor/efeitos.py` (MOLHADO), `servidor/testes/test_magias_ataque.py` — cartas 1, 2, 6, 8, 9, 12, 39, 40, 52, 55, 58, 61 |
| **Ib · suporte, invocação e amuletos** (depois do C) | `mapas_ib` 8223/5323/8233 | `servidor/sql/24_magias_suporte.sql`, `motor/magias_suporte.py`, `motor/aliados.py` (novo: invocados), `motor/efeitos.py` (PRESO, INVISIVEL, ACELERADO, FORTE, REFLETIR, ARMA_FOGO), `motor/ia.py` (só alvo: ignora INVISIVEL, ataca invocados), `motor/partidas.py` (só estado `invocados` e passivos de amuleto), `servidor/testes/test_magias_suporte.py` — cartas 13, 15, 18, 22, 57, 59, 60, 62, 63, 64, 65 e amuletos 68–72 |
| **V · partida no cliente** | `mapas_v3` 8224/5324/8234 | `cliente/src/jogo/**` (prévia com `padroes.ts`, efeitos visuais dos golpes e magias, animação de alvos/empurrões, passar item, desistir, desconectado, obstáculos/perigos/invocados), `cliente/src/mochila/barra.ts`, `cliente/src/tipos.ts` |
| **U · telas e mochila no cliente** | `mapas_u3` 8225/5325/8235 | `cliente/src/mochila/**` (menos `barra.ts`), `cliente/src/telas/**`, `cliente/src/ui/**`, `cliente/src/estilos/**` (menos os da partida), `cliente/src/main.ts`, `cliente/index.html` |

## Contrato novo da onda 2

- Mensagem `jogada` ganha `magia` (opcional): `{tipo, tiles?, de?, para?, cadeia?, impactos?, rodadas?, invocado?}` com `tipo` ∈
  `chamas | gelo | corrente | chuva | cone | muralha | fumaca | tremor | teleporte | domo | bencao | canto | manto | espelho | revelar | ressurgir | raizes | invocar | pocao | oleo`.
- Estado ganha `obstaculos: [{x, y, tipo: 'MURALHA'|'FUMACA', rodadas}]`, `invocados: [{id, tipo, sprite, x, y, vida, vida_maxima, dono, rodadas}]`;
  `perigos` (já existe) passa a incluir chamas (QUEIMADURA) e gelo (LENTO).
- Obstáculos: muralha bloqueia andar e projétil; fumaça bloqueia projétil e visão (PvPvE) mas deixa andar.
- Amuletos: só valem na MOCHILA; o estado do jogador traz `bonus` `{passos, vida_max, cura, alcance, sorte}` somado dos amuletos.
