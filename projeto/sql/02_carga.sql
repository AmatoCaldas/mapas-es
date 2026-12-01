SET client_encoding = 'UTF8';  -- files are UTF-8 (avoids WIN1252 errors in psql on Windows)
-- =============================================================================
-- MAPAS — 02_carga.sql — Seção 5.2: carga de dados
--
-- Volume gerado (aprox.): 500 jogadores, 4.096 tiles, 2.024 partidas,
-- ~5.000 participações, ~12.000 inimigos, ~8.000 loots e 200.003 jogadas.
-- A tabela JOGADA (> 200 mil linhas) é a usada nos experimentos da seção 8.
--
-- A carga é determinística: setseed fixa a sequência de random(), então duas
-- execuções a partir do banco vazio produzem exatamente os mesmos dados.
-- Senha de todos os usuários de teste: mapas2026 (armazenada só como hash bcrypt).
--
-- Os gatilhos (06_triggers.sql) só são criados depois da carga, assim como o
-- pg_dump faz numa restauração: a carga gera um histórico já consistente, e os
-- gatilhos passam a valer para as jogadas novas.
-- =============================================================================

SELECT setseed(0.2026);

-- -----------------------------------------------------------------------------
-- 1. Conteúdo do jogo (mantido pelo administrador: RF02, RF03, RF04)
-- -----------------------------------------------------------------------------
INSERT INTO terreno (id, nome, transitavel) VALUES
    (1, 'Grama', true), (2, 'Areia', true), (3, 'Lama', true),
    (4, 'Neve', true),  (5, 'Água', false), (6, 'Pedra', false);

INSERT INTO usuario (id, email, senha_hash, tipo, criado_em) VALUES
    (1, 'mestre@mapas.dev',   '$2b$10$tAPXZWmA2zBvqLrivkIsAOYH3iDmJQ9RrWijqVBhTIr9hv9fbRlaS', 'ADMINISTRADOR', '2026-01-10 09:00-03'),
    (2, 'designer@mapas.dev', '$2b$10$tAPXZWmA2zBvqLrivkIsAOYH3iDmJQ9RrWijqVBhTIr9hv9fbRlaS', 'ADMINISTRADOR', '2026-01-12 09:00-03');
INSERT INTO administrador (usuario_id, nome) VALUES
    (1, 'Mestre do Jogo'), (2, 'Designer de Balanceamento');

INSERT INTO regiao (id, nome, descricao) VALUES
    (1, 'Floresta', 'Bosque denso; a região de entrada, com inimigos mais fracos.'),
    (2, 'Pântano',  'Lamaçal coberto de névoa; poças de água bloqueiam o caminho.'),
    (3, 'Deserto',  'Dunas abertas com afloramentos de pedra.'),
    (4, 'Tundra',   'Planície gelada; a região mais difícil do mapa.');

-- Grade 32 × 32 de cada região (4 × 1.024 = 4.096 tiles). O terreno-base depende
-- do bioma; água e pedra aparecem como obstáculos em posições pseudoaleatórias.
INSERT INTO tile (regiao_id, x, y, terreno_id)
SELECT r, x, y,
       CASE
           WHEN (x * x + 3 * y + 5 * r) % 17 = 0 THEN 5                 -- Água
           WHEN (2 * x + y * y + 3 * r) % 19 = 0 THEN 6                 -- Pedra
           ELSE (ARRAY[1, 3, 2, 4])[r]                                  -- Grama, Lama, Areia, Neve
       END
FROM generate_series(1, 4) r, generate_series(0, 31) x, generate_series(0, 31) y;

