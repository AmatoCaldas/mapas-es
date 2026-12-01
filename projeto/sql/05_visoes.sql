SET client_encoding = 'UTF8';  -- files are UTF-8 (avoids WIN1252 errors in psql on Windows)
-- =============================================================================
-- MAPAS — 05_visoes.sql — Seção 7.1: visões
--
--   vw_inventario_jogador   ator: jogador (tela de lançar carta)      não atualizável
--   vw_estatistica_carta    ator: administrador (balanceamento)       não atualizável
--   vw_partida_aberta       ator: jogador/servidor (lista de partidas) atualizável
--
-- No PostgreSQL uma visão é automaticamente atualizável quando tem uma única
-- tabela no FROM e não usa agregação, DISTINCT, GROUP BY, HAVING, LIMIT,
-- UNION/INTERSECT/EXCEPT nem funções de janela no nível superior.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Visão 1 — Inventário legível do jogador (RF10)
-- Junta jogador, inventário, carta e a subclasse da carta para entregar, numa
-- linha, o que a tela precisa: nome, categoria, valor do efeito, alcance e
-- quantidade. O valor vem da subclasse certa (dano, bloqueio ou cura) sem que a
-- aplicação precise conhecer a generalização.
-- Não atualizável: tem cinco tabelas no FROM. Faz sentido que não seja: o
-- inventário só muda por jogadas e coletas, que passam pelos gatilhos.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_inventario_jogador AS
SELECT j.usuario_id                               AS jogador_id,
       j.apelido,
       c.id                                       AS carta_id,
       c.nome                                     AS carta,
       c.categoria,
       COALESCE(ca.dano, cd.bloqueio, cs.cura)    AS valor,
       CASE c.categoria WHEN 'ATAQUE' THEN 'dano'
                        WHEN 'DEFESA' THEN 'bloqueio'
                        ELSE 'cura' END           AS efeito,
       c.alcance,
       i.quantidade
FROM jogador j
JOIN inventario i          ON i.jogador_id = j.usuario_id
JOIN carta c               ON c.id = i.carta_id
LEFT JOIN carta_ataque ca  ON ca.carta_id = c.id
LEFT JOIN carta_defesa cd  ON cd.carta_id = c.id
LEFT JOIN carta_suporte cs ON cs.carta_id = c.id
WHERE i.quantidade > 0;

-- -----------------------------------------------------------------------------
-- Visão 2 — Estatísticas de uso de cada carta (RF12)
-- Para o administrador decidir rebalanceamentos: quantas vezes cada carta foi
-- usada, por quantos jogadores, qual o efeito médio realmente aplicado e que
-- fatia do total de jogadas ela representa.
-- Não atualizável: usa GROUP BY e agregações; uma linha da visão resume
-- milhares de jogadas e não corresponde a nenhuma linha de tabela.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_estatistica_carta AS
SELECT c.id                                        AS carta_id,
       c.nome                                      AS carta,
       c.categoria,
       COALESCE(ca.dano, cd.bloqueio, cs.cura)     AS valor_cadastrado,
       count(jg.id)                                AS usos,
       count(DISTINCT jg.jogador_id)               AS jogadores_distintos,
       round(avg(jg.efeito), 2)                    AS efeito_medio,
       round(100.0 * count(jg.id) / sum(count(jg.id)) OVER (), 2) AS fatia_das_jogadas_pct
FROM carta c
LEFT JOIN jogada jg        ON jg.carta_id = c.id
LEFT JOIN carta_ataque ca  ON ca.carta_id = c.id
LEFT JOIN carta_defesa cd  ON cd.carta_id = c.id
LEFT JOIN carta_suporte cs ON cs.carta_id = c.id
GROUP BY c.id, c.nome, c.categoria, ca.dano, cd.bloqueio, cs.cura;

-- -----------------------------------------------------------------------------
-- Visão 3 — Partidas em andamento (RF06)
-- O que a tela de "entrar em partida" e o servidor precisam enxergar: só as
-- partidas que ainda aceitam ações.
-- Atualizável: uma única tabela no FROM, sem agregação. WITH CHECK OPTION
-- impede que, por meio da visão, uma partida seja posta fora do filtro — por
-- exemplo, marcada como VITORIA. O encerramento fica a cargo do gatilho de
-- RN14 (vitória) ou do servidor, direto na tabela.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_partida_aberta AS
SELECT id, regiao_id, criada_por, situacao, inicio, termino
FROM partida
WHERE situacao = 'EM_ANDAMENTO'
WITH CHECK OPTION;


-- =============================================================================
-- Uso das visões e demonstração da (não) atualização
-- =============================================================================
-- Inventário da Ana, como a tela de lançar carta mostra
SELECT carta, categoria, valor, efeito, alcance, quantidade
FROM vw_inventario_jogador WHERE apelido = 'ana' ORDER BY categoria, carta;

-- As cinco cartas mais usadas
SELECT carta, categoria, valor_cadastrado, usos, efeito_medio, fatia_das_jogadas_pct
FROM vw_estatistica_carta ORDER BY usos DESC LIMIT 5;

-- Partidas abertas na Tundra
SELECT id, regiao_id, criada_por, inicio FROM vw_partida_aberta WHERE regiao_id = 4 ORDER BY id;

BEGIN;
-- Atualização aceita pela visão 3: o servidor corrige o horário de início
UPDATE vw_partida_aberta SET inicio = inicio - interval '1 minute' WHERE id = 1;

-- Atualização barrada pela visão 3 (WITH CHECK OPTION): encerrar pela visão.
-- A linha nova respeita o RN08 (tem término), mas sairia do filtro da visão.
-- ERROR:  new row violates check option for view "vw_partida_aberta"
DO $$
BEGIN
    UPDATE vw_partida_aberta SET situacao = 'ABANDONADA', termino = now() WHERE id = 1;
    RAISE EXCEPTION 'deveria ter sido barrado';
EXCEPTION WHEN with_check_option_violation THEN
    RAISE NOTICE 'vw_partida_aberta barrou: %', SQLERRM;
END $$;

-- Atualização impossível na visão 1 (junção de várias tabelas)
-- ERROR:  cannot update view "vw_inventario_jogador"
DO $$
BEGIN
    UPDATE vw_inventario_jogador SET quantidade = 99 WHERE apelido = 'ana';
    RAISE EXCEPTION 'deveria ter sido barrado';
EXCEPTION WHEN feature_not_supported OR object_not_in_prerequisite_state THEN
    RAISE NOTICE 'vw_inventario_jogador não é atualizável: %', SQLERRM;
END $$;
ROLLBACK;
