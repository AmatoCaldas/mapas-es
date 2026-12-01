SET client_encoding = 'UTF8';  -- files are UTF-8 (avoids WIN1252 errors in psql on Windows)
-- =============================================================================
-- MAPAS — 04_consultas.sql — Seção 6: consultas em SQL
--
-- Cada consulta traz um cabeçalho com:
--   Pergunta  — a pergunta de negócio que a consulta responde
--   Ator / RF — quem faz a pergunta e o requisito funcional atendido (seção 2)
--   Recursos  — os recursos de SQL exigidos pelo enunciado que ela exercita
--   Retorno   — quantas linhas ela devolve sobre a carga de 02_carga.sql
--
-- Cobertura obrigatória do enunciado:
--   INNER JOIN ......................... 01, 04, 05, 06, 07, 09, 10, 11, 13
--   LEFT JOIN .......................... 02
--   RIGHT JOIN ......................... 03
--   GROUP BY + HAVING (mín. 2) ......... 04, 05, 13
--   Subconsulta correlacionada (mín. 2)  06, 07, 12
-- =============================================================================


-- -----------------------------------------------------------------------------
-- Consulta 01
-- Pergunta : Quais cartas a jogadora "ana" tem no inventário, de que categoria
--            e em que quantidade?
-- Ator / RF: Jogador · RF10
-- Recursos : INNER JOIN (3 tabelas)
-- Retorno  : 5 linhas
-- -----------------------------------------------------------------------------
SELECT c.nome       AS carta,
       c.categoria,
       c.alcance,
       i.quantidade
FROM jogador j
INNER JOIN inventario i ON i.jogador_id = j.usuario_id
INNER JOIN carta c      ON c.id = i.carta_id
WHERE j.apelido = 'ana'
  AND i.quantidade > 0
ORDER BY c.categoria, c.nome;


-- -----------------------------------------------------------------------------
-- Consulta 02
-- Pergunta : Para cada carta do catálogo, quantas cópias a "ana" possui —
--            inclusive as cartas que ela ainda não tem (0)?
-- Ator / RF: Jogador · RF10 (comparar a coleção com o catálogo do RF03)
-- Recursos : LEFT JOIN (preserva todas as cartas do catálogo)
-- Retorno  : 22 linhas
-- -----------------------------------------------------------------------------
SELECT c.nome                     AS carta,
       c.categoria,
       COALESCE(i.quantidade, 0)  AS copias_da_ana
FROM carta c
LEFT JOIN inventario i
       ON i.carta_id = c.id
      AND i.jogador_id = (SELECT usuario_id FROM jogador WHERE apelido = 'ana')
ORDER BY copias_da_ana DESC, c.nome;


-- -----------------------------------------------------------------------------
-- Consulta 03
-- Pergunta : Quantas vezes cada tipo de inimigo já apareceu nas partidas,
--            incluindo os tipos cadastrados que nunca foram usados?
-- Ator / RF: Administrador · RF04 e RF12 (conteúdo cadastrado × usado)
-- Recursos : RIGHT JOIN (preserva todos os tipos de inimigo), GROUP BY
-- Retorno  : 8 linhas (o Dragão Ancestral aparece com 0)
-- -----------------------------------------------------------------------------
SELECT t.nome         AS tipo_inimigo,
       t.vida_maxima,
       t.dano,
       count(i.id)    AS aparicoes
FROM inimigo i
RIGHT JOIN tipo_inimigo t ON t.id = i.tipo_inimigo_id
GROUP BY t.id, t.nome, t.vida_maxima, t.dano
ORDER BY aparicoes DESC, t.nome;


-- -----------------------------------------------------------------------------
-- Consulta 04
-- Pergunta : Qual é a taxa de vitória de cada região, considerando só regiões
--            com pelo menos 100 partidas encerradas?
-- Ator / RF: Administrador · RF12 (balanceamento de dificuldade)
-- Recursos : INNER JOIN, GROUP BY + HAVING, agregação com FILTER
-- Retorno  : 4 linhas
-- -----------------------------------------------------------------------------
SELECT r.nome                                             AS regiao,
       count(*)                                           AS partidas_encerradas,
       count(*) FILTER (WHERE p.situacao = 'VITORIA')     AS vitorias,
       round(100.0 * count(*) FILTER (WHERE p.situacao = 'VITORIA') / count(*), 1)
                                                          AS taxa_vitoria_pct
FROM partida p
INNER JOIN regiao r ON r.id = p.regiao_id
WHERE p.situacao <> 'EM_ANDAMENTO'
GROUP BY r.id, r.nome
HAVING count(*) >= 100
ORDER BY taxa_vitoria_pct DESC;


-- -----------------------------------------------------------------------------
-- Consulta 05
-- Pergunta : Quais cartas de ataque foram usadas mais de 10 mil vezes, e qual
--            foi o dano médio que elas efetivamente causaram?
-- Ator / RF: Administrador · RF12 (cartas que dominam o jogo)
-- Recursos : INNER JOIN, GROUP BY + HAVING, avg
-- Retorno  : 5 linhas
-- -----------------------------------------------------------------------------
SELECT c.nome                  AS carta,
       ca.dano                 AS dano_cadastrado,
       count(*)                AS usos,
       round(avg(j.efeito), 2) AS dano_medio_causado
