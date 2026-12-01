SET client_encoding = 'UTF8';  -- files are UTF-8 (avoids WIN1252 errors in psql on Windows)
-- =============================================================================
-- MAPAS v2 — 11_turno.sql (pacote A · Fase 0): ninguém parado trava a partida
--
--   partida.segundos_turno .... duração da vez do grupo (0 = sem limite; senão 15–300 s)
--   partida.prazo_fase ........ quando a vez do grupo acaba (o timer vive no banco: sobrevive a reinício)
--   partida.ultima_atividade .. última ação/conexão; partida sem ninguém há 15 min vira ABANDONADA
--   participacao.ausente ...... 2 rodadas seguidas sem agir: fica pronto sozinho e não bloqueia o grupo
--   participacao.rodadas_inativas  rodadas seguidas que venceram sem nenhuma ação do jogador
--   participacao.rodada_ativa . última rodada em que o jogador agiu (decide se a rodada conta como inativa)
-- =============================================================================

ALTER TABLE partida
    ADD COLUMN IF NOT EXISTS segundos_turno   smallint    NOT NULL DEFAULT 45,
    ADD COLUMN IF NOT EXISTS prazo_fase       timestamptz,
    ADD COLUMN IF NOT EXISTS ultima_atividade timestamptz NOT NULL DEFAULT now();

ALTER TABLE partida DROP CONSTRAINT IF EXISTS ck_partida_segundos_turno;
ALTER TABLE partida ADD CONSTRAINT ck_partida_segundos_turno
    CHECK (segundos_turno = 0 OR segundos_turno BETWEEN 15 AND 300);

ALTER TABLE participacao
    ADD COLUMN IF NOT EXISTS ausente          boolean  NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS rodadas_inativas smallint NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS rodada_ativa     smallint NOT NULL DEFAULT 0;

ALTER TABLE participacao DROP CONSTRAINT IF EXISTS ck_participacao_inativas;
ALTER TABLE participacao ADD CONSTRAINT ck_participacao_inativas CHECK (rodadas_inativas >= 0);

-- O vigia de abandono procura partidas em andamento paradas há muito tempo.
CREATE INDEX IF NOT EXISTS idx_partida_andamento_atividade
    ON partida (ultima_atividade) WHERE situacao = 'EM_ANDAMENTO';
