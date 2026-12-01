SET client_encoding = 'UTF8';  -- files are UTF-8 (avoids WIN1252 errors in psql on Windows)
-- =============================================================================
-- MAPAS v3 — 22_itens_v3.sql — conteúdo base da v3 (onda 2, pacote C)
--
--   tipos novos ........ AMULETO (passivo enquanto estiver na MOCHILA) e MATERIAL (receita/venda)
--   efeitos novos ...... PRESO, INVISIVEL, ACELERADO, FORTE, REFLETIR, MOLHADO, ARMA_FOGO aceitos em
--                        toda CHECK de efeito (carta, tipo_inimigo, efeito_ativo, tile_perigo)
--   carta.bonus ........ o passivo do amuleto: {passos, vida_max, cura, alcance, sorte} (o motor da
--                        onda 2 soma os da mochila; aqui só o dado)
--   itens 48–75 ........ catálogo da seção 5 do contrato: carta + subclasse, forma, raridade, ícone,
--                        preço, pilha, munição, padrão + parâmetros, efeito e descrição
--   magias 1–22, 39, 40  padrão + parâmetros dos consumíveis de magia (a mecânica própria — parede,
--                        teleporte, invocação… — é dos pacotes Ia/Ib, em motor/magias_*.py)
--   RN53 ............... AMULETO e MATERIAL não se lançam
--   receitas ........... Flecha + Veneno de Aranha → Flecha Venenosa; Poção de Vida + Erva Vermelha
--                        → Poção Grande
--   loot ............... drops dos inimigos, baús/chão (drop_raridade) e o Mercador com os novos
--                        (material não se compra: só cai da aranha)
--
-- Depois do 21_golpes.sql. Tudo numa transação e idempotente (o migrar.py pode reaplicar).
-- =============================================================================

BEGIN;

-- Tipos de item e efeitos novos ------------------------------------------------------------------
ALTER TABLE carta ADD COLUMN IF NOT EXISTS bonus jsonb NOT NULL DEFAULT '{}'::jsonb;

ALTER TABLE carta
    DROP CONSTRAINT IF EXISTS ck_carta_tipo_item,
    DROP CONSTRAINT IF EXISTS ck_carta_municao_tipo,
    DROP CONSTRAINT IF EXISTS ck_carta_passivo,
    DROP CONSTRAINT IF EXISTS ck_carta_bonus,
    DROP CONSTRAINT IF EXISTS ck_carta_efeito,
    DROP CONSTRAINT IF EXISTS ck_carta_alcance_rn04;
ALTER TABLE carta
    ADD CONSTRAINT ck_carta_tipo_item CHECK (tipo_item IN
        ('ARMA', 'CONSUMIVEL', 'MUNICAO', 'TESOURO', 'AMULETO', 'MATERIAL')),
    ADD CONSTRAINT ck_carta_municao_tipo CHECK (
        (tipo_item = 'MUNICAO' AND municao IS NOT NULL AND categoria = 'ATAQUE')
        OR (tipo_item = 'ARMA')
        OR (tipo_item IN ('CONSUMIVEL', 'TESOURO', 'AMULETO', 'MATERIAL') AND municao IS NULL)),
    -- amuleto e material ficam na mochila (não miram nada): sem padrão nem alcance, categoria neutra
    ADD CONSTRAINT ck_carta_passivo CHECK (
        tipo_item NOT IN ('AMULETO', 'MATERIAL') OR (categoria = 'SUPORTE' AND padrao IS NULL AND alcance = 0)),
    -- só amuleto tem passivo, e só com as chaves que o estado do jogador soma (contrato da onda 2)
    ADD CONSTRAINT ck_carta_bonus CHECK (
        jsonb_typeof(bonus) = 'object'
        AND (bonus = '{}'::jsonb OR tipo_item = 'AMULETO')
        AND bonus - ARRAY['passos', 'vida_max', 'cura', 'alcance', 'sorte'] = '{}'::jsonb),
    ADD CONSTRAINT ck_carta_efeito CHECK (
        (efeito IS NULL AND efeito_duracao IS NULL)
        OR (efeito IN ('VENENO', 'QUEIMADURA', 'LENTO', 'CONGELADO', 'ATORDOADO', 'SANGRAMENTO',
                       'PRESO', 'INVISIVEL', 'ACELERADO', 'FORTE', 'REFLETIR', 'MOLHADO', 'ARMA_FOGO')
            AND efeito_duracao BETWEEN 1 AND 5)),
    -- RN04 revisto: o Arco Longo alcança 6 (o resto do catálogo continua até 5)
    ADD CONSTRAINT ck_carta_alcance_rn04 CHECK (alcance BETWEEN 0 AND 6);

