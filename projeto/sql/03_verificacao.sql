SET client_encoding = 'UTF8';  -- files are UTF-8 (avoids WIN1252 errors in psql on Windows)
-- =============================================================================
-- MAPAS — 03_verificacao.sql — Seção 5.3: verificação das restrições do DDL
--
-- Cada teste indica a regra de negócio verificada, o resultado esperado e a
-- mensagem que o SGBD devolveu ao barrar a violação (transcrita da execução
-- no PostgreSQL 14.18 com lc_messages em inglês; numa instalação em português
-- o texto vem traduzido, mas o nome da restrição — que carrega o número da
-- regra — é o mesmo).
--
-- Como executar: psql -d mapas -f 03_verificacao.sql
-- O arquivo roda inteiro dentro de uma transação desfeita no final (ROLLBACK),
-- então os testes não alteram a carga usada nas consultas.
--
-- Dois procedimentos auxiliares deixam cada teste em uma linha:
--   deve_falhar  — executa o comando e exige que uma restrição de integridade
--                  (classe SQLSTATE 23) o barre; mostra a mensagem do SGBD.
--                  Se o comando passar, o teste aborta com "FALHOU".
--   deve_passar  — executa o comando e exige que ele seja aceito.
-- =============================================================================

BEGIN;

CREATE PROCEDURE pg_temp.deve_falhar(p_teste text, p_comando text)
LANGUAGE plpgsql AS $$
DECLARE
    v_detalhe text;
BEGIN
    EXECUTE p_comando;
    RAISE EXCEPTION '% FALHOU: o comando deveria ter sido barrado', p_teste;
EXCEPTION
    WHEN integrity_constraint_violation THEN
        GET STACKED DIAGNOSTICS v_detalhe = PG_EXCEPTION_DETAIL;
        RAISE NOTICE '% barrado como esperado [SQLSTATE %] ERROR: % | DETAIL: %',
                     p_teste, SQLSTATE, SQLERRM, coalesce(nullif(v_detalhe, ''), '-');
END $$;

CREATE PROCEDURE pg_temp.deve_passar(p_teste text, p_comando text)
LANGUAGE plpgsql AS $$
DECLARE
    v_linhas bigint;
BEGIN
    EXECUTE p_comando;
    GET DIAGNOSTICS v_linhas = ROW_COUNT;
    RAISE NOTICE '% aceito como esperado (% linha(s))', p_teste, v_linhas;
END $$;

-- -----------------------------------------------------------------------------
-- RN01 — e-mail e apelido únicos
-- -----------------------------------------------------------------------------
-- T01 · RN01 · inserção · esperado: BARRADO (e-mail já usado pela Ana)
-- Mensagem do SGBD: [23505]
--   ERROR:  duplicate key value violates unique constraint "uq_usuario_email_rn01"
--   DETAIL: Key (email)=(ana@mapas.dev) already exists.
CALL pg_temp.deve_falhar('T01', $$
    INSERT INTO usuario (email, senha_hash, tipo)
    VALUES ('ana@mapas.dev', '$2b$10$tAPXZWmA2zBvqLrivkIsAOYH3iDmJQ9RrWijqVBhTIr9hv9fbRlaS', 'JOGADOR') $$);

-- T02 · RN01 · inserção · esperado: BARRADO (mesmo e-mail em maiúsculas; o
-- CHECK de e-mail minúsculo torna a unicidade insensível a maiúsculas)
-- Mensagem do SGBD: [23514]
--   ERROR:  new row for relation "usuario" violates check constraint "ck_usuario_email_minusculo"
--   DETAIL: Failing row contains (504, ANA@MAPAS.DEV, $2b$10$tAPX…, JOGADOR, 2026-10-02 18:44:29.021747-03).
CALL pg_temp.deve_falhar('T02', $$
    INSERT INTO usuario (email, senha_hash, tipo)
    VALUES ('ANA@MAPAS.DEV', '$2b$10$tAPXZWmA2zBvqLrivkIsAOYH3iDmJQ9RrWijqVBhTIr9hv9fbRlaS', 'JOGADOR') $$);

-- T03 · RN01 · inserção · esperado: ACEITO (e-mail novo)
CALL pg_temp.deve_passar('T03', $$
    INSERT INTO usuario (email, senha_hash, tipo)
    VALUES ('gabi@mapas.dev', '$2b$10$tAPXZWmA2zBvqLrivkIsAOYH3iDmJQ9RrWijqVBhTIr9hv9fbRlaS', 'JOGADOR') $$);

