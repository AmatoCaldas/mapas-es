SET client_encoding = 'UTF8';  -- files are UTF-8 (avoids WIN1252 errors in psql on Windows)
-- =============================================================================
-- MAPAS v2 — 16_pvpve.sql (pacote X · Fase 6): o "Mapa do Chefe" (PvPvE)
--
--   partida ............ rodadas_limite (a maré: quem não extraiu até lá morre)
--   participacao ....... grupo (1..4) no PvPvE; NULL nos outros modos
--   extracao_pvpve ..... os 4 pontos de extração da sessão e a rodada em que cada um abre
--   abate_jogador ...... quem derrubou quem (PvP): resumo do fim e crédito de XP
--   fn_arena_pvpve ..... o quadrado da arena do Dragão no centro do mapa da região
--
--   RN10 (versão do jogo) até 4 no CLASSICO, 8 na MASMORRA e 12 no PVPVE
--   RN17 (versão do jogo) no PVPVE cada classe 1 vez POR GRUPO (vaga_classe = grupo)
--   RN40 ............... PvP: ataque nunca acerta nem mira só o próprio grupo
--   RN41 ............... PvP: defesa e suporte só valem no próprio grupo
--   RN42 ............... grupos: obrigatório no PvPvE (1 a 4), até 3 por grupo; não existe fora dele
--   RN43 ............... entrada só nas 3 primeiras rodadas; timer obrigatório de pelo menos 30 s
--   RN44 ............... extração do PvPvE: só no ponto de extração e só depois que ele abre
--   RN45 ............... o Dragão não sai da arena
--   RN14/RN25 .......... (versões do jogo) matar todos os inimigos não encerra o PvPvE; extrair e
--                        morrer por jogador valem no PvPvE como na masmorra (o "saco" cai no chão)
--   crédito ............ derrubar um jogador de outro grupo dá XP (recompensa 'PVP', 1 vez por vítima);
--                        o XP do chefe vai só para o grupo de quem matou
--
-- A geração do mapa (dragão, extrações, loot, baús, inimigos), a visão por jogador e a maré
-- ficam no motor (motor/pvpve.py). O PvP e a cura até vida_max ficam no fn_processar_jogada
-- (12_itens.sql). Os scripts do curso (projeto/sql/01–07) não mudam.
-- =============================================================================

-- Partida: a maré --------------------------------------------------------------------------
ALTER TABLE partida ADD COLUMN IF NOT EXISTS rodadas_limite smallint;
ALTER TABLE partida DROP CONSTRAINT IF EXISTS ck_partida_rodadas_limite;
ALTER TABLE partida ADD CONSTRAINT ck_partida_rodadas_limite CHECK (
    (modo = 'PVPVE' AND rodadas_limite BETWEEN 10 AND 99) OR (modo <> 'PVPVE' AND rodadas_limite IS NULL));

-- RN43: timer obrigatório (0 = sem limite não vale: a sessão é de muitos grupos ao mesmo tempo)
CREATE OR REPLACE FUNCTION fn_partida_timer_pvpve() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    c_minimo CONSTANT smallint := 30;          -- pvpve.SEGUNDOS_MIN
BEGIN
    IF NEW.modo = 'PVPVE' AND NEW.segundos_turno < c_minimo THEN
        RAISE EXCEPTION 'RN43: o Mapa do Chefe exige timer de pelo menos % s por rodada', c_minimo
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS trg_partida_rn43_timer ON partida;
CREATE TRIGGER trg_partida_rn43_timer
    BEFORE INSERT OR UPDATE OF segundos_turno, modo ON partida
    FOR EACH ROW EXECUTE FUNCTION fn_partida_timer_pvpve();

-- Participação: grupo ------------------------------------------------------------------------
ALTER TABLE participacao ADD COLUMN IF NOT EXISTS grupo smallint;
ALTER TABLE participacao
    DROP CONSTRAINT IF EXISTS ck_participacao_grupo,
    DROP CONSTRAINT IF EXISTS ck_participacao_vaga_classe;
ALTER TABLE participacao
    ADD CONSTRAINT ck_participacao_grupo CHECK (grupo IS NULL OR grupo BETWEEN 1 AND 4),
    -- vaga 1..2 na masmorra; no PvPvE a vaga é o grupo (1..4)
    ADD CONSTRAINT ck_participacao_vaga_classe CHECK (vaga_classe BETWEEN 1 AND 4);

