SET client_encoding = 'UTF8';  -- files are UTF-8 (avoids WIN1252 errors in psql on Windows)
-- =============================================================================
-- MAPAS v3 — 24_magias_suporte.sql — suporte, invocação e amuletos (onda 2, pacote Ib)
--
-- A mecânica de cada carta mora em motor/magias_suporte.py (e motor/aliados.py para os
-- invocados); aqui fica o que o banco precisa arbitrar:
--
--   RN57 ....... passivo de amuleto: só vale na MOCHILA e o mesmo amuleto não soma duas vezes
--                (fn_bonus_amuletos). Vida máxima (+15) e passos (+1) entram na participação;
--                a cura (+3) na base da jogada; o alcance (+1) em PROJETIL/PERFURANTE na RN13
--   RN58 ....... invocado (Lobo Espiritual): 1 por jogador, tile livre (sem jogador, inimigo vivo
--                ou outro invocado), vida entre 0 e a máxima
--   RN59 ....... buffs: magia de suporte sem cura não cura (o bônus do Clérigo não levanta caído
--                com Revelar); Poção de Força soma +3 no golpe; Óleo de Fogo gasta 1 carga por
--                ataque e queima quem foi atingido
--   RN60 ....... Espelho (REFLETIR): o próximo projétil/magia de dano de outro jogador volta para
--                quem lançou (o alvo não leva nada); fica registrado em `reflexo`
--   Antídoto ... limpa só os efeitos ruins (não apaga Força, Velocidade, Espelho…)
--   RN16 ....... até 3 ações (ACELERADO dá +1 na rodada seguinte); passos até 12
--
-- (RN57–RN60 aqui; RN54–RN56 são do 23_magias_ataque.sql: muralha, obstáculos, chão mágico.)
--
-- Troca (CREATE OR REPLACE, todos os ramos preservados) fn_processar_jogada e fn_jogada_alvo_rn51
-- (alcance do amuleto), fn_golpe_no_jogador (espelho e antídoto) e fn_jogada_efeito (antídoto),
-- todas do 21_golpes.sql. Depois do 23. Idempotente e numa transação.
-- =============================================================================

BEGIN;

-- Turno: ACELERADO dá a 3ª ação; vento + acelerado + Batedor passam de 8 passos --------------------
ALTER TABLE participacao
    DROP CONSTRAINT IF EXISTS ck_participacao_acoes_rn16,
    DROP CONSTRAINT IF EXISTS ck_participacao_passos;
ALTER TABLE participacao
    ADD CONSTRAINT ck_participacao_acoes_rn16 CHECK (acoes BETWEEN 0 AND 3),
    ADD CONSTRAINT ck_participacao_passos CHECK (passos BETWEEN 0 AND 12);

-- quanto de vida máxima veio de amuleto (para tirar quando ele sai da mochila) e até que rodada
-- o Pergaminho de Revelar dá +3 de visão no PvPvE
ALTER TABLE participacao
    ADD COLUMN IF NOT EXISTS bonus_vida      smallint NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS visao_extra_ate smallint;
ALTER TABLE participacao DROP CONSTRAINT IF EXISTS ck_participacao_bonus_vida;
ALTER TABLE participacao ADD CONSTRAINT ck_participacao_bonus_vida CHECK (bonus_vida BETWEEN 0 AND 100);

-- RN57: passivo dos amuletos ---------------------------------------------------------------------
-- Soma por jogador dos amuletos DIFERENTES na mochila (dois Amuletos do Vento valem um).
CREATE OR REPLACE FUNCTION fn_bonus_amuletos(p_jogador integer) RETURNS jsonb
LANGUAGE sql STABLE AS $$
    SELECT jsonb_build_object(
        'passos',   coalesce(sum((a.bonus ->> 'passos')::integer), 0),
        'vida_max', coalesce(sum((a.bonus ->> 'vida_max')::integer), 0),
        'cura',     coalesce(sum((a.bonus ->> 'cura')::integer), 0),
        'alcance',  coalesce(sum((a.bonus ->> 'alcance')::integer), 0),
        'sorte',    coalesce(sum((a.bonus ->> 'sorte')::integer), 0))
    FROM (SELECT DISTINCT c.id, c.bonus FROM item i JOIN carta c ON c.id = i.carta_id
          WHERE i.jogador_id = p_jogador AND i.local = 'MOCHILA' AND c.tipo_item = 'AMULETO') a
$$;

CREATE OR REPLACE FUNCTION fn_bonus_amuleto(p_jogador integer, p_chave text) RETURNS integer
LANGUAGE sql STABLE AS $$
    SELECT coalesce((fn_bonus_amuletos(p_jogador) ->> p_chave)::integer, 0)
$$;

-- Alcance a mais (Pedra do Caçador) só em quem atira em linha
CREATE OR REPLACE FUNCTION fn_bonus_alcance(p_jogador integer, p_padrao varchar) RETURNS integer
LANGUAGE sql STABLE AS $$
    SELECT CASE WHEN p_padrao IN ('PROJETIL', 'PERFURANTE') THEN fn_bonus_amuleto(p_jogador, 'alcance') ELSE 0 END
$$;

-- Entrar na partida: vida máxima e passos com os amuletos. Nome > "trg_participacao_rn31_nivel",
-- que acabou de pôr a vida máxima do nível (e a vida cheia).
CREATE OR REPLACE FUNCTION fn_participacao_amuletos() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_bonus jsonb;
    v_vida  integer;
BEGIN
    IF NEW.classe_id IS NULL THEN
        RETURN NEW;
    END IF;
    v_bonus := fn_bonus_amuletos(NEW.jogador_id);
    v_vida := least((v_bonus ->> 'vida_max')::integer, 100);
    IF v_vida > 0 THEN
        IF NEW.vida = NEW.vida_max THEN                 -- entrou cheio: continua cheio
            NEW.vida := NEW.vida_max + v_vida;
        END IF;
        NEW.vida_max := NEW.vida_max + v_vida;
        NEW.bonus_vida := v_vida;
    END IF;
    NEW.passos := least(NEW.passos + (v_bonus ->> 'passos')::integer, 12);
    RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS trg_participacao_rn54_amuletos ON participacao;
CREATE TRIGGER trg_participacao_rn54_amuletos
    BEFORE INSERT ON participacao
    FOR EACH ROW EXECUTE FUNCTION fn_participacao_amuletos();

