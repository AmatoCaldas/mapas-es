SET client_encoding = 'UTF8';  -- files are UTF-8 (avoids WIN1252 errors in psql on Windows)
-- =============================================================================
-- MAPAS v3 — 21_golpes.sql — golpes das armas com formato (pacote N)
--
-- A geometria (que tiles o golpe cobre, quem ele pega, empurrão) é do servidor: motor/padroes.py,
-- com espelho no cliente. O banco continua árbitro do resto: a jogada valida posse, ações, fase,
-- alcance até T e munição (fn_processar_jogada); os alvos calculados viram linhas em jogada_alvo e
-- um gatilho aplica dano/cura/escudo × fator com a lógica de sempre (escudo, TANQUE, chefe
-- vulnerável/enterrado, PvP ×2 só em outro grupo, efeito da carta e da munição, morto_por, cura até
-- vida_max). jogada.efeito passa a ser a soma real do que entrou nos alvos.
--
--   carta.padrao ....... formato do golpe (UNICO, VARREDURA, ESTOCADA… ARQUITETURA_V3.md, seção 3)
--   carta.padrao_params  largura, comprimento, saltos, distancia, raio, impactos, empurra, puxa, flanco
--   jogada.padrao/base . golpe com padrão: o valor por alvo (antes do fator) fica na jogada
--   jogada_alvo ........ um alvo por linha: (jogada, tipo, id) é a PK — ninguém leva o mesmo golpe 2×
--   RN51 ............... alvos só na transação da jogada, do lado certo, no tile dele e dentro do golpe
--   RN52 ............... impacto (empurrão contra parede/unidade) só cresce e só em golpe de ataque
--
-- Só as ARMAS ganham padrão nesta onda; consumíveis e pergaminhos seguem pela área da v2 (a
-- onda 2 preenche o padrão deles). Idempotente: o migrar.py pode reaplicar. Numa transação só
-- (gatilhos de jogada trocados sem janela, com o container da v2 ainda atendendo).
-- =============================================================================

BEGIN;

-- Padrão na carta ----------------------------------------------------------------------------------
ALTER TABLE carta
    ADD COLUMN IF NOT EXISTS padrao        varchar(12),
    ADD COLUMN IF NOT EXISTS padrao_params jsonb NOT NULL DEFAULT '{}'::jsonb;
ALTER TABLE carta DROP CONSTRAINT IF EXISTS ck_carta_padrao;
ALTER TABLE carta ADD CONSTRAINT ck_carta_padrao CHECK (padrao IN
    ('UNICO', 'VARREDURA', 'ESTOCADA', 'GIRO', 'CRUZ', 'PROJETIL', 'PERFURANTE', 'RICOCHETE',
     'CORRENTE', 'CONE', 'AREA', 'DOMO', 'PROPRIO', 'PONTO', 'MURALHA', 'CHUVA'));
ALTER TABLE carta DROP CONSTRAINT IF EXISTS ck_carta_padrao_params;
ALTER TABLE carta ADD CONSTRAINT ck_carta_padrao_params CHECK (jsonb_typeof(padrao_params) = 'object');

-- Armas do catálogo v3 (seção 5). Martelo e Machado batem em vários: valor menor que na v2.
UPDATE carta c SET padrao = v.padrao, padrao_params = v.params::jsonb
FROM (VALUES
    (3,  'VARREDURA',  '{"largura": 3}'),
    (7,  'UNICO',      '{"flanco": 1.5}'),
    (31, 'ESTOCADA',   '{"comprimento": 2}'),
    (32, 'GIRO',       '{}'),
    (5,  'CRUZ',       '{"empurra": 1}'),
    (23, 'PROJETIL',   '{}'),
    (27, 'PERFURANTE', '{}'),
    (29, 'RICOCHETE',  '{"saltos": 2, "distancia": 2}'),
    (10, 'ESTOCADA',   '{"comprimento": 2}'),
    (34, 'VARREDURA',  '{"largura": 5}'),
    (43, 'GIRO',       '{}'),
    (11, 'PROPRIO',    '{}'),
    (14, 'PROPRIO',    '{}'),
    (33, 'PROPRIO',    '{}'),
    (16, 'DOMO',       '{"raio": 1}')
) AS v (id, padrao, params)
WHERE c.id = v.id AND c.tipo_item = 'ARMA';