-- Arena do Dragão: o quadrado no centro do mapa 32×32 (espelha pvpve.ARENA_MIN/ARENA_MAX) ------------
CREATE OR REPLACE FUNCTION fn_arena_pvpve(p_x integer, p_y integer) RETURNS boolean
LANGUAGE sql IMMUTABLE AS $$
    SELECT p_x BETWEEN 9 AND 22 AND p_y BETWEEN 9 AND 22
$$;

-- Extrações da sessão ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS extracao_pvpve (
    partida_id  integer  NOT NULL,
    x           smallint NOT NULL,
    y           smallint NOT NULL,
    abre_rodada smallint NOT NULL DEFAULT 1,        -- 1 = aberta desde o início; as outras abrem na metade
    CONSTRAINT pk_extracao_pvpve PRIMARY KEY (partida_id, x, y),
    CONSTRAINT fk_extracao_pvpve_partida FOREIGN KEY (partida_id) REFERENCES partida (id) ON DELETE CASCADE,
    CONSTRAINT ck_extracao_pvpve_coord_rn05 CHECK (x BETWEEN 0 AND 31 AND y BETWEEN 0 AND 31),   -- RN05
    CONSTRAINT ck_extracao_pvpve_abre CHECK (abre_rodada BETWEEN 1 AND 99)
);

-- RN44: o ponto de extração é chão (transitável) da região, fora da arena, e só no PvPvE
CREATE OR REPLACE FUNCTION fn_extracao_pvpve_validar() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_partida partida%ROWTYPE;
BEGIN
    SELECT * INTO v_partida FROM partida WHERE id = NEW.partida_id;
    IF v_partida.modo IS DISTINCT FROM 'PVPVE' THEN
        RAISE EXCEPTION 'RN44: pontos de extração no mapa da região só existem no Mapa do Chefe'
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF fn_arena_pvpve(NEW.x, NEW.y) OR NOT EXISTS (
            SELECT 1 FROM tile t JOIN terreno te ON te.id = t.terreno_id AND te.transitavel
            WHERE t.regiao_id = v_partida.regiao_id AND t.x = NEW.x AND t.y = NEW.y) THEN
        RAISE EXCEPTION 'RN44: a extração em (%, %) precisa ser chão fora da arena', NEW.x, NEW.y
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS trg_extracao_pvpve_rn44 ON extracao_pvpve;
CREATE TRIGGER trg_extracao_pvpve_rn44
    BEFORE INSERT OR UPDATE ON extracao_pvpve
    FOR EACH ROW EXECUTE FUNCTION fn_extracao_pvpve_validar();

-- Abates de jogador (PvP) ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS abate_jogador (
    id         bigint      GENERATED BY DEFAULT AS IDENTITY,
    partida_id integer     NOT NULL,
    vitima_id  integer     NOT NULL,
    autor_id   integer     NOT NULL,
    rodada     smallint    NOT NULL,
    criado_em  timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_abate_jogador PRIMARY KEY (id),
    CONSTRAINT fk_abate_jogador_partida FOREIGN KEY (partida_id) REFERENCES partida (id) ON DELETE CASCADE,
    CONSTRAINT ck_abate_jogador_outro CHECK (vitima_id <> autor_id)
);
CREATE INDEX IF NOT EXISTS ix_abate_jogador_partida ON abate_jogador (partida_id);

-- Crédito do abate de jogador: pequeno (a recompensa de verdade é o saco), 1 vez por vítima na sessão
ALTER TABLE progresso_evento DROP CONSTRAINT IF EXISTS ck_progresso_evento_motivo;
ALTER TABLE progresso_evento ADD CONSTRAINT ck_progresso_evento_motivo CHECK (motivo IN
    ('ABATE', 'CHEFE', 'VITORIA', 'EXTRACAO', 'PARTIDA', 'COMPRA', 'VENDA', 'MELHORIA', 'AMPLIACAO', 'PVP'));
CREATE UNIQUE INDEX IF NOT EXISTS uq_progresso_evento_pvp
    ON progresso_evento (partida_id, jogador_id, detalhe) WHERE motivo = 'PVP';
INSERT INTO recompensa (motivo, xp, ouro, xp_por_andar) VALUES ('PVP', 25, 0, 0)
ON CONFLICT (motivo) DO UPDATE SET xp = EXCLUDED.xp, ouro = EXCLUDED.ouro;

