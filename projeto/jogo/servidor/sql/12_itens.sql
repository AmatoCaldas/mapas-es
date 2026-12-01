SET client_encoding = 'UTF8';  -- files are UTF-8 (avoids WIN1252 errors in psql on Windows)
-- =============================================================================
-- MAPAS v2 — 12_itens.sql — mochila estilo RE4 (pacote B, Fase 1)
--
--   carta ............. ganha formato (largura×altura), pilha, tipo de item, munição, raridade, preço, ícone, área
--   mochila ........... grade por jogador (6×4 no começo), capacidade do baú, bolso seguro
--   item .............. instância de uma carta: MOCHILA, BAU, BOLSO ou CHAO (de uma partida)
--   RN19 .............. itens não se sobrepõem na mochila        (EXCLUDE USING gist + btree_gist)
--   RN20 .............. item cabe na grade/baú/bolso do dono      (gatilho em item)
--   RN21 .............. arma à distância exige e gasta 1 munição  (gatilho de jogada)
--   RN22 .............. pilha não passa do limite da carta        (gatilho em item)
--   receita ........... par de cartas que combinam (Erva + Erva = Mistura)
--   jogada ............ passa a usar uma instância da mochila (item_id); ARMA não é consumida;
--                       efeito = dano REAL (depois do escudo/TANQUE); guarda a carta da munição gasta
--   fim de partida .... VITORIA garante o loot em risco de quem está de pé; quem caiu, DERROTA e
--                       ABANDONADA perdem (e o chão é limpo). fn_loot_garantir/fn_loot_perder fazem
--                       o mesmo por jogador (extração/morte da masmorra) e contam os itens no resumo
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS btree_gist;   -- extensão "trusted": o dono do banco pode criar

-- Carta vira item ---------------------------------------------------------------
ALTER TABLE carta
    ADD COLUMN IF NOT EXISTS tipo_item varchar(10) NOT NULL DEFAULT 'CONSUMIVEL',
    ADD COLUMN IF NOT EXISTS largura   smallint    NOT NULL DEFAULT 1,
    ADD COLUMN IF NOT EXISTS altura    smallint    NOT NULL DEFAULT 1,
    ADD COLUMN IF NOT EXISTS empilha   smallint    NOT NULL DEFAULT 1,
    ADD COLUMN IF NOT EXISTS municao   varchar(8),
    ADD COLUMN IF NOT EXISTS raridade  varchar(8)  NOT NULL DEFAULT 'COMUM',
    ADD COLUMN IF NOT EXISTS preco     integer     NOT NULL DEFAULT 10,
    ADD COLUMN IF NOT EXISTS icone     varchar(40),
    ADD COLUMN IF NOT EXISTS area      smallint    NOT NULL DEFAULT 0;

ALTER TABLE carta
    DROP CONSTRAINT IF EXISTS ck_carta_tipo_item,
    DROP CONSTRAINT IF EXISTS ck_carta_formato,
    DROP CONSTRAINT IF EXISTS ck_carta_empilha,
    DROP CONSTRAINT IF EXISTS ck_carta_municao,
    DROP CONSTRAINT IF EXISTS ck_carta_raridade,
    DROP CONSTRAINT IF EXISTS ck_carta_preco,
    DROP CONSTRAINT IF EXISTS ck_carta_area,
    DROP CONSTRAINT IF EXISTS ck_carta_municao_tipo,
    DROP CONSTRAINT IF EXISTS ck_carta_tesouro;
ALTER TABLE carta
    ADD CONSTRAINT ck_carta_tipo_item CHECK (tipo_item IN ('ARMA', 'CONSUMIVEL', 'MUNICAO', 'TESOURO')),
    ADD CONSTRAINT ck_carta_formato CHECK (largura BETWEEN 1 AND 3 AND altura BETWEEN 1 AND 3),
    ADD CONSTRAINT ck_carta_empilha CHECK (empilha BETWEEN 1 AND 20),
    ADD CONSTRAINT ck_carta_municao CHECK (municao IN ('FLECHA', 'VIROTE', 'MANA')),
    ADD CONSTRAINT ck_carta_raridade CHECK (raridade IN ('COMUM', 'INCOMUM', 'RARO', 'EPICO', 'LENDARIO')),
    ADD CONSTRAINT ck_carta_preco CHECK (preco >= 0),
    ADD CONSTRAINT ck_carta_area CHECK (area BETWEEN 0 AND 3),
    -- munição pertence a uma família; tesouro não tem família (só se vende)
    ADD CONSTRAINT ck_carta_municao_tipo CHECK (
        (tipo_item = 'MUNICAO' AND municao IS NOT NULL AND categoria = 'ATAQUE')
        OR (tipo_item = 'ARMA')
        OR (tipo_item IN ('CONSUMIVEL', 'TESOURO') AND municao IS NULL)),
    ADD CONSTRAINT ck_carta_tesouro CHECK (tipo_item <> 'TESOURO' OR categoria = 'SUPORTE');