INSERT INTO carta (id, nome, descricao, alcance, categoria, criada_por) VALUES
    ( 1, 'Lança de Gelo',      'Projétil congelante.',                3, 'ATAQUE',  1),
    ( 2, 'Bola de Fogo',       'Explosão à distância.',               4, 'ATAQUE',  1),
    ( 3, 'Golpe de Espada',    'Ataque corpo a corpo.',               1, 'ATAQUE',  1),
    ( 4, 'Flecha Certeira',    'Disparo de longo alcance.',           5, 'ATAQUE',  1),
    ( 5, 'Martelo Sísmico',    'Golpe pesado e curto.',               1, 'ATAQUE',  2),
    ( 6, 'Raio',               'Descarga elétrica.',                  3, 'ATAQUE',  2),
    ( 7, 'Adaga Rápida',       'Corte veloz.',                        1, 'ATAQUE',  2),
    ( 8, 'Chuva de Pedras',    'Pedras caem sobre o alvo.',           2, 'ATAQUE',  2),
    ( 9, 'Sopro Gélido',       'Rajada de vento frio.',               2, 'ATAQUE',  1),
    (10, 'Lâmina Sombria',     'Corte envenenado.',                   2, 'ATAQUE',  1),
    (11, 'Escudo de Carvalho', 'Proteção de madeira.',                0, 'DEFESA',  1),
    (12, 'Muralha de Pedra',   'Barreira robusta para um aliado.',    1, 'DEFESA',  1),
    (13, 'Barreira Arcana',    'Proteção mágica à distância.',        3, 'DEFESA',  2),
    (14, 'Armadura de Ferro',  'Armadura pesada.',                    0, 'DEFESA',  2),
    (15, 'Manto de Névoa',     'Névoa que desvia golpes.',            2, 'DEFESA',  2),
    (16, 'Égide',              'O escudo mais forte do jogo.',        0, 'DEFESA',  1),
    (17, 'Poção de Vida',      'Recupera muita vida de quem bebe.',   0, 'SUPORTE', 1),
    (18, 'Bênção',             'Cura um aliado próximo.',             2, 'SUPORTE', 1),
    (19, 'Chá de Ervas',       'Cura leve.',                          1, 'SUPORTE', 2),
    (20, 'Orvalho Curativo',   'Cura à distância.',                   3, 'SUPORTE', 2),
    (21, 'Elixir',             'Cura completa e rara.',               0, 'SUPORTE', 1),
    (22, 'Canto Revigorante',  'Cura a longa distância.',             4, 'SUPORTE', 2);

INSERT INTO carta_ataque (carta_id, dano) VALUES
    (1, 4), (2, 6), (3, 3), (4, 2), (5, 8), (6, 5), (7, 2), (8, 4), (9, 3), (10, 7);
INSERT INTO carta_defesa (carta_id, bloqueio) VALUES
    (11, 5), (12, 10), (13, 6), (14, 8), (15, 4), (16, 12);
INSERT INTO carta_suporte (carta_id, cura) VALUES
    (17, 20), (18, 15), (19, 10), (20, 12), (21, 30), (22, 8);

-- O Dragão Ancestral (id 8) não aparece em nenhuma partida da carga: ele é
-- conteúdo cadastrado e ainda não liberado (usado na consulta com RIGHT JOIN).
INSERT INTO tipo_inimigo (id, nome, vida_maxima, dano) VALUES
    (1, 'Goblin', 10, 3), (2, 'Lobo', 8, 4), (3, 'Esqueleto', 12, 3), (4, 'Slime', 6, 2),
    (5, 'Orc', 20, 6), (6, 'Escorpião Gigante', 14, 5), (7, 'Yeti', 25, 7),
    (8, 'Dragão Ancestral', 80, 15);

-- -----------------------------------------------------------------------------
-- 2. Jogadores. Os seis primeiros são os personagens do cenário da seção 2.2;
--    os demais (jogador009 … jogador502) são gerados.
-- -----------------------------------------------------------------------------
INSERT INTO usuario (id, email, senha_hash, tipo, criado_em) VALUES
    (3, 'ana@mapas.dev',   '$2b$10$tAPXZWmA2zBvqLrivkIsAOYH3iDmJQ9RrWijqVBhTIr9hv9fbRlaS', 'JOGADOR', '2026-02-01 10:00-03'),
    (4, 'bruno@mapas.dev', '$2b$10$tAPXZWmA2zBvqLrivkIsAOYH3iDmJQ9RrWijqVBhTIr9hv9fbRlaS', 'JOGADOR', '2026-02-01 10:05-03'),
    (5, 'carla@mapas.dev', '$2b$10$tAPXZWmA2zBvqLrivkIsAOYH3iDmJQ9RrWijqVBhTIr9hv9fbRlaS', 'JOGADOR', '2026-02-01 10:10-03'),
    (6, 'davi@mapas.dev',  '$2b$10$tAPXZWmA2zBvqLrivkIsAOYH3iDmJQ9RrWijqVBhTIr9hv9fbRlaS', 'JOGADOR', '2026-02-01 10:15-03'),
    (7, 'eva@mapas.dev',   '$2b$10$tAPXZWmA2zBvqLrivkIsAOYH3iDmJQ9RrWijqVBhTIr9hv9fbRlaS', 'JOGADOR', '2026-02-01 10:20-03'),
    (8, 'fabio@mapas.dev', '$2b$10$tAPXZWmA2zBvqLrivkIsAOYH3iDmJQ9RrWijqVBhTIr9hv9fbRlaS', 'JOGADOR', '2026-02-01 10:25-03');
