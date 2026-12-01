SET client_encoding = 'UTF8';  -- files are UTF-8 (avoids WIN1252 errors in psql on Windows)
-- =============================================================================
-- MAPAS v2 — 13_inimigos.sql (pacote D · Fase 2): inimigos com comportamento,
-- efeitos de estado, drops e baús no mapa.
--
--   tipo_inimigo ...... arquétipo, passos, alcance, percepção, sprite, xp, ouro, efeito
--   carta ............. efeito que a carta aplica no alvo (efeito/efeito_duracao)
--   inimigo_regiao .... elenco de cada região (peso no sorteio)
--   drop_inimigo ...... o que cada inimigo deixa cair (chance por linha)
--   drop_raridade ..... conteúdo dos baús por raridade
--   efeito_ativo ...... VENENO, QUEIMADURA, LENTO, CONGELADO, ATORDOADO, SANGRAMENTO
--   bau_mapa .......... baús da partida; abertura_bau registra quem abriu (RN23)
--   abates ............ inimigo.morto_por = quem deu o golpe final, inclusive em área e por
--                       veneno/queimadura (crédito de quem aplicou: efeito_ativo.aplicado_por)
--   gatilhos .......... carta aplica efeito / revela emboscada (AFTER INSERT jogada)
--                       escudo do inimigo e escudo frontal do TANQUE (BEFORE UPDATE inimigo)
--                       slime que se divide ao morrer (AFTER UPDATE inimigo, antes da RN14)
--                       sangramento ao andar (BEFORE UPDATE participacao)
--                       RN23: baú abre uma vez, do tile ou adjacente, gastando 1 ação
--
-- A IA, o tique dos efeitos e o sorteio do loot ficam no motor (ia.py, efeitos.py,
-- spawn.py) com testes; aqui ficam os dados e a integridade.
-- =============================================================================

-- Tipos de inimigo ------------------------------------------------------------
ALTER TABLE tipo_inimigo
    ADD COLUMN IF NOT EXISTS arquetipo      varchar(10) NOT NULL DEFAULT 'BRUTO',
    ADD COLUMN IF NOT EXISTS passos         smallint    NOT NULL DEFAULT 3,
    ADD COLUMN IF NOT EXISTS alcance        smallint    NOT NULL DEFAULT 1,
    ADD COLUMN IF NOT EXISTS percepcao      smallint    NOT NULL DEFAULT 7,
    ADD COLUMN IF NOT EXISTS sprite         varchar(30),
    ADD COLUMN IF NOT EXISTS tamanho        smallint    NOT NULL DEFAULT 1,
    ADD COLUMN IF NOT EXISTS xp             smallint    NOT NULL DEFAULT 10,
    ADD COLUMN IF NOT EXISTS ouro_min       smallint    NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS ouro_max       smallint    NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS efeito         varchar(12),
    ADD COLUMN IF NOT EXISTS efeito_duracao smallint,
    ADD COLUMN IF NOT EXISTS chefe          boolean     NOT NULL DEFAULT false,
    -- lacuna do contrato: em que tipo o DIVISOR se transforma ao morrer (dado, não código)
    ADD COLUMN IF NOT EXISTS divide_em      smallint;

ALTER TABLE tipo_inimigo
    DROP CONSTRAINT IF EXISTS ck_tipo_inimigo_arquetipo,
    DROP CONSTRAINT IF EXISTS ck_tipo_inimigo_movimento,
    DROP CONSTRAINT IF EXISTS ck_tipo_inimigo_tamanho,
    DROP CONSTRAINT IF EXISTS ck_tipo_inimigo_ouro,
    DROP CONSTRAINT IF EXISTS ck_tipo_inimigo_efeito,
    DROP CONSTRAINT IF EXISTS fk_tipo_inimigo_divide_em;
ALTER TABLE tipo_inimigo
    ADD CONSTRAINT ck_tipo_inimigo_arquetipo CHECK (arquetipo IN
        ('BRUTO', 'MATILHA', 'ATIRADOR', 'INVESTIDA', 'DIVISOR', 'XAMA', 'EXPLOSIVO', 'TANQUE', 'EMBOSCADA', 'CHEFE')),
    ADD CONSTRAINT ck_tipo_inimigo_movimento CHECK (passos BETWEEN 0 AND 8 AND alcance BETWEEN 1 AND 6
                                                    AND percepcao BETWEEN 1 AND 32),
    ADD CONSTRAINT ck_tipo_inimigo_tamanho CHECK (tamanho BETWEEN 1 AND 2),
    ADD CONSTRAINT ck_tipo_inimigo_ouro CHECK (ouro_min >= 0 AND ouro_max >= ouro_min AND xp >= 0),
    ADD CONSTRAINT ck_tipo_inimigo_efeito CHECK (
        (efeito IS NULL AND efeito_duracao IS NULL)
        OR (efeito IN ('VENENO', 'QUEIMADURA', 'LENTO', 'CONGELADO', 'ATORDOADO', 'SANGRAMENTO')
            AND efeito_duracao BETWEEN 1 AND 5)),
    ADD CONSTRAINT fk_tipo_inimigo_divide_em FOREIGN KEY (divide_em) REFERENCES tipo_inimigo (id);

