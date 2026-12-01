SET client_encoding = 'UTF8';  -- files are UTF-8 (avoids WIN1252 errors in psql on Windows)
-- =============================================================================
-- MAPAS v3 — 20_formas.sql — formas de Tetris na mochila (pacote S2)
--
--   carta.forma ....... a peça na notação da v3: linhas de cima para baixo separadas por '/',
--                       '#' ocupada, '.' vazia, na rotação 0 (ex.: L de 3 = '#./##').
--                       largura/altura passam a ser DERIVADAS da forma (gatilho); quem ainda
--                       escreve só largura×altura (v2) ganha a forma retangular equivalente
--   item.rotacao ...... 0–3, 90° horário por passo: (x, y) numa caixa L×A vira (A−1−y, x).
--                       Substitui `girado` (true → 1). `girado` continua como espelho
--                       (rotação ímpar) para quem ainda lê ou escreve a coluna da v2
--   item_celula ....... RN19 nova: uma linha por célula ocupada na MOCHILA, PRIMARY KEY
--                       (jogador_id, x, y) — duas peças nunca ocupam a mesma célula. Mantida
--                       por gatilho a partir de x, y, rotação e forma. Sai o EXCLUDE de caixa
--   RN20 .............. toda célula dentro da grade; o BOLSO só aceita item de 1 célula
--   reacomodar ........ quando a forma de uma carta muda (aqui e nas próximas migrações), as
--                       mochilas com aquela carta são refeitas sem perder nada: quem ainda cabe
--                       fica onde estava; o resto procura lugar em qualquer rotação; o que não
--                       couber vai para o baú (ou, se for loot em risco de partida em andamento,
--                       para o chão aos pés do dono). Cada mudança fica em item_realocado
--
-- Ordem: depois do 19_sessao.sql; antes do 21_golpes.sql. Tudo numa transação: ou migra
-- inteiro, ou nada muda (e o migrar.py reaplica na próxima subida).
-- =============================================================================

BEGIN;

-- Geometria das formas (a mesma conta de motor/formas.py) -----------------------
-- Forma válida: só '#', '.' e '/', linhas do mesmo tamanho, sem linha/coluna de borda vazia
-- (normalizada: a mesma peça não tem duas escritas).
CREATE OR REPLACE FUNCTION fn_forma_valida(p_forma text) RETURNS boolean
LANGUAGE sql IMMUTABLE AS $$
    SELECT coalesce(
           length(p_forma) <= 40
       AND p_forma ~ '^[#.]+(/[#.]+)*$'
       AND (SELECT count(DISTINCT length(l)) = 1 FROM unnest(string_to_array(p_forma, '/')) l)
       AND split_part(p_forma, '/', 1) LIKE '%#%'
       AND (string_to_array(p_forma, '/'))[array_length(string_to_array(p_forma, '/'), 1)] LIKE '%#%'
       AND EXISTS (SELECT 1 FROM unnest(string_to_array(p_forma, '/')) l WHERE left(l, 1) = '#')
       AND EXISTS (SELECT 1 FROM unnest(string_to_array(p_forma, '/')) l WHERE right(l, 1) = '#'),
       false)
$$;

-- Células (cx, cy) da forma na rotação p_rotacao, relativas ao canto da caixa JÁ girada.
-- Passo horário: (x, y) → (A−1−y, x). Fechado para r passos (L×A = caixa da rotação 0):
--   r0 (x, y) · r1 (A−1−y, x) · r2 (L−1−x, A−1−y) · r3 (y, L−1−x)
CREATE OR REPLACE FUNCTION fn_forma_celulas(p_forma text, p_rotacao integer)
RETURNS TABLE (cx integer, cy integer)
LANGUAGE sql IMMUTABLE AS $$
    WITH linhas AS (
        SELECT linha, (n - 1)::integer AS y
        FROM unnest(string_to_array(p_forma, '/')) WITH ORDINALITY AS u(linha, n)
    ), caixa AS (
        SELECT max(length(linha)) AS larg, count(*)::integer AS alt FROM linhas
    ), cheias AS (
        SELECT (i - 1)::integer AS x, l.y FROM linhas l, generate_series(1, length(l.linha)) i
        WHERE substr(l.linha, i, 1) = '#'
    )
    SELECT CASE p_rotacao % 4 WHEN 0 THEN c.x WHEN 1 THEN k.alt - 1 - c.y
                              WHEN 2 THEN k.larg - 1 - c.x ELSE c.y END,
           CASE p_rotacao % 4 WHEN 0 THEN c.y WHEN 1 THEN c.x
                              WHEN 2 THEN k.alt - 1 - c.y ELSE k.larg - 1 - c.x END
    FROM cheias c, caixa k