-- Amuleto entrou ou saiu da mochila no meio da partida: a vida máxima acompanha. Ganhar não cura
-- (senão passar o anel de mão em mão viraria poção infinita); perder corta a vida no máximo novo.
CREATE OR REPLACE FUNCTION fn_amuleto_vida_max(p_jogador integer) RETURNS void
LANGUAGE plpgsql AS $$
DECLARE
    v_bonus integer;
BEGIN
    IF p_jogador IS NULL THEN
        RETURN;
    END IF;
    v_bonus := least(fn_bonus_amuleto(p_jogador, 'vida_max'), 100);
    UPDATE participacao pa
       SET vida_max   = pa.vida_max - pa.bonus_vida + v_bonus,
           vida       = least(pa.vida, pa.vida_max - pa.bonus_vida + v_bonus),
           bonus_vida = v_bonus
      FROM partida p
     WHERE p.id = pa.partida_id AND p.situacao = 'EM_ANDAMENTO'
       AND pa.jogador_id = p_jogador AND pa.resultado = 'EM_JOGO' AND pa.classe_id IS NOT NULL
       AND pa.bonus_vida <> v_bonus;
END $$;

CREATE OR REPLACE FUNCTION fn_item_amuleto() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_carta integer := CASE WHEN TG_OP = 'DELETE' THEN OLD.carta_id ELSE NEW.carta_id END;
BEGIN
    IF NOT EXISTS (SELECT 1 FROM carta WHERE id = v_carta AND tipo_item = 'AMULETO') THEN
        RETURN NULL;
    END IF;
    IF TG_OP <> 'INSERT' THEN
        PERFORM fn_amuleto_vida_max(OLD.jogador_id);
    END IF;
    IF TG_OP <> 'DELETE' AND (TG_OP = 'INSERT' OR NEW.jogador_id IS DISTINCT FROM OLD.jogador_id) THEN
        PERFORM fn_amuleto_vida_max(NEW.jogador_id);
    END IF;
    RETURN NULL;
END $$;
DROP TRIGGER IF EXISTS trg_item_rn54_amuleto_ins ON item;
CREATE TRIGGER trg_item_rn54_amuleto_ins
    AFTER INSERT ON item
    FOR EACH ROW EXECUTE FUNCTION fn_item_amuleto();
DROP TRIGGER IF EXISTS trg_item_rn54_amuleto_upd ON item;
CREATE TRIGGER trg_item_rn54_amuleto_upd
    AFTER UPDATE OF local, jogador_id ON item
    FOR EACH ROW
    WHEN (OLD.local IS DISTINCT FROM NEW.local OR OLD.jogador_id IS DISTINCT FROM NEW.jogador_id)
    EXECUTE FUNCTION fn_item_amuleto();
DROP TRIGGER IF EXISTS trg_item_rn54_amuleto_del ON item;
CREATE TRIGGER trg_item_rn54_amuleto_del
    AFTER DELETE ON item
    FOR EACH ROW EXECUTE FUNCTION fn_item_amuleto();

-- RN58: invocados ---------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS invocado (
    id          integer     GENERATED BY DEFAULT AS IDENTITY,
    partida_id  integer     NOT NULL,
    dono_id     integer     NOT NULL,
    grupo       smallint,                          -- PvPvE: o grupo do dono
    andar       smallint,                          -- masmorra: o andar onde nasceu (descer o deixa para trás)
    tipo        varchar(20) NOT NULL,
    sprite      varchar(40) NOT NULL,
    x           smallint    NOT NULL,
    y           smallint    NOT NULL,
    vida        smallint    NOT NULL,
    vida_maxima smallint    NOT NULL,
    dano        smallint    NOT NULL,
    passos      smallint    NOT NULL DEFAULT 4,
    rodadas     smallint    NOT NULL,              -- fases dos inimigos que ainda vai lutar
    CONSTRAINT pk_invocado PRIMARY KEY (id),
    CONSTRAINT fk_invocado_partida FOREIGN KEY (partida_id) REFERENCES partida (id) ON DELETE CASCADE,
    CONSTRAINT ck_invocado_tipo CHECK (tipo IN ('LOBO_ESPIRITUAL')),
    CONSTRAINT ck_invocado_coord CHECK (x BETWEEN 0 AND 31 AND y BETWEEN 0 AND 31),
    CONSTRAINT ck_invocado_vida CHECK (vida_maxima BETWEEN 1 AND 99 AND vida BETWEEN 0 AND vida_maxima),
    CONSTRAINT ck_invocado_numeros CHECK (dano BETWEEN 0 AND 30 AND passos BETWEEN 0 AND 8 AND rodadas BETWEEN 0 AND 9)
);
-- 1 por jogador na partida: invocar outro com um em campo é recusado (a carta não é gasta)
CREATE UNIQUE INDEX IF NOT EXISTS uq_invocado_dono ON invocado (partida_id, dono_id);
CREATE UNIQUE INDEX IF NOT EXISTS uq_invocado_tile ON invocado (partida_id, coalesce(andar, 0), x, y);

CREATE OR REPLACE FUNCTION fn_invocado_rn55() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' AND EXISTS (SELECT 1 FROM invocado WHERE partida_id = NEW.partida_id AND dono_id = NEW.dono_id) THEN
        RAISE EXCEPTION 'RN58: você já tem um invocado em campo'
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF EXISTS (SELECT 1 FROM participacao WHERE partida_id = NEW.partida_id AND resultado = 'EM_JOGO'
                                            AND (x, y) = (NEW.x, NEW.y))
       OR EXISTS (SELECT 1 FROM inimigo i JOIN tipo_inimigo t ON t.id = i.tipo_inimigo_id
                  WHERE i.partida_id = NEW.partida_id AND i.vida_atual > 0
                    AND NEW.x BETWEEN i.x AND i.x + t.tamanho - 1 AND NEW.y BETWEEN i.y AND i.y + t.tamanho - 1) THEN
        RAISE EXCEPTION 'RN58: o tile (%, %) está ocupado', NEW.x, NEW.y
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS trg_invocado_rn55 ON invocado;
CREATE TRIGGER trg_invocado_rn55
    BEFORE INSERT OR UPDATE OF x, y ON invocado
    FOR EACH ROW EXECUTE FUNCTION fn_invocado_rn55();

-- RN58: o invocado sai junto com o dono (desistiu, extraiu, morreu, abandonou): sem isso o lobo
-- seguia no mapa, ocupando o tile e lutando, com os abates creditados a quem já tinha ido embora.
CREATE OR REPLACE FUNCTION fn_participacao_leva_invocado() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    DELETE FROM invocado WHERE partida_id = NEW.partida_id AND dono_id = NEW.jogador_id;
    RETURN NULL;
