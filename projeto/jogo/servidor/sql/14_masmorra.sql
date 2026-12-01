SET client_encoding = 'UTF8';  -- files are UTF-8 (avoids WIN1252 errors in psql on Windows)
-- =============================================================================
-- MAPAS v2 — 14_masmorra.sql (pacote M · Fase 3): o modo MASMORRA de ponta a ponta
--
--   terreno ............ 7 Piso, 8 Parede (bloqueia), 9 Escada, 10 Extração
--   partida ............ modo (CLASSICO | MASMORRA | PVPVE), andar atual e total de andares
--   andar / andar_tile . cada andar gerado (semente, tamanho, grupo) e o terreno de cada tile
--   participacao ....... resultado (EM_JOGO | EXTRAIU | MORREU), rodada em que caiu, vaga da classe
--   inimigo ............ estado_chefe (jsonb de motor/chefes.py) e vida_max (vida escalada pelo grupo)
--   tile_perigo ........ poças de veneno e gelo deixados pelos chefes (efeito em quem pisa/fica)
--
--   RN10 (versão do jogo) até 4 jogadores no CLASSICO e 8 na MASMORRA
--   RN11 (versão do jogo) na masmorra só se entra enquanto a expedição está no 1º andar
--   RN14 (versão do jogo) na masmorra matar todos os inimigos do andar não encerra a partida
--   RN17 (versão do jogo) cada classe 1 vez no CLASSICO; até 2 vezes na MASMORRA (vaga_classe)
--   RN24 ............... inimigo da masmorra fica num tile transitável do andar atual
--   RN25 ............... extrair/morrer: resultado definitivo, extração no portal (no último andar
--                        só com o chefe morto); garante ou perde o loot DAQUELE jogador e encerra
--                        a partida quando ninguém mais está EM_JOGO
--   chefe 2×2 .......... o golpe em qualquer dos 4 tiles acerta; enterrado ignora dano;
--                        vulnerável recebe ×1,5 (espelha chefes.MULT_DANO_VULNERAVEL)
--
-- A geração do andar, a IA do chefe e a expedição (criar, entrar, descer, extrair) ficam no
-- motor (masmorra.py, chefes.py, expedicao.py); aqui ficam os dados e a integridade.
-- Os scripts do curso (projeto/sql/01–07) não mudam: as versões do jogo das regras são
-- CREATE OR REPLACE das funções e trocas de restrição feitas aqui.
-- =============================================================================

-- Terrenos da masmorra ------------------------------------------------------------
INSERT INTO terreno (id, nome, transitavel) VALUES
    (7, 'Piso', true), (8, 'Parede', false), (9, 'Escada', true), (10, 'Extração', true)
ON CONFLICT (id) DO UPDATE SET nome = EXCLUDED.nome, transitavel = EXCLUDED.transitavel;
SELECT setval(pg_get_serial_sequence('terreno', 'id'), greatest(10, (SELECT max(id) FROM terreno)));

-- Partida: modo e andar --------------------------------------------------------------
ALTER TABLE partida
    ADD COLUMN IF NOT EXISTS modo    varchar(8) NOT NULL DEFAULT 'CLASSICO',
    ADD COLUMN IF NOT EXISTS andar   smallint,
    ADD COLUMN IF NOT EXISTS andares smallint;
ALTER TABLE partida
    DROP CONSTRAINT IF EXISTS ck_partida_modo,
    DROP CONSTRAINT IF EXISTS ck_partida_andar;
ALTER TABLE partida
    ADD CONSTRAINT ck_partida_modo CHECK (modo IN ('CLASSICO', 'MASMORRA', 'PVPVE')),
    ADD CONSTRAINT ck_partida_andar CHECK (
        (modo = 'MASMORRA' AND andares BETWEEN 1 AND 9 AND andar BETWEEN 1 AND andares)
        OR (modo <> 'MASMORRA' AND andar IS NULL AND andares IS NULL));