FROM jogada j
INNER JOIN carta c         ON c.id = j.carta_id
INNER JOIN carta_ataque ca ON ca.carta_id = c.id
GROUP BY c.id, c.nome, ca.dano
HAVING count(*) > 10000
ORDER BY usos DESC;


-- -----------------------------------------------------------------------------
-- Consulta 06
-- Pergunta : Em cada partida em andamento, quais inimigos vivos têm vida acima
--            da média dos inimigos vivos da própria partida (as maiores ameaças)?
-- Ator / RF: Jogador e servidor do jogo · RF11
-- Recursos : INNER JOIN, subconsulta correlacionada (média por partida)
-- Retorno  : 44 linhas
-- -----------------------------------------------------------------------------
SELECT i.partida_id,
       t.nome        AS inimigo,
       i.x, i.y,
       i.vida_atual
FROM inimigo i
INNER JOIN tipo_inimigo t ON t.id = i.tipo_inimigo_id
INNER JOIN partida p      ON p.id = i.partida_id
WHERE p.situacao = 'EM_ANDAMENTO'
  AND i.vida_atual > (SELECT avg(i2.vida_atual)
                      FROM inimigo i2
                      WHERE i2.partida_id = i.partida_id      -- correlação
                        AND i2.vida_atual > 0)
ORDER BY i.partida_id, i.vida_atual DESC;


-- -----------------------------------------------------------------------------
-- Consulta 07
-- Pergunta : Quais loots da partida 1 ainda não foram coletados, e a quantos
--            tiles de distância da "ana" cada um está?
-- Ator / RF: Jogador · RF11 (e planejamento do RF09)
-- Recursos : INNER JOIN, subconsulta correlacionada com NOT EXISTS
-- Retorno  : 2 linhas
-- -----------------------------------------------------------------------------
SELECT l.id                                AS loot,
       c.nome                              AS carta_concedida,
       l.x, l.y,
       abs(l.x - pa.x) + abs(l.y - pa.y)   AS distancia_da_ana
FROM loot l
INNER JOIN carta c         ON c.id = l.carta_id
INNER JOIN jogador j       ON j.apelido = 'ana'
INNER JOIN participacao pa ON pa.partida_id = l.partida_id AND pa.jogador_id = j.usuario_id
WHERE l.partida_id = 1
  AND NOT EXISTS (SELECT 1
                  FROM coleta co
                  WHERE co.loot_id = l.id)                      -- correlação
ORDER BY distancia_da_ana;


-- -----------------------------------------------------------------------------
-- Consulta 08
-- Pergunta : O que existe na coordenada (12, 11) da partida 1?
--            (é a consulta que o servidor faz ao receber uma carta solta num tile;
--            o protótipo usa a mesma consulta com partida, x e y como parâmetros)
-- Ator / RF: Servidor do jogo e jogador · RF11
-- Recursos : UNION ALL de três consultas com INNER JOIN, filtro por parâmetros
-- Retorno  : 1 linha (o Goblin com vida 6)
-- -----------------------------------------------------------------------------
SELECT 'inimigo' AS ocupante, t.nome AS descricao, i.vida_atual AS vida
FROM inimigo i
INNER JOIN tipo_inimigo t ON t.id = i.tipo_inimigo_id
WHERE i.partida_id = 1 AND i.x = 12 AND i.y = 11
UNION ALL
SELECT 'jogador', j.apelido, pa.vida
FROM participacao pa
INNER JOIN jogador j ON j.usuario_id = pa.jogador_id
WHERE pa.partida_id = 1 AND pa.x = 12 AND pa.y = 11
UNION ALL
SELECT 'loot', 'concede ' || c.nome, NULL
FROM loot l
INNER JOIN carta c ON c.id = l.carta_id
WHERE l.partida_id = 1 AND l.x = 12 AND l.y = 11
  AND NOT EXISTS (SELECT 1 FROM coleta co WHERE co.loot_id = l.id);


-- -----------------------------------------------------------------------------
-- Consulta 09
-- Pergunta : Quem são os 10 jogadores com mais vitórias?
-- Ator / RF: Jogador (ranking) · RF12
-- Recursos : INNER JOIN, GROUP BY, ORDER BY com LIMIT
-- Retorno  : 10 linhas
-- -----------------------------------------------------------------------------
SELECT j.apelido,
       count(*)                     AS vitorias,
       count(DISTINCT p.regiao_id)  AS regioes_vencidas
FROM participacao pa
INNER JOIN partida p ON p.id = pa.partida_id
INNER JOIN jogador j ON j.usuario_id = pa.jogador_id
WHERE p.situacao = 'VITORIA'
GROUP BY j.usuario_id, j.apelido
ORDER BY vitorias DESC, j.apelido
LIMIT 10;