-- RN04 revisto: munição é bônus (pode ser +0) e tesouro/antídoto não curam.
-- O "> 0" passa a valer por tipo de item, num gatilho (CHECK não enxerga a carta).
ALTER TABLE carta_ataque DROP CONSTRAINT IF EXISTS ck_carta_ataque_dano_rn04;
ALTER TABLE carta_ataque ADD CONSTRAINT ck_carta_ataque_dano_rn04 CHECK (dano >= 0);
ALTER TABLE carta_suporte DROP CONSTRAINT IF EXISTS ck_carta_suporte_cura_rn04;
ALTER TABLE carta_suporte ADD CONSTRAINT ck_carta_suporte_cura_rn04 CHECK (cura >= 0);

CREATE OR REPLACE FUNCTION fn_validar_dano_rn04() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.dano = 0 AND NOT EXISTS (SELECT 1 FROM carta WHERE id = NEW.carta_id AND tipo_item = 'MUNICAO') THEN
        RAISE EXCEPTION 'RN04: só munição pode ter dano 0 (é bônus somado ao da arma)'
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS trg_carta_ataque_rn04 ON carta_ataque;
CREATE TRIGGER trg_carta_ataque_rn04
    BEFORE INSERT OR UPDATE ON carta_ataque
    FOR EACH ROW EXECUTE FUNCTION fn_validar_dano_rn04();

-- Catálogo (ARQUITETURA_V2.md, seção 4) --------------------------------------
-- Preço por raridade: COMUM 10 · INCOMUM 30 · RARO 80 · EPICO 200 · LENDARIO 500 (tesouros: tabela)
BEGIN;
CREATE TEMP TABLE _catalogo (
    id smallint, tipo_item varchar(10), largura smallint, altura smallint, empilha smallint,
    municao varchar(8), raridade varchar(8), icone varchar(40), area smallint, preco integer
) ON COMMIT DROP;