-- Andares gerados -------------------------------------------------------------------------
-- O andar inteiro sai de (região, número, total, semente, jogadores): guardar isso basta para
-- regerar o plano (salas, vagas); os tiles ficam gravados para o banco conferir posições.
CREATE TABLE IF NOT EXISTS andar (
    partida_id    integer  NOT NULL,
    numero        smallint NOT NULL,
    semente       bigint   NOT NULL,
    largura       smallint NOT NULL DEFAULT 16,
    altura        smallint NOT NULL DEFAULT 16,
    jogadores     smallint NOT NULL DEFAULT 1,      -- tamanho do grupo usado na geração (regera igual)
    grupo         smallint NOT NULL DEFAULT 1,      -- grupo para o qual o andar está escalado (cresce com reforços)
    rodada_inicio smallint NOT NULL DEFAULT 1,      -- rodada em que o grupo chegou ao andar
    CONSTRAINT pk_andar PRIMARY KEY (partida_id, numero),
    CONSTRAINT fk_andar_partida FOREIGN KEY (partida_id) REFERENCES partida (id) ON DELETE CASCADE,
    CONSTRAINT ck_andar_numero CHECK (numero BETWEEN 1 AND 9),
    CONSTRAINT ck_andar_tamanho_rn05 CHECK (largura BETWEEN 8 AND 32 AND altura BETWEEN 8 AND 32),
    CONSTRAINT ck_andar_jogadores CHECK (jogadores BETWEEN 1 AND 8 AND grupo BETWEEN 1 AND 8),
    CONSTRAINT ck_andar_rodada CHECK (rodada_inicio >= 1)
);

CREATE TABLE IF NOT EXISTS andar_tile (
    partida_id integer  NOT NULL,
    numero     smallint NOT NULL,
    x          smallint NOT NULL,
    y          smallint NOT NULL,
    terreno_id smallint NOT NULL,
    CONSTRAINT pk_andar_tile PRIMARY KEY (partida_id, numero, x, y),
    CONSTRAINT fk_andar_tile_andar FOREIGN KEY (partida_id, numero)
        REFERENCES andar (partida_id, numero) ON DELETE CASCADE,
    CONSTRAINT fk_andar_tile_terreno FOREIGN KEY (terreno_id) REFERENCES terreno (id),
    CONSTRAINT ck_andar_tile_coord_rn05 CHECK (x BETWEEN 0 AND 31 AND y BETWEEN 0 AND 31)   -- RN05
);

-- RN05 no andar: o tile cabe na grade daquele andar (16×16 hoje), não só na do curso (32×32)
CREATE OR REPLACE FUNCTION fn_andar_tile_rn05() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_andar andar%ROWTYPE;
BEGIN
    SELECT * INTO v_andar FROM andar WHERE partida_id = NEW.partida_id AND numero = NEW.numero;
    IF FOUND AND (NEW.x >= v_andar.largura OR NEW.y >= v_andar.altura) THEN
        RAISE EXCEPTION 'RN05: o tile (%, %) está fora do andar %×%', NEW.x, NEW.y, v_andar.largura, v_andar.altura
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS trg_andar_tile_rn05 ON andar_tile;
CREATE TRIGGER trg_andar_tile_rn05
    BEFORE INSERT OR UPDATE ON andar_tile
    FOR EACH ROW EXECUTE FUNCTION fn_andar_tile_rn05();

-- Participação: resultado na expedição -------------------------------------------------------
ALTER TABLE participacao
    ADD COLUMN IF NOT EXISTS resultado   varchar(7) NOT NULL DEFAULT 'EM_JOGO',
    ADD COLUMN IF NOT EXISTS caiu_rodada smallint,                 -- caiu (vida 0) nesta rodada: 1 rodada para ser levantado
    ADD COLUMN IF NOT EXISTS vaga_classe smallint   NOT NULL DEFAULT 1;
ALTER TABLE participacao
    DROP CONSTRAINT IF EXISTS ck_participacao_resultado,
    DROP CONSTRAINT IF EXISTS ck_participacao_vaga_classe,
    DROP CONSTRAINT IF EXISTS uq_participacao_classe_rn17;