INSERT INTO jogador (usuario_id, apelido) VALUES
    (3, 'ana'), (4, 'bruno'), (5, 'carla'), (6, 'davi'), (7, 'eva'), (8, 'fabio');

INSERT INTO usuario (id, email, senha_hash, tipo, criado_em)
SELECT i, format('jogador%s@mapas.dev', lpad(i::text, 3, '0')),
       '$2b$10$tAPXZWmA2zBvqLrivkIsAOYH3iDmJQ9RrWijqVBhTIr9hv9fbRlaS', 'JOGADOR',
       timestamptz '2026-02-02 08:00-03' + i * interval '7 minutes'
FROM generate_series(9, 502) i;
INSERT INTO jogador (usuario_id, apelido)
SELECT i, 'jogador' || lpad(i::text, 3, '0') FROM generate_series(9, 502) i;

-- -----------------------------------------------------------------------------
-- 3. Partidas de demonstração (cenário da seção 2.2 e Figura 1)
--    Partida 1: Pântano, em andamento — Ana, Bruno e Carla (abatida).
--    Partida 2: Floresta, em andamento — Fábio diante do último inimigo vivo.
--    Partidas 3–6: vitórias de Ana nas quatro regiões (Bruno participa só das três primeiras).
-- -----------------------------------------------------------------------------
INSERT INTO partida (id, regiao_id, criada_por, situacao, inicio, termino) VALUES
    (1, 2, 3, 'EM_ANDAMENTO', now() - interval '25 minutes', NULL),
    (2, 1, 8, 'EM_ANDAMENTO', now() - interval '10 minutes', NULL),
    (3, 1, 3, 'VITORIA', '2026-04-04 19:00-03', '2026-04-04 19:31-03'),
    (4, 2, 3, 'VITORIA', '2026-05-09 20:10-03', '2026-05-09 20:52-03'),
    (5, 3, 3, 'VITORIA', '2026-06-13 18:30-03', '2026-06-13 19:15-03'),
    (6, 4, 3, 'VITORIA', '2026-08-01 21:00-03', '2026-08-01 21:58-03');

INSERT INTO participacao (partida_id, jogador_id, x, y, vida, escudo, entrou_em) VALUES
    (1, 3, 10, 10, 100, 0, now() - interval '25 minutes'),
    (1, 4,  8,  9,  60, 5, now() - interval '24 minutes'),
    (1, 5, 11, 14,   0, 0, now() - interval '23 minutes'),
    (2, 8,  5,  5,  80, 0, now() - interval '10 minutes'),
    (3, 3, 16, 16,  72, 0, '2026-04-04 19:00-03'), (3, 4, 17, 16, 55, 3, '2026-04-04 19:01-03'),
    (4, 3, 16, 16,  40, 0, '2026-05-09 20:10-03'), (4, 4, 17, 16, 18, 0, '2026-05-09 20:11-03'),
    (5, 3, 16, 16,  91, 6, '2026-06-13 18:30-03'), (5, 4, 17, 16, 77, 0, '2026-06-13 18:31-03'),
    (6, 3, 16, 16,  33, 0, '2026-08-01 21:00-03'), (6, 6, 17, 16, 12, 0, '2026-08-01 21:02-03');