$$;

-- Carta ganha a forma -----------------------------------------------------------
ALTER TABLE carta ADD COLUMN IF NOT EXISTS forma varchar(40);
-- o ponto de partida é o retângulo da v2 (nada muda para os itens); as formas novas vêm no fim
UPDATE carta SET forma = array_to_string(array_fill(repeat('#', largura), ARRAY[altura::integer]), '/')
WHERE forma IS NULL;
ALTER TABLE carta ALTER COLUMN forma SET NOT NULL;

ALTER TABLE carta
    DROP CONSTRAINT IF EXISTS ck_carta_forma,
    DROP CONSTRAINT IF EXISTS ck_carta_formato;
ALTER TABLE carta
    ADD CONSTRAINT ck_carta_forma CHECK (fn_forma_valida(forma)),
    -- a peça cabe na menor mochila (4×3, ck_mochila_grade) em alguma rotação
    ADD CONSTRAINT ck_carta_formato CHECK (largura BETWEEN 1 AND 4 AND altura BETWEEN 1 AND 4
                                           AND least(largura, altura) <= 3);

-- largura/altura derivadas da forma. Quem escreve só largura×altura (código/migração da v2)
-- ganha o retângulo equivalente.
CREATE OR REPLACE FUNCTION fn_carta_forma() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.forma IS NULL
       OR (TG_OP = 'UPDATE' AND NEW.forma IS NOT DISTINCT FROM OLD.forma
           AND (NEW.largura, NEW.altura) IS DISTINCT FROM (OLD.largura, OLD.altura)) THEN
        NEW.forma := array_to_string(array_fill(repeat('#', greatest(NEW.largura, 1)),
                                                ARRAY[greatest(NEW.altura, 1)::integer]), '/');
    END IF;
    IF fn_forma_valida(NEW.forma) THEN              -- inválida: o ck_carta_forma recusa
        NEW.largura := length(split_part(NEW.forma, '/', 1));
        NEW.altura := array_length(string_to_array(NEW.forma, '/'), 1);
    END IF;
    RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS trg_carta_forma ON carta;
CREATE TRIGGER trg_carta_forma
    BEFORE INSERT OR UPDATE ON carta
    FOR EACH ROW EXECUTE FUNCTION fn_carta_forma();

-- Item ganha a rotação (girado vira espelho) ------------------------------------------
ALTER TABLE item ADD COLUMN IF NOT EXISTS rotacao smallint NOT NULL DEFAULT 0;
ALTER TABLE item DROP CONSTRAINT IF EXISTS ck_item_rotacao;
ALTER TABLE item ADD CONSTRAINT ck_item_rotacao CHECK (rotacao BETWEEN 0 AND 3);
UPDATE item SET rotacao = 1 WHERE girado AND rotacao = 0;          -- girado = true → 1 passo

-- RN19 nova: ocupação por célula --------------------------------------------------
-- A caixa (`area`, gerada de x, y, girado e largura×altura) continua existindo como a caixa
-- da peça girada, mas não decide mais nada: L com L encaixa onde as caixas se cruzam.
ALTER TABLE item DROP CONSTRAINT IF EXISTS ex_item_sobreposicao_rn19;