-- Quem derrubou (vida → 0) um jogador de outro grupo numa jogada: registra e credita.
-- mapas.jogador é marcado pelo gatilho da jogada (15_progressao.sql); fora de jogada (inimigos,
-- veneno, maré) fica vazio e ninguém leva o abate.
CREATE OR REPLACE FUNCTION fn_participacao_abatido_pvp() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_autor  integer := nullif(coalesce(current_setting('mapas.jogador', true), ''), '')::integer;
    v_rodada smallint;
BEGIN
    IF v_autor IS NULL OR v_autor = NEW.jogador_id THEN
        RETURN NULL;
    END IF;
    SELECT rodada INTO v_rodada FROM partida WHERE id = NEW.partida_id AND modo = 'PVPVE';
    IF NOT FOUND THEN
        RETURN NULL;
    END IF;
    INSERT INTO abate_jogador (partida_id, vitima_id, autor_id, rodada)
    VALUES (NEW.partida_id, NEW.jogador_id, v_autor, v_rodada);
    INSERT INTO progresso_evento (jogador_id, partida_id, motivo, xp, ouro, detalhe)
    SELECT v_autor, NEW.partida_id, 'PVP', r.xp, r.ouro, 'vitima:' || NEW.jogador_id
    FROM recompensa r WHERE r.motivo = 'PVP'
    ON CONFLICT (partida_id, jogador_id, detalhe) WHERE motivo = 'PVP' DO NOTHING;
    RETURN NULL;
END $$;
DROP TRIGGER IF EXISTS trg_participacao_abatido_pvp ON participacao;
CREATE TRIGGER trg_participacao_abatido_pvp
    AFTER UPDATE OF vida ON participacao
    FOR EACH ROW
    WHEN (OLD.vida > 0 AND NEW.vida = 0)
    EXECUTE FUNCTION fn_participacao_abatido_pvp();

-- Efeito da carta em quem levou dano PvP (veneno da Lâmina Sombria, flecha de fogo...).
-- O fn_processar_jogada (12) deixa em mapas.pvp_feridos quem de outro grupo ficou ferido e de pé;
-- roda depois de "trg_jogada_efeito" (o mesmo cálculo de efeito, munição manda).
CREATE OR REPLACE FUNCTION fn_jogada_pvp_efeito() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_feridos text := coalesce(current_setting('mapas.pvp_feridos', true), '');
    v_efeito  varchar(12);
    v_duracao smallint;
BEGIN
    IF v_feridos = '' THEN
        RETURN NULL;
    END IF;
    PERFORM set_config('mapas.pvp_feridos', '', true);
    SELECT c.efeito, c.efeito_duracao INTO v_efeito, v_duracao FROM carta c WHERE c.id = NEW.carta_id;
    IF NEW.municao_carta_id IS NOT NULL THEN
        SELECT coalesce(c.efeito, v_efeito), coalesce(c.efeito_duracao, v_duracao)
          INTO v_efeito, v_duracao FROM carta c WHERE c.id = NEW.municao_carta_id;
    END IF;
    IF v_efeito IS NULL OR coalesce(v_duracao, 0) < 1 THEN
        RETURN NULL;
    END IF;
    INSERT INTO efeito_ativo (partida_id, alvo_tipo, alvo_id, efeito, rodadas, intensidade, aplicado_por)
    SELECT NEW.partida_id, 'JOGADOR', f::integer, v_efeito, v_duracao, fn_intensidade_efeito(v_efeito), NEW.jogador_id
    FROM unnest(string_to_array(trim(BOTH ',' FROM v_feridos), ',')) AS f
    ON CONFLICT (partida_id, alvo_tipo, alvo_id, efeito) DO UPDATE
        SET rodadas = greatest(efeito_ativo.rodadas, EXCLUDED.rodadas),
            intensidade = greatest(efeito_ativo.intensidade, EXCLUDED.intensidade),
            aplicado_por = EXCLUDED.aplicado_por;
    RETURN NULL;
END $$;
DROP TRIGGER IF EXISTS trg_jogada_pvp_efeito ON jogada;
CREATE TRIGGER trg_jogada_pvp_efeito
    AFTER INSERT ON jogada
    FOR EACH ROW EXECUTE FUNCTION fn_jogada_pvp_efeito();