INSERT INTO inimigo (partida_id, tipo_inimigo_id, x, y, vida_atual) VALUES
    (1, 1, 12, 11,  6),   -- Goblin da Figura 1: ao alcance 3 de Ana
    (1, 5, 14, 13, 20),   -- Orc fora do alcance (distância 7)
    (1, 4,  5, 20,  6),
    (1, 2,  8,  5,  0),   -- Lobo já derrotado por Bruno
    (2, 4,  6,  5,  3),   -- último inimigo vivo da partida 2
    (2, 1,  9,  9,  0),
    (3, 1,  3, 12, 0), (3, 2,  6, 19, 0), (3, 4,  9, 26, 0),
    (4, 4,  3, 12, 0), (4, 6,  6, 19, 0), (4, 3,  9, 26, 0),
    (5, 6,  3, 12, 0), (5, 5,  6, 19, 0), (5, 3,  9, 26, 0),
    (6, 7,  3, 12, 0), (6, 5,  6, 19, 0), (6, 2,  9, 26, 0);

INSERT INTO loot (partida_id, carta_id, x, y) VALUES
    (1,  2,  9, 12),      -- Bola de Fogo, à espera de Ana
    (1, 17, 25, 25),      -- Poção de Vida
    (1, 11,  3,  3),      -- Escudo de Carvalho, já coletado por Bruno
    (2, 18, 20, 20);
INSERT INTO coleta (loot_id, partida_id, jogador_id, coletada_em)
SELECT id, 1, 4, now() - interval '20 minutes' FROM loot WHERE partida_id = 1 AND x = 3 AND y = 3;

-- -----------------------------------------------------------------------------
-- 4. Partidas históricas geradas (7 … 2006, encerradas) e partidas em
--    andamento geradas (2007 … 2024). A chance de vitória cai da Floresta
--    (70%) para a Tundra (30%), dando às estatísticas de balanceamento (RF12)
--    uma diferença real entre regiões.
-- -----------------------------------------------------------------------------
CREATE TEMP TABLE tmp_partida AS
SELECT i,
       1 + floor(random() * 4)::int                                       AS regiao,
       1 + floor(random() * 4)::int                                       AS qtd_jogadores,
       4 + floor(random() * 5)::int                                       AS qtd_inimigos,
       3 + floor(random() * 3)::int                                       AS qtd_loots,
       random()                                                           AS sorteio,
       timestamptz '2026-03-01 08:00-03' + random() * interval '200 days' AS inicio,
       interval '8 minutes' + random() * interval '50 minutes'            AS duracao
FROM generate_series(7, 2024) i;

ALTER TABLE tmp_partida ADD COLUMN situacao varchar(12);
UPDATE tmp_partida t SET situacao =
    CASE
        WHEN t.i > 2006 THEN 'EM_ANDAMENTO'
        WHEN t.sorteio < p.vitoria THEN 'VITORIA'
        WHEN t.sorteio < p.vitoria + (1 - p.vitoria) * 0.7 THEN 'DERROTA'
        ELSE 'ABANDONADA'
    END
FROM (VALUES (1, 0.70), (2, 0.55), (3, 0.45), (4, 0.30)) AS p(regiao, vitoria)
WHERE p.regiao = t.regiao;
-- partidas em andamento começaram há poucos minutos
UPDATE tmp_partida SET inicio = now() - (i - 2000) * interval '2 minutes' WHERE i > 2006;

-- Jogadores de cada partida. Encerradas: sorteio fixo no grupo 9…502.
-- Em andamento: jogadores exclusivos (409…480), pois ninguém pode estar em
-- duas partidas em andamento ao mesmo tempo (RN11).
CREATE TEMP TABLE tmp_participante AS
SELECT t.i AS partida_id, j AS ordem,
       CASE WHEN t.i > 2006 THEN 409 + (t.i - 2007) * 4 + j
            ELSE 9 + ((t.i * 37 + j * 101) % 494) END AS jogador_id
FROM tmp_partida t, generate_series(0, 3) j
WHERE j < t.qtd_jogadores;

INSERT INTO partida (id, regiao_id, criada_por, situacao, inicio, termino)
SELECT t.i, t.regiao, p.jogador_id, t.situacao, t.inicio,
       CASE WHEN t.situacao = 'EM_ANDAMENTO' THEN NULL ELSE t.inicio + t.duracao END
FROM tmp_partida t
JOIN tmp_participante p ON p.partida_id = t.i AND p.ordem = 0;