ALTER TABLE participacao
    ADD CONSTRAINT ck_participacao_resultado CHECK (resultado IN ('EM_JOGO', 'EXTRAIU', 'MORREU')),
    ADD CONSTRAINT ck_participacao_vaga_classe CHECK (vaga_classe BETWEEN 1 AND 2),
    -- RN17 (versão do jogo): mesma restrição, com a vaga da classe; o clássico só usa a vaga 1
    ADD CONSTRAINT uq_participacao_classe_rn17 UNIQUE (partida_id, classe_id, vaga_classe);

-- Inimigo: estado do chefe e vida escalada pelo grupo ---------------------------------------------
ALTER TABLE inimigo
    ADD COLUMN IF NOT EXISTS estado_chefe jsonb,       -- EstadoChefe.para_dict() (fase, cooldowns, telegrafia...)
    ADD COLUMN IF NOT EXISTS vida_max     smallint;    -- NULL = tipo_inimigo.vida_maxima
ALTER TABLE inimigo DROP CONSTRAINT IF EXISTS ck_inimigo_vida_max;
ALTER TABLE inimigo ADD CONSTRAINT ck_inimigo_vida_max CHECK (vida_max IS NULL OR vida_max >= 1);

-- Perigos no chão (poça de veneno, gelo) -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS tile_perigo (
    partida_id integer     NOT NULL,
    x          smallint    NOT NULL,
    y          smallint    NOT NULL,
    efeito     varchar(12) NOT NULL,
    rodadas    smallint    NOT NULL,                 -- quantas fases dos inimigos o perigo ainda dura
    duracao    smallint    NOT NULL DEFAULT 2,       -- duração do efeito aplicado em quem pisa/fica
    CONSTRAINT pk_tile_perigo PRIMARY KEY (partida_id, x, y, efeito),
    CONSTRAINT fk_tile_perigo_partida FOREIGN KEY (partida_id) REFERENCES partida (id) ON DELETE CASCADE,
    CONSTRAINT ck_tile_perigo_coord_rn05 CHECK (x BETWEEN 0 AND 31 AND y BETWEEN 0 AND 31),
    CONSTRAINT ck_tile_perigo_efeito CHECK (efeito IN ('VENENO', 'QUEIMADURA', 'LENTO', 'CONGELADO')),
    CONSTRAINT ck_tile_perigo_rodadas CHECK (rodadas BETWEEN 1 AND 9),
    CONSTRAINT ck_tile_perigo_duracao CHECK (duracao BETWEEN 1 AND 5)
);

-- RN10 e RN11 (versão do jogo) -----------------------------------------------------------------------
-- Mesmas mensagens do curso; o limite depende do modo e a masmorra só aceita gente no 1º andar.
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

    v_limite := CASE WHEN v_partida.modo = 'MASMORRA' THEN 8 ELSE 4 END;
    SELECT count(*) INTO v_jogadores FROM participacao WHERE partida_id = NEW.partida_id;
    IF v_jogadores >= v_limite THEN
        RAISE EXCEPTION 'RN10: a partida % já tem % jogadores', NEW.partida_id, v_limite
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF v_partida.modo = 'MASMORRA' AND v_partida.andar > 1 THEN
        RAISE EXCEPTION 'RN11: a expedição % já desceu do 1º andar; só dá para entrar no começo', NEW.partida_id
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

-- RN17 (versão do jogo): na masmorra (até 8) cada classe tem 2 vagas. Roda depois da trava da
-- RN10 ("rn17" > "rn10"); a 3ª pessoa da mesma classe cai na UNIQUE uq_participacao_classe_rn17.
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
    END IF;
    RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS trg_participacao_rn17_vaga ON participacao;
CREATE TRIGGER trg_participacao_rn17_vaga
    BEFORE INSERT ON participacao
    FOR EACH ROW EXECUTE FUNCTION fn_participacao_vaga_classe();

