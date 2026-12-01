export type Categoria = "ATAQUE" | "DEFESA" | "SUPORTE";

export interface Jogador {
  id: number; apelido: string; classe_id: number | null; classe: string | null;
  x: number; y: number; vida: number; escudo: number; acoes: number; passos: number; pronto: boolean;
}
export interface Inimigo { id: number; tipo: number; nome: string; x: number; y: number; vida: number; vida_maxima: number; dano: number; }
export interface Loot { id: number; carta_id: number; carta: string; categoria: Categoria; x: number; y: number; }
export interface Estado {
  id: number; regiao_id: number; regiao: string; situacao: string; rodada: number; fase: "JOGADORES" | "INIMIGOS";
  jogadores: Jogador[]; inimigos: Inimigo[];
  /** v1: o cliente usa `chao` (ItemChao); `loots` só existe por compatibilidade com servidores antigos. */
  loots?: Loot[];
}
export interface CartaMao { carta_id: number; carta: string; categoria: Categoria; valor: number; efeito: string; alcance: number; quantidade: number; }
export interface Classe { id: number; nome: string; descricao: string; passos: number; categoria_bonus: Categoria | null; bonus_efeito: number; bonus_alcance: number; }
export interface Regiao { id: number; nome: string; descricao: string; }
export interface PartidaAberta { id: number; regiao_id: number; regiao: string; criada_por: string; rodada: number; jogadores: number; classes_ocupadas: number[]; }
export interface Sessao { token: string; jogador: { id: number; apelido: string }; partida_atual: number | null; }

export type Pos = [number, number];

// sprites: classe → folha e tipo de inimigo → folha
export const SPRITE_CLASSE: Record<number, string> = { 1: "guerreiro", 2: "guardiao", 3: "clerigo", 4: "batedor" };
// reserva quando o estado não traz `sprite` (catálogo da seção 5 do contrato)
export const SPRITE_INIMIGO: Record<number, string> = {
  1: "goblin", 2: "lobo", 3: "esqueleto", 4: "slime", 5: "orc", 6: "escorpiao", 7: "yeti", 8: "dragao_ancestral",
  9: "goblin_xama", 10: "esqueleto_arqueiro", 11: "javali", 12: "cogumelo", 13: "orc_escudeiro", 14: "aranha",
  15: "slime_pequeno", 16: "rei_goblin", 17: "matriarca_lodo", 18: "escorpiao_imperador", 19: "yeti_anciao",
};
/** Terrenos: 1–6 do mapa clássico; 7 Piso, 8 Parede, 9 Escada, 10 Extração da masmorra. */
export const TERRENO = { PISO: 7, PAREDE: 8, ESCADA: 9, EXTRACAO: 10 } as const;
export const TERRENO_BLOQUEIA = new Set([5, 6, 8]);   // Água, Pedra e Parede (terreno.transitavel = false)

// ============================================================================================
// v2 — tipos compartilhados (contrato em projeto/jogo/ARQUITETURA_V2.md). Campos novos de
// Estado/Jogador/Inimigo são opcionais: cada pacote preenche os seus sem quebrar os outros.
// ============================================================================================
export type Modo = "CLASSICO" | "MASMORRA" | "PVPVE";
export type TipoItem = "ARMA" | "CONSUMIVEL" | "MUNICAO" | "TESOURO" | "AMULETO" | "MATERIAL";
export type Raridade = "COMUM" | "INCOMUM" | "RARO" | "EPICO" | "LENDARIO";
export type LocalItem = "MOCHILA" | "BAU" | "CHAO" | "BOLSO";
export type Efeito = "VENENO" | "QUEIMADURA" | "LENTO" | "CONGELADO" | "ATORDOADO" | "SANGRAMENTO"
  | "PRESO" | "INVISIVEL" | "ACELERADO" | "FORTE" | "REFLETIR" | "MOLHADO" | "ARMA_FOGO";