INSERT INTO participacao (partida_id, jogador_id, x, y, vida, escudo, entrou_em)
SELECT p.partida_id, p.jogador_id, 16 + p.ordem, 16,
       CASE t.situacao
           WHEN 'DERROTA'      THEN 0
           WHEN 'EM_ANDAMENTO' THEN 30 + floor(random() * 71)::int
           ELSE 1 + floor(random() * 100)::int
       END,
       floor(random() * 11)::int,
       t.inicio + p.ordem * interval '30 seconds'
FROM tmp_participante p JOIN tmp_partida t ON t.i = p.partida_id;

-- Inimigos: posições distintas (3k mod 32, (5 + 7k) mod 32) — RN06.
-- Em partidas vencidas todos estão derrotados (vida 0).
INSERT INTO inimigo (partida_id, tipo_inimigo_id, x, y, vida_atual)
SELECT s.i, s.tipo, (3 * s.k) % 32, (5 + 7 * s.k) % 32,
       CASE s.situacao
           WHEN 'VITORIA'      THEN 0
           WHEN 'EM_ANDAMENTO' THEN 1 + floor(random() * ti.vida_maxima)::int
           ELSE floor(random() * (ti.vida_maxima + 1))::int
       END
FROM (SELECT t.i, t.situacao, k, 1 + floor(random() * 7)::int AS tipo
      FROM tmp_partida t, generate_series(1, 8) k
      WHERE k <= t.qtd_inimigos) s
JOIN tipo_inimigo ti ON ti.id = s.tipo;

-- Loots: posições ((5k + 2) mod 32, (11k + 1) mod 32)
INSERT INTO loot (partida_id, carta_id, x, y)
SELECT t.i, 1 + floor(random() * 22)::int, (5 * k + 2) % 32, (11 * k + 1) % 32
FROM tmp_partida t, generate_series(1, 5) k
WHERE k <= t.qtd_loots;

-- Coletas: ~60% dos loots das encerradas e ~30% dos das em andamento,
-- sempre por um participante da mesma partida.
INSERT INTO coleta (loot_id, partida_id, jogador_id, coletada_em)
SELECT l.id, l.partida_id, p.jogador_id,
       t.inicio + random() * CASE WHEN t.situacao = 'EM_ANDAMENTO'
                                  THEN now() - t.inicio ELSE t.duracao END
FROM loot l
JOIN tmp_partida t ON t.i = l.partida_id
JOIN tmp_participante p ON p.partida_id = l.partida_id
                       AND p.ordem = (l.id % t.qtd_jogadores)
WHERE random() < CASE WHEN t.situacao = 'EM_ANDAMENTO' THEN 0.3 ELSE 0.6 END;

-- -----------------------------------------------------------------------------
-- 5. Inventários
-- -----------------------------------------------------------------------------
-- Ana tem a Lança de Gelo (2 cópias) e não tem o Martelo Sísmico (casos dos testes de RN12)
INSERT INTO inventario (jogador_id, carta_id, quantidade) VALUES
    (3,  1, 2), (3, 11, 1), (3, 17, 1), (3, 18, 1), (3, 4, 3),
    (4,  2, 2), (4, 11, 1), (4, 12, 2), (4, 19, 1),
    (5,  3, 1), (5, 20, 2),
    (6,  1, 1), (6,  6, 2),
    (7,  7, 3),
    (8,  3, 1), (8, 17, 1);

-- Demais jogadores: 8 cartas distintas cada, de 1 a 10 cópias
INSERT INTO inventario (jogador_id, carta_id, quantidade)
SELECT j, 1 + ((j * 7 + k * 3) % 22), 1 + floor(random() * 10)::int
FROM generate_series(9, 502) j, generate_series(0, 7) k;

-- -----------------------------------------------------------------------------
-- 6. Jogadas
-- -----------------------------------------------------------------------------
-- Histórico da partida 1 coerente com a Figura 1: Bruno derrotou o Lobo com duas
-- Bolas de Fogo (6 + 2 de dano); Ana já tinha acertado o Goblin com uma Lança de Gelo.
INSERT INTO jogada (partida_id, jogador_id, carta_id, alvo_x, alvo_y, efeito, realizada_em) VALUES
    (1, 4, 2,  8, 5, 6, now() - interval '22 minutes'),
    (1, 4, 2,  8, 5, 2, now() - interval '21 minutes'),
    (1, 3, 1, 12, 11, 4, now() - interval '15 minutes');