-- RN14 (versão do jogo): na masmorra o fim é por extração/morte (RN25), não por andar limpo --------
CREATE OR REPLACE FUNCTION fn_verificar_vitoria() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM partida WHERE id = NEW.partida_id AND modo = 'MASMORRA') THEN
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

-- RN24: tile livre do andar -----------------------------------------------------------------------------
-- Transitável no andar atual, sem jogador, sem outro inimigo e fora do corpo de um chefe 2×2 vivo.
CREATE OR REPLACE FUNCTION fn_tile_livre_andar(p_partida integer, p_x integer, p_y integer, p_exceto integer)
RETURNS boolean
LANGUAGE sql STABLE AS $$
    SELECT EXISTS (SELECT 1 FROM partida p
                   JOIN andar_tile t ON t.partida_id = p.id AND t.numero = p.andar AND t.x = p_x AND t.y = p_y
                   JOIN terreno te ON te.id = t.terreno_id AND te.transitavel
                   WHERE p.id = p_partida)
       AND NOT EXISTS (SELECT 1 FROM participacao pa WHERE pa.partida_id = p_partida AND pa.x = p_x AND pa.y = p_y)
       AND NOT EXISTS (SELECT 1 FROM inimigo i JOIN tipo_inimigo ti ON ti.id = i.tipo_inimigo_id
                       WHERE i.partida_id = p_partida AND i.id IS DISTINCT FROM p_exceto
                         AND ((i.x = p_x AND i.y = p_y)
                              OR (i.vida_atual > 0 AND ti.tamanho > 1
                                  AND p_x BETWEEN i.x AND i.x + ti.tamanho - 1
                                  AND p_y BETWEEN i.y AND i.y + ti.tamanho - 1)))
$$;

-- Na masmorra o inimigo nasce/anda só em tile transitável do andar. Filhote de divisão (o gatilho
-- do slime em 13_inimigos.sql procura vaga no mapa 32×32 da região) é realocado para o tile livre
-- mais perto do pai; sem vaga, simplesmente não nasce.
CREATE OR REPLACE FUNCTION fn_inimigo_no_andar() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_andar smallint;
    v_pai   inimigo%ROWTYPE;
    v_vaga  record;
BEGIN
    SELECT andar INTO v_andar FROM partida WHERE id = NEW.partida_id AND modo = 'MASMORRA';
    IF v_andar IS NULL THEN
        RETURN NEW;
    END IF;
    IF TG_OP = 'INSERT' AND NEW.pai_id IS NOT NULL THEN
        IF fn_tile_livre_andar(NEW.partida_id, NEW.x, NEW.y, NULL) THEN
            RETURN NEW;
        END IF;
        SELECT * INTO v_pai FROM inimigo WHERE id = NEW.pai_id;
        SELECT t.x, t.y INTO v_vaga FROM andar_tile t
        WHERE t.partida_id = NEW.partida_id AND t.numero = v_andar
          AND abs(t.x - v_pai.x) + abs(t.y - v_pai.y) BETWEEN 1 AND 3
          AND fn_tile_livre_andar(NEW.partida_id, t.x, t.y, NULL)
        ORDER BY abs(t.x - v_pai.x) + abs(t.y - v_pai.y), t.x, t.y
        LIMIT 1;
        IF NOT FOUND THEN
            RETURN NULL;                                  -- sem vaga perto: o filhote não nasce
        END IF;
        NEW.x := v_vaga.x;
        NEW.y := v_vaga.y;
        RETURN NEW;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM andar_tile t JOIN terreno te ON te.id = t.terreno_id AND te.transitavel
                   WHERE t.partida_id = NEW.partida_id AND t.numero = v_andar AND t.x = NEW.x AND t.y = NEW.y) THEN
        RAISE EXCEPTION 'RN24: o inimigo não pode ficar em (%, %): não é chão do andar %', NEW.x, NEW.y, v_andar
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS trg_inimigo_rn24_andar ON inimigo;
CREATE TRIGGER trg_inimigo_rn24_andar
    BEFORE INSERT OR UPDATE OF x, y ON inimigo
    FOR EACH ROW EXECUTE FUNCTION fn_inimigo_no_andar();