-- Catálogo da seção 5 do contrato (1–8 atualizados, 9–19 novos)
INSERT INTO tipo_inimigo (id, nome, vida_maxima, dano, arquetipo, passos, alcance, percepcao, sprite,
                          tamanho, xp, ouro_min, ouro_max, efeito, efeito_duracao, chefe) VALUES
    ( 1, 'Goblin',              10,  3, 'BRUTO',     3, 1,  7, 'goblin',              1,  10,   1,   4, NULL, NULL, false),
    ( 2, 'Lobo',                 8,  4, 'MATILHA',   5, 1,  8, 'lobo',                1,  12,   0,   3, NULL, NULL, false),
    ( 3, 'Esqueleto',           12,  3, 'BRUTO',     3, 1,  7, 'esqueleto',           1,  12,   2,   5, NULL, NULL, false),
    ( 4, 'Slime',                6,  2, 'DIVISOR',   2, 1,  6, 'slime',               1,   8,   0,   2, NULL, NULL, false),
    ( 5, 'Orc',                 20,  6, 'BRUTO',     3, 1,  7, 'orc',                 1,  25,   4,   9, NULL, NULL, false),
    ( 6, 'Escorpião Gigante',   14,  5, 'INVESTIDA', 3, 1,  7, 'escorpiao',           1,  22,   3,   7, 'VENENO', 2, false),
    ( 7, 'Yeti',                25,  7, 'BRUTO',     2, 1,  7, 'yeti',                1,  30,   5,  10, 'LENTO', 1, false),
    ( 8, 'Dragão Ancestral',   160, 15, 'CHEFE',     2, 3, 14, 'dragao_ancestral',    2, 500, 100, 200, 'QUEIMADURA', 2, true),
    ( 9, 'Goblin Xamã',          9,  2, 'XAMA',      3, 3,  8, 'goblin_xama',         1,  15,   3,   6, NULL, NULL, false),
    (10, 'Esqueleto Arqueiro',  10,  3, 'ATIRADOR',  3, 4,  8, 'esqueleto_arqueiro',  1,  15,   2,   5, NULL, NULL, false),
    (11, 'Javali',              16,  6, 'INVESTIDA', 4, 1,  7, 'javali',              1,  18,   1,   4, NULL, NULL, false),
    (12, 'Cogumelo-Bomba',       6, 10, 'EXPLOSIVO', 2, 1,  6, 'cogumelo',            1,  10,   0,   3, 'VENENO', 1, false),
    (13, 'Orc Escudeiro',       24,  5, 'TANQUE',    2, 1,  7, 'orc_escudeiro',       1,  30,   5,  10, NULL, NULL, false),
    (14, 'Aranha da Névoa',     11,  4, 'EMBOSCADA', 4, 1,  7, 'aranha',              1,  18,   2,   6, 'VENENO', 2, false),
    (15, 'Slime Pequeno',        3,  1, 'BRUTO',     3, 1,  6, 'slime_pequeno',       1,   3,   0,   1, NULL, NULL, false),
    (16, 'Rei Goblin',          90,  8, 'CHEFE',     2, 1, 12, 'rei_goblin',          2, 200,  50,  90, NULL, NULL, true),
    (17, 'Matriarca do Lodo',  100,  7, 'CHEFE',     2, 2, 12, 'matriarca_lodo',      2, 220,  55, 100, 'VENENO', 2, true),
    (18, 'Escorpião-Imperador',110, 10, 'CHEFE',     3, 1, 12, 'escorpiao_imperador', 2, 250,  60, 110, 'VENENO', 3, true),
    (19, 'Yeti Ancião',        130, 11, 'CHEFE',     2, 2, 12, 'yeti_anciao',         2, 300,  70, 130, 'CONGELADO', 1, true)
ON CONFLICT (id) DO UPDATE SET
    nome = EXCLUDED.nome, vida_maxima = EXCLUDED.vida_maxima, dano = EXCLUDED.dano,
    arquetipo = EXCLUDED.arquetipo, passos = EXCLUDED.passos, alcance = EXCLUDED.alcance,
    percepcao = EXCLUDED.percepcao, sprite = EXCLUDED.sprite, tamanho = EXCLUDED.tamanho, xp = EXCLUDED.xp,
    ouro_min = EXCLUDED.ouro_min, ouro_max = EXCLUDED.ouro_max, efeito = EXCLUDED.efeito,
    efeito_duracao = EXCLUDED.efeito_duracao, chefe = EXCLUDED.chefe;
