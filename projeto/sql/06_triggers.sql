SET client_encoding = 'UTF8';  -- files are UTF-8 (avoids WIN1252 errors in psql on Windows)
-- =============================================================================
-- MAPAS — 06_triggers.sql — Seções 7.2 (gatilhos e funções) e 7.3 (verificação)
--
-- Três funções implementam as regras RN10 a RN14, que dependem de outras linhas
-- ou tabelas e, por isso, não podem ser restrições declarativas: o PostgreSQL
-- não aceita subconsultas em CHECK nem implementa CREATE ASSERTION.
--
--   fn_validar_participacao  BEFORE INSERT em participacao      RN10, RN11
--   fn_processar_jogada      BEFORE INSERT em jogada            RN12, RN13
--   fn_verificar_vitoria     AFTER UPDATE OF vida_atual em inimigo  RN14
--
-- As violações são sinalizadas com SQLSTATE 23000 (integrity_constraint_violation),
-- a mesma classe das restrições do DDL, e a mensagem começa pelo número da regra.
-- Assim a aplicação trata todas as violações de regra do mesmo jeito.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- RN10 — uma partida tem no máximo 4 jogadores
-- RN11 — só se entra em partida em andamento, e um jogador não pode estar em
--        duas partidas em andamento ao mesmo tempo
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_validar_participacao() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_situacao   partida.situacao%TYPE;
    v_jogadores  integer;
    v_outra      integer;
BEGIN
    -- As travas (FOR UPDATE) serializam entradas simultâneas: duas pessoas
    -- entrando ao mesmo tempo na mesma partida, ou a mesma pessoa entrando em
    -- duas partidas ao mesmo tempo, não conseguem burlar as contagens abaixo.
    SELECT situacao INTO v_situacao FROM partida WHERE id = NEW.partida_id FOR UPDATE;
    IF NOT FOUND THEN
        RETURN NEW;                       -- a FK de participacao acusa a partida inexistente
    END IF;
    PERFORM 1 FROM jogador WHERE usuario_id = NEW.jogador_id FOR UPDATE;

    IF v_situacao <> 'EM_ANDAMENTO' THEN
        RAISE EXCEPTION 'RN11: a partida % está encerrada (%); só é possível entrar em partida em andamento',
                        NEW.partida_id, v_situacao
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;

    SELECT count(*) INTO v_jogadores FROM participacao WHERE partida_id = NEW.partida_id;
    IF v_jogadores >= 4 THEN
        RAISE EXCEPTION 'RN10: a partida % já tem 4 jogadores', NEW.partida_id
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;

    SELECT p.partida_id INTO v_outra
    FROM participacao p
    JOIN partida pa ON pa.id = p.partida_id
    WHERE p.jogador_id = NEW.jogador_id
      AND pa.situacao = 'EM_ANDAMENTO'
      AND p.partida_id <> NEW.partida_id
    LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'RN11: o jogador % já está na partida % em andamento', NEW.jogador_id, v_outra
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;

    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS trg_participacao_rn10_rn11 ON participacao;
CREATE TRIGGER trg_participacao_rn10_rn11
    BEFORE INSERT ON participacao
    FOR EACH ROW EXECUTE FUNCTION fn_validar_participacao();

-- -----------------------------------------------------------------------------
-- RN12 — só se lança carta que se tem no inventário; cada lançamento consome uma
-- RN13 — partida em andamento, lançador participante e vivo, alvo ao alcance
--        (distância de Manhattan) e alvo compatível com a categoria da carta
-- Se a jogada passa nas validações, a função aplica o efeito e grava em
-- NEW.efeito o valor efetivamente aplicado. Se qualquer validação falha, a
-- exceção desfaz tudo: a carta não é consumida e nada muda no mapa.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_processar_jogada() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_situacao   partida.situacao%TYPE;
    v_lancador   participacao%ROWTYPE;
    v_carta      carta%ROWTYPE;
    v_quantidade inventario.quantidade%TYPE;
    v_distancia  integer;
    v_inimigo    inimigo%ROWTYPE;
    v_alvo       participacao%ROWTYPE;
    v_valor      smallint;