CREATE TABLE IF NOT EXISTS item_celula (
    jogador_id integer  NOT NULL,
    x          smallint NOT NULL,
    y          smallint NOT NULL,
    item_id    bigint   NOT NULL,
    CONSTRAINT pk_item_celula PRIMARY KEY (jogador_id, x, y),                          -- RN19
    CONSTRAINT fk_item_celula_item FOREIGN KEY (item_id) REFERENCES item (id) ON DELETE CASCADE,
    CONSTRAINT ck_item_celula_coord CHECK (x BETWEEN 0 AND 31 AND y BETWEEN 0 AND 31)
);
CREATE INDEX IF NOT EXISTS ix_item_celula_item ON item_celula (item_id);

-- Registro do que a reacomodação mexeu (para responder "cadê o meu item?")
CREATE TABLE IF NOT EXISTS item_realocado (
    id         bigint      GENERATED BY DEFAULT AS IDENTITY,
    item_id    bigint      NOT NULL,
    jogador_id integer     NOT NULL,
    carta_id   smallint    NOT NULL,
    de         varchar(7)  NOT NULL,           -- MOCHILA ou BOLSO
    para       varchar(7)  NOT NULL,           -- MOCHILA (outro lugar), BAU ou CHAO
    x          smallint,
    y          smallint,
    rotacao    smallint,
    em         timestamptz NOT NULL DEFAULT now(),
    visto_em   timestamptz,                    -- o jogador já leu o aviso (GET/POST /api/sessao)
    CONSTRAINT pk_item_realocado PRIMARY KEY (id)
);
ALTER TABLE item_realocado ADD COLUMN IF NOT EXISTS visto_em timestamptz;
CREATE INDEX IF NOT EXISTS ix_item_realocado_jogador ON item_realocado (jogador_id) WHERE visto_em IS NULL;

-- RN20 (cabe no lugar, célula a célula) e RN22 (pilha) — substitui o do 12_itens.sql,
-- com os mesmos ramos (baú com capacidade, bolso liberado, chão sem checagem de grade)
CREATE OR REPLACE FUNCTION fn_validar_item() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_carta   carta%ROWTYPE;
    v_mochila mochila%ROWTYPE;
    v_no_bau  integer;
BEGIN
    SELECT * INTO v_carta FROM carta WHERE id = NEW.carta_id;
    IF NOT FOUND THEN
        RETURN NEW;                                  -- a FK acusa a carta inexistente
    END IF;
    NEW.largura := v_carta.largura;
    NEW.altura := v_carta.altura;
    -- compatibilidade: quem ainda escreve só `girado` (v2) gira 1 passo; a rotação manda
    IF TG_OP = 'INSERT' THEN
        IF NEW.girado AND NEW.rotacao = 0 THEN
            NEW.rotacao := 1;
        END IF;
    ELSIF NEW.rotacao IS NOT DISTINCT FROM OLD.rotacao AND NEW.girado IS DISTINCT FROM OLD.girado THEN
        NEW.rotacao := CASE WHEN NEW.girado THEN 1 ELSE 0 END;
    END IF;
    IF NEW.quantidade > v_carta.empilha THEN
        RAISE EXCEPTION 'RN22: "%" empilha no máximo % por espaço', v_carta.nome, v_carta.empilha
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF NEW.local <> 'MOCHILA' THEN                   -- fora da grade não há giro
        NEW.rotacao := 0;
    END IF;
    IF NEW.local IN ('BAU', 'BOLSO') THEN            -- baú é lista; bolso é uma célula só
        NEW.x := NULL;
        NEW.y := NULL;
    END IF;
    NEW.girado := NEW.rotacao % 2 = 1;
    IF NEW.local = 'CHAO' THEN
        RETURN NEW;
    END IF;

    SELECT * INTO v_mochila FROM mochila WHERE jogador_id = NEW.jogador_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'RN20: o jogador % ainda não tem mochila', NEW.jogador_id
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;

    IF NEW.local = 'MOCHILA' THEN
        IF EXISTS (SELECT 1 FROM fn_forma_celulas(v_carta.forma, NEW.rotacao) c
                   WHERE NEW.x + c.cx NOT BETWEEN 0 AND v_mochila.largura - 1
                      OR NEW.y + c.cy NOT BETWEEN 0 AND v_mochila.altura - 1) THEN
            RAISE EXCEPTION 'RN20: "%" não cabe na mochila %×% a partir de (%, %)',
                            v_carta.nome, v_mochila.largura, v_mochila.altura, NEW.x, NEW.y
                  USING ERRCODE = 'integrity_constraint_violation';
        END IF;
    ELSIF NEW.local = 'BOLSO' THEN
        IF NOT v_mochila.bolso THEN
            RAISE EXCEPTION 'RN20: você ainda não tem o bolso seguro'
                  USING ERRCODE = 'integrity_constraint_violation';
        END IF;
        IF (SELECT count(*) FROM fn_forma_celulas(v_carta.forma, 0)) > 1 THEN
            RAISE EXCEPTION 'RN20: no bolso seguro só cabe item de 1 célula ("%" ocupa mais)', v_carta.nome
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
-- o gatilho trg_item_rn20_rn22 (12_itens.sql) já chama esta função