UPDATE tipo_inimigo SET divide_em = 15 WHERE id = 4;          -- Slime → 2 Slimes Pequenos
SELECT setval(pg_get_serial_sequence('tipo_inimigo', 'id'), (SELECT max(id) FROM tipo_inimigo));

-- Efeito das cartas (seção 4) ---------------------------------------------------
ALTER TABLE carta
    ADD COLUMN IF NOT EXISTS efeito         varchar(12),
    ADD COLUMN IF NOT EXISTS efeito_duracao smallint;
ALTER TABLE carta DROP CONSTRAINT IF EXISTS ck_carta_efeito;
ALTER TABLE carta ADD CONSTRAINT ck_carta_efeito CHECK (
    (efeito IS NULL AND efeito_duracao IS NULL)
    OR (efeito IN ('VENENO', 'QUEIMADURA', 'LENTO', 'CONGELADO', 'ATORDOADO', 'SANGRAMENTO')
        AND efeito_duracao BETWEEN 1 AND 5));

-- as cartas 23–47 são do pacote B (12_itens.sql); o UPDATE só atinge as que existirem
UPDATE carta c SET efeito = v.efeito, efeito_duracao = v.duracao
FROM (VALUES ( 1, 'LENTO', 2), ( 2, 'QUEIMADURA', 2), ( 5, 'ATORDOADO', 1), ( 6, 'ATORDOADO', 1),
             ( 7, 'SANGRAMENTO', 2), ( 9, 'CONGELADO', 1), (10, 'VENENO', 3), (25, 'QUEIMADURA', 2),
             (26, 'LENTO', 2), (32, 'SANGRAMENTO', 2), (43, 'QUEIMADURA', 3)) AS v (id, efeito, duracao)
WHERE c.id = v.id;

-- Elenco por região -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS inimigo_regiao (
    tipo_inimigo_id smallint NOT NULL,
    regiao_id       smallint NOT NULL,
    peso            smallint NOT NULL DEFAULT 1,
    CONSTRAINT pk_inimigo_regiao PRIMARY KEY (tipo_inimigo_id, regiao_id),
    CONSTRAINT fk_inimigo_regiao_tipo FOREIGN KEY (tipo_inimigo_id) REFERENCES tipo_inimigo (id) ON DELETE CASCADE,
    CONSTRAINT fk_inimigo_regiao_regiao FOREIGN KEY (regiao_id) REFERENCES regiao (id) ON DELETE CASCADE,
    CONSTRAINT ck_inimigo_regiao_peso CHECK (peso BETWEEN 1 AND 100)
);
-- chefes ficam no elenco (a masmorra da onda 2 acha o chefe da região aqui); o spawn comum os ignora
INSERT INTO inimigo_regiao (tipo_inimigo_id, regiao_id, peso) VALUES
    ( 1, 1, 4), ( 2, 1, 3), ( 9, 1, 2), (11, 1, 2), (12, 1, 2),                 -- Floresta
    ( 3, 2, 3), ( 4, 2, 3), (10, 2, 2), (12, 2, 2), (14, 2, 2),                 -- Pântano
    ( 5, 3, 3), ( 6, 3, 3), (10, 3, 2), (11, 3, 2), ( 3, 3, 1),                 -- Deserto
    ( 2, 4, 3), ( 3, 4, 2), ( 7, 4, 3), (13, 4, 2),                             -- Tundra
    (16, 1, 1), (17, 2, 1), (18, 3, 1), (19, 4, 1)                              -- chefes
ON CONFLICT (tipo_inimigo_id, regiao_id) DO UPDATE SET peso = EXCLUDED.peso;

