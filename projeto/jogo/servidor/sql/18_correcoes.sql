SET client_encoding = 'UTF8';  -- files are UTF-8 (avoids WIN1252 errors in psql on Windows)
-- =============================================================================
-- MAPAS v2 — 18_correcoes.sql — correções da revisão da onda 3 (servidor)
--
-- O migrar.py nunca reaplica um arquivo já aplicado: as correções de funções dos scripts 14–16 vêm
-- aqui como CREATE OR REPLACE (vale para banco novo e para banco já migrado). Tudo é idempotente.
--
--   RN11 ............... quem já EXTRAIU ou MORREU numa masmorra/PvPvE em andamento está livre:
--                        pode criar/entrar em outra partida, usar o Mercador e o Acampamento.
--                        A carga histórica (participação sem classe) não prende ninguém. A
--                        mensagem não expõe o id interno do jogador.
--   RN25 (loot) ........ itens garantidos/perdidos de quem sai contam também na MASMORRA
--   RN23 ............... baú longe responde "chegue ao lado" antes de dizer se já foi aberto
--                        (no PvPvE, dizer "já foi aberto" de longe revelava a atividade de rivais)
--   partida.semente .... semente secreta da partida (layout do PvPvE, conteúdo de baú e drops):
--                        não deriva do id público, que aparece no lobby
--   apelido ............ único sem diferenciar maiúsculas (qa_ana × QA_ANA), se o banco já permitir
-- =============================================================================

-- RN11: só participação ainda no mapa (EM_JOGO) e do jogo (com classe) prende o jogador ------------
CREATE OR REPLACE FUNCTION fn_em_partida(p_jogador integer) RETURNS boolean
LANGUAGE sql STABLE AS $$
    SELECT EXISTS (SELECT 1 FROM participacao pa JOIN partida p ON p.id = pa.partida_id
                   WHERE pa.jogador_id = p_jogador AND p.situacao = 'EM_ANDAMENTO'
                     AND pa.resultado = 'EM_JOGO'           -- extraiu/morreu: já está no acampamento
                     AND pa.classe_id IS NOT NULL)          -- a carga histórica não prende ninguém
$$;

CREATE OR REPLACE FUNCTION fn_validar_participacao() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_partida   partida%ROWTYPE;
    v_limite    integer;
    v_jogadores integer;
    v_outra     integer;
BEGIN
    -- as travas serializam entradas simultâneas (mesma partida ou mesma pessoa em duas)
    SELECT * INTO v_partida FROM partida WHERE id = NEW.partida_id FOR UPDATE;
    IF NOT FOUND THEN
        RETURN NEW;                       -- a FK de participacao acusa a partida inexistente
    END IF;
    PERFORM 1 FROM jogador WHERE usuario_id = NEW.jogador_id FOR UPDATE;

    IF v_partida.situacao <> 'EM_ANDAMENTO' THEN
        RAISE EXCEPTION 'RN11: a partida % está encerrada (%); só é possível entrar em partida em andamento',
                        NEW.partida_id, v_partida.situacao
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;

    v_limite := CASE v_partida.modo WHEN 'MASMORRA' THEN 8 WHEN 'PVPVE' THEN 12 ELSE 4 END;
    SELECT count(*) INTO v_jogadores FROM participacao WHERE partida_id = NEW.partida_id;
    IF v_jogadores >= v_limite THEN
        RAISE EXCEPTION 'RN10: a partida % já tem % jogadores', NEW.partida_id, v_limite
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF v_partida.modo = 'MASMORRA' AND v_partida.andar > 1 THEN
        RAISE EXCEPTION 'RN11: a expedição % já desceu do 1º andar; só dá para entrar no começo', NEW.partida_id
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    PERFORM fn_validar_grupo_pvpve(v_partida, NEW);

    SELECT p.partida_id INTO v_outra
    FROM participacao p
    JOIN partida pa ON pa.id = p.partida_id
    WHERE p.jogador_id = NEW.jogador_id
      AND pa.situacao = 'EM_ANDAMENTO'
      AND p.partida_id <> NEW.partida_id
      AND p.resultado = 'EM_JOGO'           -- quem extraiu ou morreu já saiu daquela partida
      AND p.classe_id IS NOT NULL           -- a carga histórica não prende ninguém
    LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'RN11: você já está na partida #% em andamento', v_outra
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END $$;