UPDATE carta_ataque SET dano = 7 WHERE carta_id = 5 AND dano <> 7;         -- Martelo Sísmico (cruz)
UPDATE carta_ataque SET dano = 6 WHERE carta_id = 32 AND dano <> 6;        -- Machado de Guerra (giro)
UPDATE carta SET efeito = 'SANGRAMENTO', efeito_duracao = 2                -- Lâmina do Rei sangra
WHERE id = 34 AND efeito IS NULL;
UPDATE carta SET descricao = v.descricao
FROM (VALUES
    (3,  'Varre os 3 tiles à sua frente.'),
    (7,  'Golpe rápido; +50% se outro aliado estiver colado no alvo. Faz sangrar.'),
    (31, 'Estocada que perfura 2 tiles em linha.'),
    (32, 'Gira e acerta todos os 8 tiles ao redor. Faz sangrar.'),
    (5,  'Acerta o alvo e os 4 vizinhos e empurra 1 tile; bater na parede dói mais. Atordoa.'),
    (23, 'Flecha em linha: para no primeiro que encontrar. Pedra segura o tiro.'),
    (27, 'Virote que atravessa todos na linha até o alcance.'),
    (29, 'Raio que ricocheteia em até 2 inimigos próximos (60% e 40%).'),
    (10, 'Estocada envenenada que perfura 2 tiles em linha.'),
    (34, 'Varre 5 tiles à sua frente. Faz sangrar.'),
    (43, 'Gira em chamas e acerta todos ao redor.'),
    (16, 'Escudo em você e nos aliados colados.')
) AS v (id, descricao)
WHERE carta.id = v.id;

-- Jogada com padrão ---------------------------------------------------------------------------------
ALTER TABLE jogada
    ADD COLUMN IF NOT EXISTS padrao varchar(12),
    ADD COLUMN IF NOT EXISTS base   smallint;

CREATE TABLE IF NOT EXISTS jogada_alvo (
    jogada_id bigint       NOT NULL,
    alvo_tipo varchar(7)   NOT NULL,
    alvo_id   integer      NOT NULL,
    x         smallint     NOT NULL,          -- tile do golpe que pegou nele
    y         smallint     NOT NULL,
    fator     numeric(3,2) NOT NULL DEFAULT 1,
    impacto   smallint     NOT NULL DEFAULT 0, -- dano extra de quem foi empurrado contra algo
    efeito    smallint     NOT NULL DEFAULT 0, -- o que de fato entrou (dano na vida, escudo ou cura)
    CONSTRAINT pk_jogada_alvo PRIMARY KEY (jogada_id, alvo_tipo, alvo_id),
    CONSTRAINT fk_jogada_alvo_jogada FOREIGN KEY (jogada_id) REFERENCES jogada (id) ON DELETE CASCADE,
    CONSTRAINT ck_jogada_alvo_tipo CHECK (alvo_tipo IN ('INIMIGO', 'JOGADOR')),
    CONSTRAINT ck_jogada_alvo_coord CHECK (x BETWEEN 0 AND 31 AND y BETWEEN 0 AND 31),
    CONSTRAINT ck_jogada_alvo_fator CHECK (fator > 0 AND fator <= 2),
    CONSTRAINT ck_jogada_alvo_impacto CHECK (impacto BETWEEN 0 AND 9),
    CONSTRAINT ck_jogada_alvo_efeito CHECK (efeito >= 0)
);