-- 200.000 jogadas distribuídas pelas participações das partidas encerradas (3 … 2006).
-- A escolha da carta é enviesada (power(random(), 1.6)): as primeiras cartas do
-- catálogo saem mais, como acontece num jogo real em que algumas cartas dominam —
-- é o tipo de desequilíbrio que as estatísticas de balanceamento (RF12) revelam.
CREATE TEMP TABLE tmp_part AS
SELECT row_number() OVER (ORDER BY p.partida_id, p.jogador_id) AS rn,
       p.partida_id, p.jogador_id, pa.inicio, pa.termino
FROM participacao p JOIN partida pa ON pa.id = p.partida_id
WHERE pa.id BETWEEN 3 AND 2006;

INSERT INTO jogada (partida_id, jogador_id, carta_id, alvo_x, alvo_y, efeito, realizada_em)
SELECT s.partida_id, s.jogador_id, s.carta_id, s.alvo_x, s.alvo_y,
       COALESCE(1 + floor(random() * ca.dano)::int,
                cd.bloqueio,
                1 + floor(random() * cs.cura)::int),
       s.realizada_em
FROM (SELECT t.partida_id, t.jogador_id,
             1 + floor(power(random(), 1.6) * 22)::int  AS carta_id,
             floor(random() * 32)::int                   AS alvo_x,
             floor(random() * 32)::int                   AS alvo_y,
             t.inicio + random() * (t.termino - t.inicio) AS realizada_em
      FROM generate_series(1, 200000) g
      JOIN tmp_part t ON t.rn = 1 + (g % (SELECT count(*) FROM tmp_part))) s
LEFT JOIN carta_ataque  ca ON ca.carta_id = s.carta_id
LEFT JOIN carta_defesa  cd ON cd.carta_id = s.carta_id
LEFT JOIN carta_suporte cs ON cs.carta_id = s.carta_id;

-- -----------------------------------------------------------------------------
-- 7. Ajustes finais
-- -----------------------------------------------------------------------------
-- A aplicação só posiciona jogadores, inimigos e loots em tiles transitáveis.
-- Aqui o terreno de qualquer tile ocupado vira o terreno-base do bioma.
UPDATE tile t SET terreno_id = (ARRAY[1, 3, 2, 4])[t.regiao_id]
FROM (SELECT pa.regiao_id, o.x, o.y
      FROM (SELECT partida_id, x, y FROM participacao
            UNION SELECT partida_id, x, y FROM inimigo
            UNION SELECT partida_id, x, y FROM loot) o
      JOIN partida pa ON pa.id = o.partida_id) ocupado
WHERE t.regiao_id = ocupado.regiao_id AND t.x = ocupado.x AND t.y = ocupado.y
  AND t.terreno_id IN (5, 6);

-- Ids explícitos foram usados acima: as sequências de identidade passam a
-- continuar do maior id existente.
SELECT setval(pg_get_serial_sequence('usuario', 'id'),      (SELECT max(id) FROM usuario));
SELECT setval(pg_get_serial_sequence('terreno', 'id'),      (SELECT max(id) FROM terreno));
SELECT setval(pg_get_serial_sequence('regiao', 'id'),       (SELECT max(id) FROM regiao));
SELECT setval(pg_get_serial_sequence('carta', 'id'),        (SELECT max(id) FROM carta));
SELECT setval(pg_get_serial_sequence('tipo_inimigo', 'id'), (SELECT max(id) FROM tipo_inimigo));
SELECT setval(pg_get_serial_sequence('partida', 'id'),      (SELECT max(id) FROM partida));

DROP TABLE tmp_partida, tmp_participante, tmp_part;

-- ANALYZE atualiza as estatísticas (pg_statistic) que o otimizador usa para
-- estimar quantas linhas cada filtro devolve. Sem ele, logo após uma carga em
-- massa, o planejador trabalharia com estimativas defasadas e poderia escolher
-- planos ruins — o que distorceria as medições de desempenho da seção 8.
ANALYZE;