-- Drops por inimigo ---------------------------------------------------------------
CREATE TABLE IF NOT EXISTS drop_inimigo (
    tipo_inimigo_id smallint     NOT NULL,
    carta_id        smallint     NOT NULL,
    chance          numeric(4,3) NOT NULL,
    qtd_min         smallint     NOT NULL DEFAULT 1,
    qtd_max         smallint     NOT NULL DEFAULT 1,
    CONSTRAINT pk_drop_inimigo PRIMARY KEY (tipo_inimigo_id, carta_id),
    CONSTRAINT fk_drop_inimigo_tipo FOREIGN KEY (tipo_inimigo_id) REFERENCES tipo_inimigo (id) ON DELETE CASCADE,
    CONSTRAINT fk_drop_inimigo_carta FOREIGN KEY (carta_id) REFERENCES carta (id) ON DELETE CASCADE,
    CONSTRAINT ck_drop_inimigo_chance CHECK (chance > 0 AND chance <= 1),
    CONSTRAINT ck_drop_inimigo_qtd CHECK (qtd_min >= 1 AND qtd_max >= qtd_min AND qtd_max <= 20)
);
-- JOIN carta: linhas de cartas que ainda não existem (pacote B) ficam de fora até o merge
INSERT INTO drop_inimigo (tipo_inimigo_id, carta_id, chance, qtd_min, qtd_max)
SELECT v.tipo, v.carta, v.chance, v.qmin, v.qmax
FROM (VALUES
    ( 1, 35, 0.30, 1, 1), ( 1, 24, 0.35, 2, 4), ( 1, 44, 0.50, 1, 3), ( 1, 19, 0.20, 1, 1), ( 1,  7, 0.05, 1, 1),
    ( 2, 35, 0.25, 1, 1), ( 2, 44, 0.40, 1, 2), ( 2, 17, 0.10, 1, 1), ( 2, 40, 0.15, 1, 2), ( 2, 24, 0.20, 2, 3),
    ( 3, 24, 0.40, 3, 5), ( 3, 28, 0.20, 2, 4), ( 3, 11, 0.08, 1, 1), ( 3, 44, 0.40, 1, 3), ( 3, 12, 0.10, 1, 1),
    ( 4, 36, 0.30, 1, 1), ( 4, 19, 0.25, 1, 1), ( 4, 30, 0.15, 1, 1),
    ( 5, 31, 0.10, 1, 1), ( 5, 32, 0.06, 1, 1), ( 5, 35, 0.35, 1, 2), ( 5, 44, 0.60, 2, 5), ( 5,  8, 0.15, 1, 1), ( 5, 17, 0.15, 1, 1),
    ( 6, 41, 0.35, 1, 1), ( 6, 10, 0.04, 1, 1), ( 6, 45, 0.05, 1, 1), ( 6, 40, 0.25, 1, 2), ( 6, 19, 0.20, 1, 1),
    ( 7,  9, 0.20, 1, 1), ( 7, 26, 0.30, 2, 4), ( 7, 42, 0.12, 1, 1), ( 7, 46, 0.03, 1, 1), ( 7,  1, 0.20, 1, 1),
    ( 9, 30, 0.35, 1, 2), ( 9, 18, 0.25, 1, 1), ( 9, 13, 0.10, 1, 1), ( 9, 29, 0.04, 1, 1), ( 9, 22, 0.10, 1, 1),
    ( 9, 26, 0.12, 2, 3),
    (10, 24, 0.50, 3, 6), (10, 25, 0.20, 2, 3), (10, 23, 0.06, 1, 1), (10, 27, 0.03, 1, 1), (10,  4, 0.20, 1, 2),
    (11, 35, 0.30, 1, 1), (11, 37, 0.10, 1, 1), (11, 44, 0.45, 1, 3), (11, 17, 0.12, 1, 1), (11, 24, 0.20, 2, 4),
    (11, 40, 0.15, 1, 2),
    (12, 40, 0.50, 1, 3), (12, 39, 0.20, 1, 1), (12, 41, 0.20, 1, 1), (12,  2, 0.08, 1, 1),
    (13, 33, 0.04, 1, 1), (13, 14, 0.08, 1, 1), (13, 16, 0.01, 1, 1), (13, 44, 0.60, 2, 6), (13, 15, 0.15, 1, 1),
    (14, 41, 0.35, 1, 1), (14, 10, 0.06, 1, 1), (14, 45, 0.06, 1, 1), (14,  6, 0.15, 1, 1), (14, 20, 0.15, 1, 1),
    (15, 19, 0.10, 1, 1), (15, 44, 0.20, 1, 1),
    (16, 47, 1.00, 1, 1), (16, 34, 0.30, 1, 1), (16, 21, 0.50, 1, 1), (16, 44, 1.00, 5, 10),
    (17, 21, 0.60, 1, 1), (17, 10, 0.40, 1, 1), (17, 46, 0.50, 1, 1), (17, 38, 0.80, 1, 1),
    (18, 45, 1.00, 1, 1), (18, 43, 0.25, 1, 1), (18, 16, 0.20, 1, 1), (18, 41, 1.00, 2, 2),
    (19, 16, 0.40, 1, 1), (19, 46, 1.00, 1, 1), (19, 42, 1.00, 1, 1), (19,  9, 0.60, 1, 1),
    ( 8, 43, 1.00, 1, 1), ( 8, 16, 0.50, 1, 1), ( 8, 47, 0.50, 1, 1), ( 8, 21, 1.00, 1, 1)
) AS v (tipo, carta, chance, qmin, qmax)
JOIN carta c ON c.id = v.carta
ON CONFLICT (tipo_inimigo_id, carta_id) DO UPDATE
    SET chance = EXCLUDED.chance, qtd_min = EXCLUDED.qtd_min, qtd_max = EXCLUDED.qtd_max;

