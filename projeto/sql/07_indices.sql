SET client_encoding = 'UTF8';  -- files are UTF-8 (avoids WIN1252 errors in psql on Windows)
-- =============================================================================
-- MAPAS — 07_indices.sql — Seção 8.1: índices secundários
--
-- O PostgreSQL cria índice automaticamente só para PRIMARY KEY e UNIQUE.
-- Colunas de chave estrangeira NÃO ganham índice sozinhas; por isso várias
-- entradas abaixo cobrem FKs usadas em junções, nos gatilhos e nas ações
-- referenciais (ON DELETE CASCADE / verificação de exclusão).
--
-- Já existem (criados pelas restrições do 01_esquema.sql) e também servem às
-- consultas: inimigo (partida_id, x, y) e participacao (partida_id, x, y), que
-- atendem a consulta 08 e a busca do alvo no gatilho de jogada; e
-- participacao (partida_id, jogador_id), a chave primária.
--
-- Custo: cada índice em JOGADA torna a inserção de jogadas um pouco mais cara.
-- Para o jogo isso é aceitável — há muito mais leitura de histórico do que
-- inserção, e cada jogada insere uma linha por vez.
-- =============================================================================

-- I1 · jogada (jogador_id, realizada_em DESC) · B-tree composto
-- Consulta 10 (histórico de um jogador, mais recentes primeiro) — experimento 1.
-- A ordem do índice já é a ordem pedida, então o LIMIT 20 lê só 20 entradas,
-- sem ordenar nada.
CREATE INDEX idx_jogada_jogador_data ON jogada (jogador_id, realizada_em DESC);

-- I2 · jogada (realizada_em) · B-tree
-- Consulta 11 (jogadas de um dia, painel do administrador) — experimento 2.
-- Atende filtros por intervalo de datas.
CREATE INDEX idx_jogada_realizada_em ON jogada (realizada_em);

-- I3 · jogada (partida_id, jogador_id) · B-tree composto sobre a FK
-- Ao apagar uma partida ou participação, o ON DELETE CASCADE precisa achar as
-- jogadas dela; sem índice, cada exclusão varreria as 200 mil linhas (teste T34).
CREATE INDEX idx_jogada_participacao ON jogada (partida_id, jogador_id);

-- I4 · participacao (jogador_id) · B-tree sobre a FK
-- Consultas 09 e 12 (vitórias e divisão por jogador) e gatilho de RN11, que
-- procura as outras partidas em andamento do jogador a cada entrada.
CREATE INDEX idx_participacao_jogador ON participacao (jogador_id);

-- I5 · partida (regiao_id) WHERE situacao = 'EM_ANDAMENTO' · B-tree parcial
-- Consulta 13 e visão vw_partida_aberta (partidas abertas, por região).
-- Só cerca de 1% das partidas está em andamento: o índice parcial guarda só
-- essas linhas, fica minúsculo e é exatamente o recorte que a tela consulta.
CREATE INDEX idx_partida_aberta_regiao ON partida (regiao_id) WHERE situacao = 'EM_ANDAMENTO';

-- I6 · inimigo (tipo_inimigo_id) · B-tree sobre a FK
-- Consulta 03 (aparições por tipo de inimigo) e verificação de FK ao excluir
-- ou alterar um tipo de inimigo.
CREATE INDEX idx_inimigo_tipo ON inimigo (tipo_inimigo_id);

-- I7 · loot (partida_id) · B-tree sobre a FK
-- Consultas 07 e 08 (loots de uma partida) e ON DELETE CASCADE de partida.
CREATE INDEX idx_loot_partida ON loot (partida_id);

ANALYZE jogada, participacao, partida, inimigo, loot;