BEGIN
    -- RN13: a partida precisa estar em andamento
    SELECT situacao INTO v_situacao FROM partida WHERE id = NEW.partida_id;
    IF v_situacao IS DISTINCT FROM 'EM_ANDAMENTO' THEN
        RAISE EXCEPTION 'RN13: a partida % não está em andamento', NEW.partida_id
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;

    -- RN13: quem lança participa da partida e está vivo
    SELECT * INTO v_lancador FROM participacao
    WHERE partida_id = NEW.partida_id AND jogador_id = NEW.jogador_id
    FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'RN13: o jogador % não participa da partida %', NEW.jogador_id, NEW.partida_id
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF v_lancador.vida = 0 THEN
        RAISE EXCEPTION 'RN13: o jogador % está abatido (vida 0) e não pode lançar cartas', NEW.jogador_id
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;

    -- RN12: o jogador precisa ter ao menos uma cópia da carta
    SELECT quantidade INTO v_quantidade FROM inventario
    WHERE jogador_id = NEW.jogador_id AND carta_id = NEW.carta_id
    FOR UPDATE;
    IF coalesce(v_quantidade, 0) < 1 THEN
        RAISE EXCEPTION 'RN12: o jogador % não possui a carta % no inventário', NEW.jogador_id, NEW.carta_id
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;

    -- RN13: o alvo precisa estar ao alcance da carta
    SELECT * INTO v_carta FROM carta WHERE id = NEW.carta_id;
    v_distancia := abs(NEW.alvo_x - v_lancador.x) + abs(NEW.alvo_y - v_lancador.y);
    IF v_distancia > v_carta.alcance THEN
        RAISE EXCEPTION 'RN13: o alvo (%, %) está a % tiles, fora do alcance % da carta "%"',
                        NEW.alvo_x, NEW.alvo_y, v_distancia, v_carta.alcance, v_carta.nome
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;

    -- RN13: o que existe na coordenada precisa combinar com a categoria.
    -- Como cada tile tem no máximo um inimigo e um jogador por partida (RN06),
    -- a coordenada identifica o alvo sem ambiguidade.
    IF v_carta.categoria = 'ATAQUE' THEN
        SELECT * INTO v_inimigo FROM inimigo
        WHERE partida_id = NEW.partida_id AND x = NEW.alvo_x AND y = NEW.alvo_y AND vida_atual > 0
        FOR UPDATE;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'RN13: não há inimigo vivo em (%, %) na partida %', NEW.alvo_x, NEW.alvo_y, NEW.partida_id
                  USING ERRCODE = 'integrity_constraint_violation';
        END IF;
        SELECT least(dano, v_inimigo.vida_atual) INTO v_valor FROM carta_ataque WHERE carta_id = NEW.carta_id;
        UPDATE inimigo SET vida_atual = vida_atual - v_valor WHERE id = v_inimigo.id;   -- pode disparar RN14
    ELSE
        SELECT * INTO v_alvo FROM participacao
        WHERE partida_id = NEW.partida_id AND x = NEW.alvo_x AND y = NEW.alvo_y
        FOR UPDATE;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'RN13: não há jogador da partida % em (%, %) para receber a carta de %',
                            NEW.partida_id, NEW.alvo_x, NEW.alvo_y, lower(v_carta.categoria)
                  USING ERRCODE = 'integrity_constraint_violation';
        END IF;
        IF v_carta.categoria = 'DEFESA' THEN
            SELECT bloqueio INTO v_valor FROM carta_defesa WHERE carta_id = NEW.carta_id;
            UPDATE participacao SET escudo = escudo + v_valor
            WHERE partida_id = NEW.partida_id AND jogador_id = v_alvo.jogador_id;
        ELSE
            SELECT least(cura, 100 - v_alvo.vida) INTO v_valor FROM carta_suporte WHERE carta_id = NEW.carta_id;
            UPDATE participacao SET vida = vida + v_valor
            WHERE partida_id = NEW.partida_id AND jogador_id = v_alvo.jogador_id;
        END IF;
    END IF;

    -- RN12: a jogada aceita consome uma cópia da carta
    UPDATE inventario SET quantidade = quantidade - 1
    WHERE jogador_id = NEW.jogador_id AND carta_id = NEW.carta_id;

    NEW.efeito := v_valor;
    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS trg_jogada_rn12_rn13 ON jogada;