-- Conteúdo dos baús por raridade -----------------------------------------------------
CREATE TABLE IF NOT EXISTS drop_raridade (
    raridade varchar(8) NOT NULL,
    carta_id smallint   NOT NULL,
    peso     smallint   NOT NULL DEFAULT 1,
    qtd_min  smallint   NOT NULL DEFAULT 1,
    qtd_max  smallint   NOT NULL DEFAULT 1,
    CONSTRAINT pk_drop_raridade PRIMARY KEY (raridade, carta_id),
    CONSTRAINT fk_drop_raridade_carta FOREIGN KEY (carta_id) REFERENCES carta (id) ON DELETE CASCADE,
    CONSTRAINT ck_drop_raridade_raridade CHECK (raridade IN ('COMUM', 'INCOMUM', 'RARO', 'EPICO', 'LENDARIO')),
    CONSTRAINT ck_drop_raridade_peso CHECK (peso BETWEEN 1 AND 100),
    CONSTRAINT ck_drop_raridade_qtd CHECK (qtd_min >= 1 AND qtd_max >= qtd_min AND qtd_max <= 20)
);
INSERT INTO drop_raridade (raridade, carta_id, peso, qtd_min, qtd_max)
SELECT v.raridade, v.carta, v.peso, v.qmin, v.qmax
FROM (VALUES
    ('COMUM', 35, 4, 1, 2), ('COMUM', 24, 4, 3, 6), ('COMUM', 19, 3, 1, 2), ('COMUM', 44, 4, 2, 5),
    ('COMUM', 40, 3, 1, 3), ('COMUM', 28, 2, 2, 4), ('COMUM', 12, 2, 1, 1), ('COMUM', 17, 1, 1, 1),
    ('COMUM',  3, 2, 1, 1), ('COMUM',  4, 2, 1, 1), ('COMUM', 11, 1, 1, 1),
    ('INCOMUM', 36, 3, 1, 2), ('INCOMUM', 37, 2, 1, 1), ('INCOMUM', 17, 3, 1, 1), ('INCOMUM', 39, 3, 1, 2),
    ('INCOMUM', 41, 3, 1, 1), ('INCOMUM', 25, 3, 2, 4), ('INCOMUM', 26, 3, 2, 4), ('INCOMUM',  1, 2, 1, 1),
    ('INCOMUM',  8, 2, 1, 1), ('INCOMUM', 18, 2, 1, 1), ('INCOMUM', 15, 2, 1, 1), ('INCOMUM', 31, 1, 1, 1),
    ('INCOMUM', 30, 2, 1, 3), ('INCOMUM', 12, 2, 1, 1), ('INCOMUM', 20, 2, 1, 1),
    ('RARO', 38, 3, 1, 1), ('RARO', 42, 3, 1, 1), ('RARO',  2, 3, 1, 1), ('RARO',  6, 3, 1, 1),
    ('RARO',  9, 2, 1, 1), ('RARO',  5, 2, 1, 1), ('RARO', 32, 2, 1, 1), ('RARO', 27, 2, 1, 1),
    ('RARO', 29, 2, 1, 1), ('RARO', 14, 2, 1, 1), ('RARO', 13, 2, 1, 1), ('RARO', 22, 2, 1, 1), ('RARO', 45, 2, 1, 1),
    ('EPICO', 10, 3, 1, 1), ('EPICO', 33, 3, 1, 1), ('EPICO', 46, 3, 1, 1), ('EPICO', 38, 2, 1, 2),
    ('EPICO', 42, 2, 1, 1), ('EPICO', 21, 2, 1, 1), ('EPICO', 16, 1, 1, 1),
    ('LENDARIO', 34, 3, 1, 1), ('LENDARIO', 16, 3, 1, 1), ('LENDARIO', 21, 3, 1, 1), ('LENDARIO', 43, 3, 1, 1),
    ('LENDARIO', 47, 2, 1, 1)
) AS v (raridade, carta, peso, qmin, qmax)
JOIN carta c ON c.id = v.carta
ON CONFLICT (raridade, carta_id) DO UPDATE
    SET peso = EXCLUDED.peso, qtd_min = EXCLUDED.qtd_min, qtd_max = EXCLUDED.qtd_max;

-- Inimigo na partida --------------------------------------------------------------
ALTER TABLE inimigo
    ADD COLUMN IF NOT EXISTS telegrafia jsonb,                       -- ataque planejado para a próxima fase
    ADD COLUMN IF NOT EXISTS fase       smallint NOT NULL DEFAULT 1,  -- fase do chefe (pacote E)
    ADD COLUMN IF NOT EXISTS escudo     smallint NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS oculto     boolean  NOT NULL DEFAULT false,
    -- lacunas do contrato: para onde o TANQUE está virado, de quem o slime nasceu e se o drop já caiu
    ADD COLUMN IF NOT EXISTS frente_x   smallint NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS frente_y   smallint NOT NULL DEFAULT 1,
    ADD COLUMN IF NOT EXISTS pai_id     integer,
    ADD COLUMN IF NOT EXISTS drop_feito boolean  NOT NULL DEFAULT false,
    -- abate exato (turno.resumo e perfil): o jogador que deu o golpe final; NULL = ninguém
    -- (explosão de aliado, cena montada à mão ou partida de antes desta coluna)
    ADD COLUMN IF NOT EXISTS morto_por  integer;