export type Arquetipo =
  | "BRUTO" | "MATILHA" | "ATIRADOR" | "INVESTIDA" | "DIVISOR" | "XAMA" | "EXPLOSIVO" | "TANQUE" | "EMBOSCADA" | "CHEFE";

/** Uma instância de item (carta) — na mochila, no baú, no bolso ou no chão. */
export interface Item {
  id: number; carta_id: number; nome: string; descricao: string; categoria: Categoria; tipo_item: TipoItem;
  raridade: Raridade; icone: string; largura: number; altura: number; girado: boolean;
  local: LocalItem; x: number | null; y: number | null; quantidade: number; empilha: number;
  nivel: number; valor: number; alcance: number; area: number; municao: string | null;
  efeito: Efeito | null; preco: number; em_risco: boolean;
}
export interface Mochila { largura: number; altura: number; itens: Item[]; }
/** GET /api/mochila (fora da partida). */
export interface EstadoMochila {
  mochila: Mochila; bau: Item[]; bau_capacidade: number; bolso: Item | null;
  tem_bolso?: boolean;                 // B: a mochila tem o bolso seguro liberado
}
/** Receita do catálogo (`GET /api/catalogo/itens` → receitas): par não ordenado → resultado. */
export interface ReceitaCatalogo { carta_a: number; carta_b: number; resultado: number; }
export interface ItemChao { id: number; carta_id: number; nome: string; icone: string; raridade: Raridade; x: number; y: number; quantidade: number; }
export interface EfeitoAtivo { efeito: Efeito; rodadas: number; }
export interface BauMapa { id: number; x: number; y: number; aberto: boolean; raridade: Raridade; }
export interface Telegrafia {
  tiles: Pos[]; dano: number; efeito: Efeito | null;
  tipo?: "investida" | "explodir";     // inimigo comum (D)
  ataque?: string;                     // chefe (E): "cone" | "investida" | "cuspe_acido" | "pisao" | "sopro" | "emergir"…
  efeito_duracao?: number;
  destino?: Pos | null;                // onde o chefe termina (investida, emergir)
}
export interface ResumoJogador {
  id: number; apelido: string; dano: number; cura: number; abates: number; resultado: ResultadoJogador;
  xp: number; ouro: number; itens_garantidos: number; itens_perdidos: number;
}
export interface ResumoPartida { situacao: string; rodadas: number; mvp: number | null; jogadores: ResumoJogador[]; }

// extensões opcionais dos tipos da v1
export interface Jogador {
  efeitos?: EfeitoAtivo[]; ausente?: boolean; conectado?: boolean; nivel?: number;
  resultado?: ResultadoJogador; grupo?: number;
}
export interface Inimigo {
  arquetipo?: Arquetipo; sprite?: string; tamanho?: 1 | 2; efeitos?: EfeitoAtivo[]; telegrafia?: Telegrafia | null;
  fase?: number; chefe?: boolean; escudo?: number;
  frente?: Pos;                        // TANQUE: para onde o escudo aponta [dx, dy]
  vulneravel?: number;                 // chefe: rodadas de janela vulnerável (dano ×1,5)
  enterrado?: boolean;                 // chefe: invulnerável e escondido
}
/** Tile perigoso no chão (poça de veneno, gelo). Aceita a forma agrupada (E) ou uma linha por tile (tile_perigo). */
export interface Perigo { tiles?: Pos[]; x?: number; y?: number; efeito: string; rodadas: number; }
export interface Estado {
  modo?: Modo; andar?: number; andares?: number; prazo_fase?: string | null; segundos_turno?: number;
  chao?: ItemChao[]; baus?: BauMapa[]; escada?: Pos | null; rodadas_restantes?: number | null;
  /** Masmorra: tiles `[x, y]` (abertos conforme `extracao_apos_chefe`). PvPvE: `{x, y, aberta}` cada um. */
  extracoes?: (Pos | Extracao)[];
  extracao_apos_chefe?: boolean;       // a extração do último andar só abre com o chefe morto
  perigos?: Perigo[];
}