-- T04 · RN01 · inserção · esperado: BARRADO (apelido "ana" já existe)
-- Mensagem do SGBD: [23505]
--   ERROR:  duplicate key value violates unique constraint "uq_jogador_apelido_rn01"
--   DETAIL: Key (apelido)=(ana) already exists.
CALL pg_temp.deve_falhar('T04', $$
    INSERT INTO jogador (usuario_id, apelido)
    SELECT id, 'ana' FROM usuario WHERE email = 'gabi@mapas.dev' $$);

-- T05 · RN01 · inserção · esperado: ACEITO (apelido novo)
CALL pg_temp.deve_passar('T05', $$
    INSERT INTO jogador (usuario_id, apelido)
    SELECT id, 'gabi' FROM usuario WHERE email = 'gabi@mapas.dev' $$);

-- T06 · generalização USUARIO · inserção · esperado: BARRADO (um usuário do tipo
-- JOGADOR não pode virar ADMINISTRADOR: a FK composta (id, tipo) garante a disjunção)
-- Mensagem do SGBD: [23503]
--   ERROR:  insert or update on table "administrador" violates foreign key constraint "fk_administrador_usuario"
--   DETAIL: Key (usuario_id, tipo)=(3, ADMINISTRADOR) is not present in table "usuario".
CALL pg_temp.deve_falhar('T06', $$
    INSERT INTO administrador (usuario_id, nome) VALUES (3, 'Ana Administradora') $$);

-- T07 · obrigatoriedade · inserção · esperado: BARRADO (usuário sem e-mail)
-- Mensagem do SGBD: [23502]
--   ERROR:  null value in column "email" of relation "usuario" violates not-null constraint
--   DETAIL: Failing row contains (506, null, $2b$10$tAPX…, JOGADOR, 2026-10-02 18:44:29.021747-03).
CALL pg_temp.deve_falhar('T07', $$
    INSERT INTO usuario (email, senha_hash, tipo)
    VALUES (NULL, '$2b$10$tAPXZWmA2zBvqLrivkIsAOYH3iDmJQ9RrWijqVBhTIr9hv9fbRlaS', 'JOGADOR') $$);

-- -----------------------------------------------------------------------------
-- RN03 — toda carta pertence a exatamente uma categoria
-- -----------------------------------------------------------------------------
-- T08 · RN03 · inserção · esperado: BARRADO (categoria inexistente)
-- Mensagem do SGBD: [23514]
--   ERROR:  new row for relation "carta" violates check constraint "ck_carta_categoria_rn03"
--   DETAIL: Failing row contains (23, Feitiço, null, 2, MAGIA, 1).
CALL pg_temp.deve_falhar('T08', $$
    INSERT INTO carta (nome, alcance, categoria, criada_por) VALUES ('Feitiço', 2, 'MAGIA', 1) $$);

-- T09 · RN03 · inserção · esperado: BARRADO (o Escudo de Carvalho é DEFESA e não
-- pode ganhar atributos de ataque: não existe a chave (11, 'ATAQUE') em CARTA)
-- Mensagem do SGBD: [23503]
--   ERROR:  insert or update on table "carta_ataque" violates foreign key constraint "fk_carta_ataque_carta_rn03"
--   DETAIL: Key (carta_id, categoria)=(11, ATAQUE) is not present in table "carta".
CALL pg_temp.deve_falhar('T09', $$
    INSERT INTO carta_ataque (carta_id, dano) VALUES (11, 5) $$);

-- T10 · RN03 · inserção · esperado: BARRADO (tabela de ataque só aceita categoria ATAQUE)
-- Mensagem do SGBD: [23514]
--   ERROR:  new row for relation "carta_ataque" violates check constraint "ck_carta_ataque_categoria_rn03"
--   DETAIL: Failing row contains (11, DEFESA, 5).
CALL pg_temp.deve_falhar('T10', $$
    INSERT INTO carta_ataque (carta_id, categoria, dano) VALUES (11, 'DEFESA', 5) $$);

-- T11 · RN03 · inserção · esperado: ACEITO (carta de ataque nova, com seu dano)
CALL pg_temp.deve_passar('T11', $$
    WITH nova AS (INSERT INTO carta (nome, alcance, categoria, criada_por)
                  VALUES ('Trovão', 3, 'ATAQUE', 2) RETURNING id)
    INSERT INTO carta_ataque (carta_id, dano) SELECT id, 5 FROM nova $$);