END $$;
DROP TRIGGER IF EXISTS trg_participacao_leva_invocado ON participacao;
CREATE TRIGGER trg_participacao_leva_invocado
    AFTER UPDATE OF resultado ON participacao
    FOR EACH ROW
    WHEN (OLD.resultado = 'EM_JOGO' AND NEW.resultado <> 'EM_JOGO')
    EXECUTE FUNCTION fn_participacao_leva_invocado();

-- RN54 (23_magias_ataque.sql) + o invocado: a muralha também não nasce em cima do lobo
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
       AND NOT EXISTS (SELECT 1 FROM invocado v JOIN partida p ON p.id = v.partida_id
                       WHERE v.partida_id = p_partida AND v.vida > 0 AND v.x = p_x AND v.y = p_y
                         AND (p.modo <> 'MASMORRA' OR v.andar IS NOT DISTINCT FROM p.andar))
$$;

-- RN60: o que o Espelho devolveu (a mensagem `jogada` lê daqui) -------------------------------------
CREATE TABLE IF NOT EXISTS reflexo (
    jogada_id   bigint   NOT NULL,
    refletor_id integer  NOT NULL,                 -- quem tinha o Espelho
    autor_id    integer  NOT NULL,                 -- quem lançou e levou de volta
    dano        smallint NOT NULL,                 -- o que entrou de fato (vida)
    CONSTRAINT pk_reflexo PRIMARY KEY (jogada_id, refletor_id),
    CONSTRAINT fk_reflexo_jogada FOREIGN KEY (jogada_id) REFERENCES jogada (id) ON DELETE CASCADE,
    CONSTRAINT ck_reflexo_dano CHECK (dano >= 0)
);

-- Efeitos: quais são ruins (Bênção e Antídoto tiram só esses) e quais vivem de carga -------------
-- intensidade (13_inimigos.sql) + FORTE guarda o dano a mais (efeitos.INTENSIDADE espelha)
CREATE OR REPLACE FUNCTION fn_intensidade_efeito(p_efeito varchar) RETURNS smallint
LANGUAGE sql IMMUTABLE AS $$
    SELECT (CASE p_efeito WHEN 'VENENO' THEN 2 WHEN 'QUEIMADURA' THEN 3 WHEN 'LENTO' THEN 2
                          WHEN 'SANGRAMENTO' THEN 1 WHEN 'FORTE' THEN 3 ELSE 1 END)::smallint
$$;

CREATE OR REPLACE FUNCTION fn_efeito_negativo(p_efeito varchar) RETURNS boolean
LANGUAGE sql IMMUTABLE AS $$
    SELECT p_efeito IN ('VENENO', 'QUEIMADURA', 'LENTO', 'CONGELADO', 'ATORDOADO', 'SANGRAMENTO', 'PRESO', 'MOLHADO')
$$;

CREATE OR REPLACE FUNCTION fn_tem_efeito(p_partida integer, p_tipo varchar, p_alvo integer, p_efeito varchar)
RETURNS boolean LANGUAGE sql STABLE AS $$
    SELECT EXISTS (SELECT 1 FROM efeito_ativo WHERE partida_id = p_partida AND alvo_tipo = p_tipo
                                               AND alvo_id = p_alvo AND efeito = p_efeito)
$$;

-- Gasta 1 carga (REFLETIR, ARMA_FOGO): devolve true se havia
CREATE OR REPLACE FUNCTION fn_gastar_carga(p_partida integer, p_tipo varchar, p_alvo integer, p_efeito varchar)
RETURNS boolean LANGUAGE plpgsql AS $$
DECLARE
    v_rodadas smallint;
BEGIN
    SELECT rodadas INTO v_rodadas FROM efeito_ativo
    WHERE partida_id = p_partida AND alvo_tipo = p_tipo AND alvo_id = p_alvo AND efeito = p_efeito FOR UPDATE;
    IF NOT FOUND THEN
        RETURN false;
    END IF;
    IF v_rodadas <= 1 THEN
        DELETE FROM efeito_ativo WHERE partida_id = p_partida AND alvo_tipo = p_tipo AND alvo_id = p_alvo AND efeito = p_efeito;
    ELSE
        UPDATE efeito_ativo SET rodadas = rodadas - 1
        WHERE partida_id = p_partida AND alvo_tipo = p_tipo AND alvo_id = p_alvo AND efeito = p_efeito;
    END IF;
    RETURN true;
END $$;

-- RN59: a base do golpe com os buffs de quem lança ----------------------------------------------------
-- Nome > "trg_jogada_rn12_rn13_vida_max": roda depois do processamento, que acabou de pôr NEW.base
-- (golpe com padrão) ou de aplicar a cura da v2.
CREATE OR REPLACE FUNCTION fn_jogada_buffs() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    c_forte  CONSTANT integer := 3;        -- Poção de Força: +3 de dano (magias_suporte.BONUS_FORTE)
    v_carta  carta%ROWTYPE;
    v_cura   integer;
BEGIN
    PERFORM set_config('mapas.arma_fogo', '', true);
    IF NEW.base IS NULL THEN               -- jogada da v2 (sem padrão): a cura já entrou
        NEW.efeito := least(NEW.efeito + fn_cura_amuleto_v2(NEW), 32767);
        RETURN NEW;
    END IF;
    SELECT * INTO v_carta FROM carta WHERE id = NEW.carta_id;
    IF v_carta.categoria = 'ATAQUE' THEN
        IF fn_tem_efeito(NEW.partida_id, 'JOGADOR', NEW.jogador_id, 'FORTE') THEN
            NEW.base := least(NEW.base + c_forte, 32767);
        END IF;
        IF fn_gastar_carga(NEW.partida_id, 'JOGADOR', NEW.jogador_id, 'ARMA_FOGO') THEN
            PERFORM set_config('mapas.arma_fogo', NEW.id::text, true);
        END IF;
    ELSIF v_carta.categoria = 'SUPORTE' THEN
        SELECT cura INTO v_cura FROM carta_suporte WHERE carta_id = v_carta.id;
        IF coalesce(v_cura, 0) = 0 THEN
            NEW.base := 0;                 -- magia de suporte sem cura não cura (nem com o Clérigo)
        ELSE
            NEW.base := least(NEW.base + fn_bonus_amuleto(NEW.jogador_id, 'cura'), 32767);
        END IF;
    END IF;
    RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS trg_jogada_rn56_buffs ON jogada;
CREATE TRIGGER trg_jogada_rn56_buffs
    BEFORE INSERT ON jogada
    FOR EACH ROW EXECUTE FUNCTION fn_jogada_buffs();