CREATE TRIGGER trg_jogada_rn12_rn13
    BEFORE INSERT ON jogada
    FOR EACH ROW EXECUTE FUNCTION fn_processar_jogada();

-- -----------------------------------------------------------------------------
-- RN14 — quando o último inimigo vivo cai, a partida termina em VITORIA
-- A cláusula WHEN faz o gatilho rodar só na transição "vivo → derrotado".
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_verificar_vitoria() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM inimigo
                   WHERE partida_id = NEW.partida_id AND vida_atual > 0) THEN
        UPDATE partida
           SET situacao = 'VITORIA', termino = greatest(now(), inicio)
         WHERE id = NEW.partida_id AND situacao = 'EM_ANDAMENTO';
    END IF;
    RETURN NULL;                          -- gatilho AFTER: o retorno é ignorado
END $$;

DROP TRIGGER IF EXISTS trg_inimigo_vitoria_rn14 ON inimigo;
CREATE TRIGGER trg_inimigo_vitoria_rn14
    AFTER UPDATE OF vida_atual ON inimigo
    FOR EACH ROW
    WHEN (OLD.vida_atual > 0 AND NEW.vida_atual = 0)
    EXECUTE FUNCTION fn_verificar_vitoria();


-- =============================================================================
-- 7.3 — Verificação dos gatilhos
-- Cenário da Figura 1 (partida 1, Pântano): Ana em (10, 10), Bruno em (8, 9),
-- Carla abatida em (11, 14); Goblin com vida 6 em (12, 11); Orc em (14, 13).
-- Partida 2 (Floresta): Fábio em (5, 5) diante do último inimigo vivo, um
-- Slime com vida 3 em (6, 5).
-- Tudo roda numa transação desfeita no final (ROLLBACK).
-- =============================================================================
BEGIN;

CREATE PROCEDURE pg_temp.deve_falhar(p_teste text, p_comando text)
LANGUAGE plpgsql AS $$
BEGIN
    EXECUTE p_comando;
    RAISE EXCEPTION '% FALHOU: o comando deveria ter sido barrado', p_teste;
EXCEPTION
    WHEN integrity_constraint_violation THEN
        RAISE NOTICE '% barrado como esperado [SQLSTATE %] ERROR: %', p_teste, SQLSTATE, SQLERRM;
END $$;

CREATE PROCEDURE pg_temp.deve_passar(p_teste text, p_comando text)
LANGUAGE plpgsql AS $$
DECLARE
    v_linhas bigint;
BEGIN
    EXECUTE p_comando;
    GET DIAGNOSTICS v_linhas = ROW_COUNT;
    RAISE NOTICE '% aceito como esperado (% linha(s))', p_teste, v_linhas;
END $$;

-- ---- RN10: no máximo 4 jogadores -------------------------------------------
-- G01 · RN10 · esperado: ACEITO (Davi é o 4º jogador da partida 1)
CALL pg_temp.deve_passar('G01', $$
    INSERT INTO participacao (partida_id, jogador_id, x, y) VALUES (1, 6, 20, 20) $$);
-- G02 · RN10 · esperado: BARRADO (Eva seria a 5ª)
-- Mensagem do SGBD: [23000]
--   ERROR:  RN10: a partida 1 já tem 4 jogadores
CALL pg_temp.deve_falhar('G02', $$
    INSERT INTO participacao (partida_id, jogador_id, x, y) VALUES (1, 7, 21, 20) $$);

