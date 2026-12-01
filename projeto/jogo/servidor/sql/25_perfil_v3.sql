SET client_encoding = 'UTF8';  -- files are UTF-8 (avoids WIN1252 errors in psql on Windows)
-- =============================================================================
-- MAPAS v3 — 25_perfil_v3.sql — Perfil com desistir/abandonar (correção da v3)
--
-- O 19_sessao.sql tirou o crédito de vitória de quem DESISTIU ou ABANDONOU, mas as views do Perfil
-- (17_perfil.sql, já em produção) contavam a vitória pela situação da PARTIDA: quem saiu e viu o
-- grupo vencer depois ganhava vitória e taxa de vitória (até 100% junto com 100% de abandono).
--
--   vw_perfil_partida ... ganha `resultado` (o da participação) no fim — CREATE OR REPLACE só
--                         aceita coluna nova depois das que já existiam
--   vw_perfil_jogador ... vitória = partida VITORIA e o jogador não desistiu nem abandonou
--   vw_perfil_classe .... idem
--
-- Idempotente e numa transação.
-- =============================================================================

BEGIN;

CREATE OR REPLACE VIEW vw_perfil_partida AS
SELECT pa.jogador_id,
       pa.partida_id,
       p.regiao_id,
       r.nome                              AS regiao,
       p.situacao,
       p.inicio,
       p.termino,
       p.rodada                            AS rodadas,
       pa.classe_id,
       c.nome                              AS classe,
       pa.vida                             AS vida_final,
       COALESCE(s.jogadas, 0)              AS jogadas,
       COALESCE(s.dano, 0)                 AS dano,
       COALESCE(s.cura, 0)                 AS cura,
       COALESCE(s.bloqueio, 0)             AS bloqueio,
       COALESCE(a.abates, 0)               AS abates,
       pa.resultado
FROM participacao pa
JOIN partida p     ON p.id = pa.partida_id
JOIN regiao r      ON r.id = p.regiao_id
LEFT JOIN classe c ON c.id = pa.classe_id
LEFT JOIN LATERAL (
    SELECT count(*)                                              AS jogadas,
           sum(jg.efeito) FILTER (WHERE ca.categoria = 'ATAQUE')  AS dano,
           sum(jg.efeito) FILTER (WHERE ca.categoria = 'SUPORTE') AS cura,
           sum(jg.efeito) FILTER (WHERE ca.categoria = 'DEFESA')  AS bloqueio
    FROM jogada jg
    JOIN carta ca ON ca.id = jg.carta_id
    WHERE jg.partida_id = pa.partida_id AND jg.jogador_id = pa.jogador_id
) s ON true
LEFT JOIN LATERAL (
    SELECT count(*) AS abates
    FROM inimigo i
    WHERE i.partida_id = pa.partida_id
      AND i.vida_atual = 0
      AND (SELECT jg.jogador_id
           FROM jogada jg
           JOIN carta ca ON ca.id = jg.carta_id
           WHERE jg.partida_id = i.partida_id AND jg.alvo_x = i.x AND jg.alvo_y = i.y
             AND ca.categoria = 'ATAQUE' AND jg.efeito > 0
           ORDER BY jg.realizada_em DESC, jg.id DESC
           LIMIT 1) = pa.jogador_id
) a ON true;

-- Totais. A taxa de vitória conta só partidas encerradas; quem desistiu ou abandonou não venceu,
-- mesmo que o grupo tenha vencido depois (a partida conta como encerrada, sem vitória).
CREATE OR REPLACE VIEW vw_perfil_jogador AS
SELECT j.usuario_id                                                   AS jogador_id,
       j.apelido,
       u.criado_em                                                    AS desde,
       count(pp.partida_id)                                           AS partidas,
       count(*) FILTER (WHERE pp.situacao = 'VITORIA'
                          AND pp.resultado NOT IN ('DESISTIU', 'ABANDONOU')) AS vitorias,
       count(*) FILTER (WHERE pp.situacao = 'DERROTA')                AS derrotas,
       count(*) FILTER (WHERE pp.situacao = 'ABANDONADA')             AS abandonadas,
       count(*) FILTER (WHERE pp.situacao = 'EM_ANDAMENTO')           AS em_andamento,
       COALESCE(round(100.0 * count(*) FILTER (WHERE pp.situacao = 'VITORIA'
                                                 AND pp.resultado NOT IN ('DESISTIU', 'ABANDONOU'))
                / NULLIF(count(*) FILTER (WHERE pp.situacao <> 'EM_ANDAMENTO'), 0), 1), 0)
                                                                      AS taxa_vitoria,
       COALESCE(sum(pp.dano), 0)::integer                             AS dano,
       COALESCE(sum(pp.cura), 0)::integer                             AS cura,
       COALESCE(sum(pp.bloqueio), 0)::integer                         AS bloqueio,
       COALESCE(sum(pp.abates), 0)::integer                           AS abates,
       COALESCE(sum(pp.jogadas), 0)::integer                          AS jogadas,
       COALESCE(max(pp.rodadas), 0)                                   AS maior_rodada
FROM jogador j
JOIN usuario u ON u.id = j.usuario_id
LEFT JOIN vw_perfil_partida pp ON pp.jogador_id = j.usuario_id
GROUP BY j.usuario_id, j.apelido, u.criado_em;

CREATE OR REPLACE VIEW vw_perfil_classe AS
SELECT pa.jogador_id,
       c.id                                             AS classe_id,
       c.nome                                           AS classe,
       count(*)                                         AS partidas,
       count(*) FILTER (WHERE p.situacao = 'VITORIA'
                          AND pa.resultado NOT IN ('DESISTIU', 'ABANDONOU')) AS vitorias
FROM participacao pa
JOIN partida p ON p.id = pa.partida_id
JOIN classe c  ON c.id = pa.classe_id
GROUP BY pa.jogador_id, c.id, c.nome;

COMMIT;