-- Cura da v2 (consumível sem padrão: Chá, Orvalho, ervas, Poção Grande): a cura já entrou no
-- processamento; o Amuleto do Curandeiro soma em quem a área pegou e ainda não está cheio.
CREATE OR REPLACE FUNCTION fn_cura_amuleto_v2(p_jogada jogada) RETURNS integer
LANGUAGE plpgsql AS $$
DECLARE
    v_carta  carta%ROWTYPE;
    v_bonus  integer;
    v_pvp    boolean;
    v_grupo  smallint;
    v_total  integer := 0;
    v_ganho  integer;
    r        record;
BEGIN
    SELECT * INTO v_carta FROM carta WHERE id = p_jogada.carta_id;
    IF v_carta.categoria IS DISTINCT FROM 'SUPORTE' OR coalesce(p_jogada.efeito, 0) <= 0 THEN
        RETURN 0;
    END IF;
    v_bonus := fn_bonus_amuleto(p_jogada.jogador_id, 'cura');
    IF v_bonus <= 0 THEN
        RETURN 0;
    END IF;
    SELECT modo = 'PVPVE' INTO v_pvp FROM partida WHERE id = p_jogada.partida_id;
    SELECT grupo INTO v_grupo FROM participacao WHERE partida_id = p_jogada.partida_id AND jogador_id = p_jogada.jogador_id;
    FOR r IN SELECT pa.jogador_id, pa.vida, pa.vida_max FROM participacao pa
             WHERE pa.partida_id = p_jogada.partida_id AND pa.vida > 0 AND pa.vida < pa.vida_max
               AND abs(pa.x - p_jogada.alvo_x) + abs(pa.y - p_jogada.alvo_y) <= v_carta.area
               AND (NOT v_pvp OR (pa.grupo = v_grupo AND pa.resultado = 'EM_JOGO'))
             ORDER BY pa.jogador_id FOR UPDATE OF pa LOOP
        v_ganho := least(v_bonus, r.vida_max - r.vida);
        UPDATE participacao SET vida = vida + v_ganho
        WHERE partida_id = p_jogada.partida_id AND jogador_id = r.jogador_id;
        v_total := v_total + v_ganho;
    END LOOP;
    RETURN v_total;
END $$;
DROP TRIGGER IF EXISTS trg_jogada_rn56_cura_amuleto ON jogada;
DROP FUNCTION IF EXISTS fn_jogada_cura_amuleto();

-- Óleo de Fogo: o ataque que gastou a carga queima todo mundo que ele feriu
CREATE OR REPLACE FUNCTION fn_jogada_alvo_arma_fogo() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    c_duracao CONSTANT smallint := 2;
    v_jogada  jogada%ROWTYPE;
    v_vivo    boolean;
BEGIN
    IF coalesce(current_setting('mapas.arma_fogo', true), '') IS DISTINCT FROM NEW.jogada_id::text
       OR NEW.efeito <= 0 THEN
        RETURN NULL;
    END IF;
    SELECT * INTO v_jogada FROM jogada WHERE id = NEW.jogada_id;
    IF NEW.alvo_tipo = 'INIMIGO' THEN
        SELECT vida_atual > 0 INTO v_vivo FROM inimigo WHERE id = NEW.alvo_id;
    ELSE
        SELECT vida > 0 INTO v_vivo FROM participacao WHERE partida_id = v_jogada.partida_id AND jogador_id = NEW.alvo_id;
    END IF;
    IF NOT coalesce(v_vivo, false) THEN
        RETURN NULL;
    END IF;
    INSERT INTO efeito_ativo (partida_id, alvo_tipo, alvo_id, efeito, rodadas, intensidade, aplicado_por)
    VALUES (v_jogada.partida_id, NEW.alvo_tipo, NEW.alvo_id, 'QUEIMADURA', c_duracao,
            fn_intensidade_efeito('QUEIMADURA'), v_jogada.jogador_id)
    ON CONFLICT (partida_id, alvo_tipo, alvo_id, efeito) DO UPDATE
        SET rodadas = greatest(efeito_ativo.rodadas, EXCLUDED.rodadas),
            intensidade = greatest(efeito_ativo.intensidade, EXCLUDED.intensidade),
            aplicado_por = EXCLUDED.aplicado_por;
    RETURN NULL;
END $$;
DROP TRIGGER IF EXISTS trg_jogada_alvo_rn56_arma_fogo ON jogada_alvo;
CREATE TRIGGER trg_jogada_alvo_rn56_arma_fogo
    AFTER INSERT ON jogada_alvo
    FOR EACH ROW EXECUTE FUNCTION fn_jogada_alvo_arma_fogo();

-- RN60: Espelho ------------------------------------------------------------------------------------
-- Projétil (linha, ricochete, corrente) ou consumível de ataque (magia, bomba, adagas) é refletível.
CREATE OR REPLACE FUNCTION fn_golpe_refletivel(p_carta integer) RETURNS boolean
LANGUAGE sql STABLE AS $$
    SELECT coalesce((SELECT c.padrao IN ('PROJETIL', 'PERFURANTE', 'RICOCHETE', 'CORRENTE')
                            OR (c.tipo_item = 'CONSUMIVEL' AND c.categoria = 'ATAQUE')
                     FROM carta c WHERE c.id = p_carta), false)
$$;

-- O golpe volta inteiro (com o PvP ×2) para quem lançou: escudo antes da vida; se derrubar, o abate
-- é de quem refletiu.
CREATE OR REPLACE FUNCTION fn_refletir_golpe(p_jogada jogada, p_refletor integer, p_dano integer) RETURNS void
LANGUAGE plpgsql AS $$
DECLARE
    v_refletor participacao%ROWTYPE;
    v_antes    integer;
    v_depois   integer;
BEGIN
    SELECT * INTO v_refletor FROM participacao WHERE partida_id = p_jogada.partida_id AND jogador_id = p_refletor;
    SELECT vida INTO v_antes FROM participacao
    WHERE partida_id = p_jogada.partida_id AND jogador_id = p_jogada.jogador_id FOR UPDATE;
    PERFORM fn_golpe_contexto(p_refletor, v_refletor.x, v_refletor.y, false);
    UPDATE participacao
       SET escudo = greatest(escudo - p_dano, 0),
           vida   = greatest(vida - greatest(p_dano - escudo, 0), 0)
     WHERE partida_id = p_jogada.partida_id AND jogador_id = p_jogada.jogador_id AND vida > 0
    RETURNING vida INTO v_depois;
    INSERT INTO reflexo (jogada_id, refletor_id, autor_id, dano)
    VALUES (p_jogada.id, p_refletor, p_jogada.jogador_id, greatest(coalesce(v_antes - v_depois, 0), 0))
    ON CONFLICT (jogada_id, refletor_id) DO NOTHING;
    PERFORM fn_golpe_contexto(NULL, NULL, NULL, false);
