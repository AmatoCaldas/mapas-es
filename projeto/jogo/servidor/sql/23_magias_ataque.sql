SET client_encoding = 'UTF8';  -- files are UTF-8 (avoids WIN1252 errors in psql on Windows)
-- =============================================================================
-- MAPAS v3 — 23_magias_ataque.sql — magias de ataque e terreno (onda 2, pacote Ia)
--
-- A geometria e o dano dos pergaminhos já passam por motor/golpes.py (padrão gravado pelo
-- 22_itens_v3.sql). Aqui entra o que a magia deixa NO MAPA e as travas do banco para isso:
--
--   obstaculo .......... muralha (bloqueia andar e projétil) e fumaça (bloqueia projétil e a visão
--                        no PvPvE; deixa andar), com rodadas que acabam na virada da rodada
--   tile_perigo ........ ganha `magia` e `aplicado_por`: chão em chamas (Bola de Fogo) e gelo
--                        (Lança de Gelo) pegam INIMIGOS (e, no PvPvE, jogadores de OUTRO grupo);
--                        os perigos dos chefes continuam como eram (só jogadores)
--   RN54 ............... muralha só nasce em chão livre: transitável, sem unidade (viva, caída ou
--                        corpo), sem baú, fora da escada e das extrações
--   RN55 ............... obstáculo dura `rodadas` viradas de rodada e some ao trocar de andar (a
--                        escada e o portal nunca ficam tampados para sempre)
--   RN56 ............... chão mágico não fere o grupo de quem lançou (no clássico e na masmorra,
--                        nenhum jogador): quem pisa leva o efeito na hora; quem fica, a cada fase
--   cartas ............. Lança de Gelo e Sopro Gélido mantêm o efeito da v2 (LENTO 2 / CONGELADO 1,
--                        conferidos pelo test_inimigos.py); o gelo no chão é da mecânica
--   teleporte .......... não abre a ferida do sangramento (mapas.teleporte, motor/magias_ataque.py)
--
-- Depois do 22_itens_v3.sql. Tudo numa transação e idempotente (o migrar.py pode reaplicar).
-- =============================================================================

BEGIN;

-- Obstáculos temporários ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS obstaculo (
    partida_id integer    NOT NULL,
    x          smallint   NOT NULL,
    y          smallint   NOT NULL,
    tipo       varchar(7) NOT NULL,
    rodadas    smallint   NOT NULL,              -- quantas viradas de rodada ainda dura (RN55)
    criado_por integer,                          -- jogador que lançou (crédito e PvPvE)
    jogada_id  bigint,
    CONSTRAINT pk_obstaculo PRIMARY KEY (partida_id, x, y, tipo),
    CONSTRAINT fk_obstaculo_partida FOREIGN KEY (partida_id) REFERENCES partida (id) ON DELETE CASCADE,
    CONSTRAINT ck_obstaculo_tipo CHECK (tipo IN ('MURALHA', 'FUMACA')),
    CONSTRAINT ck_obstaculo_coord_rn05 CHECK (x BETWEEN 0 AND 31 AND y BETWEEN 0 AND 31),
    CONSTRAINT ck_obstaculo_rodadas CHECK (rodadas BETWEEN 1 AND 9)
);
CREATE INDEX IF NOT EXISTS idx_obstaculo_partida ON obstaculo (partida_id);

-- Chão mágico em tile_perigo ------------------------------------------------------------------------
ALTER TABLE tile_perigo
    ADD COLUMN IF NOT EXISTS magia        boolean NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS aplicado_por integer;          -- quem lançou: leva o abate da queimadura

-- O tile (x, y) do mapa ATUAL da partida é chão transitável? Clássico e PvPvE: tile da região (o
-- que falta é Grama); masmorra: o andar atual (o que falta é Parede).
CREATE OR REPLACE FUNCTION fn_tile_transitavel(p_partida integer, p_x integer, p_y integer)
RETURNS boolean LANGUAGE sql STABLE AS $$
    SELECT CASE WHEN p.modo = 'MASMORRA' THEN
               coalesce((SELECT te.transitavel FROM andar_tile t JOIN terreno te ON te.id = t.terreno_id
                         WHERE t.partida_id = p.id AND t.numero = p.andar AND t.x = p_x AND t.y = p_y), false)
           ELSE
               coalesce((SELECT te.transitavel FROM tile t JOIN terreno te ON te.id = t.terreno_id
                         WHERE t.regiao_id = p.regiao_id AND t.x = p_x AND t.y = p_y), true)
           END
    FROM partida p WHERE p.id = p_partida
$$;