-- Até onde (Manhattan a partir do herói) um padrão pode chegar com o alcance efetivo. Espelha a
-- geometria de motor/padroes.py; é a trava do banco contra alvo inventado longe do golpe.
CREATE OR REPLACE FUNCTION fn_golpe_alcance_max(p_padrao varchar, p_params jsonb, p_alcance integer)
RETURNS integer LANGUAGE sql IMMUTABLE AS $$
    SELECT CASE p_padrao
        WHEN 'VARREDURA'  THEN 1 + (coalesce((p_params ->> 'largura')::integer, 3) - 1) / 2
        WHEN 'ESTOCADA'   THEN coalesce((p_params ->> 'comprimento')::integer, 1)
        WHEN 'GIRO'       THEN 2
        WHEN 'CRUZ'       THEN p_alcance + 1
        WHEN 'RICOCHETE'  THEN p_alcance + coalesce((p_params ->> 'saltos')::integer, 0)
                                         * (coalesce((p_params ->> 'distancia')::integer, 0) + 1)
        WHEN 'CORRENTE'   THEN p_alcance + coalesce((p_params ->> 'saltos')::integer, 0)
                                         * (coalesce((p_params ->> 'distancia')::integer, 0) + 1)
        WHEN 'CONE'       THEN 2 * coalesce((p_params ->> 'comprimento')::integer, 1) - 1
        WHEN 'AREA'       THEN p_alcance + coalesce((p_params ->> 'raio')::integer, 0)
        WHEN 'DOMO'       THEN p_alcance + coalesce((p_params ->> 'raio')::integer, 0)
        WHEN 'CHUVA'      THEN p_alcance + 2
        WHEN 'MURALHA'    THEN p_alcance + coalesce((p_params ->> 'comprimento')::integer, 1) / 2
        WHEN 'PROPRIO'    THEN 0
        ELSE p_alcance
    END
$$;

-- RN12, RN13, RN15, RN16, RN18, RN21 (12_itens.sql) + v3: carta com padrão não aplica nada aqui —
-- valida e consome como sempre, guarda o valor por alvo em NEW.base e libera a transação para os
-- alvos (mapas.golpe = id da jogada); o efeito vem da soma de jogada_alvo. Sem padrão, igual à v2
-- (área em losango, PvP ×2 e grupos do 16_pvpve.sql, cura até vida_max do 15_progressao.sql).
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
        RAISE EXCEPTION 'RN16: você já usou as 2 ações desta rodada'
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

-- Efeito da carta no alvo (13_inimigos.sql) — golpe com padrão aplica o efeito por alvo em
-- jogada_alvo (só em quem foi atingido de verdade); aqui só limpa o contexto, como antes.
CREATE OR REPLACE FUNCTION fn_jogada_efeito() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    c_antidoto CONSTANT smallint := 41;     -- Antídoto: limpa os efeitos do aliado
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
          AND pa.partida_id = NEW.partida_id
          AND abs(pa.x - NEW.alvo_x) + abs(pa.y - NEW.alvo_y) <= v_area;
    END IF;
    RETURN NULL;
END $$;

-- Aplicação por alvo --------------------------------------------------------------------------------
-- Contexto que os gatilhos de inimigo/participação leem (13, 15, 16): de onde vem o golpe (escudo
-- frontal do TANQUE), quem leva o abate (morto_por, ultimo_atacante, abate PvP) e se é cura.
CREATE OR REPLACE FUNCTION fn_golpe_contexto(p_jogador integer, p_x integer, p_y integer, p_cura boolean)
RETURNS void LANGUAGE plpgsql AS $$
BEGIN
    PERFORM set_config('mapas.atacante', coalesce(p_x || ',' || p_y, ''), true);
    PERFORM set_config('mapas.autor', coalesce(p_jogador::text, ''), true);
    PERFORM set_config('mapas.jogador', coalesce(p_jogador::text, ''), true);
    PERFORM set_config('mapas.cura', CASE WHEN p_cura THEN '1' ELSE '' END, true);
END $$;

-- Efeito de estado da carta (a munição manda: Flecha de Fogo queima) num alvo.
CREATE OR REPLACE FUNCTION fn_golpe_estado(p_jogada jogada, p_tipo varchar, p_alvo integer)
RETURNS void LANGUAGE plpgsql AS $$
DECLARE
    v_efeito  varchar(12);
    v_duracao smallint;