-- ---- RN11: só em partida em andamento, e uma de cada vez --------------------
-- G03 · RN11 · esperado: BARRADO (a partida 3 já terminou)
-- Mensagem do SGBD: [23000]
--   ERROR:  RN11: a partida 3 está encerrada (VITORIA); só é possível entrar em partida em andamento
CALL pg_temp.deve_falhar('G03', $$
    INSERT INTO participacao (partida_id, jogador_id, x, y) VALUES (3, 7, 0, 0) $$);
-- G04 · RN11 · esperado: ACEITO (Eva cria uma partida no Deserto e entra nela)
CALL pg_temp.deve_passar('G04', $$
    WITH nova AS (INSERT INTO partida (regiao_id, criada_por) VALUES (3, 7) RETURNING id)
    INSERT INTO participacao (partida_id, jogador_id, x, y) SELECT id, 7, 0, 0 FROM nova $$);
-- G05 · RN11 · esperado: BARRADO (Fábio já está na partida 2, em andamento)
-- Mensagem do SGBD: [23000]
--   ERROR:  RN11: o jogador 8 já está na partida 2 em andamento
CALL pg_temp.deve_falhar('G05', $$
    INSERT INTO participacao (partida_id, jogador_id, x, y)
    SELECT id, 8, 1, 1 FROM partida WHERE criada_por = 7 AND situacao = 'EM_ANDAMENTO' $$);

-- ---- RN12: posse e consumo da carta ------------------------------------------
-- G06 · RN12 · esperado: BARRADO (Ana não tem o Martelo Sísmico, carta 5)
-- Mensagem do SGBD: [23000]
--   ERROR:  RN12: o jogador 3 não possui a carta 5 no inventário
CALL pg_temp.deve_falhar('G06', $$
    INSERT INTO jogada (partida_id, jogador_id, carta_id, alvo_x, alvo_y) VALUES (1, 3, 5, 12, 11) $$);

-- ---- RN13: partida, lançador, alcance e alvo ---------------------------------
-- G07 · RN13 · esperado: BARRADO (Orc em (14, 13) está a 7 tiles; alcance da Lança é 3)
-- Mensagem do SGBD: [23000]
--   ERROR:  RN13: o alvo (14, 13) está a 7 tiles, fora do alcance 3 da carta "Lança de Gelo"
CALL pg_temp.deve_falhar('G07', $$
    INSERT INTO jogada (partida_id, jogador_id, carta_id, alvo_x, alvo_y) VALUES (1, 3, 1, 14, 13) $$);
-- G08 · RN13 · esperado: BARRADO (tile (11, 10) está vazio)
-- Mensagem do SGBD: [23000]
--   ERROR:  RN13: não há inimigo vivo em (11, 10) na partida 1
CALL pg_temp.deve_falhar('G08', $$
    INSERT INTO jogada (partida_id, jogador_id, carta_id, alvo_x, alvo_y) VALUES (1, 3, 1, 11, 10) $$);
-- G09 · RN13 · esperado: BARRADO (carta de suporte sobre tile sem jogador)
-- Mensagem do SGBD: [23000]
--   ERROR:  RN13: não há jogador da partida 1 em (11, 11) para receber a carta de suporte
CALL pg_temp.deve_falhar('G09', $$
    INSERT INTO jogada (partida_id, jogador_id, carta_id, alvo_x, alvo_y) VALUES (1, 3, 18, 11, 11) $$);
-- G10 · RN13 · esperado: BARRADO (Carla está abatida, vida 0)
-- Mensagem do SGBD: [23000]
--   ERROR:  RN13: o jogador 5 está abatido (vida 0) e não pode lançar cartas
CALL pg_temp.deve_falhar('G10', $$
    INSERT INTO jogada (partida_id, jogador_id, carta_id, alvo_x, alvo_y) VALUES (1, 5, 3, 12, 11) $$);
-- G11 · RN13 · esperado: BARRADO (Ana não participa da partida 2)
-- Mensagem do SGBD: [23000]
--   ERROR:  RN13: o jogador 3 não participa da partida 2
CALL pg_temp.deve_falhar('G11', $$
    INSERT INTO jogada (partida_id, jogador_id, carta_id, alvo_x, alvo_y) VALUES (2, 3, 1, 6, 5) $$);