// ============================================================================================
// Protocolo da onda 2 — ações dos inimigos e mensagens novas (servidor → cliente)
// ============================================================================================
export type TipoAcaoInimigo =
  | "mover" | "atacar" | "telegrafar" | "investida" | "explodir" | "invocar" | "curar" | "dividir" | "efeito"
  | "executar" | "emergir" | "pular" | "enterrar" | "poca" | "gelo" | "fase" | "vulneravel"
  // v3 onda 2: o lobo espiritual (aliados.agir / aliados.expirar)
  | "invocado" | "invocado_sumiu";
export interface Atingido { jogador: number; vida: number; escudo: number; }
export interface InimigoAtingido { inimigo: number; vida: number; }
export interface AcertoChefe { jogador_id: number; dano: number; }
export interface NovoInimigo { id: number; tipo: number; nome: string; x: number; y: number; }
export interface ItemSolto { carta_id: number; nome: string; quantidade: number; icone?: string; raridade?: Raridade; }

/** Uma ação da fase dos inimigos (docstrings de servidor/motor/ia.py e chefes.py). Os campos de
 *  cada `tipo` são opcionais aqui; a cena lê só os do tipo. Chefe: `mover.caminho` é o canto
 *  superior esquerdo do bloco 2×2, `atacar` traz `jogador_id` (o comum traz `ataca`). */
export interface AcaoInimigo {
  tipo: TipoAcaoInimigo; inimigo_id: number | null;
  caminho?: Pos[];
  ataca?: number; jogador_id?: number; dano?: number; distancia?: number;
  efeito?: string | null; efeito_duracao?: number; vida?: number; escudo?: number;
  ataque?: string; tiles?: Pos[]; destino?: Pos | null;
  atingidos?: Atingido[]; inimigos_atingidos?: InimigoAtingido[]; acertos?: AcertoChefe[];
  aliado?: number | null; valor?: number; telegrafia_cancelada?: boolean;
  alvo_tipo?: "JOGADOR" | "INIMIGO"; alvo_id?: number;
  novos?: NovoInimigo[]; tipo_inimigo?: number; posicoes?: Pos[];
  pos?: Pos; de?: Pos; para?: Pos; motivo?: "pulo" | "voo" | "tempo"; rodadas?: number; fase?: number;
  revelado?: boolean; frente?: Pos;
  /** v3: o lobo espiritual que agiu/sumiu (`invocado`, `invocado_sumiu`) ou que levou o golpe
   *  (`atacar` com `ataca` null); `alvo` = inimigo mordido; `x`/`y` = onde o lobo sumiu. */
  invocado_id?: number; invocado?: number; alvo?: number | null; x?: number; y?: number;
  /** v3: o Espelho devolveu o projétil (aliados/magias_suporte.refletir_ataque). */
  refletido?: boolean; vida_atirador?: number;
}
export interface Morte { inimigo_id: number; x: number; y: number; drops: ItemSolto[]; ouro: number; novos: NovoInimigo[]; }

export interface MsgFaseInimigos { tipo: "fase_inimigos"; acoes: AcaoInimigo[]; mortes?: Morte[]; situacao: string; rodada: number; }
export interface MsgJogada {
  tipo: "jogada"; jogador: number; carta: string; categoria: Categoria; efeito: number; alvo: Pos; situacao: string;
  jogada_id?: number; item_id?: number | null; municao_id?: number | null; area_alvos?: Pos[];
  efeito_aplicado?: Efeito | null; mortes?: Morte[];
}
export interface MsgBauAberto { tipo: "bau_aberto"; jogador: number; bau: number; x: number; y: number; raridade: Raridade; itens: ItemSolto[]; }
/** Primeira mensagem da sala. `modo`, `regiao_id`, `andar` e `andares` chegam com a masmorra (onda 2). */
export interface MsgInicio {
  tipo: "inicio"; eu: number; mapa: number[][]; classes: Classe[]; cartas?: unknown[];
  modo?: Modo; regiao_id?: number; andar?: number; andares?: number;
}
/** Andar novo (masmorra): a cena troca o mapa com transição. */
export interface MsgMapa { tipo: "mapa"; mapa: number[][]; andar: number; andares: number; regiao_id: number; modo: Modo; }
export interface MsgExtraido { tipo: "extraido"; jogador: number; grupo?: number; itens_garantidos?: number; }
export type TipoPing = "VIR" | "ATACAR" | "PERIGO" | "LOOT";
/** Ping no mapa. O tipo do ping vem em `ping` (o campo `tipo` é o da mensagem). */
export interface MsgPing { tipo: "ping"; jogador: number; x: number; y: number; ping: TipoPing; }