ALTER TABLE inimigo
    DROP CONSTRAINT IF EXISTS ck_inimigo_escudo,
    DROP CONSTRAINT IF EXISTS ck_inimigo_fase,
    DROP CONSTRAINT IF EXISTS ck_inimigo_frente,
    DROP CONSTRAINT IF EXISTS fk_inimigo_pai,
    DROP CONSTRAINT IF EXISTS fk_inimigo_morto_por;
ALTER TABLE inimigo
    ADD CONSTRAINT ck_inimigo_escudo CHECK (escudo >= 0),
    ADD CONSTRAINT ck_inimigo_fase CHECK (fase BETWEEN 1 AND 3),
    ADD CONSTRAINT ck_inimigo_frente CHECK (abs(frente_x) + abs(frente_y) = 1),
    ADD CONSTRAINT fk_inimigo_pai FOREIGN KEY (pai_id) REFERENCES inimigo (id) ON DELETE SET NULL,
    ADD CONSTRAINT fk_inimigo_morto_por FOREIGN KEY (morto_por) REFERENCES jogador (usuario_id) ON DELETE SET NULL;

-- Efeitos de estado ativos (em jogadores e inimigos) ------------------------------------
CREATE TABLE IF NOT EXISTS efeito_ativo (
    id          bigint      GENERATED BY DEFAULT AS IDENTITY,
    partida_id  integer     NOT NULL,
    alvo_tipo   varchar(7)  NOT NULL,
    alvo_id     integer     NOT NULL,       -- jogador_id ou inimigo.id, conforme alvo_tipo
    efeito      varchar(12) NOT NULL,
    rodadas     smallint    NOT NULL,
    intensidade smallint    NOT NULL DEFAULT 1,
    aplicado_por integer,                   -- jogador que aplicou (o abate por veneno é dele)
    CONSTRAINT pk_efeito_ativo PRIMARY KEY (id),
    CONSTRAINT fk_efeito_ativo_partida FOREIGN KEY (partida_id) REFERENCES partida (id) ON DELETE CASCADE,
    CONSTRAINT uq_efeito_ativo_alvo UNIQUE (partida_id, alvo_tipo, alvo_id, efeito),   -- reaplicar renova
    CONSTRAINT ck_efeito_ativo_alvo CHECK (alvo_tipo IN ('JOGADOR', 'INIMIGO')),
    CONSTRAINT ck_efeito_ativo_efeito CHECK (efeito IN
        ('VENENO', 'QUEIMADURA', 'LENTO', 'CONGELADO', 'ATORDOADO', 'SANGRAMENTO')),
    CONSTRAINT ck_efeito_ativo_rodadas CHECK (rodadas BETWEEN 1 AND 9),
    CONSTRAINT ck_efeito_ativo_intensidade CHECK (intensidade BETWEEN 0 AND 20)
);

-- Intensidade padrão (dano por rodada, passos a menos…). Espelha motor/efeitos.py:INTENSIDADE
-- (um teste confere que os dois concordam).
CREATE OR REPLACE FUNCTION fn_intensidade_efeito(p_efeito varchar) RETURNS smallint
LANGUAGE sql IMMUTABLE AS $$
    SELECT (CASE p_efeito WHEN 'VENENO' THEN 2 WHEN 'QUEIMADURA' THEN 3 WHEN 'LENTO' THEN 2
                          WHEN 'SANGRAMENTO' THEN 1 ELSE 1 END)::smallint
$$;

-- Baús no mapa -------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS bau_mapa (
    id         integer    GENERATED BY DEFAULT AS IDENTITY,
    partida_id integer    NOT NULL,
    x          smallint   NOT NULL,
    y          smallint   NOT NULL,
    raridade   varchar(8) NOT NULL DEFAULT 'COMUM',
    aberto     boolean    NOT NULL DEFAULT false,
    CONSTRAINT pk_bau_mapa PRIMARY KEY (id),
    CONSTRAINT fk_bau_mapa_partida FOREIGN KEY (partida_id) REFERENCES partida (id) ON DELETE CASCADE,
    CONSTRAINT uq_bau_mapa_posicao UNIQUE (partida_id, x, y),
    CONSTRAINT ck_bau_mapa_coord CHECK (x BETWEEN 0 AND 31 AND y BETWEEN 0 AND 31),
    CONSTRAINT ck_bau_mapa_raridade CHECK (raridade IN ('COMUM', 'INCOMUM', 'RARO', 'EPICO', 'LENDARIO'))
);
CREATE INDEX IF NOT EXISTS idx_bau_mapa_partida ON bau_mapa (partida_id);