END $$;

-- Golpe num jogador (21_golpes.sql) + RN60 (Espelho) + Antídoto só nos efeitos ruins.
CREATE OR REPLACE FUNCTION fn_golpe_no_jogador(p_jogada jogada, p_alvo jogada_alvo, p_valor integer,
                                               p_golpe boolean) RETURNS integer
LANGUAGE plpgsql AS $$
DECLARE
    c_mult_pvp  CONSTANT integer := 2;          -- igual ao fn_processar_jogada
    c_antidoto  CONSTANT smallint := 41;
    v_categoria varchar(7);
    v_pvp       boolean;
    v_grupo     smallint;
    v_jogador   participacao%ROWTYPE;
    v_dano      integer;
    v_valor     integer;
    v_depois    integer;
BEGIN
    SELECT categoria INTO v_categoria FROM carta WHERE id = p_jogada.carta_id;
    SELECT modo = 'PVPVE' INTO v_pvp FROM partida WHERE id = p_jogada.partida_id;
    SELECT grupo INTO v_grupo FROM participacao
    WHERE partida_id = p_jogada.partida_id AND jogador_id = p_jogada.jogador_id;
    SELECT * INTO v_jogador FROM participacao
    WHERE partida_id = p_jogada.partida_id AND jogador_id = p_alvo.alvo_id FOR UPDATE;
    IF NOT FOUND OR v_jogador.resultado <> 'EM_JOGO' THEN
        RAISE EXCEPTION 'RN51: esse jogador não está no mapa'
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF p_golpe AND (v_jogador.x, v_jogador.y) <> (p_alvo.x, p_alvo.y) THEN
        RAISE EXCEPTION 'RN51: o jogador não está no tile (%, %)', p_alvo.x, p_alvo.y
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;

    IF v_categoria = 'ATAQUE' THEN
        IF NOT v_pvp OR v_jogador.grupo IS NOT DISTINCT FROM v_grupo THEN
            RAISE EXCEPTION 'RN40: não dá para atacar o seu próprio grupo'
                  USING ERRCODE = 'integrity_constraint_violation';
        END IF;
        IF v_jogador.vida = 0 THEN
            RETURN 0;
        END IF;
        v_dano := p_valor * CASE WHEN p_golpe THEN c_mult_pvp ELSE 1 END;
        -- RN60: o Espelho devolve o projétil/magia inteiro e se gasta
        IF p_golpe AND fn_golpe_refletivel(p_jogada.carta_id)
           AND fn_gastar_carga(p_jogada.partida_id, 'JOGADOR', v_jogador.jogador_id, 'REFLETIR') THEN
            PERFORM fn_refletir_golpe(p_jogada, v_jogador.jogador_id, v_dano);
            RETURN 0;
        END IF;
        UPDATE participacao
           SET escudo = greatest(escudo - v_dano, 0),
               vida   = greatest(vida - greatest(v_dano - escudo, 0), 0)
         WHERE partida_id = p_jogada.partida_id AND jogador_id = v_jogador.jogador_id
        RETURNING vida INTO v_depois;                                              -- vida 0: abate (16)
        IF p_golpe AND 0 < v_depois AND v_depois < v_jogador.vida THEN
            PERFORM fn_golpe_estado(p_jogada, 'JOGADOR', v_jogador.jogador_id);
        END IF;
        RETURN v_jogador.vida - v_depois;
    END IF;

    IF v_pvp AND v_jogador.grupo IS DISTINCT FROM v_grupo THEN
        RAISE EXCEPTION 'RN41: % só vale no seu grupo', lower(v_categoria)
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF v_categoria = 'DEFESA' THEN
        v_valor := p_valor;
        UPDATE participacao SET escudo = escudo + v_valor
        WHERE partida_id = p_jogada.partida_id AND jogador_id = v_jogador.jogador_id;
    ELSE
        v_valor := least(p_valor, greatest(v_jogador.vida_max - v_jogador.vida, 0));
        UPDATE participacao SET vida = vida + v_valor
        WHERE partida_id = p_jogada.partida_id AND jogador_id = v_jogador.jogador_id;
        IF p_jogada.carta_id = c_antidoto THEN
            DELETE FROM efeito_ativo
            WHERE partida_id = p_jogada.partida_id AND alvo_tipo = 'JOGADOR' AND alvo_id = v_jogador.jogador_id
              AND fn_efeito_negativo(efeito);
        END IF;
    END IF;
    RETURN v_valor;
END $$;

-- Efeito da carta (21_golpes.sql) com o Antídoto tirando só os efeitos ruins.
CREATE OR REPLACE FUNCTION fn_jogada_efeito() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    c_antidoto CONSTANT smallint := 41;     -- Antídoto: limpa os efeitos ruins do aliado
    v_carta    carta%ROWTYPE;
    v_area     integer;
    v_efeito   varchar(12);
    v_duracao  smallint;
    v_municao  smallint;
