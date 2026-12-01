# Revisão de arte (out/2026)

Diagnóstico da pixel art do MAPAS e o que foi corrigido. As imagens desta pasta são as provas.

## Diagnóstico

O que já estava certo e deve ser mantido:

| Item | Situação |
|---|---|
| Paleta | 0% de cor fora das 33 do Tiny Tactics nos 150 assets |
| Contorno | roxo de 1 px igual em heróis, inimigos, itens e chefes |
| Escala | chefes 64 px e heróis 32 px na mesma densidade de pixel; mochila em 3× exato |

Problemas, por prioridade:

| # | Achado | Prova | Fase |
|---|---|---|---|
| 1 | Zoom não inteiro (2,5× desktop, 2,1× celular, livre 1,2–5): metade dos pixels com 2 px e metade com 3 | `zoom_nao_inteiro.png` | 1 ✅ |
| 2 | Itens no chão encolhidos para 13 px (`objetos.ts`, `LADO_ICONE`): a lança de 64 px perde 31 das 64 linhas | `zoom_nao_inteiro.png` | 2 |
| 3 | Personagem não se destaca do cenário: no teste em cinza, parede 110, goblin 122, piso 155 | `teste_valor_floresta.png` | 2 |
| 4 | Fundo do menu esticado por `object-fit: cover` (2,67× em 1280×720) | — | 1 ✅ |
| 5 | Fontes do sistema (Palatino, Trebuchet) suavizadas ao lado da pixel art; mudam por aparelho | — | 2 |
| 6 | Itens com forma ditada pela grade da mochila (talismã, pedra do caçador); 14 pergaminhos no mesmo molde | `../prancha_v3_itens.png` | 3 |
| 7 | Efeitos com alfa em degradê (até 204 tons) e flechas giradas em qualquer ângulo | — | 1 ✅ |

## Fase 1 — exibição (feita)

- **Canvas alinhado aos px físicos e zoom inteiro** (`cliente/src/pixel-tela.ts`): cada px do canvas
  cai em k×k px do aparelho, com k inteiro (1 quando cabe no teto de px do perfil: 4,2 Mpx no desktop,
  1,6 Mpx no celular, 0,5 Mpx no celular fraco), e a câmera só usa zoom inteiro, inclusive a 125% ou
  2,625×. O perfil é decidido uma vez por partida. A roda anda um inteiro por dente; pinça e trackpad
  trocam com histerese. A janela é acompanhada a cada quadro ao redimensionar e quando muda de monitor
  (dpr). Medido no quadro renderizado: 97,9% das corridas de cor em múltiplos do zoom a 1,25× (antes
  38%), 100% a 2,625× (`fase1_recorte.png`). No desktop a 100% o zoom inicial é 2 (o 2,5 de antes
  empata entre 2 e 3; ficou o que mostra mais mapa).
- **Fundo do menu** em múltiplo inteiro de px físicos, centralizado (a sobra é cortada).
- **Efeitos**: alfa em 4 degraus (`pixel.NIVEIS_ALFA` = 40/100/170/255) em `vfx.py` e `mundo.py`
  (`fase1_vfx_alfa.png`); flecha e orbe pré-girados (RotSprite) em 16 direções limpas, as 8 do grid
  isométrico e as do meio (`fase1_projeteis_16dir.png`). O cliente escolhe o quadro, não gira.
  O lobo espiritual é personagem e guarda a translucidez dele.

Ficou para depois: varredura e estocada (giram e achatam no chão), a corrente esticada e a escala
não inteira dos projéteis (`escala` 1,3 / 0,8 / 0,6 em magias-fx e golpes-fx).

## Fase 2 — direção de arte (feita)

- **Terreno (item 3): decidido manter as cores de hoje.** As duas propostas de contraste viraram
  variações guardadas para fases novas (`arte/variacoes_terreno.py`): *crepúsculo* (um degrau) e
  *noite* (dois), com o Deserto feito à mão (a areia vai para o salmão). Saem em
  `arte/variacoes/masmorra_<variação>.png`, no formato do `masmorra.png`: uma região nova usa uma linha
  dessas. Comparação em `../prancha_variacoes_terreno.png`.
- **Ícones de chão (item 2):** `arte/itens_chao.py` gera um ícone 16×16 para cada um dos 75 itens
  (`cliente/public/assets/itens_chao/`): os 39 que já são 16×16 na mochila usam o próprio sprite; os
  36 maiores foram desenhados no estilo aprovado (v2: silhueta exagerada, sombra com hue shift, um
  detalhe por item, contorno roxo dos personagens; armas longas na diagonal). No mundo (chão, item
  saltando, item passado de mão) o ícone aparece em 1× inteiro; a mochila continua com os sprites
  grandes. Prancha em `../prancha_itens_chao.png`; no jogo em `fase2_chao_no_jogo.png`.
- **Fonte (item 5): Jersey 10 nos títulos** (OFL, recorte latino de 15,5 KB em
  `cliente/public/fontes/`). Fonte pixel só é nítida em múltiplos da grade (1 em = 18,67 px, medido nos
  contornos; a Pixelify Sans saiu porque não tem grade): `ui/fonte-pixel.ts` publica `--fp1`…`--fp4`
  pelo dpr e cada título usa o degrau cuja maiúscula fica mais perto da que tinha em Palatino;
  espaçamento entre letras em px da fonte (`--px-fonte`); sem negrito sintético. Ficaram de fora, de
  propósito: números pequenos e contadores (Consolas — abaixo da grade borram, e os dígitos da Jersey
  são proporcionais) e falas/lemas em itálico (Palatino em `--fonte-serifa`). A 125% os degraus nítidos
  são 8 e 16 px de maiúscula: títulos de cartão ficam do tamanho do texto, destacados pelo peso e cor.
  Garantia: o teste estático `cliente/src/ui/fonte-pixel.teste.mjs` varre todo o CSS (inclusive
  `@media` e os filhos que herdam a fonte) e falha se algum tamanho de título não vier de
  `var(--fpN)` ou se o espaçamento não vier de `--px-fonte`. A revisão de código achou regras de celular
  que escapavam (HUD, anúncio de andar, mira, perfil); corrigidas, e a auditoria no DOM a 125% e a
  2,625× (menu, expedição, mercador, perfil, partida) ficou sem nenhum título fora da grade. No celular
  o "Jogar" do menu fica um degrau acima dos outros itens; no desktop o degrau seguinte seria grande
  demais e o destaque fica pela cor. Prévia das candidatas em `fase2_fontes.png`.

## Fase 3 — retoques

Item 6 e a aranha (patas de 1 px serrilhadas).