-- Quem abriu cada baú. A PK no baú garante que ele abre uma vez só (RN23), como a coleta (RN09).
CREATE TABLE IF NOT EXISTS abertura_bau (
    bau_id     integer     NOT NULL,
    partida_id integer     NOT NULL,
    jogador_id integer     NOT NULL,
    rodada     smallint,
    aberto_em  timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_abertura_bau_rn23 PRIMARY KEY (bau_id),
    CONSTRAINT fk_abertura_bau_bau FOREIGN KEY (bau_id) REFERENCES bau_mapa (id) ON DELETE CASCADE,
    CONSTRAINT fk_abertura_bau_participacao FOREIGN KEY (partida_id, jogador_id)
        REFERENCES participacao (partida_id, jogador_id) ON DELETE CASCADE
);

-- RN23 — baú: fase dos jogadores, jogador vivo, no tile ou adjacente, 1 ação (RN16), uma vez só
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
    IF v_bau.aberto THEN
        RAISE EXCEPTION 'RN23: esse baú já foi aberto'
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF abs(v_bau.x - v_jogador.x) + abs(v_bau.y - v_jogador.y) > 1 THEN
        RAISE EXCEPTION 'RN23: chegue ao lado do baú para abri-lo'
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

DROP TRIGGER IF EXISTS trg_abertura_bau_rn23 ON abertura_bau;
CREATE TRIGGER trg_abertura_bau_rn23
    BEFORE INSERT ON abertura_bau
    FOR EACH ROW EXECUTE FUNCTION fn_abrir_bau();

-- Jogada: quem ataca (para o escudo frontal) e efeito da carta no alvo ----------------------
-- O BEFORE roda antes do fn_processar_jogada (gatilhos do mesmo evento vão em ordem alfabética:
-- "trg_jogada_0…" < "trg_jogada_rn12…") e guarda a posição do atacante na transação.
CREATE OR REPLACE FUNCTION fn_jogada_atacante() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_x smallint;
    v_y smallint;
BEGIN
    SELECT x, y INTO v_x, v_y FROM participacao
    WHERE partida_id = NEW.partida_id AND jogador_id = NEW.jogador_id;
    PERFORM set_config('mapas.atacante', coalesce(v_x || ',' || v_y, ''), true);
    PERFORM set_config('mapas.autor', NEW.jogador_id::text, true);      -- quem leva o abate
    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS trg_jogada_0_atacante ON jogada;
CREATE TRIGGER trg_jogada_0_atacante
    BEFORE INSERT ON jogada
    FOR EACH ROW EXECUTE FUNCTION fn_jogada_atacante();

-- Depois da jogada aceita: revela quem estava de tocaia no alvo e aplica o efeito da carta.
-- A munição gasta (jogada.municao_carta_id, do 12_itens.sql) manda no efeito: Flecha de Fogo queima.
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

DROP TRIGGER IF EXISTS trg_jogada_efeito ON jogada;
CREATE TRIGGER trg_jogada_efeito
    AFTER INSERT ON jogada
    FOR EACH ROW EXECUTE FUNCTION fn_jogada_efeito();

-- Dano no inimigo: escudo frontal do TANQUE e escudo (do Xamã) ------------------------------
-- TANQUE: golpe de jogador vindo da frente (produto escalar com frente > 0) perde metade.
-- Escudo absorve antes da vida, a menos que o próprio UPDATE mexa no escudo (morte forçada)
-- ou o motor peça dano direto (veneno, queimadura e sangramento passam pelo escudo).
CREATE OR REPLACE FUNCTION fn_inimigo_defesa() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_dano      integer := OLD.vida_atual - NEW.vida_atual;
    v_atacante  text := coalesce(current_setting('mapas.atacante', true), '');
    v_arquetipo varchar(10);
    v_ax        integer;
    v_ay        integer;
    v_absorvido integer;