ALTER TABLE tipo_inimigo DROP CONSTRAINT IF EXISTS ck_tipo_inimigo_efeito;
ALTER TABLE tipo_inimigo ADD CONSTRAINT ck_tipo_inimigo_efeito CHECK (
    (efeito IS NULL AND efeito_duracao IS NULL)
    OR (efeito IN ('VENENO', 'QUEIMADURA', 'LENTO', 'CONGELADO', 'ATORDOADO', 'SANGRAMENTO',
                   'PRESO', 'INVISIVEL', 'ACELERADO', 'FORTE', 'REFLETIR', 'MOLHADO', 'ARMA_FOGO')
        AND efeito_duracao BETWEEN 1 AND 5));

ALTER TABLE efeito_ativo DROP CONSTRAINT IF EXISTS ck_efeito_ativo_efeito;
ALTER TABLE efeito_ativo ADD CONSTRAINT ck_efeito_ativo_efeito CHECK (efeito IN
    ('VENENO', 'QUEIMADURA', 'LENTO', 'CONGELADO', 'ATORDOADO', 'SANGRAMENTO',
     'PRESO', 'INVISIVEL', 'ACELERADO', 'FORTE', 'REFLETIR', 'MOLHADO', 'ARMA_FOGO'));

ALTER TABLE tile_perigo DROP CONSTRAINT IF EXISTS ck_tile_perigo_efeito;
ALTER TABLE tile_perigo ADD CONSTRAINT ck_tile_perigo_efeito CHECK (efeito IN
    ('VENENO', 'QUEIMADURA', 'LENTO', 'CONGELADO', 'ATORDOADO', 'SANGRAMENTO',
     'PRESO', 'INVISIVEL', 'ACELERADO', 'FORTE', 'REFLETIR', 'MOLHADO', 'ARMA_FOGO'));

-- Catálogo 48–75 (seção 5) ----------------------------------------------------------------------
-- Preço por raridade (12_itens.sql): COMUM 10 · INCOMUM 30 · RARO 80 · EPICO 200 · LENDARIO 500;
-- tesouros pela tabela. valor = dano (ATAQUE), bloqueio (DEFESA) ou cura (SUPORTE); 0 = a mecânica
-- da magia é o efeito (teleporte, lobo, fumaça…).
CREATE TEMP TABLE _v3 (
    id smallint, nome varchar(40), descricao varchar(200), categoria varchar(7), tipo_item varchar(10),
    raridade varchar(8), forma varchar(40), icone varchar(40), alcance smallint, valor smallint,
    empilha smallint, municao varchar(8), area smallint, padrao varchar(12), params text,
    efeito varchar(12), duracao smallint, preco integer, bonus text
) ON COMMIT DROP;