-- Chefe: enterrado não recebe dano; vulnerável recebe ×1,5 ---------------------------------------------
-- Roda depois do escudo ("trg_inimigo_0_defesa" < "trg_inimigo_1_chefe"). Veneno/queimadura
-- (mapas.dano_direto) não são multiplicados.
CREATE OR REPLACE FUNCTION fn_inimigo_chefe_dano() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    c_mult CONSTANT numeric := 1.5;           -- chefes.MULT_DANO_VULNERAVEL
    v_dano integer;
BEGIN
    IF NEW.estado_chefe IS NULL OR NEW.vida_atual >= OLD.vida_atual THEN
        RETURN NEW;
    END IF;
    IF coalesce((NEW.estado_chefe ->> 'enterrado')::boolean, false) THEN
        NEW.vida_atual := OLD.vida_atual;      -- debaixo da areia nada o alcança
        RETURN NEW;
    END IF;
    IF coalesce((NEW.estado_chefe ->> 'vulneravel')::integer, 0) > 0
       AND coalesce(current_setting('mapas.dano_direto', true), '') <> '1' THEN
        v_dano := OLD.vida_atual - NEW.vida_atual;
        NEW.vida_atual := greatest(OLD.vida_atual - ceil(v_dano * c_mult)::integer, 0);
    END IF;
    RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS trg_inimigo_1_chefe ON inimigo;
CREATE TRIGGER trg_inimigo_1_chefe
    BEFORE UPDATE OF vida_atual ON inimigo
    FOR EACH ROW EXECUTE FUNCTION fn_inimigo_chefe_dano();

-- Chefe 2×2 como alvo ----------------------------------------------------------------------------------------
-- O inimigo grande é UMA linha ancorada no canto superior esquerdo (x, y) e ocupa x..x+1, y..y+1.
-- As regras de jogada (12_itens.sql) olham só o tile (x, y) do inimigo; para o golpe valer em
-- qualquer tile do corpo, a âncora vai para o tile do corpo mais perto do alvo antes da jogada
-- ("trg_jogada_0_chefe" roda antes de "trg_jogada_rn12_rn13") e volta depois do efeito
-- ("trg_jogada_z_chefe" roda depois de "trg_jogada_efeito"). Tudo na mesma transação.
CREATE OR REPLACE FUNCTION fn_jogada_chefe_alvo() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    r         record;
    v_x       integer;
    v_y       integer;
    v_ancoras text := '';
BEGIN
    FOR r IN SELECT i.id, i.x, i.y, t.tamanho FROM inimigo i JOIN tipo_inimigo t ON t.id = i.tipo_inimigo_id
             WHERE i.partida_id = NEW.partida_id AND i.vida_atual > 0 AND t.tamanho > 1
             ORDER BY i.id FOR UPDATE OF i LOOP
        v_x := least(greatest(NEW.alvo_x, r.x), r.x + r.tamanho - 1);
        v_y := least(greatest(NEW.alvo_y, r.y), r.y + r.tamanho - 1);
        IF (v_x <> r.x OR v_y <> r.y)
           AND NOT EXISTS (SELECT 1 FROM inimigo o WHERE o.partida_id = NEW.partida_id AND o.x = v_x AND o.y = v_y) THEN
            UPDATE inimigo SET x = v_x, y = v_y WHERE id = r.id;
            v_ancoras := v_ancoras || r.id || ':' || r.x || ':' || r.y || ';';
        END IF;
    END LOOP;
    PERFORM set_config('mapas.ancoras', v_ancoras, true);
    RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS trg_jogada_0_chefe ON jogada;
CREATE TRIGGER trg_jogada_0_chefe
    BEFORE INSERT ON jogada
    FOR EACH ROW EXECUTE FUNCTION fn_jogada_chefe_alvo();

CREATE OR REPLACE FUNCTION fn_jogada_chefe_volta() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_ancoras text := coalesce(current_setting('mapas.ancoras', true), '');
    v_item    text;
    v_partes  text[];