BEGIN
    IF v_dano <= 0 OR coalesce(current_setting('mapas.dano_direto', true), '') = '1' THEN
        RETURN NEW;
    END IF;
    SELECT arquetipo INTO v_arquetipo FROM tipo_inimigo WHERE id = OLD.tipo_inimigo_id;
    IF v_arquetipo = 'TANQUE' AND v_atacante <> '' THEN
        v_ax := split_part(v_atacante, ',', 1)::integer;
        v_ay := split_part(v_atacante, ',', 2)::integer;
        IF (v_ax - OLD.x) * OLD.frente_x + (v_ay - OLD.y) * OLD.frente_y > 0 THEN
            v_dano := v_dano - v_dano / 2;               -- metade, arredondando a favor do jogador
        END IF;
    END IF;
    IF OLD.escudo > 0 AND NEW.escudo = OLD.escudo THEN
        v_absorvido := least(OLD.escudo, v_dano);
        NEW.escudo := OLD.escudo - v_absorvido;
        v_dano := v_dano - v_absorvido;
    END IF;
    NEW.vida_atual := OLD.vida_atual - v_dano;
    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS trg_inimigo_0_defesa ON inimigo;
CREATE TRIGGER trg_inimigo_0_defesa
    BEFORE UPDATE OF vida_atual ON inimigo
    FOR EACH ROW EXECUTE FUNCTION fn_inimigo_defesa();

-- Abate exato: quem pôs o inimigo no chão. O motor marca o autor na transação (mapas.autor:
-- jogada, tique de veneno/queimadura de quem aplicou); roda depois do escudo ("_0_defesa" < "_1_autor").
CREATE OR REPLACE FUNCTION fn_inimigo_autor() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.vida_atual > 0 AND NEW.vida_atual = 0 AND NEW.morto_por IS NULL THEN
        NEW.morto_por := nullif(coalesce(current_setting('mapas.autor', true), ''), '')::integer;
    END IF;
    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS trg_inimigo_1_autor ON inimigo;
CREATE TRIGGER trg_inimigo_1_autor
    BEFORE UPDATE OF vida_atual ON inimigo
    FOR EACH ROW EXECUTE FUNCTION fn_inimigo_autor();

-- DIVISOR: ao morrer nasce o tipo divide_em em até 2 tiles livres ao redor. Fica no banco
-- porque precisa acontecer antes da RN14 ("trg_inimigo_dividir" < "trg_inimigo_vitoria_rn14"):
-- matar o último slime não pode dar vitória com os filhotes nascendo.
CREATE OR REPLACE FUNCTION fn_inimigo_dividir() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_filho  smallint;
    v_regiao smallint;
    v_vida   smallint;
BEGIN
    SELECT divide_em INTO v_filho FROM tipo_inimigo WHERE id = NEW.tipo_inimigo_id;
    SELECT regiao_id INTO v_regiao FROM partida WHERE id = NEW.partida_id AND situacao = 'EM_ANDAMENTO';
    IF v_filho IS NULL OR v_regiao IS NULL THEN
        RETURN NULL;
    END IF;
    SELECT vida_maxima INTO v_vida FROM tipo_inimigo WHERE id = v_filho;
    INSERT INTO inimigo (partida_id, tipo_inimigo_id, x, y, vida_atual, pai_id, drop_feito)
    SELECT NEW.partida_id, v_filho, t.x, t.y, v_vida, NEW.id, false
    FROM tile t JOIN terreno te ON te.id = t.terreno_id AND te.transitavel
    WHERE t.regiao_id = v_regiao
      AND abs(t.x - NEW.x) + abs(t.y - NEW.y) BETWEEN 1 AND 2
      AND NOT EXISTS (SELECT 1 FROM inimigo i WHERE i.partida_id = NEW.partida_id AND i.x = t.x AND i.y = t.y)
      AND NOT EXISTS (SELECT 1 FROM participacao p WHERE p.partida_id = NEW.partida_id AND p.x = t.x AND p.y = t.y)
    ORDER BY abs(t.x - NEW.x) + abs(t.y - NEW.y), t.x, t.y
    LIMIT 2;
    RETURN NULL;
END $$;

DROP TRIGGER IF EXISTS trg_inimigo_dividir ON inimigo;
CREATE TRIGGER trg_inimigo_dividir
    AFTER UPDATE OF vida_atual ON inimigo
    FOR EACH ROW
    WHEN (OLD.vida_atual > 0 AND NEW.vida_atual = 0)
    EXECUTE FUNCTION fn_inimigo_dividir();

-- SANGRAMENTO: andar abre a ferida — perde intensidade × tiles andados, sem cair abaixo de 1
-- (o sangramento enfraquece; quem derruba são os inimigos).
CREATE OR REPLACE FUNCTION fn_participacao_sangramento() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_intensidade smallint;
    v_tiles       integer;
BEGIN
    IF NEW.vida = 0 OR (NEW.x = OLD.x AND NEW.y = OLD.y) THEN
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

DROP TRIGGER IF EXISTS trg_participacao_sangramento ON participacao;
CREATE TRIGGER trg_participacao_sangramento
    BEFORE UPDATE OF x, y ON participacao
    FOR EACH ROW EXECUTE FUNCTION fn_participacao_sangramento();

CREATE INDEX IF NOT EXISTS idx_efeito_ativo_partida ON efeito_ativo (partida_id);