-- As células do item na mochila: refeitas sempre que lugar, dono, rotação ou forma mudam.
-- A PK de item_celula é a RN19; o conflito vira a mensagem do jogo (e pega também a corrida
-- de duas transações soltando peças na mesma célula ao mesmo tempo).
CREATE OR REPLACE FUNCTION fn_item_celulas_rn19() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'UPDATE' THEN
        DELETE FROM item_celula WHERE item_id = OLD.id;
    END IF;
    IF NEW.local = 'MOCHILA' THEN
        BEGIN
            INSERT INTO item_celula (jogador_id, x, y, item_id)
            SELECT NEW.jogador_id, NEW.x + c.cx, NEW.y + c.cy, NEW.id
            FROM carta k CROSS JOIN LATERAL fn_forma_celulas(k.forma, NEW.rotacao) c
            WHERE k.id = NEW.carta_id;
        EXCEPTION WHEN unique_violation THEN
            RAISE EXCEPTION 'RN19: esse espaço da mochila já está ocupado'
                  USING ERRCODE = 'integrity_constraint_violation', CONSTRAINT = 'pk_item_celula';
        END;
    END IF;
    RETURN NULL;
END $$;
DROP TRIGGER IF EXISTS trg_item_celulas_ins ON item;
CREATE TRIGGER trg_item_celulas_ins
    AFTER INSERT ON item
    FOR EACH ROW WHEN (NEW.local = 'MOCHILA')
    EXECUTE FUNCTION fn_item_celulas_rn19();
DROP TRIGGER IF EXISTS trg_item_celulas_upd ON item;
CREATE TRIGGER trg_item_celulas_upd
    AFTER UPDATE ON item
    FOR EACH ROW
    WHEN ((OLD.local = 'MOCHILA' OR NEW.local = 'MOCHILA')
          AND (OLD.local, OLD.jogador_id, OLD.x, OLD.y, OLD.rotacao, OLD.carta_id, OLD.largura, OLD.altura)
              IS DISTINCT FROM
              (NEW.local, NEW.jogador_id, NEW.x, NEW.y, NEW.rotacao, NEW.carta_id, NEW.largura, NEW.altura))
    EXECUTE FUNCTION fn_item_celulas_rn19();
-- DELETE do item: a FK (ON DELETE CASCADE) apaga as células

-- RN20 quando a mochila muda de tamanho (Mercador): nenhuma célula pode ficar fora da grade
CREATE OR REPLACE FUNCTION fn_validar_tamanho_mochila() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM item_celula ic
               WHERE ic.jogador_id = NEW.jogador_id AND (ic.x >= NEW.largura OR ic.y >= NEW.altura)) THEN
        RAISE EXCEPTION 'RN20: há itens fora da nova grade %×%', NEW.largura, NEW.altura
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END $$;

-- As mochilas que já existem (v2, retângulos sem sobreposição pelo EXCLUDE) ganham as células
DELETE FROM item_celula;
INSERT INTO item_celula (jogador_id, x, y, item_id)
SELECT i.jogador_id, i.x + c.cx, i.y + c.cy, i.id
FROM item i JOIN carta k ON k.id = i.carta_id CROSS JOIN LATERAL fn_forma_celulas(k.forma, i.rotacao) c
WHERE i.local = 'MOCHILA';