BEGIN
    PERFORM set_config('mapas.atacante', '', true);
    PERFORM set_config('mapas.autor', '', true);
    IF NEW.padrao IS NOT NULL THEN
        RETURN NULL;
    END IF;
    SELECT * INTO v_carta FROM carta WHERE id = NEW.carta_id;
    v_area := v_carta.area;
    v_efeito := v_carta.efeito;
    v_duracao := v_carta.efeito_duracao;
    v_municao := NEW.municao_carta_id;
    IF v_municao IS NOT NULL THEN                    -- flecha de fogo/gelo: a munição manda
        SELECT coalesce(c.efeito, v_efeito), coalesce(c.efeito_duracao, v_duracao)
          INTO v_efeito, v_duracao FROM carta c WHERE c.id = v_municao;
    END IF;

    IF v_carta.categoria = 'ATAQUE' THEN
        UPDATE inimigo SET oculto = false
        WHERE partida_id = NEW.partida_id AND oculto
          AND abs(x - NEW.alvo_x) + abs(y - NEW.alvo_y) <= v_area;
        IF v_efeito IS NOT NULL THEN
            INSERT INTO efeito_ativo (partida_id, alvo_tipo, alvo_id, efeito, rodadas, intensidade, aplicado_por)
            SELECT NEW.partida_id, 'INIMIGO', i.id, v_efeito, v_duracao, fn_intensidade_efeito(v_efeito),
                   NEW.jogador_id
            FROM inimigo i
            WHERE i.partida_id = NEW.partida_id AND i.vida_atual > 0
              AND abs(i.x - NEW.alvo_x) + abs(i.y - NEW.alvo_y) <= v_area
            ON CONFLICT (partida_id, alvo_tipo, alvo_id, efeito) DO UPDATE
                SET rodadas = greatest(efeito_ativo.rodadas, EXCLUDED.rodadas),
                    intensidade = greatest(efeito_ativo.intensidade, EXCLUDED.intensidade),
                    aplicado_por = EXCLUDED.aplicado_por;          -- quem renovou leva o abate
        END IF;
    ELSIF NEW.carta_id = c_antidoto THEN
        DELETE FROM efeito_ativo e
        USING participacao pa
        WHERE e.partida_id = NEW.partida_id AND e.alvo_tipo = 'JOGADOR' AND e.alvo_id = pa.jogador_id
          AND pa.partida_id = NEW.partida_id AND fn_efeito_negativo(e.efeito)
          AND abs(pa.x - NEW.alvo_x) + abs(pa.y - NEW.alvo_y) <= v_area;
    END IF;
    RETURN NULL;
END $$;

-- RN57 no alcance: fn_processar_jogada (21_golpes.sql) com o alcance da Pedra do Caçador ----------
-- Única mudança em relação ao 21: a linha "v_alcance := v_alcance + fn_bonus_alcance(...)".
CREATE OR REPLACE FUNCTION fn_processar_jogada() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_partida   partida%ROWTYPE;
    v_lancador  participacao%ROWTYPE;
    v_item      item%ROWTYPE;
    v_municao   item%ROWTYPE;
    v_carta     carta%ROWTYPE;
    v_classe    classe%ROWTYPE;
    v_extra     integer := 0;      -- bônus da munição + nível do item
    v_bonus     integer := 0;      -- bônus de classe (RN18)
    v_alcance   integer;
    v_distancia integer;
    v_base      integer;
    v_valor     integer;
    v_total     integer := 0;
    v_atingidos integer := 0;
    v_depois    integer;
    v_pvp       boolean;       -- Mapa do Chefe (16_pvpve.sql): PvP entre grupos
    c_mult_pvp  CONSTANT integer := 2;   -- golpe em jogador dói o dobro (pvpve.MULT_PVP): com 100–200 de
                                         -- vida, sem isso uma luta entre grupos levaria 10 rodadas
    v_feridos   text := '';    -- jogadores de outro grupo feridos e de pé (efeito da carta, 16)
    r           record;
