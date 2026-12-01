SET client_encoding = 'UTF8';  -- files are UTF-8 (avoids WIN1252 errors in psql on Windows)
-- =============================================================================
-- MAPAS v3 — 19_sessao.sql (pacote S1): desistir, desconexão, abandono e bloqueio
--
--   participacao.resultado ... aceita também DESISTIU e ABANDONOU (varchar(9))
--   participacao.desconectado_desde  quando a última conexão do jogador na sala caiu (NULL = na sala);
--                              quem entra começa com now() (ainda não abriu o WebSocket); a sala
--                              (motor/sessao.py) marca e limpa
--   abandono .................. uma linha por partida abandonada (jogador, partida, quando)
--   fn_bloqueado_ate .......... 3 abandonos em 24 h (janela móvel) → 10 min sem jogar
--   fn_mensagem_bloqueio ...... o texto da RN50 (o mesmo no gatilho e na rota, uma fonte só)
--   vw_perfil_sessao .......... abandonos, desistências e partidas concluídas (taxa no Perfil)
--
--   DESISTIU ... em qualquer modo, com a partida em andamento: o loot em risco vira saco no tile
--                (a mesma lógica da morte na masmorra), o bolso e o que ele trouxe ficam com ele,
--                sai do mapa (vaga fora) e, sem ninguém mais EM_JOGO, a partida termina. Sem penalidade.
--   ABANDONOU .. a partida terminou (ou ele foi resolvido: morreu) com ele EM_JOGO e desconectado
--                há mais de 20 s (fn_caiu_de_vez: um F5 ou a troca de rede do celular não contam):
--                o loot em risco é APAGADO (mesmo na vitória), sem crédito de fim, e conta 1 abandono.
--                Quem entra pela REST começa desconectado (motor/partidas.py): nunca abrir o
--                WebSocket também é estar fora da sala.
--   RN50 ....... bloqueado não cria nem entra em partida (mensagem com o tempo que falta)
--
-- O 11–18 já está em produção e não é reaplicado: as funções mudadas aqui são CREATE OR REPLACE
-- preservando todos os ramos de antes (masmorra, PvPvE, RN10/RN11/RN25/RN44, contagem de loot).
-- Tudo idempotente e numa transação só: os gatilhos de participacao saem e voltam juntos (o container
-- da v2 ainda atende durante a migração; sem a transação, uma extração nessa janela rodaria sem eles).
-- =============================================================================

BEGIN;

-- Resultado: DESISTIU e ABANDONOU -----------------------------------------------------------
-- A coluna cresce de varchar(7) para varchar(9). O PostgreSQL não altera o tipo de coluna usada
-- em gatilho: os gatilhos que olham `resultado` saem e voltam iguais (os do 14, 15 e 16) logo abaixo.
DROP VIEW IF EXISTS vw_perfil_sessao;                                 -- deste arquivo (reaplicação)
DROP TRIGGER IF EXISTS trg_participacao_0_abandono ON participacao;   -- deste arquivo (reaplicação)
DROP TRIGGER IF EXISTS trg_participacao_fora ON participacao;
DROP TRIGGER IF EXISTS trg_participacao_extraiu ON participacao;
DROP TRIGGER IF EXISTS trg_participacao_resultado_rn25 ON participacao;
DROP TRIGGER IF EXISTS trg_participacao_resultado_rn25_loot ON participacao;
DROP TRIGGER IF EXISTS trg_participacao_saiu ON participacao;
-- só na 1ª vez: reaplicado depois do 24/25, a coluna já é varchar(9) e tem outros dependentes
-- (gatilho do invocado, vw_perfil_partida) que o ALTER recusaria
DO $$
BEGIN
    IF (SELECT character_maximum_length FROM information_schema.columns
        WHERE table_schema = current_schema() AND table_name = 'participacao' AND column_name = 'resultado') < 9 THEN
        ALTER TABLE participacao ALTER COLUMN resultado TYPE varchar(9);
    END IF;
END $$;
ALTER TABLE participacao DROP CONSTRAINT IF EXISTS ck_participacao_resultado;
ALTER TABLE participacao ADD CONSTRAINT ck_participacao_resultado
    CHECK (resultado IN ('EM_JOGO', 'EXTRAIU', 'MORREU', 'DESISTIU', 'ABANDONOU'));