-- Reacomodação (quando a forma de uma carta muda) ---------------------------------------
-- A peça cabe em (x, y) com essa rotação: dentro da grade e sem célula de outra peça.
CREATE OR REPLACE FUNCTION fn_cabe_na_mochila(p_jogador integer, p_largura integer, p_altura integer,
                                              p_forma text, p_rotacao integer, p_x integer, p_y integer)
RETURNS boolean
LANGUAGE sql STABLE AS $$
    SELECT bool_and(p_x + c.cx BETWEEN 0 AND p_largura - 1 AND p_y + c.cy BETWEEN 0 AND p_altura - 1)
       AND NOT EXISTS (SELECT 1 FROM fn_forma_celulas(p_forma, p_rotacao) d
                       JOIN item_celula ic ON ic.jogador_id = p_jogador
                                          AND ic.x = p_x + d.cx AND ic.y = p_y + d.cy)
    FROM fn_forma_celulas(p_forma, p_rotacao) c
$$;

-- Encaixe automático, na mesma ordem do motor/formas.encaixar: cada rotação distinta (0 primeiro)
-- e, nela, linha a linha de cima para baixo. Sem lugar: ex/ey/erot nulos.
CREATE OR REPLACE FUNCTION fn_encaixar_na_mochila(p_jogador integer, p_forma text,
                                                  OUT ex integer, OUT ey integer, OUT erot integer)
LANGUAGE plpgsql AS $$
DECLARE
    v_grade   record;
    v_vistos  text[] := '{}';
    v_desenho text;
    v_larg    integer;
    v_alt     integer;
    v_r       integer;
    v_x       integer;
    v_y       integer;
BEGIN
    SELECT m.largura, m.altura INTO v_grade FROM mochila m WHERE m.jogador_id = p_jogador;
    IF NOT FOUND THEN
        RETURN;
    END IF;
    FOR v_r IN 0..3 LOOP
        SELECT string_agg(c.cx || ',' || c.cy, ';' ORDER BY c.cy, c.cx), max(c.cx) + 1, max(c.cy) + 1
          INTO v_desenho, v_larg, v_alt
          FROM fn_forma_celulas(p_forma, v_r) c;
        CONTINUE WHEN v_desenho = ANY (v_vistos);
        v_vistos := v_vistos || v_desenho;
        FOR v_y IN 0..v_grade.altura - v_alt LOOP
            FOR v_x IN 0..v_grade.largura - v_larg LOOP
                IF fn_cabe_na_mochila(p_jogador, v_grade.largura, v_grade.altura, p_forma, v_r, v_x, v_y) THEN
                    ex := v_x;
                    ey := v_y;
                    erot := v_r;
                    RETURN;
                END IF;
            END LOOP;
        END LOOP;
    END LOOP;
END $$;

-- Vaga no baú para um item que sai da mochila sem lugar: o baú cresce o necessário (como na
-- conversão do inventário da v1) — a coleção não se perde. No teto (500) a migração para.
CREATE OR REPLACE FUNCTION fn_vaga_no_bau(p_jogador integer) RETURNS void
LANGUAGE plpgsql AS $$
DECLARE
    v_no_bau integer;
BEGIN
    SELECT count(*) INTO v_no_bau FROM item WHERE jogador_id = p_jogador AND local = 'BAU';
    IF v_no_bau >= 500 THEN
        RAISE EXCEPTION 'RN20: o baú do jogador % está no limite (500): não há onde guardar o item', p_jogador
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    UPDATE mochila SET bau_capacidade = greatest(bau_capacidade, v_no_bau + 1) WHERE jogador_id = p_jogador;
END $$;

-- Tira da mochila um item que não coube em lugar nenhum: loot em risco de partida em andamento
-- (com o dono ainda no mapa) cai no chão aos pés dele — continua na expedição, ele pode pegar de
-- volta —; o resto vai para o baú (garantido: o baú não guarda loot em risco).
CREATE OR REPLACE FUNCTION fn_tirar_da_mochila(p_item bigint, p_jogador integer) RETURNS varchar
LANGUAGE plpgsql AS $$
DECLARE
    v_partida integer;
    v_pe      record;