/** Ações novas cliente → servidor (onda 2). */
export type AcaoExtracao = { acao: "descer" } | { acao: "extrair" } | { acao: "ping"; x: number; y: number; tipo: TipoPing };

// ============================================================================================
// Onda 3 — Mapa do Chefe (PvPvE). Contrato em ARQUITETURA_V2.md, seção "Contrato do PvPvE".
// Tudo opcional: no clássico e na masmorra nada disso vem e a cena segue igual.
// ============================================================================================
/** Ponto de extração do PvPvE: 2 abertos desde o início, 2 abrem na metade do tempo. */
export interface Extracao {
  x: number; y: number; aberta: boolean;
  abre_rodada?: number | null;         // rodada em que abre (se o servidor mandar; senão o cliente estima pela maré)
}
export interface Estado {
  grupo?: number;                      // PvPvE: o SEU grupo (1..4)
  visao?: number;                      // PvPvE: raio da névoa (tiles em volta de cada membro vivo do grupo)
  rodadas_limite?: number;             // PvPvE: total da maré (opcional: o cliente deduz de rodada + rodadas_restantes)
}
export interface ItemChao {
  saco?: boolean;                      // PvPvE/masmorra: item do loot de alguém que caiu (desenhado como saco)
}
export interface ResumoJogador { grupo?: number; }
/** Quem já está num grupo de uma sessão PvPvE aberta. */
export interface MembroGrupo { apelido: string; classe_id: number; }
/** Grupo de uma sessão PvPvE aberta (GET /api/lobby, pvpve.sessoes_abertas). */
export interface GrupoAberto {
  grupo: number;
  jogadores: MembroGrupo[];            // quem já está no grupo (a contagem é o length)
  vagas: number;                       // vagas LIVRES no grupo (3 − jogadores)
  classes_ocupadas?: number[];
}
export interface PartidaAberta {
  /** Clássico/masmorra: capacidade da partida (4 ou 8). PvPvE: vagas LIVRES na sessão (12 − jogadores). */
  vagas?: number;
  modo?: Modo; segundos_turno?: number;
  grupos?: GrupoAberto[];              // PvPvE: grupos com quem já está (máx. 3 cada, 4 grupos, 12 na partida)
  grupo_novo?: boolean;                // PvPvE: ainda cabe um grupo novo (menos de 4)
  entrada_ate?: number;                // PvPvE: última rodada em que ainda se entra (contrato: 3)
  rodadas_limite?: number;             // PvPvE: rodadas da maré
}
/** Fim: da partida inteira ou, no PvPvE, só seu (você extraiu/caiu e pode continuar assistindo o grupo). */
export interface MsgFim {
  tipo: "fim"; situacao: string; resumo?: ResumoPartida;
  individual?: boolean; jogador?: number; resultado?: "EXTRAIU" | "MORREU" | "DESISTIU" | "ABANDONOU";
}

// ============================================================================================
// v3 — tipos compartilhados (contrato em projeto/jogo/ARQUITETURA_V3.md). Opcionais: cada pacote
// preenche os seus sem quebrar os outros.
// ============================================================================================
export type ResultadoJogador = "EM_JOGO" | "EXTRAIU" | "MORREU" | "DESISTIU" | "ABANDONOU";
export type Padrao =
  | "UNICO" | "VARREDURA" | "ESTOCADA" | "GIRO" | "CRUZ" | "PROJETIL" | "PERFURANTE" | "RICOCHETE"
  | "CORRENTE" | "CONE" | "AREA" | "DOMO" | "PROPRIO" | "PONTO" | "MURALHA" | "CHUVA";