-- -----------------------------------------------------------------------------
-- RN04 — valores válidos de cartas e inimigos
-- -----------------------------------------------------------------------------
-- T12 · RN04 · inserção · esperado: BARRADO (alcance acima de 5)
-- Mensagem do SGBD: [23514]
--   ERROR:  new row for relation "carta" violates check constraint "ck_carta_alcance_rn04"
--   DETAIL: Failing row contains (25, Canhão, null, 6, ATAQUE, 1).
CALL pg_temp.deve_falhar('T12', $$
    INSERT INTO carta (nome, alcance, categoria, criada_por) VALUES ('Canhão', 6, 'ATAQUE', 1) $$);

-- T13 · RN04 · alteração · esperado: BARRADO (rebalancear a Lança de Gelo para dano 0)
-- Mensagem do SGBD: [23514]
--   ERROR:  new row for relation "carta_ataque" violates check constraint "ck_carta_ataque_dano_rn04"
--   DETAIL: Failing row contains (1, ATAQUE, 0).
CALL pg_temp.deve_falhar('T13', $$
    UPDATE carta_ataque SET dano = 0 WHERE carta_id = 1 $$);

-- T14 · RN04 · inserção · esperado: BARRADO (tipo de inimigo com vida máxima negativa)
-- Mensagem do SGBD: [23514]
--   ERROR:  new row for relation "tipo_inimigo" violates check constraint "ck_tipo_inimigo_vida_rn04"
--   DETAIL: Failing row contains (9, Fantasma, -5, 2).
CALL pg_temp.deve_falhar('T14', $$
    INSERT INTO tipo_inimigo (nome, vida_maxima, dano) VALUES ('Fantasma', -5, 2) $$);

-- T15 · RN04 · alteração · esperado: ACEITO (rebalanceamento válido: dano 4 → 5)
CALL pg_temp.deve_passar('T15', $$
    UPDATE carta_ataque SET dano = 5 WHERE carta_id = 1 $$);

-- -----------------------------------------------------------------------------
-- RN05 — coordenadas dentro da grade 32 × 32
-- -----------------------------------------------------------------------------
-- T16 · RN05 · inserção · esperado: BARRADO (inimigo em x = 32, fora da grade)
-- Mensagem do SGBD: [23514]
--   ERROR:  new row for relation "inimigo" violates check constraint "ck_inimigo_coord_rn05"
--   DETAIL: Failing row contains (12230, 1, 1, 32, 0, 10).
CALL pg_temp.deve_falhar('T16', $$
    INSERT INTO inimigo (partida_id, tipo_inimigo_id, x, y, vida_atual) VALUES (1, 1, 32, 0, 10) $$);

-- T17 · RN05 · alteração · esperado: BARRADO (mover a Ana para y = -1)
-- Mensagem do SGBD: [23514]
--   ERROR:  new row for relation "participacao" violates check constraint "ck_participacao_coord_rn05"
--   DETAIL: Failing row contains (1, 3, 10, -1, 100, 0, 2026-10-02 18:17:21.658361-03).
CALL pg_temp.deve_falhar('T17', $$
    UPDATE participacao SET y = -1 WHERE partida_id = 1 AND jogador_id = 3 $$);

-- T18 · RN05 · inserção · esperado: BARRADO (alvo de jogada fora da grade)
-- Mensagem do SGBD: [23514]
--   ERROR:  new row for relation "jogada" violates check constraint "ck_jogada_alvo_rn05"
--   DETAIL: Failing row contains (200004, 1, 3, 1, 12, 40, 0, 2026-10-02 18:44:29.021747-03).
CALL pg_temp.deve_falhar('T18', $$
    INSERT INTO jogada (partida_id, jogador_id, carta_id, alvo_x, alvo_y) VALUES (1, 3, 1, 12, 40) $$);

-- -----------------------------------------------------------------------------
-- RN06 — no máximo um inimigo e um jogador por tile em cada partida
-- -----------------------------------------------------------------------------
-- T19 · RN06 · inserção · esperado: BARRADO (já existe o Goblin em (12, 11) na partida 1)
-- Mensagem do SGBD: [23505]
--   ERROR:  duplicate key value violates unique constraint "uq_inimigo_posicao_rn06"
--   DETAIL: Key (partida_id, x, y)=(1, 12, 11) already exists.
CALL pg_temp.deve_falhar('T19', $$
    INSERT INTO inimigo (partida_id, tipo_inimigo_id, x, y, vida_atual) VALUES (1, 5, 12, 11, 20) $$);