BEGIN
    SELECT * INTO v_partida FROM partida WHERE id = NEW.partida_id;
    v_pvp := v_partida.modo = 'PVPVE';
    IF v_partida.situacao IS DISTINCT FROM 'EM_ANDAMENTO' THEN
        RAISE EXCEPTION 'RN13: a partida % não está em andamento', NEW.partida_id
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF v_partida.fase <> 'JOGADORES' THEN
        RAISE EXCEPTION 'RN15: agora é a vez dos inimigos; espere a próxima rodada'
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;

    SELECT * INTO v_lancador FROM participacao
    WHERE partida_id = NEW.partida_id AND jogador_id = NEW.jogador_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'RN13: o jogador % não participa da partida %', NEW.jogador_id, NEW.partida_id
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF v_lancador.vida = 0 THEN
        RAISE EXCEPTION 'RN13: você está abatido e não pode usar itens'
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF v_lancador.acoes < 1 THEN
        RAISE EXCEPTION 'RN16: você já usou as ações desta rodada'
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;

    -- RN12: o item precisa estar na MOCHILA de quem usa (só a carta: 1ª instância dela)
    IF NEW.item_id IS NULL THEN
        SELECT * INTO v_item FROM item
        WHERE jogador_id = NEW.jogador_id AND local = 'MOCHILA' AND carta_id = NEW.carta_id
        ORDER BY id LIMIT 1 FOR UPDATE;
    ELSE
        SELECT * INTO v_item FROM item WHERE id = NEW.item_id FOR UPDATE;
    END IF;
    IF NOT FOUND OR v_item.jogador_id IS DISTINCT FROM NEW.jogador_id OR v_item.local <> 'MOCHILA' THEN
        RAISE EXCEPTION 'RN12: esse item não está na sua mochila'
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    NEW.item_id := v_item.id;
    NEW.carta_id := v_item.carta_id;
    SELECT * INTO v_carta FROM carta WHERE id = v_item.carta_id;
    IF v_carta.tipo_item = 'TESOURO' THEN
        RAISE EXCEPTION 'RN12: "%" é tesouro: não se usa, se vende', v_carta.nome
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF v_carta.tipo_item = 'MUNICAO' THEN
        RAISE EXCEPTION 'RN21: "%" é munição: dispare com uma arma de %', v_carta.nome, lower(v_carta.municao)
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;

    -- RN21: arma à distância exige munição da família (escolhida, ou a de menor bônus)
    NEW.municao_id := CASE WHEN v_carta.municao IS NULL THEN NULL ELSE NEW.municao_id END;
    NEW.municao_carta_id := NULL;
    IF v_carta.municao IS NOT NULL THEN
        SELECT i.* INTO v_municao
        FROM item i JOIN carta c ON c.id = i.carta_id JOIN carta_ataque ca ON ca.carta_id = c.id
        WHERE i.jogador_id = NEW.jogador_id AND i.local = 'MOCHILA' AND c.tipo_item = 'MUNICAO'
          AND c.municao = v_carta.municao AND (NEW.municao_id IS NULL OR i.id = NEW.municao_id)
        ORDER BY ca.dano, i.quantidade, i.id
        LIMIT 1 FOR UPDATE OF i;
        IF NOT FOUND AND NEW.municao_id IS NOT NULL THEN
            RAISE EXCEPTION 'RN21: essa munição não serve em "%" (precisa de %)', v_carta.nome, lower(v_carta.municao)
                  USING ERRCODE = 'integrity_constraint_violation';
        ELSIF NOT FOUND THEN
            RAISE EXCEPTION 'RN21: sem munição: "%" precisa de % na mochila', v_carta.nome, lower(v_carta.municao)
                  USING ERRCODE = 'integrity_constraint_violation';
        END IF;
        NEW.municao_id := v_municao.id;
        NEW.municao_carta_id := v_municao.carta_id;
        SELECT dano INTO v_extra FROM carta_ataque WHERE carta_id = v_municao.carta_id;
    END IF;
    v_extra := v_extra + v_item.nivel;

    SELECT * INTO v_classe FROM classe WHERE id = v_lancador.classe_id;
    v_alcance := v_carta.alcance;
    IF v_classe.categoria_bonus = v_carta.categoria THEN                        -- RN18
        v_bonus := v_classe.bonus_efeito;
        v_alcance := v_alcance + v_classe.bonus_alcance;
    END IF;
    v_alcance := v_alcance + fn_bonus_alcance(NEW.jogador_id, v_carta.padrao);   -- RN57 (Pedra do Caçador)
    v_distancia := abs(NEW.alvo_x - v_lancador.x) + abs(NEW.alvo_y - v_lancador.y);
    IF v_distancia > v_alcance THEN
        RAISE EXCEPTION 'RN13: o alvo está a % tiles; "%" alcança %', v_distancia, v_carta.nome, v_alcance
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;

    NEW.padrao := v_carta.padrao;          -- só a carta decide (ninguém força o modo por fora)
    NEW.base := NULL;
    IF v_carta.padrao IS NOT NULL THEN
        -- v3: o valor por alvo fica na jogada; os alvos chegam em jogada_alvo nesta transação
        IF v_carta.categoria = 'ATAQUE' THEN
            SELECT dano + v_bonus + v_extra INTO v_base FROM carta_ataque WHERE carta_id = v_carta.id;
        ELSIF v_carta.categoria = 'DEFESA' THEN
            SELECT bloqueio + v_bonus + v_extra INTO v_base FROM carta_defesa WHERE carta_id = v_carta.id;
        ELSE
            SELECT cura + v_bonus + v_extra INTO v_base FROM carta_suporte WHERE carta_id = v_carta.id;
        END IF;
        NEW.base := least(greatest(coalesce(v_base, 0), 0), 32767);
        PERFORM set_config('mapas.golpe', NEW.id::text, true);
        PERFORM set_config('mapas.pvp_feridos', '', true);
    -- efeito: área 0 = só o tile do alvo; área > 0 = todos no raio (Manhattan) em volta dele
    ELSIF v_carta.categoria = 'ATAQUE' THEN
        SELECT dano + v_bonus + v_extra INTO v_base FROM carta_ataque WHERE carta_id = v_carta.id;
        FOR r IN SELECT i.id, i.vida_atual FROM inimigo i
                 WHERE i.partida_id = NEW.partida_id AND i.vida_atual > 0
                   AND abs(i.x - NEW.alvo_x) + abs(i.y - NEW.alvo_y) <= v_carta.area
                 ORDER BY abs(i.x - NEW.alvo_x) + abs(i.y - NEW.alvo_y), i.id
                 FOR UPDATE OF i LOOP
            -- o escudo do inimigo e o escudo frontal do TANQUE (gatilho BEFORE UPDATE do 13) reduzem
            -- o golpe: o efeito da jogada é o dano que de fato entrou (vida antes − vida depois)
            UPDATE inimigo SET vida_atual = vida_atual - least(v_base, r.vida_atual)
            WHERE id = r.id RETURNING vida_atual INTO v_depois;                      -- pode disparar RN14
            v_total := v_total + (r.vida_atual - v_depois);
            v_atingidos := v_atingidos + 1;
        END LOOP;
        -- PvP (RN40): no Mapa do Chefe o ataque também acerta quem está de pé em OUTRO grupo, com
        -- dano ×c_mult_pvp; o escudo dele absorve antes da vida. O próprio grupo nunca é atingido.
        IF v_pvp THEN
            FOR r IN SELECT pa.jogador_id, pa.vida FROM participacao pa
                     WHERE pa.partida_id = NEW.partida_id AND pa.vida > 0 AND pa.resultado = 'EM_JOGO'
                       AND pa.grupo IS DISTINCT FROM v_lancador.grupo
                       AND abs(pa.x - NEW.alvo_x) + abs(pa.y - NEW.alvo_y) <= v_carta.area
                     ORDER BY abs(pa.x - NEW.alvo_x) + abs(pa.y - NEW.alvo_y), pa.jogador_id
                     FOR UPDATE OF pa LOOP
                UPDATE participacao
                   SET escudo = greatest(escudo - v_base * c_mult_pvp, 0),
                       vida   = greatest(vida - greatest(v_base * c_mult_pvp - escudo, 0), 0)
                 WHERE partida_id = NEW.partida_id AND jogador_id = r.jogador_id
                RETURNING vida INTO v_depois;                                         -- vida 0: abate (16)
                v_total := v_total + (r.vida - v_depois);
                v_atingidos := v_atingidos + 1;
                IF 0 < v_depois AND v_depois < r.vida THEN
                    v_feridos := v_feridos || r.jogador_id || ',';
                END IF;
            END LOOP;
            PERFORM set_config('mapas.pvp_feridos', v_feridos, true);
            IF v_atingidos = 0 AND EXISTS (
                    SELECT 1 FROM participacao pa
                    WHERE pa.partida_id = NEW.partida_id AND pa.grupo = v_lancador.grupo AND pa.resultado = 'EM_JOGO'
                      AND abs(pa.x - NEW.alvo_x) + abs(pa.y - NEW.alvo_y) <= v_carta.area) THEN
                RAISE EXCEPTION 'RN40: não dá para atacar o seu próprio grupo'
                      USING ERRCODE = 'integrity_constraint_violation';
            END IF;
        END IF;
        IF v_atingidos = 0 THEN
            RAISE EXCEPTION 'RN13: não há % %', CASE WHEN v_pvp THEN 'alvo de pé' ELSE 'inimigo vivo' END,
                            CASE WHEN v_carta.area > 0 THEN 'na área' ELSE 'nesse tile' END
                  USING ERRCODE = 'integrity_constraint_violation';
        END IF;
    ELSE
        IF v_carta.categoria = 'DEFESA' THEN
            SELECT bloqueio + v_bonus + v_extra INTO v_base FROM carta_defesa WHERE carta_id = v_carta.id;
        ELSE
            SELECT cura + v_bonus + v_extra INTO v_base FROM carta_suporte WHERE carta_id = v_carta.id;
        END IF;
        -- no Mapa do Chefe (RN41) só o próprio grupo, e só quem ainda está no mapa
        FOR r IN SELECT pa.jogador_id, pa.vida, pa.vida_max FROM participacao pa
                 WHERE pa.partida_id = NEW.partida_id
                   AND abs(pa.x - NEW.alvo_x) + abs(pa.y - NEW.alvo_y) <= v_carta.area
                   AND (NOT v_pvp OR (pa.grupo = v_lancador.grupo AND pa.resultado = 'EM_JOGO'))
                 ORDER BY pa.jogador_id
                 FOR UPDATE OF pa LOOP
            IF v_carta.categoria = 'DEFESA' THEN
                v_valor := v_base;
                UPDATE participacao SET escudo = escudo + v_valor
                WHERE partida_id = NEW.partida_id AND jogador_id = r.jogador_id;
            ELSE
                -- cura até a vida máxima do nível (participacao.vida_max, 15_progressao.sql)
                v_valor := least(v_base, greatest(r.vida_max - r.vida, 0));
                UPDATE participacao SET vida = vida + v_valor
                WHERE partida_id = NEW.partida_id AND jogador_id = r.jogador_id;
            END IF;
            v_total := v_total + v_valor;
            v_atingidos := v_atingidos + 1;
        END LOOP;
        IF v_atingidos = 0 AND v_pvp AND EXISTS (
                SELECT 1 FROM participacao pa
                WHERE pa.partida_id = NEW.partida_id AND pa.resultado = 'EM_JOGO'
                  AND abs(pa.x - NEW.alvo_x) + abs(pa.y - NEW.alvo_y) <= v_carta.area) THEN
            RAISE EXCEPTION 'RN41: % só vale no seu grupo', lower(v_carta.categoria)
                  USING ERRCODE = 'integrity_constraint_violation';
        END IF;
        IF v_atingidos = 0 THEN
            RAISE EXCEPTION 'RN13: não há aliado nesse tile para receber a carta de %', lower(v_carta.categoria)
                  USING ERRCODE = 'integrity_constraint_violation';
        END IF;
    END IF;

    -- consumo: ARMA fica; CONSUMIVEL perde 1; a munição usada perde 1 (RN21)
    IF v_carta.tipo_item = 'CONSUMIVEL' THEN
        DELETE FROM item WHERE id = v_item.id AND quantidade = 1;
        UPDATE item SET quantidade = quantidade - 1 WHERE id = v_item.id AND quantidade > 1;
    END IF;
    IF v_municao.id IS NOT NULL THEN
        DELETE FROM item WHERE id = v_municao.id AND quantidade = 1;
        UPDATE item SET quantidade = quantidade - 1 WHERE id = v_municao.id AND quantidade > 1;
    END IF;
    UPDATE participacao SET acoes = acoes - 1                                       -- RN16
    WHERE partida_id = NEW.partida_id AND jogador_id = NEW.jogador_id;

    NEW.efeito := least(v_total, 32767);          -- com padrão: 0 aqui; jogada_alvo soma o real
    NEW.rodada := v_partida.rodada;
    RETURN NEW;