BEGIN
    SELECT c.efeito, c.efeito_duracao INTO v_efeito, v_duracao FROM carta c WHERE c.id = p_jogada.carta_id;
    IF p_jogada.municao_carta_id IS NOT NULL THEN
        SELECT coalesce(c.efeito, v_efeito), coalesce(c.efeito_duracao, v_duracao)
          INTO v_efeito, v_duracao FROM carta c WHERE c.id = p_jogada.municao_carta_id;
    END IF;
    IF v_efeito IS NULL OR coalesce(v_duracao, 0) < 1 THEN
        RETURN;
    END IF;
    INSERT INTO efeito_ativo (partida_id, alvo_tipo, alvo_id, efeito, rodadas, intensidade, aplicado_por)
    VALUES (p_jogada.partida_id, p_tipo, p_alvo, v_efeito, v_duracao, fn_intensidade_efeito(v_efeito),
            p_jogada.jogador_id)
    ON CONFLICT (partida_id, alvo_tipo, alvo_id, efeito) DO UPDATE
        SET rodadas = greatest(efeito_ativo.rodadas, EXCLUDED.rodadas),
            intensidade = greatest(efeito_ativo.intensidade, EXCLUDED.intensidade),
            aplicado_por = EXCLUDED.aplicado_por;                  -- quem renovou leva o abate
END $$;

-- Golpe num inimigo: o UPDATE passa pelos gatilhos de sempre (escudo, TANQUE, chefe enterrado ou
-- vulnerável, autor do abate, divisão, RN14). Devolve a vida que de fato saiu.
CREATE OR REPLACE FUNCTION fn_golpe_no_inimigo(p_jogada jogada, p_alvo jogada_alvo, p_valor integer,
                                               p_golpe boolean) RETURNS integer
LANGUAGE plpgsql AS $$
DECLARE
    v_inimigo inimigo%ROWTYPE;
    v_tamanho smallint;
    v_depois  integer;
BEGIN
    SELECT * INTO v_inimigo FROM inimigo
    WHERE id = p_alvo.alvo_id AND partida_id = p_jogada.partida_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'RN51: esse inimigo não está nesta partida'
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM carta WHERE id = p_jogada.carta_id AND categoria = 'ATAQUE') THEN
        RAISE EXCEPTION 'RN41: defesa e suporte só valem nos aliados'
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    SELECT tamanho INTO v_tamanho FROM tipo_inimigo WHERE id = v_inimigo.tipo_inimigo_id;
    IF p_golpe AND (p_alvo.x NOT BETWEEN v_inimigo.x AND v_inimigo.x + v_tamanho - 1
                    OR p_alvo.y NOT BETWEEN v_inimigo.y AND v_inimigo.y + v_tamanho - 1) THEN
        RAISE EXCEPTION 'RN51: o inimigo não está no tile (%, %)', p_alvo.x, p_alvo.y
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF v_inimigo.vida_atual = 0 THEN
        RETURN 0;                                         -- já caiu nesta jogada (ou antes)
    END IF;
    UPDATE inimigo SET vida_atual = vida_atual - least(p_valor, vida_atual), oculto = false
    WHERE id = v_inimigo.id RETURNING vida_atual INTO v_depois;                -- pode disparar RN14
    IF p_golpe AND v_depois > 0 THEN
        PERFORM fn_golpe_estado(p_jogada, 'INIMIGO', v_inimigo.id);
    END IF;
    RETURN v_inimigo.vida_atual - v_depois;
END $$;

-- Golpe num jogador: ataque só em outro grupo do Mapa do Chefe (RN40, ×2, escudo antes da vida;
-- o impacto do empurrão não dobra); defesa/suporte só no próprio grupo (RN41), cura até vida_max.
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
            WHERE partida_id = p_jogada.partida_id AND alvo_tipo = 'JOGADOR' AND alvo_id = v_jogador.jogador_id;
        END IF;
    END IF;
    RETURN v_valor;
END $$;

-- Aplica `p_valor` no alvo com o contexto do golpe e soma o resultado na jogada.
CREATE OR REPLACE FUNCTION fn_golpe_aplicar(p_jogada jogada, p_alvo jogada_alvo, p_valor integer,
                                            p_golpe boolean) RETURNS integer