-- -----------------------------------------------------------------------------
-- Consulta 10
-- Pergunta : Quais foram as 20 jogadas mais recentes do jogador "jogador100",
--            com carta, região e efeito aplicado?
-- Ator / RF: Jogador (histórico) · RF12
-- Recursos : INNER JOIN, filtro por jogador e ordenação por data
--            (consulta usada no experimento 1 da seção 8)
-- Retorno  : 20 linhas
-- -----------------------------------------------------------------------------
SELECT jg.realizada_em,
       r.nome      AS regiao,
       c.nome      AS carta,
       jg.alvo_x, jg.alvo_y,
       jg.efeito
FROM jogada jg
INNER JOIN carta c   ON c.id = jg.carta_id
INNER JOIN partida p ON p.id = jg.partida_id
INNER JOIN regiao r  ON r.id = p.regiao_id
WHERE jg.jogador_id = (SELECT usuario_id FROM jogador WHERE apelido = 'jogador100')
ORDER BY jg.realizada_em DESC
LIMIT 20;


-- -----------------------------------------------------------------------------
-- Consulta 11
-- Pergunta : No dia 10/05/2026, quantas jogadas houve e quanto efeito foi
--            aplicado em cada categoria de carta?
-- Ator / RF: Administrador (painel diário) · RF12
-- Recursos : INNER JOIN, filtro por intervalo de datas, GROUP BY
--            (consulta usada no experimento 2 da seção 8)
-- Retorno  : 3 linhas
-- -----------------------------------------------------------------------------
SELECT c.categoria,
       count(*)       AS jogadas,
       sum(jg.efeito) AS efeito_total
FROM jogada jg
INNER JOIN carta c ON c.id = jg.carta_id
WHERE jg.realizada_em >= timestamptz '2026-05-10 00:00-03'
  AND jg.realizada_em <  timestamptz '2026-05-11 00:00-03'
GROUP BY c.categoria
ORDER BY c.categoria;


-- -----------------------------------------------------------------------------
-- Consulta 12
-- Pergunta : Quais jogadores já venceram ao menos uma partida em CADA uma das
--            quatro regiões?
-- Ator / RF: Jogador (conquista "Cartógrafo") · RF12
-- Recursos : divisão relacional em SQL com dupla negação — NOT EXISTS
--            aninhados e correlacionados ("não existe região em que ele não
--            tenha vencido")
-- Retorno  : 129 linhas (inclui "ana"; "bruno" fica de fora: venceu em 3)
-- -----------------------------------------------------------------------------
SELECT j.apelido
FROM jogador j
WHERE NOT EXISTS (
        SELECT 1
        FROM regiao r
        WHERE NOT EXISTS (
                SELECT 1
                FROM participacao pa
                JOIN partida p ON p.id = pa.partida_id
                WHERE pa.jogador_id = j.usuario_id              -- correlação com o jogador
                  AND p.regiao_id = r.id                        -- correlação com a região
                  AND p.situacao = 'VITORIA'))
ORDER BY j.apelido;


-- -----------------------------------------------------------------------------
-- Consulta 13
-- Pergunta : Quais partidas em andamento ainda têm vaga, em que região, quem
--            criou e quantos jogadores já estão nelas?
-- Ator / RF: Jogador (escolher partida para entrar) · RF06
-- Recursos : INNER JOIN, GROUP BY + HAVING
-- Retorno  : 15 linhas
-- -----------------------------------------------------------------------------
SELECT p.id                AS partida,
       r.nome              AS regiao,
       criador.apelido     AS criada_por,
       count(*)            AS jogadores,
       4 - count(*)        AS vagas
FROM partida p
INNER JOIN regiao r           ON r.id = p.regiao_id
INNER JOIN jogador criador    ON criador.usuario_id = p.criada_por
INNER JOIN participacao pa    ON pa.partida_id = p.id
WHERE p.situacao = 'EM_ANDAMENTO'
GROUP BY p.id, r.nome, criador.apelido
HAVING count(*) < 4
ORDER BY vagas DESC, p.id;


-- -----------------------------------------------------------------------------
-- Consulta 14
-- Pergunta : Quantos tiles de cada tipo de terreno há em cada região, e qual a
--            porcentagem de tiles intransitáveis (obstáculos)?
-- Ator / RF: Administrador · RF02 (conferir o mapa cadastrado)
-- Recursos : INNER JOIN, GROUP BY, agregação condicional com FILTER
-- Retorno  : 4 linhas
-- -----------------------------------------------------------------------------
SELECT r.nome                                             AS regiao,
       count(*)                                           AS tiles,
       count(*) FILTER (WHERE te.transitavel)             AS transitaveis,
       count(*) FILTER (WHERE NOT te.transitavel)         AS obstaculos,
       round(100.0 * count(*) FILTER (WHERE NOT te.transitavel) / count(*), 1)
                                                          AS obstaculos_pct
FROM tile t
INNER JOIN regiao r   ON r.id = t.regiao_id
INNER JOIN terreno te ON te.id = t.terreno_id
GROUP BY r.id, r.nome
ORDER BY r.id;