INSERT INTO _v3 VALUES
    -- armas
    (48, 'Mangual', 'Bola de ferro na corrente: alcança 2 tiles e puxa o alvo 1 tile para perto.',
         'ATAQUE', 'ARMA', 'INCOMUM', '#./##/.#', 'mangual', 2, 4, 1, NULL, 0, 'UNICO', '{"puxa": 1}',
         NULL, NULL, NULL, '{}'),
    (49, 'Chicote', 'Estala a 3 tiles, puxa o alvo 1 tile e deixa um vergão que sangra.',
         'ATAQUE', 'ARMA', 'COMUM', '##/.#', 'chicote', 3, 2, 1, NULL, 0, 'UNICO', '{"puxa": 1}',
         'SANGRAMENTO', 1, NULL, '{}'),
    (50, 'Foice', 'Ceifa os 5 tiles à sua frente. Colheita farta.',
         'ATAQUE', 'ARMA', 'RARO', '##/#./#.', 'foice', 1, 5, 1, NULL, 0, 'VARREDURA', '{"largura": 5}',
         NULL, NULL, NULL, '{}'),
    (51, 'Arco Longo', 'Flecha que voa 6 tiles e para no primeiro azarado. Gasta 1 flecha.',
         'ATAQUE', 'ARMA', 'RARO', '#/#/#/#', 'arco_longo', 6, 5, 1, 'FLECHA', 0, 'PROJETIL', '{}',
         NULL, NULL, NULL, '{}'),
    (53, 'Tridente', 'Espeta em leque (cone de 2) e puxa a pescaria 1 tile.',
         'ATAQUE', 'ARMA', 'EPICO', '#.#/###/.#.', 'tridente', 2, 7, 1, NULL, 0, 'CONE', '{"comprimento": 2, "puxa": 1}',
         NULL, NULL, NULL, '{}'),
    (54, 'Maça Estrela', 'Pancada com espinhos: o alvo vê estrelas (atordoa).',
         'ATAQUE', 'ARMA', 'INCOMUM', '##/.#', 'maca_estrela', 1, 5, 1, NULL, 0, 'UNICO', '{}',
         'ATORDOADO', 1, NULL, '{}'),
    -- consumíveis e pergaminhos
    (52, 'Adagas de Arremesso', 'Lâminas leves em linha: param no primeiro que encontrarem.',
         'ATAQUE', 'CONSUMIVEL', 'INCOMUM', '#', 'adagas_de_arremesso', 3, 3, 4, NULL, 0, 'PROJETIL', '{}',
         NULL, NULL, NULL, '{}'),
    (55, 'Pergaminho de Teleporte', 'Pisca até um tile livre a 4 de distância. Tchau, goblin!',
         'SUPORTE', 'CONSUMIVEL', 'RARO', '#', 'pergaminho_de_teleporte', 4, 0, 1, NULL, 0, 'PONTO', '{}',
         NULL, NULL, NULL, '{}'),
    (56, 'Pergaminho de Raízes', 'Raízes brotam do chão e prendem todos em volta do alvo.',
         'ATAQUE', 'CONSUMIVEL', 'INCOMUM', '#', 'pergaminho_de_raizes', 3, 1, 1, NULL, 1, 'AREA', '{"raio": 1}',
         'PRESO', 2, NULL, '{}'),
    (57, 'Pergaminho do Lobo Espiritual', 'Uiva e chama um lobo fantasma que luta ao seu lado por 3 rodadas.',
         'SUPORTE', 'CONSUMIVEL', 'EPICO', '#/#', 'pergaminho_do_lobo_espiritual', 1, 0, 1, NULL, 0, 'PONTO',
         '{"vida": 12, "dano": 4, "rodadas": 3}', NULL, NULL, NULL, '{}'),
    (58, 'Pergaminho do Tremor', 'Bate o pé e o chão treme: acerta e empurra todos ao redor.',
         'ATAQUE', 'CONSUMIVEL', 'INCOMUM', '#', 'pergaminho_do_tremor', 0, 3, 1, NULL, 0, 'GIRO', '{"empurra": 1}',
         NULL, NULL, NULL, '{}'),
    (59, 'Pergaminho de Ressurgir', 'Levanta um aliado caído ao seu lado com 30% da vida.',
         'SUPORTE', 'CONSUMIVEL', 'EPICO', '#/#', 'pergaminho_de_ressurgir', 1, 0, 1, NULL, 0, 'UNICO',
         '{"vida_pct": 30}', NULL, NULL, NULL, '{}'),
    (60, 'Pergaminho de Revelar', 'Acende os olhos: mostra quem está escondido num raio de 4.',
         'SUPORTE', 'CONSUMIVEL', 'COMUM', '#', 'pergaminho_de_revelar', 0, 0, 1, NULL, 0, 'DOMO', '{"raio": 4}',
         NULL, NULL, NULL, '{}'),
    (61, 'Bomba de Fumaça', 'Nuvem cinza por 2 rodadas: ninguém atira através dela.',
         'SUPORTE', 'CONSUMIVEL', 'INCOMUM', '#', 'bomba_de_fumaca', 3, 0, 2, NULL, 1, 'AREA', '{"raio": 1}',
         NULL, NULL, NULL, '{}'),
    (62, 'Pergaminho do Espelho', 'O próximo projétil ou magia de dano volta para quem mandou.',
         'SUPORTE', 'CONSUMIVEL', 'RARO', '#', 'pergaminho_do_espelho', 0, 0, 1, NULL, 0, 'PROPRIO', '{}',
         'REFLETIR', 1, NULL, '{}'),
    (63, 'Poção de Velocidade', 'Gosto de café forte: +1 ação e +2 passos na próxima rodada.',
         'SUPORTE', 'CONSUMIVEL', 'INCOMUM', '#/#', 'pocao_de_velocidade', 0, 0, 1, NULL, 0, 'PROPRIO', '{}',
         'ACELERADO', 1, NULL, '{}'),
    (64, 'Poção de Força', 'Músculos de troll por 2 rodadas: +3 de dano em todo ataque.',
         'SUPORTE', 'CONSUMIVEL', 'RARO', '#/#', 'pocao_de_forca', 0, 0, 1, NULL, 0, 'PROPRIO', '{}',
         'FORTE', 2, NULL, '{}'),
    (65, 'Óleo de Fogo', 'Passe na lâmina: os próximos 3 ataques queimam.',
         'SUPORTE', 'CONSUMIVEL', 'INCOMUM', '#', 'oleo_de_fogo', 0, 0, 1, NULL, 0, 'PROPRIO', '{}',
         'ARMA_FOGO', 3, NULL, '{}'),
    -- munição e material
    (66, 'Veneno de Aranha', 'Glândula da Aranha da Névoa. Molhe uma flecha nela… ou venda.',
         'SUPORTE', 'MATERIAL', 'COMUM', '#', 'veneno_de_aranha', 0, 0, 5, NULL, 0, NULL, '{}',
         NULL, NULL, NULL, '{}'),
    (67, 'Flecha Venenosa', 'Flecha com veneno de aranha: +1 de dano e envenena.',
         'ATAQUE', 'MUNICAO', 'INCOMUM', '#', 'flecha_venenosa', 0, 1, 12, 'FLECHA', 0, NULL, '{}',
         'VENENO', 2, NULL, '{}'),
    -- amuletos (só valem na mochila)
    (68, 'Amuleto do Vento', 'Pena que sopra a seu favor: +1 passo enquanto estiver na mochila.',
         'SUPORTE', 'AMULETO', 'RARO', '#', 'amuleto_do_vento', 0, 0, 1, NULL, 0, NULL, '{}',
         NULL, NULL, NULL, '{"passos": 1}'),
    (69, 'Anel da Vida', 'Pulsa no dedo: +15 de vida máxima enquanto estiver na mochila.',
         'SUPORTE', 'AMULETO', 'RARO', '#', 'anel_da_vida', 0, 0, 1, NULL, 0, NULL, '{}',
         NULL, NULL, NULL, '{"vida_max": 15}'),
    (70, 'Amuleto do Curandeiro', 'Cheira a ervas: +3 em toda cura que você faz.',
         'SUPORTE', 'AMULETO', 'INCOMUM', '#', 'amuleto_do_curandeiro', 0, 0, 1, NULL, 0, NULL, '{}',
         NULL, NULL, NULL, '{"cura": 3}'),
    (71, 'Pedra do Caçador', 'Mira firme: +1 de alcance em projéteis e perfurantes.',
         'SUPORTE', 'AMULETO', 'EPICO', '##/.#', 'pedra_do_cacador', 0, 0, 1, NULL, 0, NULL, '{}',
         NULL, NULL, NULL, '{"alcance": 1}'),
    (72, 'Talismã da Sorte', 'Trevo de ouro: 25% de chance de cada drop vir uma raridade acima.',
         'SUPORTE', 'AMULETO', 'LENDARIO', '#.#/.#.', 'talisma_da_sorte', 0, 0, 1, NULL, 0, NULL, '{}',
         NULL, NULL, NULL, '{"sorte": 25}'),
    -- tesouros
    (73, 'Ídolo de Jade', 'Estatueta verde de olhar suspeito. O Mercador paga bem.',
         'SUPORTE', 'TESOURO', 'RARO', '#/#', 'idolo_de_jade', 0, 0, 1, NULL, 0, NULL, '{}',
         NULL, NULL, 150, '{}'),
    (74, 'Tapeçaria Antiga', 'Enrolada, comprida e valiosa. Não cabe em qualquer lugar.',
         'SUPORTE', 'TESOURO', 'EPICO', '####', 'tapecaria_antiga', 0, 0, 1, NULL, 0, NULL, '{}',
         NULL, NULL, 280, '{}'),
    (75, 'Ovo de Dragão', 'Ainda quente. Pesa, ocupa espaço e vale uma fortuna.',
         'SUPORTE', 'TESOURO', 'LENDARIO', '##/##', 'ovo_de_dragao', 0, 0, 1, NULL, 0, NULL, '{}',
         NULL, NULL, 900, '{}');