-- as cartas novas (23–47) entram antes do UPDATE em lote: a munição precisa existir como MUNICAO
-- antes da linha de carta_ataque com dano 0 (RN04 revisto)
INSERT INTO carta (id, nome, descricao, alcance, categoria, criada_por, tipo_item, municao) VALUES
    (23, 'Arco Curto',          'Arco leve. Cada disparo gasta 1 flecha.',               4, 'ATAQUE',  1, 'ARMA',       'FLECHA'),
    (24, 'Flecha',              'Flecha comum para arcos.',                               0, 'ATAQUE',  1, 'MUNICAO',    'FLECHA'),
    (25, 'Flecha de Fogo',      'Flecha embebida em pólvora: queima o alvo.',             0, 'ATAQUE',  1, 'MUNICAO',    'FLECHA'),
    (26, 'Flecha de Gelo',      'Ponta de cristal gelado: deixa o alvo lento.',           0, 'ATAQUE',  2, 'MUNICAO',    'FLECHA'),
    (27, 'Besta',               'Pesada e precisa. Cada disparo gasta 1 virote.',         5, 'ATAQUE',  2, 'ARMA',       'VIROTE'),
    (28, 'Virote',              'Seta curta e grossa para bestas.',                       0, 'ATAQUE',  2, 'MUNICAO',    'VIROTE'),
    (29, 'Cajado Arcano',       'Canaliza mana em rajadas. Gasta 1 cristal por disparo.', 4, 'ATAQUE',  1, 'ARMA',       'MANA'),
    (30, 'Cristal de Mana',     'Mana condensada para cajados.',                          0, 'ATAQUE',  1, 'MUNICAO',    'MANA'),
    (31, 'Lança',               'Alcança o inimigo a dois passos.',                       2, 'ATAQUE',  2, 'ARMA',       NULL),
    (32, 'Machado de Guerra',   'Corte brutal que faz sangrar.',                          1, 'ATAQUE',  2, 'ARMA',       NULL),
    (33, 'Escudo Torre',        'Muralha portátil.',                                      0, 'DEFESA',  1, 'ARMA',       NULL),
    (34, 'Lâmina do Rei',       'A espada dos antigos reis.',                             1, 'ATAQUE',  1, 'ARMA',       NULL),
    (35, 'Erva Verde',          'Cura um pouco. Combine com outra erva.',                 0, 'SUPORTE', 2, 'CONSUMIVEL', NULL),
    (36, 'Erva Vermelha',       'Sozinha quase não cura; misturada, faz milagres.',       0, 'SUPORTE', 2, 'CONSUMIVEL', NULL),
    (37, 'Mistura Verde',       'Duas ervas verdes: cura boa.',                           0, 'SUPORTE', 2, 'CONSUMIVEL', NULL),
    (38, 'Mistura Vermelha',    'Erva verde com vermelha: cura forte.',                   0, 'SUPORTE', 2, 'CONSUMIVEL', NULL),
    (39, 'Bomba',               'Explode e atinge tudo em volta do alvo.',                3, 'ATAQUE',  1, 'CONSUMIVEL', NULL),
    (40, 'Pólvora',             'Arde nos olhos. Combine para fazer bombas e flechas.',   2, 'ATAQUE',  1, 'CONSUMIVEL', NULL),
    (41, 'Antídoto',            'Limpa venenos e males do corpo.',                        0, 'SUPORTE', 2, 'CONSUMIVEL', NULL),
    (42, 'Poção Grande',        'Recupera metade da vida.',                               0, 'SUPORTE', 1, 'CONSUMIVEL', NULL),
    (43, 'Garra do Dragão',     'Arrancada de um dragão. Queima o que corta.',            1, 'ATAQUE',  1, 'ARMA',       NULL),
    (44, 'Moedas Antigas',      'Cunhagem esquecida. O Mercador aceita.',                 0, 'SUPORTE', 1, 'TESOURO',    NULL),
    (45, 'Rubi',                'Pedra rara. Vale um bom dinheiro.',                      0, 'SUPORTE', 1, 'TESOURO',    NULL),
    (46, 'Cálice de Ouro',      'Pesado e brilhante.',                                    0, 'SUPORTE', 1, 'TESOURO',    NULL),
    (47, 'Coroa do Rei Goblin', 'Troféu do chefe da floresta.',                           0, 'SUPORTE', 1, 'TESOURO',    NULL)
ON CONFLICT (id) DO NOTHING;
SELECT setval(pg_get_serial_sequence('carta', 'id'), greatest(47, (SELECT max(id) FROM carta)));

INSERT INTO carta_ataque (carta_id, dano) VALUES
    (23, 3), (24, 0), (25, 2), (26, 1), (27, 6), (28, 0), (29, 5), (30, 0), (31, 5), (32, 7),
    (34, 10), (39, 9), (40, 2), (43, 12)
ON CONFLICT (carta_id) DO NOTHING;
INSERT INTO carta_defesa (carta_id, bloqueio) VALUES (33, 9) ON CONFLICT (carta_id) DO NOTHING;
INSERT INTO carta_suporte (carta_id, cura) VALUES
    (35, 12), (36, 3), (37, 25), (38, 45), (41, 0), (42, 50), (44, 0), (45, 0), (46, 0), (47, 0)
ON CONFLICT (carta_id) DO NOTHING;