-- T20 · RN06 · alteração · esperado: BARRADO (Bruno tenta ocupar o tile da Ana)
-- Mensagem do SGBD: [23505]
--   ERROR:  duplicate key value violates unique constraint "uq_participacao_posicao_rn06"
--   DETAIL: Key (partida_id, x, y)=(1, 10, 10) already exists.
CALL pg_temp.deve_falhar('T20', $$
    UPDATE participacao SET x = 10, y = 10 WHERE partida_id = 1 AND jogador_id = 4 $$);

-- T21 · RN06 · inserção · esperado: ACEITO (mesma coordenada, mas em outra partida)
CALL pg_temp.deve_passar('T21', $$
    INSERT INTO inimigo (partida_id, tipo_inimigo_id, x, y, vida_atual) VALUES (2, 5, 12, 11, 20) $$);

-- -----------------------------------------------------------------------------
-- RN07 — vida e escudo dentro dos limites
-- -----------------------------------------------------------------------------
-- T22 · RN07 · alteração · esperado: BARRADO (vida de inimigo negativa)
-- Mensagem do SGBD: [23514]
--   ERROR:  new row for relation "inimigo" violates check constraint "ck_inimigo_vida_rn07"
--   DETAIL: Failing row contains (1, 1, 1, 12, 11, -1).
CALL pg_temp.deve_falhar('T22', $$
    UPDATE inimigo SET vida_atual = -1 WHERE partida_id = 1 AND x = 12 AND y = 11 $$);

-- T23 · RN07 · alteração · esperado: BARRADO (vida de jogador acima de 100)
-- Mensagem do SGBD: [23514]
--   ERROR:  new row for relation "participacao" violates check constraint "ck_participacao_vida_rn07"
--   DETAIL: Failing row contains (1, 4, 8, 9, 150, 5, 2026-10-02 18:18:21.658361-03).
CALL pg_temp.deve_falhar('T23', $$
    UPDATE participacao SET vida = 150 WHERE partida_id = 1 AND jogador_id = 4 $$);

-- T24 · RN07 · alteração · esperado: BARRADO (escudo negativo)
-- Mensagem do SGBD: [23514]
--   ERROR:  new row for relation "participacao" violates check constraint "ck_participacao_escudo_rn07"
--   DETAIL: Failing row contains (1, 4, 8, 9, 60, -3, 2026-10-02 18:18:21.658361-03).
CALL pg_temp.deve_falhar('T24', $$
    UPDATE participacao SET escudo = -3 WHERE partida_id = 1 AND jogador_id = 4 $$);

-- -----------------------------------------------------------------------------
-- RN08 — situação e datas coerentes
-- -----------------------------------------------------------------------------
-- T25 · RN08 · inserção · esperado: BARRADO (situação fora do domínio)
-- Mensagem do SGBD: [23514]
--   ERROR:  new row for relation "partida" violates check constraint "ck_partida_situacao_rn08"
--   DETAIL: Failing row contains (2025, 1, 6, PAUSADA, 2026-10-02 18:44:29.021747-03, null).
CALL pg_temp.deve_falhar('T25', $$
    INSERT INTO partida (regiao_id, criada_por, situacao) VALUES (1, 6, 'PAUSADA') $$);

-- T26 · RN08 · alteração · esperado: BARRADO (encerrar como VITORIA sem data de término)
-- Mensagem do SGBD: [23514]
--   ERROR:  new row for relation "partida" violates check constraint "ck_partida_termino_rn08"
--   DETAIL: Failing row contains (1, 2, 3, VITORIA, 2026-10-02 18:17:21.65527-03, null).
CALL pg_temp.deve_falhar('T26', $$
    UPDATE partida SET situacao = 'VITORIA' WHERE id = 1 $$);