INSERT INTO carta (id, nome, descricao, alcance, categoria, criada_por, tipo_item, forma, empilha, municao,
                   raridade, preco, icone, area, efeito, efeito_duracao, padrao, padrao_params, bonus)
SELECT v.id, v.nome, v.descricao, v.alcance, v.categoria, 1, v.tipo_item, v.forma, v.empilha, v.municao,
       v.raridade,
       coalesce(v.preco, CASE v.raridade WHEN 'COMUM' THEN 10 WHEN 'INCOMUM' THEN 30 WHEN 'RARO' THEN 80
                                         WHEN 'EPICO' THEN 200 ELSE 500 END),
       v.icone, v.area, v.efeito, v.duracao, v.padrao, v.params::jsonb, v.bonus::jsonb
FROM _v3 v
ON CONFLICT (id) DO UPDATE SET
    nome = EXCLUDED.nome, descricao = EXCLUDED.descricao, alcance = EXCLUDED.alcance,
    tipo_item = EXCLUDED.tipo_item, forma = EXCLUDED.forma, empilha = EXCLUDED.empilha,
    municao = EXCLUDED.municao, raridade = EXCLUDED.raridade, preco = EXCLUDED.preco, icone = EXCLUDED.icone,
    area = EXCLUDED.area, efeito = EXCLUDED.efeito, efeito_duracao = EXCLUDED.efeito_duracao,
    padrao = EXCLUDED.padrao, padrao_params = EXCLUDED.padrao_params, bonus = EXCLUDED.bonus;