-- RN25: pilhas garantidas (extraiu) ou deixadas no saco (morreu), na masmorra e no PvPvE ---------
-- Roda antes da troca (o gatilho do 14 move os itens depois). O fim da partida não conta de novo:
-- quando ele roda, o loot de quem saiu já não tem partida_id.
CREATE OR REPLACE FUNCTION fn_participacao_contar_loot_pvpve() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_n integer;
BEGIN
    IF NOT EXISTS (SELECT 1 FROM partida WHERE id = NEW.partida_id AND modo IN ('PVPVE', 'MASMORRA')) THEN
        RETURN NEW;
    END IF;
    SELECT count(*) INTO v_n FROM item
    WHERE partida_id = NEW.partida_id AND jogador_id = NEW.jogador_id
      AND local IN ('MOCHILA', CASE WHEN NEW.resultado = 'EXTRAIU' THEN 'BOLSO' END);
    IF NEW.resultado = 'EXTRAIU' THEN
        NEW.itens_garantidos := least(OLD.itens_garantidos + v_n, 32767);
    ELSE
        NEW.itens_perdidos := least(OLD.itens_perdidos + v_n, 32767);
    END IF;
    RETURN NEW;
END $$;

-- RN23 — baú: a distância vem antes de "já foi aberto" (de longe não se sabe se um rival abriu) --
CREATE OR REPLACE FUNCTION fn_abrir_bau() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_partida partida%ROWTYPE;
    v_jogador participacao%ROWTYPE;
    v_bau     bau_mapa%ROWTYPE;
BEGIN
    SELECT * INTO v_partida FROM partida WHERE id = NEW.partida_id;
    IF v_partida.situacao IS DISTINCT FROM 'EM_ANDAMENTO' THEN
        RAISE EXCEPTION 'RN13: a partida % não está em andamento', NEW.partida_id
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF v_partida.fase <> 'JOGADORES' THEN
        RAISE EXCEPTION 'RN15: agora é a vez dos inimigos; espere a próxima rodada'
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    SELECT * INTO v_jogador FROM participacao
    WHERE partida_id = NEW.partida_id AND jogador_id = NEW.jogador_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'RN13: o jogador % não participa da partida %', NEW.jogador_id, NEW.partida_id
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF v_jogador.vida = 0 THEN
        RAISE EXCEPTION 'RN13: você está abatido e não pode abrir baús'
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    SELECT * INTO v_bau FROM bau_mapa WHERE id = NEW.bau_id FOR UPDATE;
    IF NOT FOUND OR v_bau.partida_id <> NEW.partida_id THEN
        RAISE EXCEPTION 'RN23: esse baú não está nesta partida'
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF abs(v_bau.x - v_jogador.x) + abs(v_bau.y - v_jogador.y) > 1 THEN
        RAISE EXCEPTION 'RN23: chegue ao lado do baú para abri-lo'
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF v_bau.aberto THEN
        RAISE EXCEPTION 'RN23: esse baú já foi aberto'
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF v_jogador.acoes < 1 THEN
        RAISE EXCEPTION 'RN16: você já usou as ações desta rodada'
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    UPDATE bau_mapa SET aberto = true WHERE id = NEW.bau_id;
    UPDATE participacao SET acoes = acoes - 1
    WHERE partida_id = NEW.partida_id AND jogador_id = NEW.jogador_id;
    NEW.rodada := v_partida.rodada;
    RETURN NEW;
END $$;

-- Semente secreta da partida ------------------------------------------------------------------
-- 63 bits do gen_random_uuid() (gerador forte do PostgreSQL 13+). Nunca sai em resposta da API:
-- o motor lê a coluna só para sortear o mapa do PvPvE, o conteúdo dos baús e os drops.
ALTER TABLE partida ADD COLUMN IF NOT EXISTS semente bigint;
ALTER TABLE partida ALTER COLUMN semente
    SET DEFAULT (('x' || translate(gen_random_uuid()::text, '-', ''))::bit(63))::bigint;
UPDATE partida SET semente = (('x' || translate(gen_random_uuid()::text, '-', ''))::bit(63))::bigint
WHERE semente IS NULL AND situacao = 'EM_ANDAMENTO';

-- Apelido único sem diferenciar maiúsculas ------------------------------------------------------
-- Só cria o índice se o banco ainda não tem colisão (senão a migração travaria o deploy); o
-- cadastro (motor/contas.py) recusa a colisão de qualquer jeito.
DO $$
BEGIN
    IF to_regclass('uq_jogador_apelido_ci') IS NULL THEN
        IF EXISTS (SELECT 1 FROM jogador GROUP BY lower(apelido) HAVING count(*) > 1) THEN
            RAISE NOTICE 'apelidos que só diferem em maiúsculas já existem: uq_jogador_apelido_ci não foi criado';
        ELSE
            CREATE UNIQUE INDEX uq_jogador_apelido_ci ON jogador (lower(apelido));
        END IF;
    END IF;
END $$;