-- T27 · RN08 · inserção · esperado: BARRADO (término anterior ao início)
-- Mensagem do SGBD: [23514]
--   ERROR:  new row for relation "partida" violates check constraint "ck_partida_termino_rn08"
--   DETAIL: Failing row contains (2026, 1, 6, DERROTA, 2026-05-01 20:00:00-03, 2026-05-01 19:00:00-03).
CALL pg_temp.deve_falhar('T27', $$
    INSERT INTO partida (regiao_id, criada_por, situacao, inicio, termino)
    VALUES (1, 6, 'DERROTA', '2026-05-01 20:00-03', '2026-05-01 19:00-03') $$);

-- T28 · RN08 · alteração · esperado: ACEITO (abandono com data de término)
CALL pg_temp.deve_passar('T28', $$
    UPDATE partida SET situacao = 'ABANDONADA', termino = now() WHERE id = 2 $$);

-- -----------------------------------------------------------------------------
-- RN09 — cada loot é coletado uma única vez
-- -----------------------------------------------------------------------------
-- T29 · RN09 · inserção · esperado: BARRADO (Ana tenta coletar o Escudo de Carvalho
-- que o Bruno já coletou)
-- Mensagem do SGBD: [23505]
--   ERROR:  duplicate key value violates unique constraint "pk_coleta_rn09"
--   DETAIL: Key (loot_id)=(3) already exists.
CALL pg_temp.deve_falhar('T29', $$
    INSERT INTO coleta (loot_id, partida_id, jogador_id)
    SELECT id, 1, 3 FROM loot WHERE partida_id = 1 AND x = 3 AND y = 3 $$);

-- T30 · RN09 · inserção · esperado: BARRADO (Davi não participa da partida 1; a FK
-- composta exige que quem coleta esteja na mesma partida do loot)
-- Mensagem do SGBD: [23503]
--   ERROR:  insert or update on table "coleta" violates foreign key constraint "fk_coleta_participacao"
--   DETAIL: Key (partida_id, jogador_id)=(1, 6) is not present in table "participacao".
CALL pg_temp.deve_falhar('T30', $$
    INSERT INTO coleta (loot_id, partida_id, jogador_id)
    SELECT id, 1, 6 FROM loot WHERE partida_id = 1 AND x = 9 AND y = 12 $$);

-- T31 · RN09 · inserção · esperado: ACEITO (Ana coleta a Bola de Fogo em (9, 12))
CALL pg_temp.deve_passar('T31', $$
    INSERT INTO coleta (loot_id, partida_id, jogador_id)
    SELECT id, 1, 3 FROM loot WHERE partida_id = 1 AND x = 9 AND y = 12 $$);

-- -----------------------------------------------------------------------------
-- RN12 (reforço no DDL) — quantidade no inventário nunca negativa
-- -----------------------------------------------------------------------------
-- T32 · RN12 · alteração · esperado: BARRADO
-- Mensagem do SGBD: [23514]
--   ERROR:  new row for relation "inventario" violates check constraint "ck_inventario_quantidade_rn12"
--   DETAIL: Failing row contains (3, 1, -3).
CALL pg_temp.deve_falhar('T32', $$
    UPDATE inventario SET quantidade = quantidade - 5 WHERE jogador_id = 3 AND carta_id = 1 $$);

-- -----------------------------------------------------------------------------
-- Integridade referencial nas exclusões
-- -----------------------------------------------------------------------------
-- T33 · integridade referencial · exclusão · esperado: BARRADO (a Lança de Gelo é
-- referenciada por loots, inventários e jogadas; apagá-la deixaria linhas órfãs.
-- O SGBD acusa a primeira FK que encontra, a de LOOT)
-- Mensagem do SGBD: [23503]
--   ERROR:  update or delete on table "carta" violates foreign key constraint "fk_loot_carta" on table "loot"
--   DETAIL: Key (id)=(1) is still referenced from table "loot".
CALL pg_temp.deve_falhar('T33', $$
    DELETE FROM carta WHERE id = 1 $$);

-- T34 · integridade referencial · exclusão · esperado: ACEITO em cascata (apagar
-- uma partida remove participações, inimigos, loots, coletas e jogadas dela)
CALL pg_temp.deve_passar('T34', $$
    DELETE FROM partida WHERE id = 3 $$);
SELECT 'T34 confere cascata' AS teste,
       (SELECT count(*) FROM participacao WHERE partida_id = 3) AS participacoes,
       (SELECT count(*) FROM inimigo WHERE partida_id = 3)      AS inimigos,
       (SELECT count(*) FROM jogada WHERE partida_id = 3)       AS jogadas;   -- esperado: 0, 0, 0

ROLLBACK;