INSERT INTO _catalogo (id, tipo_item, largura, altura, empilha, municao, raridade, icone, area, preco) VALUES
    ( 1, 'CONSUMIVEL', 1, 1,  1, NULL,     'INCOMUM',  'pergaminho_gelo',    0, NULL),
    ( 2, 'CONSUMIVEL', 1, 1,  1, NULL,     'RARO',     'pergaminho_fogo',    1, NULL),
    ( 3, 'ARMA',       1, 3,  1, NULL,     'COMUM',    'espada',             0, NULL),
    ( 4, 'MUNICAO',    1, 1, 12, 'FLECHA', 'INCOMUM',  'flecha_certeira',    0, NULL),
    ( 5, 'ARMA',       2, 2,  1, NULL,     'RARO',     'martelo',            0, NULL),
    ( 6, 'CONSUMIVEL', 1, 1,  1, NULL,     'RARO',     'pergaminho_raio',    0, NULL),
    ( 7, 'ARMA',       1, 2,  1, NULL,     'COMUM',    'adaga',              0, NULL),
    ( 8, 'CONSUMIVEL', 1, 1,  1, NULL,     'INCOMUM',  'pergaminho_pedras',  1, NULL),
    ( 9, 'CONSUMIVEL', 1, 1,  1, NULL,     'RARO',     'pergaminho_vento',   0, NULL),
    (10, 'ARMA',       1, 3,  1, NULL,     'EPICO',    'lamina_sombria',     0, NULL),
    (11, 'ARMA',       2, 2,  1, NULL,     'COMUM',    'escudo_carvalho',    0, NULL),
    (12, 'CONSUMIVEL', 1, 1,  1, NULL,     'INCOMUM',  'pergaminho_muralha', 0, NULL),
    (13, 'CONSUMIVEL', 1, 1,  1, NULL,     'RARO',     'pergaminho_barreira',0, NULL),
    (14, 'ARMA',       2, 3,  1, NULL,     'RARO',     'armadura',           0, NULL),
    (15, 'CONSUMIVEL', 1, 2,  1, NULL,     'INCOMUM',  'manto',              0, NULL),
    (16, 'ARMA',       2, 2,  1, NULL,     'LENDARIO', 'egide',              0, NULL),
    (17, 'CONSUMIVEL', 1, 2,  1, NULL,     'INCOMUM',  'pocao_vida',         0, NULL),
    (18, 'CONSUMIVEL', 1, 1,  1, NULL,     'INCOMUM',  'pergaminho_bencao',  0, NULL),
    (19, 'CONSUMIVEL', 1, 1,  3, NULL,     'COMUM',    'cha',                0, NULL),
    (20, 'CONSUMIVEL', 1, 1,  2, NULL,     'INCOMUM',  'orvalho',            0, NULL),
    (21, 'CONSUMIVEL', 1, 2,  1, NULL,     'LENDARIO', 'elixir',             0, NULL),
    (22, 'CONSUMIVEL', 1, 1,  1, NULL,     'RARO',     'pergaminho_canto',   0, NULL),
    (23, 'ARMA',       1, 3,  1, 'FLECHA', 'COMUM',    'arco_curto',         0, NULL),
    (24, 'MUNICAO',    1, 1, 12, 'FLECHA', 'COMUM',    'flecha',             0, NULL),
    (25, 'MUNICAO',    1, 1, 12, 'FLECHA', 'INCOMUM',  'flecha_fogo',        0, NULL),
    (26, 'MUNICAO',    1, 1, 12, 'FLECHA', 'INCOMUM',  'flecha_gelo',        0, NULL),
    (27, 'ARMA',       2, 2,  1, 'VIROTE', 'RARO',     'besta',              0, NULL),
    (28, 'MUNICAO',    1, 1,  8, 'VIROTE', 'COMUM',    'virote',             0, NULL),
    (29, 'ARMA',       1, 3,  1, 'MANA',   'RARO',     'cajado',             0, NULL),
    (30, 'MUNICAO',    1, 1,  6, 'MANA',   'INCOMUM',  'cristal_mana',       0, NULL),
    (31, 'ARMA',       1, 3,  1, NULL,     'INCOMUM',  'lanca',              0, NULL),
    (32, 'ARMA',       2, 2,  1, NULL,     'RARO',     'machado',            0, NULL),
    (33, 'ARMA',       2, 3,  1, NULL,     'EPICO',    'escudo_torre',       0, NULL),
    (34, 'ARMA',       1, 3,  1, NULL,     'LENDARIO', 'lamina_rei',         0, NULL),
    (35, 'CONSUMIVEL', 1, 1,  3, NULL,     'COMUM',    'erva_verde',         0, NULL),
    (36, 'CONSUMIVEL', 1, 1,  3, NULL,     'INCOMUM',  'erva_vermelha',      0, NULL),
    (37, 'CONSUMIVEL', 1, 1,  1, NULL,     'INCOMUM',  'mistura_verde',      0, NULL),
    (38, 'CONSUMIVEL', 1, 1,  1, NULL,     'RARO',     'mistura_vermelha',   0, NULL),
    (39, 'CONSUMIVEL', 1, 1,  2, NULL,     'INCOMUM',  'bomba',              1, NULL),
    (40, 'CONSUMIVEL', 1, 1,  5, NULL,     'COMUM',    'polvora',            0, NULL),
    (41, 'CONSUMIVEL', 1, 1,  2, NULL,     'INCOMUM',  'antidoto',           0, NULL),
    (42, 'CONSUMIVEL', 1, 2,  1, NULL,     'RARO',     'pocao_grande',       0, NULL),
    (43, 'ARMA',       2, 2,  1, NULL,     'LENDARIO', 'garra_dragao',       0, NULL),
    (44, 'TESOURO',    1, 1, 10, NULL,     'COMUM',    'moedas',             0,   5),
    (45, 'TESOURO',    1, 1,  1, NULL,     'RARO',     'rubi',               0, 120),
    (46, 'TESOURO',    1, 2,  1, NULL,     'EPICO',    'calice',             0, 300),
    (47, 'TESOURO',    2, 2,  1, NULL,     'LENDARIO', 'coroa_goblin',       0, 800);