BEGIN
    SELECT partida_id INTO v_partida FROM item WHERE id = p_item;
    IF v_partida IS NOT NULL THEN
        SELECT pa.x, pa.y INTO v_pe
        FROM participacao pa JOIN partida p ON p.id = pa.partida_id
        WHERE pa.partida_id = v_partida AND pa.jogador_id = p_jogador AND p.situacao = 'EM_ANDAMENTO'
          AND pa.resultado = 'EM_JOGO' AND pa.x IS NOT NULL AND pa.y IS NOT NULL;
        IF FOUND THEN
            UPDATE item SET local = 'CHAO', jogador_id = NULL, x = v_pe.x, y = v_pe.y WHERE id = p_item;
            RETURN 'CHAO';
        END IF;
    END IF;
    PERFORM fn_vaga_no_bau(p_jogador);
    UPDATE item SET local = 'BAU', partida_id = NULL WHERE id = p_item;
    RETURN 'BAU';
END $$;

-- Refaz a mochila de um jogador com as formas atuais. Devolve quantos itens mudaram de lugar.
--   1ª passada: na ordem de leitura da grade, quem ainda cabe onde estava fica lá;
--   2ª passada: os outros (maiores primeiro) vão para o 1º lugar livre em qualquer rotação;
--   sem lugar: fn_tirar_da_mochila (chão ou baú). No bolso, item que deixou de ser 1 célula
--   vai para o baú (o bolso é o lugar seguro: ele continua garantido).
CREATE OR REPLACE FUNCTION fn_reacomodar_mochila(p_jogador integer) RETURNS integer
LANGUAGE plpgsql AS $$
DECLARE
    v_mochila   mochila%ROWTYPE;
    v_pendentes bigint[] := '{}';
    v_movidos   integer := 0;
    v_x         integer;
    v_y         integer;
    v_rot       integer;
    v_para      varchar;
    r           record;
BEGIN
    SELECT * INTO v_mochila FROM mochila WHERE jogador_id = p_jogador FOR UPDATE;
    IF NOT FOUND THEN
        RETURN 0;
    END IF;
    DELETE FROM item_celula WHERE jogador_id = p_jogador;

    FOR r IN SELECT i.id, i.x, i.y, i.rotacao, c.forma
             FROM item i JOIN carta c ON c.id = i.carta_id
             WHERE i.jogador_id = p_jogador AND i.local = 'MOCHILA'
             ORDER BY i.y, i.x, i.id
             FOR UPDATE OF i LOOP
        IF fn_cabe_na_mochila(p_jogador, v_mochila.largura, v_mochila.altura, r.forma, r.rotacao, r.x, r.y) THEN
            INSERT INTO item_celula (jogador_id, x, y, item_id)
            SELECT p_jogador, r.x + c.cx, r.y + c.cy, r.id FROM fn_forma_celulas(r.forma, r.rotacao) c;
        ELSE
            v_pendentes := v_pendentes || r.id;
        END IF;
    END LOOP;
    -- quem ficou: largura/altura (cópia da carta, e a caixa `area`) acompanham a forma nova
    UPDATE item i SET largura = c.largura, altura = c.altura
    FROM carta c
    WHERE c.id = i.carta_id AND i.jogador_id = p_jogador AND i.local = 'MOCHILA'
      AND i.id <> ALL (v_pendentes) AND (i.largura, i.altura) IS DISTINCT FROM (c.largura, c.altura);

    FOR r IN SELECT i.id, i.carta_id, c.forma
             FROM item i JOIN carta c ON c.id = i.carta_id
             WHERE i.id = ANY (v_pendentes)
             ORDER BY (SELECT count(*) FROM fn_forma_celulas(c.forma, 0)) DESC, i.id LOOP
        SELECT e.ex, e.ey, e.erot INTO v_x, v_y, v_rot FROM fn_encaixar_na_mochila(p_jogador, r.forma) e;
        IF v_x IS NOT NULL THEN
            UPDATE item SET x = v_x, y = v_y, rotacao = v_rot WHERE id = r.id;
            v_para := 'MOCHILA';
        ELSE
            v_para := fn_tirar_da_mochila(r.id, p_jogador);
        END IF;
        INSERT INTO item_realocado (item_id, jogador_id, carta_id, de, para, x, y, rotacao)
        VALUES (r.id, p_jogador, r.carta_id, 'MOCHILA', v_para, v_x, v_y, v_rot);
        v_movidos := v_movidos + 1;
    END LOOP;

    FOR r IN SELECT i.id, i.carta_id
             FROM item i JOIN carta c ON c.id = i.carta_id
             WHERE i.jogador_id = p_jogador AND i.local = 'BOLSO'
               AND (SELECT count(*) FROM fn_forma_celulas(c.forma, 0)) > 1 LOOP
        PERFORM fn_vaga_no_bau(p_jogador);
        UPDATE item SET local = 'BAU', partida_id = NULL WHERE id = r.id;
        INSERT INTO item_realocado (item_id, jogador_id, carta_id, de, para)
        VALUES (r.id, p_jogador, r.carta_id, 'BOLSO', 'BAU');
        v_movidos := v_movidos + 1;
    END LOOP;
    RETURN v_movidos;