-- RN10, RN11, RN42 e RN43 (versão do jogo) --------------------------------------------------------
-- Mesmas mensagens do curso para RN10/RN11; o limite depende do modo. No PvPvE: grupo obrigatório,
-- até 3 por grupo e a entrada fecha depois da rodada 3.
CREATE OR REPLACE FUNCTION fn_validar_grupo_pvpve(p_partida partida, p_nova participacao) RETURNS void
LANGUAGE plpgsql AS $$
DECLARE
    c_por_grupo CONSTANT integer := 3;          -- pvpve.POR_GRUPO
    c_janela    CONSTANT integer := 3;          -- pvpve.RODADAS_ENTRADA
    v_no_grupo  integer;
BEGIN
    IF p_partida.modo <> 'PVPVE' THEN
        IF p_nova.grupo IS NOT NULL THEN
            RAISE EXCEPTION 'RN42: grupos só existem no Mapa do Chefe'
                  USING ERRCODE = 'integrity_constraint_violation';
        END IF;
        RETURN;
    END IF;
    IF p_partida.rodada > c_janela THEN
        RAISE EXCEPTION 'RN43: a entrada no Mapa do Chefe fecha depois da rodada % (a sessão está na rodada %)',
                        c_janela, p_partida.rodada
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF p_nova.grupo IS NULL THEN
        RAISE EXCEPTION 'RN42: no Mapa do Chefe é preciso entrar num grupo (1 a 4)'
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    SELECT count(*) INTO v_no_grupo FROM participacao
    WHERE partida_id = p_partida.id AND grupo = p_nova.grupo;
    IF v_no_grupo >= c_por_grupo THEN
        RAISE EXCEPTION 'RN42: o grupo % já tem % jogadores', p_nova.grupo, c_por_grupo
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    -- RN17 por grupo (a UNIQUE uq_participacao_classe_rn17 garante; aqui a mensagem fica legível)
    IF EXISTS (SELECT 1 FROM participacao WHERE partida_id = p_partida.id AND grupo = p_nova.grupo
                                            AND classe_id = p_nova.classe_id) THEN
        RAISE EXCEPTION 'RN17: o grupo % já tem um(a) %', p_nova.grupo,
                        (SELECT nome FROM classe WHERE id = p_nova.classe_id)
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
END $$;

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
    LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'RN11: o jogador % já está na partida % em andamento', NEW.jogador_id, v_outra
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END $$;

-- RN17 (versão do jogo): 1 por classe no clássico, 2 na masmorra, 1 por classe EM CADA GRUPO no PvPvE.
CREATE OR REPLACE FUNCTION fn_participacao_vaga_classe() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_modo varchar(8);
    v_ja   integer;
BEGIN
    NEW.vaga_classe := 1;
    IF NEW.classe_id IS NULL THEN
        RETURN NEW;
    END IF;
    SELECT modo INTO v_modo FROM partida WHERE id = NEW.partida_id;
    IF v_modo = 'MASMORRA' THEN
        SELECT count(*) INTO v_ja FROM participacao
        WHERE partida_id = NEW.partida_id AND classe_id = NEW.classe_id;
        NEW.vaga_classe := least(v_ja + 1, 2);
    ELSIF v_modo = 'PVPVE' THEN
        NEW.vaga_classe := coalesce(NEW.grupo, 1);
    END IF;
    RETURN NEW;
END $$;

-- RN14 (versão do jogo): na masmorra e no PvPvE o fim é por extração/morte (RN25) ------------------
CREATE OR REPLACE FUNCTION fn_verificar_vitoria() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM partida WHERE id = NEW.partida_id AND modo IN ('MASMORRA', 'PVPVE')) THEN
        RETURN NULL;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM inimigo
                   WHERE partida_id = NEW.partida_id AND vida_atual > 0) THEN
        UPDATE partida
           SET situacao = 'VITORIA', termino = greatest(now(), inicio)
         WHERE id = NEW.partida_id AND situacao = 'EM_ANDAMENTO';
    END IF;
    RETURN NULL;
END $$;

-- RN45: o Dragão fica na arena ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_inimigo_arena_pvpve() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NOT fn_arena_pvpve(NEW.x, NEW.y)
       AND EXISTS (SELECT 1 FROM tipo_inimigo t WHERE t.id = NEW.tipo_inimigo_id AND t.chefe)
       AND EXISTS (SELECT 1 FROM partida p WHERE p.id = NEW.partida_id AND p.modo = 'PVPVE') THEN
        RAISE EXCEPTION 'RN45: o Dragão não sai da arena (%, %)', NEW.x, NEW.y
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS trg_inimigo_rn45_arena ON inimigo;
CREATE TRIGGER trg_inimigo_rn45_arena
    BEFORE INSERT OR UPDATE OF x, y ON inimigo
    FOR EACH ROW EXECUTE FUNCTION fn_inimigo_arena_pvpve();