BEGIN
    IF v_ancoras <> '' THEN
        FOREACH v_item IN ARRAY string_to_array(v_ancoras, ';') LOOP
            CONTINUE WHEN v_item = '';
            v_partes := string_to_array(v_item, ':');
            UPDATE inimigo SET x = v_partes[2]::smallint, y = v_partes[3]::smallint
            WHERE id = v_partes[1]::integer;
        END LOOP;
        PERFORM set_config('mapas.ancoras', '', true);
    END IF;
    RETURN NULL;
END $$;
DROP TRIGGER IF EXISTS trg_jogada_z_chefe ON jogada;
CREATE TRIGGER trg_jogada_z_chefe
    AFTER INSERT ON jogada
    FOR EACH ROW EXECUTE FUNCTION fn_jogada_chefe_volta();

-- RN25: quem saiu da expedição não age mais ---------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_jogada_expedicao() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM participacao WHERE partida_id = NEW.partida_id AND jogador_id = NEW.jogador_id
                                            AND resultado <> 'EM_JOGO') THEN
        RAISE EXCEPTION 'RN25: você já saiu da expedição'
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS trg_jogada_0_expedicao ON jogada;
CREATE TRIGGER trg_jogada_0_expedicao
    BEFORE INSERT ON jogada
    FOR EACH ROW EXECUTE FUNCTION fn_jogada_expedicao();

-- Quem extraiu ou morreu fica sempre pronto e sem ações: não trava o grupo nem age por engano.
CREATE OR REPLACE FUNCTION fn_participacao_fora() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    NEW.pronto := true;
    NEW.acoes := 0;
    NEW.passos := 0;
    NEW.caiu_rodada := NULL;
    RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS trg_participacao_fora ON participacao;
CREATE TRIGGER trg_participacao_fora
    BEFORE UPDATE ON participacao
    FOR EACH ROW WHEN (NEW.resultado <> 'EM_JOGO')
    EXECUTE FUNCTION fn_participacao_fora();

-- RN25: extrair / morrer -----------------------------------------------------------------------------------
-- O resultado é definitivo. EXTRAIU exige estar vivo num tile de Extração do andar atual, na vez
-- do grupo, e no último andar só depois que o chefe cai. MORREU exige vida 0. Quem sai vai para
-- uma vaga fora do andar (x 16..23, y 31): libera o tile (RN06) e não vira alvo de ninguém.
CREATE OR REPLACE FUNCTION fn_participacao_resultado_rn25() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_partida partida%ROWTYPE;
    v_terreno smallint;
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
    IF v_partida.modo <> 'MASMORRA' THEN
        RAISE EXCEPTION 'RN25: extrair e morrer por jogador são regras da masmorra'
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
    ELSIF NEW.vida > 0 THEN
        RAISE EXCEPTION 'RN25: só morre quem caiu (vida 0)'
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;

    -- a trava na partida (acima) serializa as saídas: cada uma pega a próxima vaga
    SELECT count(*) INTO v_fora FROM participacao
    WHERE partida_id = NEW.partida_id AND resultado <> 'EM_JOGO';
    NEW.x := 16 + v_fora;
    NEW.y := 31;
    RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS trg_participacao_resultado_rn25 ON participacao;
CREATE TRIGGER trg_participacao_resultado_rn25
    BEFORE UPDATE OF resultado ON participacao
    FOR EACH ROW EXECUTE FUNCTION fn_participacao_resultado_rn25();