SELECT setval(pg_get_serial_sequence('carta', 'id'), greatest(75, (SELECT max(id) FROM carta)));

-- subclasse coerente com a categoria (RN03): o valor da tabela vai para dano, bloqueio ou cura
INSERT INTO carta_ataque (carta_id, dano)
SELECT id, valor FROM _v3 WHERE categoria = 'ATAQUE'
ON CONFLICT (carta_id) DO UPDATE SET dano = EXCLUDED.dano;
INSERT INTO carta_defesa (carta_id, bloqueio)
SELECT id, valor FROM _v3 WHERE categoria = 'DEFESA'
ON CONFLICT (carta_id) DO UPDATE SET bloqueio = EXCLUDED.bloqueio;
INSERT INTO carta_suporte (carta_id, cura)
SELECT id, valor FROM _v3 WHERE categoria = 'SUPORTE'
ON CONFLICT (carta_id) DO UPDATE SET cura = EXCLUDED.cura;

-- Consumíveis de magia que já existem: padrão, alcance e efeito da seção 5 ------------------------
-- (valores de dano/escudo/cura continuam os da v2). Com padrão, passam por motor/golpes.py.
-- Sopro Gélido: o cone precisa de uma direção, então fica com o alcance 2 da v2 (o tile só aponta
-- para onde soprar; o cone sai do herói).
UPDATE carta c SET padrao = v.padrao, padrao_params = v.params::jsonb, alcance = v.alcance, area = v.area
FROM (VALUES
    ( 1, 'PROJETIL', '{}',                              4, 0),
    ( 2, 'AREA',     '{"raio": 1}',                     4, 1),
    ( 6, 'CORRENTE', '{"saltos": 2, "distancia": 2}',   3, 0),
    ( 8, 'CHUVA',    '{"impactos": 3}',                 3, 1),
    ( 9, 'CONE',     '{"comprimento": 3}',              2, 0),
    (12, 'MURALHA',  '{"comprimento": 3}',              3, 0),
    (13, 'DOMO',     '{"raio": 1}',                     3, 1),
    (15, 'PROPRIO',  '{}',                              0, 0),
    (17, 'PROPRIO',  '{}',                              0, 0),
    (18, 'DOMO',     '{"raio": 1}',                     2, 1),
    (21, 'PROPRIO',  '{}',                              0, 0),
    (22, 'DOMO',     '{"raio": 2}',                     0, 2),
    (39, 'AREA',     '{"raio": 1}',                     3, 1),
    (40, 'UNICO',    '{}',                              2, 0)
) AS v (id, padrao, params, alcance, area)
WHERE c.id = v.id AND c.tipo_item = 'CONSUMIVEL';