export interface PadraoParams {
  largura?: number; comprimento?: number; saltos?: number; distancia?: number; raio?: number;
  impactos?: number; empurra?: number; puxa?: number;
  /** Ressurgir: % da vida máxima com que o caído levanta. Lobo: vida, dano e rodadas do invocado. */
  vida_pct?: number; vida?: number; dano?: number; rodadas?: number;
}
/** Campos da v3 no Item: forma na rotação 0 ('#./##'), rotação 0–3, células absolutas ocupadas, padrão do golpe. */
export interface Item {
  forma?: string; rotacao?: 0 | 1 | 2 | 3; celulas?: Pos[]; padrao?: Padrao; padrao_params?: PadraoParams;
}
export interface Jogador { desconectado_desde?: string | null; }
/** GET /api/sessao */
export interface Sessao3 { partida_atual: number | null; bloqueado_ate: string | null; abandonos_24h: number; }
export interface AlvoJogada { tipo: "INIMIGO" | "JOGADOR"; id: number; x: number; y: number; efeito: number; }
export interface MovimentoJogada { tipo: "INIMIGO" | "JOGADOR"; id: number; de: Pos; para: Pos; impacto: number; }

// ============================================================================================
// v3 onda 2 — magias, obstáculos, invocados, desistir (contrato: ARQUITETURA_V3.md, "Onda 2").
// Tudo opcional: servidor sem a mecânica nova manda o que já mandava e a cena segue igual.
// ============================================================================================
export type TipoMagia =
  | "chamas" | "gelo" | "corrente" | "chuva" | "cone" | "muralha" | "fumaca" | "tremor" | "teleporte" | "domo"
  | "bencao" | "canto" | "manto" | "espelho" | "revelar" | "ressurgir" | "raizes" | "invocar" | "pocao" | "oleo";
/** Invocado aliado (lobo espiritual): anda pela IA do servidor por algumas rodadas. */
export interface Invocado {
  id: number; tipo: string; sprite: string; x: number; y: number; vida: number; vida_maxima: number;
  dono: number; rodadas: number;
}
/** O que a magia fez além do dano: tiles (chão em chamas, muralha…), de→para (teleporte),
 *  cadeia (corrente elétrica), impactos (chuva de pedras), rodadas e o invocado. */
export interface MagiaJogada {
  tipo: TipoMagia | string; tiles?: Pos[]; de?: Pos; para?: Pos; cadeia?: Pos[]; impactos?: Pos[];
  rodadas?: number; invocado?: Invocado | null;
}
export type TipoObstaculo = "MURALHA" | "FUMACA";
export interface Obstaculo { x: number; y: number; tipo: TipoObstaculo; rodadas: number; }
/** Soma dos amuletos na MOCHILA (só valem lá). */
export interface BonusAmuletos { passos?: number; vida_max?: number; cura?: number; alcance?: number; sorte?: number; }
export interface Jogador { bonus?: BonusAmuletos; vida_max?: number; }
export interface Estado { obstaculos?: Obstaculo[]; invocados?: Invocado[]; }
/** Mensagem `jogada` da v3: alvos com o efeito real de cada um, a área desenhada, empurrões e a magia.
 *  `carta_id`/`padrao` ajudam o cliente a escolher o efeito visual (sem eles, vale o nome da carta). */
export interface MsgJogada {
  alvos?: AlvoJogada[]; tiles?: Pos[]; movimentos?: MovimentoJogada[]; magia?: MagiaJogada | null;
  carta_id?: number; padrao?: Padrao | null;
}
/** Alguém desistiu (S1): o loot em risco virou saco no tile (x, y). No PvPvE só o grupo recebe. */
export interface MsgDesistiu {
  tipo: "desistiu"; jogador: number; apelido: string; x: number; y: number; itens_no_saco: number; situacao: string;
}
export interface MsgFim { parcial?: boolean; }
export interface Sessao3 { agora?: string; }