END $$;

-- Forma de carta mudou (esta migração, a 23_conteudo, um ajuste de equilíbrio): as mochilas com
-- aquela carta são refeitas na mesma transação. Gatilho por comando: um UPDATE em lote nas
-- cartas refaz cada mochila uma vez só.
CREATE OR REPLACE FUNCTION fn_carta_forma_mudou() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    r record;
BEGIN
    FOR r IN SELECT DISTINCT i.jogador_id
             FROM antes a JOIN depois d ON d.id = a.id JOIN item i ON i.carta_id = d.id
             WHERE a.forma IS DISTINCT FROM d.forma AND i.local IN ('MOCHILA', 'BOLSO')
             ORDER BY i.jogador_id LOOP
        PERFORM fn_reacomodar_mochila(r.jogador_id);
    END LOOP;
    RETURN NULL;
END $$;
DROP TRIGGER IF EXISTS trg_carta_forma_mudou ON carta;
CREATE TRIGGER trg_carta_forma_mudou
    AFTER UPDATE ON carta
    REFERENCING OLD TABLE AS antes NEW TABLE AS depois
    FOR EACH STATEMENT EXECUTE FUNCTION fn_carta_forma_mudou();

-- Catálogo v3 (ARQUITETURA_V3.md, seção 5): as formas dos itens 1–47 ----------------------
-- A raridade pesa no espaço: comum compacto; épico/lendário grande e desajeitado.
-- (48–75 entram na onda 2, no 23_conteudo.sql.) Muda as mochilas pelo gatilho acima.
UPDATE carta c SET forma = k.forma
FROM (VALUES
    ( 1, '#'),            ( 2, '#'),            ( 3, '#/#/#'),        ( 4, '#'),
    ( 5, '###/.#.'),      ( 6, '#'),            ( 7, '#/#'),          ( 8, '#'),
    ( 9, '#'),            (10, '#./##/#.'),     (11, '##/##'),        (12, '#'),
    (13, '#'),            (14, '##/##/##'),     (15, '#/#'),          (16, '.#./###/.#.'),
    (17, '#/#'),          (18, '#'),            (19, '#'),            (20, '#'),
    (21, '##/#.'),        (22, '#'),            (23, '#/#/#'),        (24, '#'),
    (25, '#'),            (26, '#'),            (27, '###/.#.'),      (28, '#'),
    (29, '#/#/#/#'),      (30, '#'),            (31, '#/#/#/#'),      (32, '#./##'),
    (33, '##/##/##'),     (34, '###/.#./.#.'),  (35, '#'),            (36, '#'),
    (37, '#'),            (38, '#'),            (39, '#'),            (40, '#'),
    (41, '#'),            (42, '#/#'),          (43, '#.#/###'),      (44, '#'),
    (45, '#'),            (46, '###/.#.'),      (47, '#.#/###')
) AS k(id, forma)
WHERE c.id = k.id AND c.forma IS DISTINCT FROM k.forma;

COMMIT;