-- Depois de sair: o loot DAQUELE jogador (a lógica do fn_fim_partida_loot de 12_itens.sql,
-- filtrada por jogador) e o fim da partida quando ninguém mais está EM_JOGO.
-- Extraiu: o loot em risco vira garantido. Morreu: o loot em risco cai no chão onde ele caiu
-- (o "saco": um aliado ainda pode resgatar; se ninguém pegar, some no fim) e o bolso seguro fica.
CREATE OR REPLACE FUNCTION fn_participacao_saiu() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.resultado = 'EXTRAIU' THEN
        UPDATE item SET partida_id = NULL
        WHERE partida_id = NEW.partida_id AND jogador_id = NEW.jogador_id AND local <> 'CHAO';
    ELSE
        UPDATE item SET local = 'CHAO', jogador_id = NULL, x = OLD.x, y = OLD.y, girado = false
        WHERE partida_id = NEW.partida_id AND jogador_id = NEW.jogador_id AND local = 'MOCHILA';
        UPDATE item SET partida_id = NULL
        WHERE partida_id = NEW.partida_id AND jogador_id = NEW.jogador_id AND local = 'BOLSO';
    END IF;
    DELETE FROM efeito_ativo
    WHERE partida_id = NEW.partida_id AND alvo_tipo = 'JOGADOR' AND alvo_id = NEW.jogador_id;

    IF NOT EXISTS (SELECT 1 FROM participacao WHERE partida_id = NEW.partida_id AND resultado = 'EM_JOGO') THEN
        UPDATE partida
           SET situacao = CASE WHEN EXISTS (SELECT 1 FROM participacao
                                            WHERE partida_id = NEW.partida_id AND resultado = 'EXTRAIU')
                               THEN 'VITORIA' ELSE 'DERROTA' END,
               termino = greatest(now(), inicio), prazo_fase = NULL
         WHERE id = NEW.partida_id AND situacao = 'EM_ANDAMENTO';
    END IF;
    RETURN NULL;
END $$;
DROP TRIGGER IF EXISTS trg_participacao_saiu ON participacao;
CREATE TRIGGER trg_participacao_saiu
    AFTER UPDATE OF resultado ON participacao
    FOR EACH ROW
    WHEN (OLD.resultado = 'EM_JOGO' AND NEW.resultado <> 'EM_JOGO')
    EXECUTE FUNCTION fn_participacao_saiu();

-- Caído que é curado levanta: a contagem para morrer recomeça do zero.
CREATE OR REPLACE FUNCTION fn_participacao_levantou() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    NEW.caiu_rodada := NULL;
    RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS trg_participacao_levantou ON participacao;
CREATE TRIGGER trg_participacao_levantou
    BEFORE UPDATE OF vida ON participacao
    FOR EACH ROW WHEN (NEW.vida > 0 AND OLD.caiu_rodada IS NOT NULL)
    EXECUTE FUNCTION fn_participacao_levantou();

-- Perigo no chão: quem PISA (termina o movimento) numa poça/gelo pega o efeito na hora.
-- Quem FICA em cima pega de novo a cada fase dos inimigos (motor/expedicao.py).
CREATE OR REPLACE FUNCTION fn_participacao_perigo() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.vida = 0 OR NEW.resultado <> 'EM_JOGO' THEN
        RETURN NULL;
    END IF;
    INSERT INTO efeito_ativo (partida_id, alvo_tipo, alvo_id, efeito, rodadas, intensidade)
    SELECT NEW.partida_id, 'JOGADOR', NEW.jogador_id, tp.efeito, tp.duracao, fn_intensidade_efeito(tp.efeito)
    FROM tile_perigo tp
    WHERE tp.partida_id = NEW.partida_id AND tp.x = NEW.x AND tp.y = NEW.y
    ON CONFLICT (partida_id, alvo_tipo, alvo_id, efeito) DO UPDATE
        SET rodadas = greatest(efeito_ativo.rodadas, EXCLUDED.rodadas),
            intensidade = greatest(efeito_ativo.intensidade, EXCLUDED.intensidade);
    RETURN NULL;
END $$;
DROP TRIGGER IF EXISTS trg_participacao_perigo ON participacao;
CREATE TRIGGER trg_participacao_perigo
    AFTER UPDATE OF x, y ON participacao
    FOR EACH ROW
    WHEN (NEW.x IS DISTINCT FROM OLD.x OR NEW.y IS DISTINCT FROM OLD.y)
    EXECUTE FUNCTION fn_participacao_perigo();

CREATE INDEX IF NOT EXISTS idx_tile_perigo_partida ON tile_perigo (partida_id);