ALTER TABLE participacao ADD COLUMN IF NOT EXISTS desconectado_desde timestamptz;

-- Tolerância de queda: desconectado há menos que isso ainda conta como na sala (F5, troca de rede).
-- (espelho em motor/sessao.py: TOLERANCIA_QUEDA_S)
CREATE OR REPLACE FUNCTION fn_caiu_de_vez(p_desde timestamptz) RETURNS boolean
LANGUAGE sql STABLE AS $$
    SELECT p_desde IS NOT NULL AND p_desde <= now() - interval '20 seconds'
$$;

-- Abandonos ---------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS abandono (
    jogador_id integer     NOT NULL,
    partida_id integer     NOT NULL,
    em         timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_abandono PRIMARY KEY (jogador_id, partida_id),
    CONSTRAINT fk_abandono_jogador FOREIGN KEY (jogador_id) REFERENCES jogador (usuario_id) ON DELETE CASCADE,
    CONSTRAINT fk_abandono_partida FOREIGN KEY (partida_id) REFERENCES partida (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_abandono_jogador_em ON abandono (jogador_id, em);

-- Bloqueio: um abandono que fecha 3 em 24 h (contando ele) bloqueia por 10 min a partir dele.
-- Devolve até quando dura o bloqueio, ou NULL se o jogador está livre.
-- (constantes espelhadas em motor/sessao.py: ABANDONOS_PARA_BLOQUEIO, JANELA_H, BLOQUEIO_MIN)
CREATE OR REPLACE FUNCTION fn_bloqueado_ate(p_jogador integer) RETURNS timestamptz
LANGUAGE sql STABLE AS $$
    SELECT ate FROM (
        SELECT max(a.em) + interval '10 minutes' AS ate
        FROM abandono a
        WHERE a.jogador_id = p_jogador
          AND a.em > now() - interval '10 minutes'          -- só um abandono recente ainda bloqueia
          AND (SELECT count(*) FROM abandono b
               WHERE b.jogador_id = a.jogador_id
                 AND b.em > a.em - interval '24 hours' AND b.em <= a.em) >= 3
    ) t
    WHERE ate > now()
$$;

-- "9 min 41 s" / "41 s": o tempo que falta, para gente ler
CREATE OR REPLACE FUNCTION fn_tempo_texto(p_segundos integer) RETURNS text
LANGUAGE sql IMMUTABLE AS $$
    SELECT CASE WHEN p_segundos >= 60
                THEN (p_segundos / 60) || ' min' || CASE WHEN p_segundos % 60 > 0
                                                         THEN ' ' || (p_segundos % 60) || ' s' ELSE '' END
                ELSE greatest(p_segundos, 1) || ' s' END
$$;

CREATE OR REPLACE FUNCTION fn_mensagem_bloqueio(p_jogador integer) RETURNS text
LANGUAGE sql STABLE AS $$
    SELECT 'RN50: você abandonou 3 partidas em 24 h; espere ' ||
           fn_tempo_texto(ceil(extract(epoch FROM ate - now()))::integer) || ' para jogar de novo'
    FROM (SELECT fn_bloqueado_ate(p_jogador) AS ate) b
    WHERE ate IS NOT NULL
$$;

-- RN10, RN11 e RN50 (versão do 18 + bloqueio) ----------------------------------------------------
CREATE OR REPLACE FUNCTION fn_validar_participacao() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_partida   partida%ROWTYPE;
    v_limite    integer;
    v_jogadores integer;
    v_outra     integer;
    v_bloqueio  text;
BEGIN
    -- as travas serializam entradas simultâneas (mesma partida ou mesma pessoa em duas)
    SELECT * INTO v_partida FROM partida WHERE id = NEW.partida_id FOR UPDATE;
    IF NOT FOUND THEN
        RETURN NEW;                       -- a FK de participacao acusa a partida inexistente
    END IF;
    PERFORM 1 FROM jogador WHERE usuario_id = NEW.jogador_id FOR UPDATE;

    IF v_partida.situacao <> 'EM_ANDAMENTO' THEN
        RAISE EXCEPTION 'RN11: a partida % está encerrada (%); só é possível entrar em partida em andamento',
                        NEW.partida_id, v_partida.situacao
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;

    -- RN50: quem abandonou 3 partidas em 24 h espera o bloqueio passar (a carga histórica não tem classe)
    IF NEW.classe_id IS NOT NULL THEN
        v_bloqueio := fn_mensagem_bloqueio(NEW.jogador_id);
        IF v_bloqueio IS NOT NULL THEN
            RAISE EXCEPTION '%', v_bloqueio USING ERRCODE = 'integrity_constraint_violation';
        END IF;
    END IF;

    v_limite := CASE v_partida.modo WHEN 'MASMORRA' THEN 8 WHEN 'PVPVE' THEN 12 ELSE 4 END;
    SELECT count(*) INTO v_jogadores FROM participacao WHERE partida_id = NEW.partida_id;
    IF v_jogadores >= v_limite THEN
        RAISE EXCEPTION 'RN10: a partida % já tem % jogadores', NEW.partida_id, v_limite
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF v_partida.modo = 'MASMORRA' AND v_partida.andar > 1 THEN
        RAISE EXCEPTION 'RN11: a expedição % já desceu do 1º andar; só dá para entrar no começo', NEW.partida_id
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    PERFORM fn_validar_grupo_pvpve(v_partida, NEW);

    SELECT p.partida_id INTO v_outra
    FROM participacao p
    JOIN partida pa ON pa.id = p.partida_id
    WHERE p.jogador_id = NEW.jogador_id
      AND pa.situacao = 'EM_ANDAMENTO'
      AND p.partida_id <> NEW.partida_id
      AND p.resultado = 'EM_JOGO'           -- quem extraiu, morreu ou desistiu já saiu daquela partida
      AND p.classe_id IS NOT NULL           -- a carga histórica não prende ninguém
    LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'RN11: você já está na partida #% em andamento', v_outra
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END $$;

-- RN25 (versão do 16 + desistir/abandonar) ---------------------------------------------------------
-- EXTRAIU/MORREU: como antes (só masmorra e PvPvE). DESISTIU: qualquer modo, partida em andamento.
-- ABANDONOU: qualquer modo, também com a partida acabando (o gatilho de fim abaixo o usa).
-- Quem sai vai para uma vaga fora: masmorra x 16.., y 31 (fora do andar 16×16); clássico e PvPvE,
-- um tile intransitável da região sem ninguém (fn_vaga_fora_pvpve).
CREATE OR REPLACE FUNCTION fn_participacao_resultado_rn25() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_partida partida%ROWTYPE;
    v_terreno smallint;
    v_abre    smallint;
    v_fora    integer;
BEGIN
    IF OLD.resultado <> 'EM_JOGO' THEN
        RAISE EXCEPTION 'RN25: quem já saiu da expedição (%) não volta', OLD.resultado
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF NEW.resultado = OLD.resultado THEN
        RETURN NEW;
    END IF;
    SELECT * INTO v_partida FROM partida WHERE id = NEW.partida_id FOR UPDATE;

    IF NEW.resultado = 'DESISTIU' AND v_partida.situacao <> 'EM_ANDAMENTO' THEN
        RAISE EXCEPTION 'RN13: a partida % não está em andamento', NEW.partida_id
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;

    IF NEW.resultado NOT IN ('DESISTIU', 'ABANDONOU') THEN
        IF v_partida.modo NOT IN ('MASMORRA', 'PVPVE') THEN
            RAISE EXCEPTION 'RN25: extrair e morrer por jogador são regras da masmorra e do Mapa do Chefe'
                  USING ERRCODE = 'integrity_constraint_violation';
        END IF;
        IF v_partida.situacao <> 'EM_ANDAMENTO' THEN
            RAISE EXCEPTION 'RN13: a partida % não está em andamento', NEW.partida_id
                  USING ERRCODE = 'integrity_constraint_violation';
        END IF;
    END IF;

    IF NEW.resultado = 'EXTRAIU' THEN
        IF OLD.vida = 0 THEN
            RAISE EXCEPTION 'RN25: abatido não extrai; um aliado precisa te levantar antes'
                  USING ERRCODE = 'integrity_constraint_violation';
        END IF;
        IF v_partida.fase <> 'JOGADORES' THEN
            RAISE EXCEPTION 'RN15: agora é a vez dos inimigos; espere a próxima rodada'
                  USING ERRCODE = 'integrity_constraint_violation';
        END IF;
        IF v_partida.modo = 'PVPVE' THEN
            SELECT abre_rodada INTO v_abre FROM extracao_pvpve
            WHERE partida_id = NEW.partida_id AND x = OLD.x AND y = OLD.y;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'RN44: fique num ponto de extração para sair do mapa'
                      USING ERRCODE = 'integrity_constraint_violation';
            END IF;
            IF v_abre > v_partida.rodada THEN
                RAISE EXCEPTION 'RN44: essa extração ainda está fechada; abre na rodada %', v_abre
                      USING ERRCODE = 'integrity_constraint_violation';
            END IF;
        ELSE
            SELECT terreno_id INTO v_terreno FROM andar_tile
            WHERE partida_id = NEW.partida_id AND numero = v_partida.andar AND x = OLD.x AND y = OLD.y;
            IF v_terreno IS DISTINCT FROM 10 THEN
                RAISE EXCEPTION 'RN25: fique num tile de extração para sair da masmorra'
                      USING ERRCODE = 'integrity_constraint_violation';
            END IF;
            IF v_partida.andar = v_partida.andares
               AND EXISTS (SELECT 1 FROM inimigo i JOIN tipo_inimigo t ON t.id = i.tipo_inimigo_id
                           WHERE i.partida_id = NEW.partida_id AND t.chefe AND i.vida_atual > 0) THEN
                RAISE EXCEPTION 'RN25: o portal só abre quando o chefe cair'
                      USING ERRCODE = 'integrity_constraint_violation';
            END IF;
        END IF;
    ELSIF NEW.resultado = 'MORREU' AND NEW.vida > 0 THEN
        RAISE EXCEPTION 'RN25: só morre quem caiu (vida 0)'
              USING ERRCODE = 'integrity_constraint_violation';
    END IF;

    -- a trava na partida (acima) serializa as saídas: cada uma pega a próxima vaga
    IF v_partida.modo = 'MASMORRA' THEN
        SELECT count(*) INTO v_fora FROM participacao
        WHERE partida_id = NEW.partida_id AND resultado <> 'EM_JOGO';
        NEW.x := 16 + v_fora;
        NEW.y := 31;
    ELSE
        SELECT v.vaga_x, v.vaga_y INTO NEW.x, NEW.y FROM fn_vaga_fora_pvpve(v_partida) v;
    END IF;
    RETURN NEW;
END $$;

-- Morreu desconectado = abandonou: o jogador foi resolvido sem estar lá. Roda antes dos outros
-- gatilhos de resultado ("trg_participacao_0" < "trg_participacao_fora"/"_resultado_rn25").
CREATE OR REPLACE FUNCTION fn_participacao_morreu_fora() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF fn_caiu_de_vez(OLD.desconectado_desde) THEN
        NEW.resultado := 'ABANDONOU';
    END IF;
    RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS trg_participacao_0_abandono ON participacao;
CREATE TRIGGER trg_participacao_0_abandono
    BEFORE UPDATE OF resultado ON participacao
    FOR EACH ROW
    WHEN (OLD.resultado = 'EM_JOGO' AND NEW.resultado = 'MORREU' AND OLD.desconectado_desde IS NOT NULL)
    EXECUTE FUNCTION fn_participacao_morreu_fora();

-- Pilhas garantidas/perdidas de quem sai (versão do 18): na masmorra e no PvPvE como antes; quem
-- desiste ou abandona conta em qualquer modo (o saco/o que se apagou entra no resumo do fim).
CREATE OR REPLACE FUNCTION fn_participacao_contar_loot_pvpve() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_n integer;
BEGIN
    IF NEW.resultado NOT IN ('DESISTIU', 'ABANDONOU')
       AND NOT EXISTS (SELECT 1 FROM partida WHERE id = NEW.partida_id AND modo IN ('PVPVE', 'MASMORRA')) THEN
        RETURN NEW;
    END IF;
    SELECT count(*) INTO v_n FROM item
    WHERE partida_id = NEW.partida_id AND jogador_id = NEW.jogador_id
      AND local IN ('MOCHILA', CASE WHEN NEW.resultado = 'EXTRAIU' THEN 'BOLSO' END);
    IF NEW.resultado = 'EXTRAIU' THEN
        NEW.itens_garantidos := least(OLD.itens_garantidos + v_n, 32767);
    ELSE
        NEW.itens_perdidos := least(OLD.itens_perdidos + v_n, 32767);
    END IF;
    RETURN NEW;
END $$;

-- Depois de sair (versão do 14 + desistir/abandonar):
--   EXTRAIU ........ o loot em risco vira garantido
--   MORREU/DESISTIU  o loot em risco cai no chão onde ele estava (o saco); o bolso seguro fica
--   ABANDONOU ...... o loot em risco é apagado (mesmo na vitória); o bolso fica; conta o abandono
-- e a partida termina quando ninguém mais está EM_JOGO (VITORIA se alguém extraiu).
CREATE OR REPLACE FUNCTION fn_participacao_saiu() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.resultado = 'EXTRAIU' THEN
        UPDATE item SET partida_id = NULL
        WHERE partida_id = NEW.partida_id AND jogador_id = NEW.jogador_id AND local <> 'CHAO';
    ELSIF NEW.resultado = 'ABANDONOU' THEN
        DELETE FROM item WHERE partida_id = NEW.partida_id AND jogador_id = NEW.jogador_id AND local = 'MOCHILA';
        UPDATE item SET partida_id = NULL
        WHERE partida_id = NEW.partida_id AND jogador_id = NEW.jogador_id AND local = 'BOLSO';
        INSERT INTO abandono (jogador_id, partida_id) VALUES (NEW.jogador_id, NEW.partida_id)
        ON CONFLICT (jogador_id, partida_id) DO NOTHING;
    ELSE
        UPDATE item SET local = 'CHAO', jogador_id = NULL, x = OLD.x, y = OLD.y, girado = false
        WHERE partida_id = NEW.partida_id AND jogador_id = NEW.jogador_id AND local = 'MOCHILA';
        UPDATE item SET partida_id = NULL
        WHERE partida_id = NEW.partida_id AND jogador_id = NEW.jogador_id AND local = 'BOLSO';
    END IF;
    DELETE FROM efeito_ativo
    WHERE partida_id = NEW.partida_id AND alvo_tipo = 'JOGADOR' AND alvo_id = NEW.jogador_id;

    IF NOT EXISTS (SELECT 1 FROM participacao WHERE partida_id = NEW.partida_id AND resultado = 'EM_JOGO') THEN
        UPDATE partida
           SET situacao = CASE WHEN EXISTS (SELECT 1 FROM participacao
                                            WHERE partida_id = NEW.partida_id AND resultado = 'EXTRAIU')
                               THEN 'VITORIA' ELSE 'DERROTA' END,
               termino = greatest(now(), inicio), prazo_fase = NULL
         WHERE id = NEW.partida_id AND situacao = 'EM_ANDAMENTO';
    END IF;
    RETURN NULL;
END $$;

-- Os gatilhos de resultado do 14, 15 e 16, de volta como eram ------------------------------------------
CREATE TRIGGER trg_participacao_fora
    BEFORE UPDATE ON participacao
    FOR EACH ROW WHEN (NEW.resultado <> 'EM_JOGO')
    EXECUTE FUNCTION fn_participacao_fora();
CREATE TRIGGER trg_participacao_extraiu
    AFTER UPDATE OF resultado ON participacao
    FOR EACH ROW
    WHEN (NEW.resultado = 'EXTRAIU' AND OLD.resultado IS DISTINCT FROM 'EXTRAIU')
    EXECUTE FUNCTION fn_participacao_extraiu();
CREATE TRIGGER trg_participacao_resultado_rn25
    BEFORE UPDATE OF resultado ON participacao
    FOR EACH ROW EXECUTE FUNCTION fn_participacao_resultado_rn25();
CREATE TRIGGER trg_participacao_resultado_rn25_loot
    BEFORE UPDATE OF resultado ON participacao
    FOR EACH ROW
    WHEN (OLD.resultado = 'EM_JOGO' AND NEW.resultado <> 'EM_JOGO')
    EXECUTE FUNCTION fn_participacao_contar_loot_pvpve();
CREATE TRIGGER trg_participacao_saiu
    AFTER UPDATE OF resultado ON participacao
    FOR EACH ROW
    WHEN (OLD.resultado = 'EM_JOGO' AND NEW.resultado <> 'EM_JOGO')
    EXECUTE FUNCTION fn_participacao_saiu();

-- Fim da partida com gente desconectada ----------------------------------------------------------------
-- Quem ainda está EM_JOGO e fora da sala vira ABANDONOU antes de o loot ser decidido
-- ("trg_partida_a_abandono" < "trg_partida_fim_loot" < "trg_partida_progresso").
CREATE OR REPLACE FUNCTION fn_partida_abandono() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    UPDATE participacao SET resultado = 'ABANDONOU'
    WHERE partida_id = NEW.id AND resultado = 'EM_JOGO'
      AND fn_caiu_de_vez(desconectado_desde)
      AND classe_id IS NOT NULL;                       -- a carga histórica fica como está
    RETURN NULL;
END $$;
DROP TRIGGER IF EXISTS trg_partida_a_abandono ON partida;
CREATE TRIGGER trg_partida_a_abandono
    AFTER UPDATE OF situacao ON partida
    FOR EACH ROW
    WHEN (OLD.situacao = 'EM_ANDAMENTO' AND NEW.situacao <> 'EM_ANDAMENTO')
    EXECUTE FUNCTION fn_partida_abandono();

-- Crédito do fim (versão do 15): quem desistiu ou abandonou não leva vitória nem participação
-- (senão criar e desistir em laço renderia XP de graça).
CREATE OR REPLACE FUNCTION fn_partida_creditar_fim() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_vit  recompensa%ROWTYPE;
    v_part recompensa%ROWTYPE;
    r      record;
BEGIN
    SELECT * INTO v_vit FROM recompensa WHERE motivo = 'VITORIA';
    SELECT * INTO v_part FROM recompensa WHERE motivo = 'PARTIDA';
    FOR r IN SELECT pa.jogador_id, pa.vida, pa.resultado
             FROM participacao pa
             WHERE pa.partida_id = NEW.id AND pa.classe_id IS NOT NULL
               AND pa.resultado NOT IN ('DESISTIU', 'ABANDONOU')
               AND NOT EXISTS (SELECT 1 FROM progresso_evento e WHERE e.partida_id = NEW.id
                                 AND e.jogador_id = pa.jogador_id AND e.motivo = 'EXTRACAO')
             ORDER BY pa.jogador_id LOOP
        IF NEW.situacao = 'VITORIA' AND r.vida > 0 AND r.resultado <> 'MORREU' THEN
            PERFORM fn_creditar(r.jogador_id, NEW.id, 'VITORIA', v_vit.xp, v_vit.ouro);
        ELSE
            PERFORM fn_creditar(r.jogador_id, NEW.id, 'PARTIDA', v_part.xp, v_part.ouro);
        END IF;
    END LOOP;
    RETURN NULL;
END $$;

-- Perfil: abandonos e a taxa ---------------------------------------------------------------------------------
-- concluidas = participações do jogo que já acabaram para ele (partida encerrada ou ele já saiu).
CREATE OR REPLACE VIEW vw_perfil_sessao AS
SELECT j.usuario_id                                                               AS jogador_id,
       (SELECT count(*) FROM abandono a WHERE a.jogador_id = j.usuario_id)::integer AS abandonos,
       count(pa.partida_id) FILTER (WHERE pa.resultado = 'DESISTIU')::integer      AS desistencias,
       count(pa.partida_id) FILTER (WHERE p.situacao <> 'EM_ANDAMENTO'
                                       OR pa.resultado <> 'EM_JOGO')::integer      AS concluidas
FROM jogador j
LEFT JOIN participacao pa ON pa.jogador_id = j.usuario_id AND pa.classe_id IS NOT NULL
LEFT JOIN partida p ON p.id = pa.partida_id
GROUP BY j.usuario_id;

COMMIT;