-- efeitos da seção 5 que são o próprio buff (Manto some; Canto acelera) e os do contrato do gelo
-- (ARQUITETURA_V3.md, seção 5): a Lança de Gelo CONGELA o 1º (o tile dele vira gelo, LENTO 2, em
-- motor/magias_ataque.py) e o Sopro Gélido deixa LENTO 2 todo o cone (na v2 eram o contrário).
UPDATE carta c SET efeito = v.efeito, efeito_duracao = v.duracao
FROM (VALUES (15, 'INVISIVEL', 1), (22, 'ACELERADO', 1), (1, 'CONGELADO', 1), (9, 'LENTO', 2))
     AS v (id, efeito, duracao)
WHERE c.id = v.id;

UPDATE carta SET descricao = v.descricao
FROM (VALUES
    ( 1, 'Projétil gelado: para no primeiro que acertar, congela o alvo e deixa gelo no chão dele.'),
    ( 2, 'Explode em volta do alvo e deixa o chão em chamas.'),
    ( 6, 'Raio que salta para até 2 inimigos próximos. Dobra em quem está molhado.'),
    ( 8, 'Três pedras caem ao acaso no 3×3 em volta do alvo.'),
    ( 9, 'Sopro em cone de 3 à sua frente: deixa lento quem estiver no caminho.'),
    (12, 'Ergue uma parede de 3 tiles por 3 rodadas: bloqueia passagem e flechas.'),
    (13, 'Escudo em todos os aliados em volta do alvo.'),
    (15, 'Some na névoa por 1 rodada: os inimigos não miram em você.'),
    (18, 'Cura os aliados em volta do alvo e tira 1 efeito ruim.'),
    (22, 'Canto que acelera os aliados em volta: +1 ação e +2 passos.'),
    (39, 'Explode e atinge tudo em volta do alvo.'),
    (40, 'Punhado que arde nos olhos. Combine para fazer bombas e flechas.')
) AS v (id, descricao)
WHERE carta.id = v.id;

-- RN53: amuleto e material não se lançam (ficam na mochila / vão para receita e venda) -----------
CREATE OR REPLACE FUNCTION fn_jogada_rn53() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_carta carta%ROWTYPE;
BEGIN
    SELECT c.* INTO v_carta FROM carta c
    WHERE c.id = coalesce((SELECT carta_id FROM item WHERE id = NEW.item_id), NEW.carta_id);
    IF v_carta.tipo_item = 'AMULETO' THEN
        RAISE EXCEPTION 'RN53: "%" é amuleto: vale enquanto estiver na mochila, não se lança', v_carta.nome
              USING ERRCODE = 'integrity_constraint_violation';
    ELSIF v_carta.tipo_item = 'MATERIAL' THEN
        RAISE EXCEPTION 'RN53: "%" é material: use numa receita ou venda no Mercador', v_carta.nome
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END $$;
-- "trg_jogada_0_…": roda antes do processamento (trg_jogada_rn12_…), que gastaria a ação
DROP TRIGGER IF EXISTS trg_jogada_0_rn53 ON jogada;
CREATE TRIGGER trg_jogada_0_rn53
    BEFORE INSERT ON jogada
    FOR EACH ROW EXECUTE FUNCTION fn_jogada_rn53();