-- G12 · RN12 + RN13 · esperado: ACEITO — a jogada da Figura 1: Lança de Gelo em (12, 11).
-- Efeitos esperados: Goblin 6 → 2; Lanças de Gelo da Ana 2 → 1; efeito gravado = 4.
CALL pg_temp.deve_passar('G12', $$
    INSERT INTO jogada (partida_id, jogador_id, carta_id, alvo_x, alvo_y) VALUES (1, 3, 1, 12, 11) $$);
SELECT 'G12' AS teste,
       (SELECT vida_atual FROM inimigo WHERE partida_id = 1 AND x = 12 AND y = 11) AS vida_goblin,     -- 2
       (SELECT quantidade FROM inventario WHERE jogador_id = 3 AND carta_id = 1)   AS lancas_da_ana,   -- 1
       (SELECT efeito FROM jogada ORDER BY id DESC LIMIT 1)                        AS efeito_gravado;  -- 4

-- G13 · RN13 · esperado: ACEITO — carta de defesa no próprio tile (alcance 0).
-- Efeito esperado: escudo da Ana 0 → 5.
CALL pg_temp.deve_passar('G13', $$
    INSERT INTO jogada (partida_id, jogador_id, carta_id, alvo_x, alvo_y) VALUES (1, 3, 11, 10, 10) $$);
SELECT 'G13' AS teste,
       (SELECT escudo FROM participacao WHERE partida_id = 1 AND jogador_id = 3) AS escudo_da_ana;  -- 5

-- G14 · RN12 + RN07 · esperado: ACEITO — a última Lança acerta o Goblin com vida 2.
-- O dano aplicado é limitado à vida restante (efeito 2, vida 0); a partida
-- continua em andamento porque Orc e Slime seguem vivos.
CALL pg_temp.deve_passar('G14', $$
    INSERT INTO jogada (partida_id, jogador_id, carta_id, alvo_x, alvo_y) VALUES (1, 3, 1, 12, 11) $$);
SELECT 'G14' AS teste,
       (SELECT vida_atual FROM inimigo WHERE partida_id = 1 AND x = 12 AND y = 11) AS vida_goblin,   -- 0
       (SELECT efeito FROM jogada ORDER BY id DESC LIMIT 1)                        AS efeito_gravado, -- 2
       (SELECT situacao FROM partida WHERE id = 1)                                 AS situacao;       -- EM_ANDAMENTO

-- G15 · RN12 · esperado: BARRADO (a Ana gastou as duas Lanças de Gelo)
-- Mensagem do SGBD: [23000]
--   ERROR:  RN12: o jogador 3 não possui a carta 1 no inventário
CALL pg_temp.deve_falhar('G15', $$
    INSERT INTO jogada (partida_id, jogador_id, carta_id, alvo_x, alvo_y) VALUES (1, 3, 1, 14, 13) $$);

-- ---- RN14: vitória automática ------------------------------------------------
-- G16 · RN14 · esperado: ACEITO — Fábio derrota o último inimigo da partida 2 com o
-- Golpe de Espada (dano 3, alcance 1). A partida passa a VITORIA com término registrado.
CALL pg_temp.deve_passar('G16', $$
    INSERT INTO jogada (partida_id, jogador_id, carta_id, alvo_x, alvo_y) VALUES (2, 8, 3, 6, 5) $$);
SELECT 'G16' AS teste, situacao, termino IS NOT NULL AS termino_registrado
FROM partida WHERE id = 2;                                                       -- VITORIA, true

-- G17 · RN13 · esperado: BARRADO (a partida 2 acabou de ser vencida)
-- Mensagem do SGBD: [23000]
--   ERROR:  RN13: a partida 2 não está em andamento
CALL pg_temp.deve_falhar('G17', $$
    INSERT INTO jogada (partida_id, jogador_id, carta_id, alvo_x, alvo_y) VALUES (2, 8, 17, 5, 5) $$);

ROLLBACK;