UPDATE carta c
   SET tipo_item = k.tipo_item, largura = k.largura, altura = k.altura, empilha = k.empilha,
       municao = k.municao, raridade = k.raridade, icone = k.icone, area = k.area,
       preco = coalesce(k.preco, CASE k.raridade WHEN 'COMUM' THEN 10 WHEN 'INCOMUM' THEN 30 WHEN 'RARO' THEN 80
                                                 WHEN 'EPICO' THEN 200 ELSE 500 END),
       -- munição não se lança sozinha: alcance 0 (o da arma é que vale)
       alcance = CASE WHEN k.tipo_item = 'MUNICAO' THEN 0 ELSE c.alcance END
  FROM _catalogo k
 WHERE k.id = c.id;
COMMIT;

-- Mochila (uma por jogador) -----------------------------------------------------
CREATE TABLE IF NOT EXISTS mochila (
    jogador_id     integer  NOT NULL,
    largura        smallint NOT NULL DEFAULT 6,
    altura         smallint NOT NULL DEFAULT 4,
    bau_capacidade smallint NOT NULL DEFAULT 40,
    bolso          boolean  NOT NULL DEFAULT false,
    CONSTRAINT pk_mochila PRIMARY KEY (jogador_id),
    CONSTRAINT fk_mochila_jogador FOREIGN KEY (jogador_id) REFERENCES jogador (usuario_id) ON DELETE CASCADE,
    CONSTRAINT ck_mochila_grade CHECK (largura BETWEEN 4 AND 12 AND altura BETWEEN 3 AND 10),
    CONSTRAINT ck_mochila_bau CHECK (bau_capacidade BETWEEN 0 AND 500)
);