-- Receitas novas (par guardado com carta_a <= carta_b) ----------------------------------------------
INSERT INTO receita (carta_a, carta_b, resultado) VALUES
    (24, 66, 67),   -- Flecha + Veneno de Aranha → Flecha Venenosa
    (17, 36, 42)    -- Poção de Vida + Erva Vermelha → Poção Grande
ON CONFLICT (carta_a, carta_b) DO UPDATE SET resultado = EXCLUDED.resultado;

-- Drops dos inimigos ----------------------------------------------------------------------------------
-- Cada inimigo puxa o que combina com ele: a aranha deixa veneno, o dragão às vezes o ovo; os chefes
-- largam amuletos e pergaminhos épicos; armas novas são raras como as da v2.
INSERT INTO drop_inimigo (tipo_inimigo_id, carta_id, chance, qtd_min, qtd_max) VALUES
    ( 1, 49, 0.05, 1, 1), ( 1, 52, 0.10, 1, 2),                                   -- Goblin: chicote, adagas
    ( 2, 63, 0.08, 1, 1),                                                         -- Lobo: poção de velocidade
    ( 3, 50, 0.03, 1, 1), ( 3, 60, 0.10, 1, 1),                                   -- Esqueleto: foice, revelar
    ( 4, 56, 0.10, 1, 1),                                                         -- Slime: raízes
    ( 5, 48, 0.08, 1, 1), ( 5, 64, 0.08, 1, 1),                                   -- Orc: mangual, força
    ( 6, 65, 0.12, 1, 1),                                                         -- Escorpião: óleo de fogo
    ( 7, 58, 0.12, 1, 1),                                                         -- Yeti: tremor
    ( 9, 55, 0.08, 1, 1), ( 9, 56, 0.12, 1, 1), ( 9, 70, 0.03, 1, 1),             -- Xamã: magia e curandeiro
    (10, 51, 0.03, 1, 1), (10, 67, 0.20, 2, 4),                                   -- Arqueiro: arco longo, flechas
    (11, 63, 0.06, 1, 1),                                                         -- Javali: velocidade
    (12, 61, 0.20, 1, 2), (12, 65, 0.10, 1, 1),                                   -- Cogumelo-Bomba: fumaça
    (13, 54, 0.08, 1, 1), (13, 73, 0.04, 1, 1),                                   -- Orc Escudeiro: maça, ídolo
    (14, 66, 0.60, 1, 2), (14, 60, 0.12, 1, 1), (14, 61, 0.08, 1, 1),             -- Aranha: veneno de aranha
    (16, 59, 0.30, 1, 1), (16, 73, 0.50, 1, 1),                                   -- Rei Goblin
    (17, 53, 0.30, 1, 1), (17, 69, 0.20, 1, 1),                                   -- Matriarca do Lodo
    (18, 62, 0.40, 1, 1), (18, 71, 0.20, 1, 1),                                   -- Escorpião-Imperador
    (19, 57, 0.40, 1, 1), (19, 68, 0.20, 1, 1),                                   -- Yeti Ancião
    ( 8, 75, 0.50, 1, 1), ( 8, 72, 0.25, 1, 1), ( 8, 74, 0.50, 1, 1)              -- Dragão Ancestral
ON CONFLICT (tipo_inimigo_id, carta_id) DO UPDATE
    SET chance = EXCLUDED.chance, qtd_min = EXCLUDED.qtd_min, qtd_max = EXCLUDED.qtd_max;