-- RN25 (versão do jogo) e RN44: extrair / morrer na masmorra e no PvPvE --------------------------------
-- Masmorra: igual ao 14 (tile de Extração do andar; no último andar só com o chefe morto; vaga fora
-- do andar em x 16.., y 31). PvPvE: num ponto de extração já aberto; quem sai vai para um tile
-- intransitável da região (água/pedra) sem ninguém — libera o tile (RN06) sem sair da grade (RN05).
CREATE OR REPLACE FUNCTION fn_vaga_fora_pvpve(p_partida partida, OUT vaga_x smallint, OUT vaga_y smallint)
LANGUAGE plpgsql AS $$
BEGIN
    SELECT t.x, t.y INTO vaga_x, vaga_y FROM tile t JOIN terreno te ON te.id = t.terreno_id AND NOT te.transitavel
    WHERE t.regiao_id = p_partida.regiao_id
      AND NOT EXISTS (SELECT 1 FROM participacao pa WHERE pa.partida_id = p_partida.id AND pa.x = t.x AND pa.y = t.y)
    ORDER BY t.y DESC, t.x DESC
    LIMIT 1;
    IF NOT FOUND THEN                     -- região sem água/pedra (arenas de teste): o canto livre
        SELECT gx, gy INTO vaga_x, vaga_y
        FROM generate_series(31, 0, -1) gy, generate_series(31, 0, -1) gx
        WHERE NOT EXISTS (SELECT 1 FROM participacao pa WHERE pa.partida_id = p_partida.id AND pa.x = gx AND pa.y = gy)
        LIMIT 1;
    END IF;
END $$;

CREATE OR REPLACE FUNCTION fn_participacao_resultado_rn25() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_partida partida%ROWTYPE;
    v_terreno smallint;
    v_abre    smallint;
    v_fora    integer;
BEGIN
    IF OLD.resultado <> 'EM_JOGO' THEN
        RAISE EXCEPTION 'RN25: quem já saiu da expedição (%) não volta', OLD.resultado
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF NEW.resultado = OLD.resultado THEN
        RETURN NEW;
    END IF;
    SELECT * INTO v_partida FROM partida WHERE id = NEW.partida_id FOR UPDATE;
    IF v_partida.modo NOT IN ('MASMORRA', 'PVPVE') THEN
        RAISE EXCEPTION 'RN25: extrair e morrer por jogador são regras da masmorra e do Mapa do Chefe'
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF v_partida.situacao <> 'EM_ANDAMENTO' THEN
        RAISE EXCEPTION 'RN13: a partida % não está em andamento', NEW.partida_id
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;

    IF NEW.resultado = 'EXTRAIU' THEN
        IF OLD.vida = 0 THEN
            RAISE EXCEPTION 'RN25: abatido não extrai; um aliado precisa te levantar antes'
                  USING ERRCODE = 'integrity_constraint_violation';
        END IF;
        IF v_partida.fase <> 'JOGADORES' THEN
            RAISE EXCEPTION 'RN15: agora é a vez dos inimigos; espere a próxima rodada'
                  USING ERRCODE = 'integrity_constraint_violation';
        END IF;
        IF v_partida.modo = 'PVPVE' THEN
            SELECT abre_rodada INTO v_abre FROM extracao_pvpve
            WHERE partida_id = NEW.partida_id AND x = OLD.x AND y = OLD.y;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'RN44: fique num ponto de extração para sair do mapa'
                      USING ERRCODE = 'integrity_constraint_violation';
            END IF;
            IF v_abre > v_partida.rodada THEN
                RAISE EXCEPTION 'RN44: essa extração ainda está fechada; abre na rodada %', v_abre
                      USING ERRCODE = 'integrity_constraint_violation';
            END IF;
        ELSE
            SELECT terreno_id INTO v_terreno FROM andar_tile
            WHERE partida_id = NEW.partida_id AND numero = v_partida.andar AND x = OLD.x AND y = OLD.y;
            IF v_terreno IS DISTINCT FROM 10 THEN
                RAISE EXCEPTION 'RN25: fique num tile de extração para sair da masmorra'
                      USING ERRCODE = 'integrity_constraint_violation';
            END IF;
            IF v_partida.andar = v_partida.andares
               AND EXISTS (SELECT 1 FROM inimigo i JOIN tipo_inimigo t ON t.id = i.tipo_inimigo_id
                           WHERE i.partida_id = NEW.partida_id AND t.chefe AND i.vida_atual > 0) THEN
                RAISE EXCEPTION 'RN25: o portal só abre quando o chefe cair'
                      USING ERRCODE = 'integrity_constraint_violation';
            END IF;
        END IF;
    ELSIF NEW.vida > 0 THEN
        RAISE EXCEPTION 'RN25: só morre quem caiu (vida 0)'
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;

    -- a trava na partida (acima) serializa as saídas: cada uma pega a próxima vaga
    IF v_partida.modo = 'PVPVE' THEN
        SELECT v.vaga_x, v.vaga_y INTO NEW.x, NEW.y FROM fn_vaga_fora_pvpve(v_partida) v;
    ELSE
        SELECT count(*) INTO v_fora FROM participacao
        WHERE partida_id = NEW.partida_id AND resultado <> 'EM_JOGO';
        NEW.x := 16 + v_fora;
        NEW.y := 31;
    END IF;
    RETURN NEW;