-- Item: instância de uma carta ------------------------------------------------
-- largura/altura são copiadas da carta pelo gatilho (coluna gerada não lê outra tabela);
-- "area" é o retângulo ocupado na grade, já com o giro, em células inteiras e fechadas:
-- dois itens vizinhos não se tocam porque o próximo começa em x + largura.
CREATE TABLE IF NOT EXISTS item (
    id          bigint      GENERATED BY DEFAULT AS IDENTITY,
    carta_id    smallint    NOT NULL,
    jogador_id  integer,
    local       varchar(7)  NOT NULL,
    x           smallint,
    y           smallint,
    girado      boolean     NOT NULL DEFAULT false,
    quantidade  smallint    NOT NULL DEFAULT 1,
    nivel       smallint    NOT NULL DEFAULT 0,
    partida_id  integer,
    obtido_em   timestamptz NOT NULL DEFAULT now(),
    largura     smallint    NOT NULL DEFAULT 1,
    altura      smallint    NOT NULL DEFAULT 1,
    area        box GENERATED ALWAYS AS (
                    box(point(x, y),
                        point(x + (CASE WHEN girado THEN altura ELSE largura END) - 1,
                              y + (CASE WHEN girado THEN largura ELSE altura END) - 1))) STORED,
    CONSTRAINT pk_item PRIMARY KEY (id),
    CONSTRAINT fk_item_carta FOREIGN KEY (carta_id) REFERENCES carta (id),
    CONSTRAINT fk_item_jogador FOREIGN KEY (jogador_id) REFERENCES jogador (usuario_id) ON DELETE CASCADE,
    CONSTRAINT fk_item_partida FOREIGN KEY (partida_id) REFERENCES partida (id) ON DELETE CASCADE,
    CONSTRAINT ck_item_local CHECK (local IN ('MOCHILA', 'BAU', 'CHAO', 'BOLSO')),
    CONSTRAINT ck_item_quantidade_rn22 CHECK (quantidade >= 1),                               -- RN22
    CONSTRAINT ck_item_nivel CHECK (nivel BETWEEN 0 AND 5),
    CONSTRAINT ck_item_coord CHECK (x BETWEEN 0 AND 31 AND y BETWEEN 0 AND 31),
    -- onde o item está define quem é o dono e o que é obrigatório
    CONSTRAINT ck_item_lugar CHECK (
        (local = 'CHAO'    AND jogador_id IS NULL AND partida_id IS NOT NULL AND x IS NOT NULL AND y IS NOT NULL)
     OR (local = 'MOCHILA' AND jogador_id IS NOT NULL AND x IS NOT NULL AND y IS NOT NULL)
     OR (local = 'BAU'     AND jogador_id IS NOT NULL AND partida_id IS NULL)
     OR (local = 'BOLSO'   AND jogador_id IS NOT NULL)),
    -- RN19: dois itens da mesma mochila não ocupam a mesma célula
    CONSTRAINT ex_item_sobreposicao_rn19 EXCLUDE USING gist (jogador_id WITH =, area WITH &&)
        WHERE (local = 'MOCHILA')
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_item_bolso ON item (jogador_id) WHERE local = 'BOLSO';
CREATE INDEX IF NOT EXISTS ix_item_jogador_local ON item (jogador_id, local);
CREATE INDEX IF NOT EXISTS ix_item_partida ON item (partida_id) WHERE partida_id IS NOT NULL;

-- RN20 (cabe no lugar) e RN22 (pilha) -----------------------------------------
CREATE OR REPLACE FUNCTION fn_validar_item() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_carta   carta%ROWTYPE;
    v_mochila mochila%ROWTYPE;
    v_larg    integer;
    v_alt     integer;
    v_no_bau  integer;
BEGIN
    SELECT * INTO v_carta FROM carta WHERE id = NEW.carta_id;
    IF NOT FOUND THEN
        RETURN NEW;                                  -- a FK acusa a carta inexistente
    END IF;
    NEW.largura := v_carta.largura;
    NEW.altura := v_carta.altura;
    IF NEW.quantidade > v_carta.empilha THEN
        RAISE EXCEPTION 'RN22: "%" empilha no máximo % por espaço', v_carta.nome, v_carta.empilha
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF NEW.local IN ('BAU', 'BOLSO') THEN            -- baú é lista; bolso é uma célula só
        NEW.x := NULL;
        NEW.y := NULL;
        NEW.girado := false;
    END IF;
    IF NEW.local = 'CHAO' THEN
        RETURN NEW;
    END IF;

    SELECT * INTO v_mochila FROM mochila WHERE jogador_id = NEW.jogador_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'RN20: o jogador % ainda não tem mochila', NEW.jogador_id
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    v_larg := CASE WHEN NEW.girado THEN NEW.altura ELSE NEW.largura END;
    v_alt  := CASE WHEN NEW.girado THEN NEW.largura ELSE NEW.altura END;

    IF NEW.local = 'MOCHILA' THEN
        IF NEW.x < 0 OR NEW.y < 0 OR NEW.x + v_larg > v_mochila.largura OR NEW.y + v_alt > v_mochila.altura THEN
            RAISE EXCEPTION 'RN20: "%" (%×%) não cabe na mochila %×% a partir de (%, %)',
                            v_carta.nome, v_larg, v_alt, v_mochila.largura, v_mochila.altura, NEW.x, NEW.y
                  USING ERRCODE = 'integrity_constraint_violation';
        END IF;
    ELSIF NEW.local = 'BOLSO' THEN
        IF NOT v_mochila.bolso THEN
            RAISE EXCEPTION 'RN20: você ainda não tem o bolso seguro'
                  USING ERRCODE = 'integrity_constraint_violation';
        END IF;
        IF NEW.largura * NEW.altura > 1 THEN
            RAISE EXCEPTION 'RN20: no bolso seguro só cabe item 1×1'
                  USING ERRCODE = 'integrity_constraint_violation';
        END IF;
    ELSIF TG_OP = 'INSERT' OR OLD.local IS DISTINCT FROM 'BAU' OR OLD.jogador_id IS DISTINCT FROM NEW.jogador_id THEN
        -- entrando no baú: a trava na mochila serializa dois depósitos ao mesmo tempo
        PERFORM 1 FROM mochila WHERE jogador_id = NEW.jogador_id FOR UPDATE;
        SELECT count(*) INTO v_no_bau FROM item WHERE jogador_id = NEW.jogador_id AND local = 'BAU';
        IF v_no_bau >= v_mochila.bau_capacidade THEN
            RAISE EXCEPTION 'RN20: o baú está cheio (% de % espaços)', v_no_bau, v_mochila.bau_capacidade
                  USING ERRCODE = 'integrity_constraint_violation';
        END IF;
    END IF;
    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS trg_item_rn20_rn22 ON item;
CREATE TRIGGER trg_item_rn20_rn22
    BEFORE INSERT OR UPDATE ON item
    FOR EACH ROW EXECUTE FUNCTION fn_validar_item();

-- RN20 também quando a mochila muda de tamanho (Mercador): nada pode ficar fora da grade
CREATE OR REPLACE FUNCTION fn_validar_tamanho_mochila() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM item i
               WHERE i.jogador_id = NEW.jogador_id AND i.local = 'MOCHILA'
                 AND (i.x + (CASE WHEN i.girado THEN i.altura ELSE i.largura END) > NEW.largura
                      OR i.y + (CASE WHEN i.girado THEN i.largura ELSE i.altura END) > NEW.altura)) THEN
        RAISE EXCEPTION 'RN20: há itens fora da nova grade %×%', NEW.largura, NEW.altura
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS trg_mochila_rn20 ON mochila;
CREATE TRIGGER trg_mochila_rn20
    BEFORE UPDATE OF largura, altura ON mochila
    FOR EACH ROW EXECUTE FUNCTION fn_validar_tamanho_mochila();