-- Baús e loot do chão (drop_raridade) ---------------------------------------------------------------
-- Pergaminhos novos espalhados pelas raridades; amuletos a partir do baú raro (o melhor, só no lendário).
INSERT INTO drop_raridade (raridade, carta_id, peso, qtd_min, qtd_max) VALUES
    ('COMUM',    49, 1, 1, 1), ('COMUM',    60, 2, 1, 1), ('COMUM',    66, 1, 1, 2),
    ('INCOMUM',  48, 1, 1, 1), ('INCOMUM',  52, 2, 2, 4), ('INCOMUM',  54, 1, 1, 1),
    ('INCOMUM',  56, 2, 1, 1), ('INCOMUM',  58, 2, 1, 1), ('INCOMUM',  61, 2, 1, 2),
    ('INCOMUM',  63, 2, 1, 1), ('INCOMUM',  65, 2, 1, 1), ('INCOMUM',  67, 2, 2, 4),
    ('RARO',     50, 2, 1, 1), ('RARO',     51, 2, 1, 1), ('RARO',     55, 2, 1, 1),
    ('RARO',     62, 2, 1, 1), ('RARO',     64, 2, 1, 1), ('RARO',     70, 2, 1, 1),
    ('RARO',     68, 1, 1, 1), ('RARO',     69, 1, 1, 1), ('RARO',     73, 2, 1, 1),
    ('EPICO',    53, 2, 1, 1), ('EPICO',    57, 2, 1, 1), ('EPICO',    59, 2, 1, 1),
    ('EPICO',    68, 2, 1, 1), ('EPICO',    69, 2, 1, 1), ('EPICO',    71, 2, 1, 1),
    ('EPICO',    74, 2, 1, 1),
    ('LENDARIO', 71, 2, 1, 1), ('LENDARIO', 72, 2, 1, 1), ('LENDARIO', 75, 1, 1, 1)
ON CONFLICT (raridade, carta_id) DO UPDATE
    SET peso = EXCLUDED.peso, qtd_min = EXCLUDED.qtd_min, qtd_max = EXCLUDED.qtd_max;

-- Mercador (15_progressao.sql): igual, mas material não se compra (só cai da aranha) -------------
CREATE OR REPLACE FUNCTION fn_estoque_mercador(p_dia date)
RETURNS TABLE (carta_id smallint, lote smallint, preco integer, oferta boolean, ordem integer)
LANGUAGE sql STABLE AS $$
    WITH fixos AS (
        SELECT c.id, c.tipo_item, c.empilha, c.preco, false AS oferta, -2 + row_number() OVER (ORDER BY c.id) AS ordem
        FROM carta c WHERE c.id IN (24, 35)
    ), sorteados AS (
        SELECT c.id, c.tipo_item, c.empilha, c.preco, c.raridade,
               power(fn_sorteio(p_dia::text || ':' || c.id), 1.0 / mp.peso) AS chave
        FROM carta c JOIN mercador_peso mp ON mp.raridade = c.raridade
        WHERE c.tipo_item NOT IN ('TESOURO', 'MATERIAL') AND c.id NOT IN (24, 35)
        ORDER BY chave DESC
        LIMIT 6
    ), oferta AS (
        SELECT s.id FROM sorteados s WHERE s.raridade IN ('RARO', 'EPICO', 'LENDARIO')
        ORDER BY s.chave DESC LIMIT 1
    ), tudo AS (
        SELECT f.id, f.tipo_item, f.empilha, f.preco, f.oferta, f.ordem::integer FROM fixos f
        UNION ALL
        SELECT s.id, s.tipo_item, s.empilha, s.preco, s.id IN (SELECT id FROM oferta),
               (row_number() OVER (ORDER BY s.chave DESC))::integer
        FROM sorteados s
    )
    SELECT t.id::smallint, fn_lote(t.tipo_item, t.empilha),
           CASE WHEN t.oferta THEN (t.preco * 3 + 3) / 4 ELSE t.preco END,
           t.oferta, t.ordem
    FROM tudo t ORDER BY t.ordem
$$;

COMMIT;