-- RN54: onde uma muralha pode nascer. Também serve ao motor (filtra os tiles antes de inserir).
CREATE OR REPLACE FUNCTION fn_muralha_cabe(p_partida integer, p_x integer, p_y integer)
RETURNS boolean LANGUAGE sql STABLE AS $$
    SELECT coalesce(fn_tile_transitavel(p_partida, p_x, p_y), false)
       AND NOT EXISTS (SELECT 1 FROM participacao pa
                       WHERE pa.partida_id = p_partida AND pa.resultado = 'EM_JOGO' AND pa.x = p_x AND pa.y = p_y)
       AND NOT EXISTS (SELECT 1 FROM inimigo i JOIN tipo_inimigo t ON t.id = i.tipo_inimigo_id
                       WHERE i.partida_id = p_partida
                         AND p_x BETWEEN i.x AND i.x + t.tamanho - 1 AND p_y BETWEEN i.y AND i.y + t.tamanho - 1)
       AND NOT EXISTS (SELECT 1 FROM bau_mapa b WHERE b.partida_id = p_partida AND b.x = p_x AND b.y = p_y)
       AND NOT EXISTS (SELECT 1 FROM partida p JOIN andar_tile t ON t.partida_id = p.id AND t.numero = p.andar
                       WHERE p.id = p_partida AND p.modo = 'MASMORRA' AND t.x = p_x AND t.y = p_y
                         AND t.terreno_id IN (9, 10))                     -- escada e extração
       AND NOT EXISTS (SELECT 1 FROM extracao_pvpve e WHERE e.partida_id = p_partida AND e.x = p_x AND e.y = p_y)
$$;

CREATE OR REPLACE FUNCTION fn_obstaculo_rn54() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.tipo = 'MURALHA' AND NOT fn_muralha_cabe(NEW.partida_id, NEW.x, NEW.y) THEN
        RAISE EXCEPTION 'RN54: a muralha só nasce em chão livre (o tile (%, %) está ocupado ou não é chão)',
                        NEW.x, NEW.y
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS trg_obstaculo_rn54 ON obstaculo;
CREATE TRIGGER trg_obstaculo_rn54
    BEFORE INSERT OR UPDATE OF x, y, tipo ON obstaculo
    FOR EACH ROW EXECUTE FUNCTION fn_obstaculo_rn54();

-- RN55: a virada da rodada gasta uma rodada de cada obstáculo; o andar novo começa sem nenhum.
CREATE OR REPLACE FUNCTION fn_partida_obstaculos_rn55() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_passaram integer;
BEGIN
    IF NEW.andar IS DISTINCT FROM OLD.andar THEN
        DELETE FROM obstaculo WHERE partida_id = NEW.id;
        RETURN NULL;
    END IF;
    v_passaram := NEW.rodada - OLD.rodada;
    IF v_passaram > 0 THEN
        DELETE FROM obstaculo WHERE partida_id = NEW.id AND rodadas <= v_passaram;
        UPDATE obstaculo SET rodadas = rodadas - v_passaram WHERE partida_id = NEW.id;
    END IF;
    RETURN NULL;
END $$;
DROP TRIGGER IF EXISTS trg_partida_obstaculos_rn55 ON partida;
CREATE TRIGGER trg_partida_obstaculos_rn55
    AFTER UPDATE OF rodada, andar ON partida
    FOR EACH ROW
    WHEN (NEW.rodada IS DISTINCT FROM OLD.rodada OR NEW.andar IS DISTINCT FROM OLD.andar)
    EXECUTE FUNCTION fn_partida_obstaculos_rn55();

-- RN56: o chão mágico pega este jogador? Só no PvPvE, e só quem não é do grupo de quem lançou.
CREATE OR REPLACE FUNCTION fn_perigo_magico_pega(p_partida integer, p_lancador integer, p_grupo integer)
RETURNS boolean LANGUAGE sql STABLE AS $$
    SELECT p.modo = 'PVPVE'
       AND (p_lancador IS NULL
            OR (SELECT pa.grupo FROM participacao pa
                WHERE pa.partida_id = p_partida AND pa.jogador_id = p_lancador) IS DISTINCT FROM p_grupo)
    FROM partida p WHERE p.id = p_partida
$$;

-- Perigo no chão (14_masmorra.sql) + RN56: o perigo do chefe pega quem PISA, como antes; o chão
-- mágico só pega quem a RN56 deixa, e o abate da queimadura vai para quem lançou.
CREATE OR REPLACE FUNCTION fn_participacao_perigo() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.vida = 0 OR NEW.resultado <> 'EM_JOGO' THEN
        RETURN NULL;
    END IF;
    INSERT INTO efeito_ativo (partida_id, alvo_tipo, alvo_id, efeito, rodadas, intensidade, aplicado_por)
    SELECT NEW.partida_id, 'JOGADOR', NEW.jogador_id, tp.efeito, tp.duracao, fn_intensidade_efeito(tp.efeito),
           CASE WHEN tp.magia THEN tp.aplicado_por END
    FROM tile_perigo tp
    WHERE tp.partida_id = NEW.partida_id AND tp.x = NEW.x AND tp.y = NEW.y
      AND (NOT tp.magia OR fn_perigo_magico_pega(NEW.partida_id, tp.aplicado_por, NEW.grupo))
    ON CONFLICT (partida_id, alvo_tipo, alvo_id, efeito) DO UPDATE
        SET rodadas = greatest(efeito_ativo.rodadas, EXCLUDED.rodadas),
            intensidade = greatest(efeito_ativo.intensidade, EXCLUDED.intensidade),
            aplicado_por = coalesce(EXCLUDED.aplicado_por, efeito_ativo.aplicado_por);
    RETURN NULL;