-- Receitas (par não ordenado, guardado com carta_a <= carta_b) --------------------
CREATE TABLE IF NOT EXISTS receita (
    carta_a   smallint NOT NULL,
    carta_b   smallint NOT NULL,
    resultado smallint NOT NULL,
    CONSTRAINT pk_receita PRIMARY KEY (carta_a, carta_b),
    CONSTRAINT fk_receita_a FOREIGN KEY (carta_a) REFERENCES carta (id),
    CONSTRAINT fk_receita_b FOREIGN KEY (carta_b) REFERENCES carta (id),
    CONSTRAINT fk_receita_resultado FOREIGN KEY (resultado) REFERENCES carta (id),
    CONSTRAINT ck_receita_par_ordenado CHECK (carta_a <= carta_b)
);
INSERT INTO receita (carta_a, carta_b, resultado) VALUES
    (35, 35, 37),   -- Erva Verde + Erva Verde → Mistura Verde
    (35, 36, 38),   -- Erva Verde + Erva Vermelha → Mistura Vermelha
    (36, 37, 38),   -- Erva Vermelha + Mistura Verde → Mistura Vermelha
    (24, 40, 25),   -- Flecha + Pólvora → Flecha de Fogo
    (40, 40, 39)    -- Pólvora + Pólvora → Bomba
ON CONFLICT DO NOTHING;

-- Jogada com item -----------------------------------------------------------------
-- Sem FK em item_id/municao_id: o consumível some ao ser usado, mas a jogada fica no histórico.
-- municao_carta_id: a carta da munição gasta (o item pode ter acabado); o gatilho de efeito do
-- 13_inimigos.sql aplica o efeito dela (Flecha de Fogo queima, Flecha de Gelo deixa lento).
ALTER TABLE jogada
    ADD COLUMN IF NOT EXISTS item_id          bigint,
    ADD COLUMN IF NOT EXISTS municao_id       bigint,
    ADD COLUMN IF NOT EXISTS municao_carta_id smallint;

-- Quantos itens (pilhas) cada um garantiu ou perdeu na partida: o resumo do fim mostra.
ALTER TABLE participacao
    ADD COLUMN IF NOT EXISTS itens_garantidos smallint NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS itens_perdidos   smallint NOT NULL DEFAULT 0;