LANGUAGE plpgsql AS $$
DECLARE
    v_lancador participacao%ROWTYPE;
    v_cura     boolean;
    v_efeito   integer;
BEGIN
    SELECT * INTO v_lancador FROM participacao
    WHERE partida_id = p_jogada.partida_id AND jogador_id = p_jogada.jogador_id;
    SELECT categoria = 'SUPORTE' INTO v_cura FROM carta WHERE id = p_jogada.carta_id;
    PERFORM fn_golpe_contexto(p_jogada.jogador_id, v_lancador.x, v_lancador.y, v_cura);
    IF p_alvo.alvo_tipo = 'INIMIGO' THEN
        v_efeito := fn_golpe_no_inimigo(p_jogada, p_alvo, p_valor, p_golpe);
    ELSE
        v_efeito := fn_golpe_no_jogador(p_jogada, p_alvo, p_valor, p_golpe);
    END IF;
    PERFORM fn_golpe_contexto(NULL, NULL, NULL, false);
    UPDATE jogada SET efeito = least(efeito + v_efeito, 32767) WHERE id = p_jogada.id;
    RETURN v_efeito;
END $$;

-- RN51: o alvo entra na mesma transação da jogada (mapas.golpe), só em golpe com padrão, e dentro
-- do alcance máximo do padrão a partir do herói (folga de 2 para o corpo de um chefe 2×2).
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
    v_maximo := fn_golpe_alcance_max(v_jogada.padrao, v_carta.padrao_params, coalesce(v_alcance, v_carta.alcance))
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

DROP TRIGGER IF EXISTS trg_jogada_alvo_rn51 ON jogada_alvo;
CREATE TRIGGER trg_jogada_alvo_rn51
    BEFORE INSERT ON jogada_alvo
    FOR EACH ROW EXECUTE FUNCTION fn_jogada_alvo_rn51();

-- RN52: depois de aplicado, o alvo só ganha impacto (o empurrão bateu em algo): o dano extra
-- entra pelo mesmo caminho, sem PvP ×2 nem efeito de estado.
CREATE OR REPLACE FUNCTION fn_jogada_alvo_rn52() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_jogada jogada%ROWTYPE;
BEGIN
    IF (NEW.jogada_id, NEW.alvo_tipo, NEW.alvo_id, NEW.x, NEW.y, NEW.fator)
       IS DISTINCT FROM (OLD.jogada_id, OLD.alvo_tipo, OLD.alvo_id, OLD.x, OLD.y, OLD.fator)
       OR NEW.impacto < OLD.impacto THEN
        RAISE EXCEPTION 'RN52: um golpe aplicado só pode ganhar impacto'
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    NEW.efeito := OLD.efeito;
    IF NEW.impacto = OLD.impacto THEN
        RETURN NEW;
    END IF;
    IF coalesce(current_setting('mapas.golpe', true), '') IS DISTINCT FROM NEW.jogada_id::text THEN
        RAISE EXCEPTION 'RN52: o impacto entra na mesma jogada do empurrão'
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    SELECT * INTO v_jogada FROM jogada WHERE id = NEW.jogada_id;
    IF NOT EXISTS (SELECT 1 FROM carta WHERE id = v_jogada.carta_id AND categoria = 'ATAQUE') THEN
        RAISE EXCEPTION 'RN52: só golpe de ataque empurra'
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    NEW.efeito := least(OLD.efeito + fn_golpe_aplicar(v_jogada, NEW, NEW.impacto - OLD.impacto, false), 32767);
    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS trg_jogada_alvo_rn52 ON jogada_alvo;
CREATE TRIGGER trg_jogada_alvo_rn52
    BEFORE UPDATE ON jogada_alvo
    FOR EACH ROW EXECUTE FUNCTION fn_jogada_alvo_rn52();

CREATE INDEX IF NOT EXISTS idx_jogada_alvo_alvo ON jogada_alvo (alvo_tipo, alvo_id);

COMMIT;