END $$;

-- RN51 (21_golpes.sql) com o alcance do amuleto no teto do golpe.
CREATE OR REPLACE FUNCTION fn_jogada_alvo_rn51() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_jogada  jogada%ROWTYPE;
    v_carta   carta%ROWTYPE;
    v_x       smallint;
    v_y       smallint;
    v_alcance integer;
    v_maximo  integer;
BEGIN
    IF coalesce(current_setting('mapas.golpe', true), '') IS DISTINCT FROM NEW.jogada_id::text THEN
        RAISE EXCEPTION 'RN51: os alvos de um golpe só entram junto com a jogada'
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    SELECT * INTO v_jogada FROM jogada WHERE id = NEW.jogada_id;
    IF v_jogada.padrao IS NULL OR v_jogada.base IS NULL THEN
        RAISE EXCEPTION 'RN51: essa jogada não é um golpe com padrão'
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    SELECT * INTO v_carta FROM carta WHERE id = v_jogada.carta_id;
    SELECT pa.x, pa.y, v_carta.alcance + CASE WHEN c.categoria_bonus = v_carta.categoria
                                              THEN c.bonus_alcance ELSE 0 END
      INTO v_x, v_y, v_alcance
    FROM participacao pa LEFT JOIN classe c ON c.id = pa.classe_id
    WHERE pa.partida_id = v_jogada.partida_id AND pa.jogador_id = v_jogada.jogador_id;
    v_alcance := coalesce(v_alcance, v_carta.alcance) + fn_bonus_alcance(v_jogada.jogador_id, v_carta.padrao);
    v_maximo := fn_golpe_alcance_max(v_jogada.padrao, v_carta.padrao_params, v_alcance)
                + CASE WHEN NEW.alvo_tipo = 'INIMIGO' THEN 2 ELSE 0 END;
    IF abs(NEW.x - v_x) + abs(NEW.y - v_y) > v_maximo THEN
        RAISE EXCEPTION 'RN51: o tile (%, %) está fora do golpe de "%"', NEW.x, NEW.y, v_carta.nome
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    NEW.efeito := fn_golpe_aplicar(v_jogada, NEW,
                                   (v_jogada.base * round(NEW.fator * 100)::integer + 50) / 100 + NEW.impacto,
                                   true);
    RETURN NEW;
END $$;

-- Textos das cartas desta onda (a mecânica de verdade) --------------------------------------------
UPDATE carta SET descricao = v.descricao
FROM (VALUES
    (13, 'Domo de escudo: protege todos os aliados em volta do alvo.'),
    (15, 'Some na névoa: os inimigos não miram em você nesta rodada (no Mapa do Chefe, os rivais não te veem).'),
    (18, 'Cura os aliados em volta do alvo e tira 1 efeito ruim de cada um.'),
    (22, 'Canto que cura os aliados em volta e acelera: +1 ação e +2 passos na próxima rodada.'),
    (56, 'Raízes brotam do chão e prendem todos em volta do alvo: 2 rodadas sem andar.'),
    (57, 'Chama um lobo fantasma (vida 12, dano 4) que caça o inimigo mais perto por 3 rodadas.'),
    (59, 'Levanta um aliado caído ao seu lado com 30% da vida.'),
    (60, 'Revela quem está escondido num raio de 4. No Mapa do Chefe, +3 de visão por 2 rodadas.'),
    (62, 'O próximo projétil ou magia de dano que te atingir volta para quem mandou.'),
    (63, 'Gosto de café forte: +1 ação e +2 passos na próxima rodada.'),
    (64, 'Músculos de troll: +3 de dano em todo ataque nesta rodada e na próxima.'),
    (65, 'Passe na lâmina: os próximos 3 ataques queimam quem for atingido.')
) AS v (id, descricao)
WHERE carta.id = v.id;

COMMIT;