-- RN12 (posse na mochila), RN13 (partida, lançador, alcance, alvo), RN15 (fase), RN16 (ações),
-- RN18 (bônus de classe), RN21 (munição) — e o efeito aplicado, inclusive em área.
-- No Mapa do Chefe (modo PVPVE, 16_pvpve.sql): RN40 ataque acerta jogadores de outros grupos e
-- nunca o próprio; RN41 defesa/suporte só no próprio grupo. A cura vai até participacao.vida_max.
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

    -- efeito: área 0 = só o tile do alvo; área > 0 = todos no raio (Manhattan) em volta dele
    IF v_carta.categoria = 'ATAQUE' THEN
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

    NEW.efeito := least(v_total, 32767);
    NEW.rodada := v_partida.rodada;
    RETURN NEW;
END $$;

-- Fim de partida: o destino do loot em risco ----------------------------------------
-- Loot em risco = item com partida_id (pego no chão, recebido de aliado ou combinado com loot).
-- As duas funções valem por jogador: o fim da partida chama para todos, a masmorra (onda 2)
-- chama para quem extrai ou morre. Devolvem quantas pilhas garantiram/perderam.
CREATE OR REPLACE FUNCTION fn_loot_garantir(p_partida integer, p_jogador integer) RETURNS integer
LANGUAGE plpgsql AS $$
DECLARE
    v_n integer;
BEGIN
    UPDATE item SET partida_id = NULL
    WHERE partida_id = p_partida AND jogador_id = p_jogador AND local IN ('MOCHILA', 'BOLSO');
    GET DIAGNOSTICS v_n = ROW_COUNT;
    UPDATE participacao SET itens_garantidos = least(itens_garantidos + v_n, 32767)
    WHERE partida_id = p_partida AND jogador_id = p_jogador;
    RETURN v_n;
END $$;

CREATE OR REPLACE FUNCTION fn_loot_perder(p_partida integer, p_jogador integer) RETURNS integer
LANGUAGE plpgsql AS $$
DECLARE
    v_n      integer;
    v_bolso  integer;
BEGIN
    DELETE FROM item WHERE partida_id = p_partida AND jogador_id = p_jogador AND local = 'MOCHILA';
    GET DIAGNOSTICS v_n = ROW_COUNT;
    UPDATE item SET partida_id = NULL                                                 -- bolso seguro
    WHERE partida_id = p_partida AND jogador_id = p_jogador AND local = 'BOLSO';
    GET DIAGNOSTICS v_bolso = ROW_COUNT;
    UPDATE participacao SET itens_perdidos = least(itens_perdidos + v_n, 32767),
                            itens_garantidos = least(itens_garantidos + v_bolso, 32767)
    WHERE partida_id = p_partida AND jogador_id = p_jogador;
    RETURN v_n;
END $$;

-- VITORIA: quem está de pé fica com o loot; quem caiu perde (reviver o colega antes do último golpe
-- vale a pena). DERROTA/ABANDONADA: todos perdem. O chão da partida é limpo nos dois casos.
CREATE OR REPLACE FUNCTION fn_fim_partida_loot() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    r record;
BEGIN
    FOR r IN SELECT jogador_id, vida FROM participacao WHERE partida_id = NEW.id ORDER BY jogador_id LOOP
        IF NEW.situacao = 'VITORIA' AND r.vida > 0 THEN
            PERFORM fn_loot_garantir(NEW.id, r.jogador_id);
        ELSE
            PERFORM fn_loot_perder(NEW.id, r.jogador_id);
        END IF;
    END LOOP;
    -- sobra de quem não participa mais (ex.: item recebido e participação apagada): não fica em risco
    DELETE FROM item WHERE partida_id = NEW.id AND local = 'MOCHILA';
    UPDATE item SET partida_id = NULL WHERE partida_id = NEW.id AND local = 'BOLSO';
    DELETE FROM item WHERE partida_id = NEW.id AND local = 'CHAO';                      -- o que ficou no chão
    RETURN NULL;
END $$;

DROP TRIGGER IF EXISTS trg_partida_fim_loot ON partida;
CREATE TRIGGER trg_partida_fim_loot
    AFTER UPDATE OF situacao ON partida
    FOR EACH ROW
    WHEN (OLD.situacao = 'EM_ANDAMENTO' AND NEW.situacao <> 'EM_ANDAMENTO')
    EXECUTE FUNCTION fn_fim_partida_loot();