END $$;

-- Quantas pilhas quem sai garantiu (extraiu) ou deixou no saco (morreu): o resumo do fim mostra.
-- Roda antes da troca (o gatilho do 14 move os itens depois); só no PvPvE.
CREATE OR REPLACE FUNCTION fn_participacao_contar_loot_pvpve() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_n integer;
BEGIN
    IF NOT EXISTS (SELECT 1 FROM partida WHERE id = NEW.partida_id AND modo = 'PVPVE') THEN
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
DROP TRIGGER IF EXISTS trg_participacao_resultado_rn25_loot ON participacao;
CREATE TRIGGER trg_participacao_resultado_rn25_loot
    BEFORE UPDATE OF resultado ON participacao
    FOR EACH ROW
    WHEN (OLD.resultado = 'EM_JOGO' AND NEW.resultado <> 'EM_JOGO')
    EXECUTE FUNCTION fn_participacao_contar_loot_pvpve();

-- Crédito do chefe (versão do PvPvE do 15_progressao.sql): o XP vai para quem matou e para quem
-- ainda está na luta DO MESMO GRUPO. Fora do PvPvE o grupo é NULL para todos: nada muda.
CREATE OR REPLACE FUNCTION fn_inimigo_creditar() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_matador integer := coalesce((to_jsonb(NEW) ->> 'morto_por')::integer, NEW.ultimo_atacante);
    v_tipo    tipo_inimigo%ROWTYPE;
    v_grupo   smallint;
    r         record;
BEGIN
    IF v_matador IS NULL OR NEW.ouro IS NULL THEN       -- ouro nulo = morte sem drop (explosão)
        RETURN NULL;
    END IF;
    SELECT grupo INTO v_grupo FROM participacao WHERE partida_id = NEW.partida_id AND jogador_id = v_matador;
    IF NOT FOUND THEN
        RETURN NULL;
    END IF;
    SELECT * INTO v_tipo FROM tipo_inimigo WHERE id = NEW.tipo_inimigo_id;
    IF NOT v_tipo.chefe THEN
        PERFORM fn_creditar(v_matador, NEW.partida_id, 'ABATE', v_tipo.xp, NEW.ouro, NEW.id);
        RETURN NULL;
    END IF;
    FOR r IN SELECT pa.jogador_id FROM participacao pa
             WHERE pa.partida_id = NEW.partida_id
               AND (pa.jogador_id = v_matador
                    OR (pa.vida > 0 AND pa.resultado = 'EM_JOGO' AND pa.grupo IS NOT DISTINCT FROM v_grupo))
             ORDER BY pa.jogador_id LOOP
        PERFORM fn_creditar(r.jogador_id, NEW.partida_id, 'CHEFE', v_tipo.xp,
                            CASE WHEN r.jogador_id = v_matador THEN NEW.ouro ELSE 0 END, NEW.id);
    END LOOP;
    RETURN NULL;
END $$;

CREATE INDEX IF NOT EXISTS ix_participacao_partida_grupo ON participacao (partida_id, grupo) WHERE grupo IS NOT NULL;