END $$;

-- Inimigo que PISA (anda, é empurrado, investe) no chão mágico pega o efeito na hora.
CREATE OR REPLACE FUNCTION fn_inimigo_perigo_magico() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.vida_atual = 0 THEN
        RETURN NULL;
    END IF;
    INSERT INTO efeito_ativo (partida_id, alvo_tipo, alvo_id, efeito, rodadas, intensidade, aplicado_por)
    SELECT DISTINCT ON (tp.efeito) NEW.partida_id, 'INIMIGO', NEW.id, tp.efeito, tp.duracao,
           fn_intensidade_efeito(tp.efeito), tp.aplicado_por
    FROM tile_perigo tp JOIN tipo_inimigo t ON t.id = NEW.tipo_inimigo_id
    WHERE tp.partida_id = NEW.partida_id AND tp.magia
      AND tp.x BETWEEN NEW.x AND NEW.x + t.tamanho - 1 AND tp.y BETWEEN NEW.y AND NEW.y + t.tamanho - 1
    ORDER BY tp.efeito, tp.duracao DESC
    ON CONFLICT (partida_id, alvo_tipo, alvo_id, efeito) DO UPDATE
        SET rodadas = greatest(efeito_ativo.rodadas, EXCLUDED.rodadas),
            intensidade = greatest(efeito_ativo.intensidade, EXCLUDED.intensidade),
            aplicado_por = coalesce(EXCLUDED.aplicado_por, efeito_ativo.aplicado_por);
    RETURN NULL;
END $$;
DROP TRIGGER IF EXISTS trg_inimigo_perigo_magico ON inimigo;
CREATE TRIGGER trg_inimigo_perigo_magico
    AFTER UPDATE OF x, y ON inimigo
    FOR EACH ROW
    WHEN (NEW.x IS DISTINCT FROM OLD.x OR NEW.y IS DISTINCT FROM OLD.y)
    EXECUTE FUNCTION fn_inimigo_perigo_magico();

-- SANGRAMENTO (13_inimigos.sql): andar abre a ferida — perde intensidade × tiles andados, sem cair
-- abaixo de 1. O teleporte não anda: com mapas.teleporte ligado na transação, não sangra.
CREATE OR REPLACE FUNCTION fn_participacao_sangramento() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_intensidade smallint;
    v_tiles       integer;
BEGIN
    IF NEW.vida = 0 OR (NEW.x = OLD.x AND NEW.y = OLD.y) THEN
        RETURN NEW;
    END IF;
    IF coalesce(current_setting('mapas.teleporte', true), '') = '1' THEN
        RETURN NEW;
    END IF;
    SELECT intensidade INTO v_intensidade FROM efeito_ativo
    WHERE partida_id = NEW.partida_id AND alvo_tipo = 'JOGADOR' AND alvo_id = NEW.jogador_id
      AND efeito = 'SANGRAMENTO';
    IF NOT FOUND THEN
        RETURN NEW;
    END IF;
    v_tiles := greatest(OLD.passos - NEW.passos, abs(NEW.x - OLD.x) + abs(NEW.y - OLD.y));
    NEW.vida := greatest(NEW.vida - v_tiles * v_intensidade, least(NEW.vida, 1));
    RETURN NEW;
END $$;

-- Descrições -----------------------------------------------------------------------------------------
UPDATE carta SET descricao = v.descricao
FROM (VALUES
    ( 1, 'Projétil gelado: para no primeiro, deixa lento e cobre o chão de gelo por 3 rodadas.'),
    ( 2, 'Explode em volta do alvo e deixa o chão em chamas por 2 rodadas.'),
    ( 6, 'Raio que salta para até 2 inimigos próximos. Dobra em quem está molhado (beira d''água, poça, gelo).'),
    ( 8, 'Três pedras caem ao acaso no 3×3 em volta do alvo.'),
    (12, 'Ergue uma parede de 3 tiles num chão livre por 3 rodadas: bloqueia passagem e flechas.'),
    (55, 'Pisca até um tile livre a até 4 de distância. Tchau, goblin!'),
    (58, 'Bate o pé e o chão treme: acerta e empurra 1 tile todos ao redor; bater em algo dói mais.'),
    (61, 'Nuvem cinza por 2 rodadas: ninguém atira através dela e, no Mapa do Chefe, ninguém vê dentro.')
) AS v (id, descricao)
WHERE carta.id = v.id;

COMMIT;
