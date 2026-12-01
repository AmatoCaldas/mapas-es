# MAPAS — Seção 8.2: experimentos com índices

Ambiente: PostgreSQL 14.18, compiled by Visual C++ build 1944, 64-bit. Tabela JOGADA com 200.003 linhas, após `ANALYZE`.
Método: para cada consulta, `EXPLAIN (ANALYZE, BUFFERS)` 2× de aquecimento + 7× medidas; vale a mediana. Depois cria-se o índice, roda-se `ANALYZE` e repete-se (medição automatizada por um script Python).

| Consulta | Linhas na tabela | Tempo sem índice | Tempo com índice | Operação antes | Operação depois |
|---|---|---|---|---|---|
| Consulta 10 — `idx_jogada_jogador_data` | 200.003 | 29,06 ms | 0,153 ms | Parallel Seq Scan + Sort | Index Scan (idx_jogada_jogador_data) (sem Sort) |
| Consulta 11 — `idx_jogada_realizada_em` | 200.003 | 27,73 ms | 0,604 ms | Parallel Seq Scan | Bitmap Index Scan + Bitmap Heap Scan |
| Consulta 05 (contraexemplo) — `idx_jogada_carta_exp` | 200.003 | 56,03 ms | 55,285 ms | Parallel Seq Scan | Parallel Seq Scan |

## Análise

**Experimento 1 (consulta 10, histórico de um jogador).** Sem índice: *Parallel Seq Scan* em toda a tabela + *Sort* por data + *Gather Merge* + *Limit*. Com o índice composto (jogador_id, realizada_em DESC): *Index Scan* que já entrega as linhas na ordem pedida; o *Sort* some e o *Limit* para após 20 entradas. Tempo 29,06 → 0,153 ms (~190×); custo estimado 3.974,09 → 92,94 (~42,8×).

**Experimento 2 (consulta 11, jogadas de um dia).** Sem índice: *Parallel Seq Scan* para aproveitar ~0,6% das linhas. Com índice em realizada_em: *Bitmap Index Scan* + *Bitmap Heap Scan* (as jogadas do dia estão espalhadas pela tabela; o bitmap lê cada página uma vez, em ordem física). Tempo 27,73 → 0,604 ms (~46×); custo 4.275,49 → 1.538,11 (~2,8×).

**Custo × tempo.** O custo do EXPLAIN é uma estimativa em unidades arbitrárias (página sequencial = 1, aleatória = 4, início de paralelismo = 1000) que supõe páginas fora da memória. Com os dados em cache, as leituras aleatórias do Bitmap Heap Scan saíram quase de graça, e por isso o ganho real de tempo foi muito maior que a razão dos custos. O custo serve para o otimizador *comparar* planos — e nos dois casos ele escolheu o mais rápido; a ordem de grandeza do ganho só aparece no tempo medido.

**Contraexemplo (consulta 05, agregação sobre todas as jogadas).** Com índice em carta_id o plano não muda (Parallel Seq Scan, custo 4.751,12 nos dois casos; 56,03 × 55,285 ms). Para ler quase tudo, a varredura sequencial é mais barata; por isso esse índice não está em 07_indices.sql.

## Planos completos

### Experimento 1 — consulta 10

Sem índice:

```
Limit  (cost=3959.78..3974.09 rows=20 width=36) (actual time=25.602..28.950 rows=20 loops=1)
  Buffers: shared hit=1566
  InitPlan 1 (returns $0)
    ->  Index Scan using uq_jogador_apelido_rn01 on jogador  (cost=0.27..8.29 rows=1 width=4) (actual time=0.013..0.014 rows=1 loops=1)
          Index Cond: ((apelido)::text = 'jogador100'::text)
          Buffers: shared hit=3
  ->  Nested Loop  (cost=3951.49..4239.22 rows=402 width=36) (actual time=25.601..28.946 rows=20 loops=1)
        Buffers: shared hit=1566
        ->  Nested Loop  (cost=3951.35..4229.32 rows=402 width=30) (actual time=25.592..28.929 rows=20 loops=1)
              Buffers: shared hit=1564
              ->  Nested Loop  (cost=3951.07..4010.73 rows=402 width=32) (actual time=25.582..28.898 rows=20 loops=1)
                    Buffers: shared hit=1504
                    ->  Gather Merge  (cost=3950.92..3996.74 rows=402 width=20) (actual time=25.548..28.838 rows=20 loops=1)
                          Workers Planned: 1
                          Params Evaluated: $0
                          Workers Launched: 1
                          Buffers: shared hit=1482
                          ->  Sort  (cost=2950.91..2951.50 rows=236 width=20) (actual time=8.094..8.095 rows=10 loops=2)
                                Sort Key: jg.realizada_em DESC
                                Sort Method: quicksort  Memory: 58kB
                                Buffers: shared hit=1479
                                Worker 0:  Sort Method: quicksort  Memory: 25kB
                                ->  Parallel Seq Scan on jogada jg  (cost=0.00..2941.61 rows=236 width=20) (actual time=0.733..7.995 rows=216 loops=2)
                                      Filter: (jogador_id = $0)
                                      Rows Removed by Filter: 99785
                                      Buffers: shared hit=1471
                    ->  Memoize  (cost=0.15..0.19 rows=1 width=16) (actual time=0.002..0.002 rows=1 loops=20)
                          Cache Key: jg.carta_id
                          Cache Mode: logical
                          Hits: 9  Misses: 11  Evictions: 0  Overflows: 0  Memory Usage: 2kB
                          Buffers: shared hit=22
                          ->  Index Scan using uq_carta_id_categoria_rn03 on carta c  (cost=0.14..0.18 rows=1 width=16) (actual time=0.003..0.003 rows=1 loops=11)
                                Index Cond: (id = jg.carta_id)
                                Buffers: shared hit=22
              ->  Index Scan using pk_partida on partida p  (cost=0.28..0.54 rows=1 width=6) (actual time=0.001..0.001 rows=1 loops=20)
                    Index Cond: (id = jg.partida_id)
                    Buffers: shared hit=60
        ->  Memoize  (cost=0.14..0.16 rows=1 width=10) (actual time=0.001..0.001 rows=1 loops=20)
              Cache Key: p.regiao_id
              Cache Mode: logical
              Hits: 19  Misses: 1  Evictions: 0  Overflows: 0  Memory Usage: 1kB
              Buffers: shared hit=2
              ->  Index Scan using pk_regiao on regiao r  (cost=0.13..0.15 rows=1 width=10) (actual time=0.005..0.006 rows=1 loops=1)
                    Index Cond: (id = p.regiao_id)
                    Buffers: shared hit=2
Planning:
  Buffers: shared hit=20
Planning Time: 0.446 ms
Execution Time: 29.061 ms
```

Com `CREATE INDEX idx_jogada_jogador_data ON jogada (jogador_id, realizada_em DESC)`:

```
Limit  (cost=9.14..92.94 rows=20 width=36) (actual time=0.048..0.102 rows=20 loops=1)
  Buffers: shared hit=90
  InitPlan 1 (returns $0)
    ->  Index Scan using uq_jogador_apelido_rn01 on jogador  (cost=0.27..8.29 rows=1 width=4) (actual time=0.016..0.016 rows=1 loops=1)
          Index Cond: ((apelido)::text = 'jogador100'::text)
          Buffers: shared hit=3
  ->  Nested Loop  (cost=0.84..1685.39 rows=402 width=36) (actual time=0.047..0.099 rows=20 loops=1)
        Join Filter: (p.regiao_id = r.id)
        Rows Removed by Join Filter: 60
        Buffers: shared hit=90
        ->  Nested Loop  (cost=0.84..1663.82 rows=402 width=30) (actual time=0.037..0.080 rows=20 loops=1)
              Buffers: shared hit=89
              ->  Nested Loop  (cost=0.57..1445.23 rows=402 width=32) (actual time=0.033..0.055 rows=20 loops=1)
                    Buffers: shared hit=29
                    ->  Index Scan using idx_jogada_jogador_data on jogada jg  (cost=0.42..1431.24 rows=402 width=20) (actual time=0.026..0.029 rows=20 loops=1)
                          Index Cond: (jogador_id = $0)
                          Buffers: shared hit=7
                    ->  Memoize  (cost=0.15..0.19 rows=1 width=16) (actual time=0.001..0.001 rows=1 loops=20)
                          Cache Key: jg.carta_id
                          Cache Mode: logical
                          Hits: 9  Misses: 11  Evictions: 0  Overflows: 0  Memory Usage: 2kB
                          Buffers: shared hit=22
                          ->  Index Scan using uq_carta_id_categoria_rn03 on carta c  (cost=0.14..0.18 rows=1 width=16) (actual time=0.001..0.001 rows=1 loops=11)
                                Index Cond: (id = jg.carta_id)
                                Buffers: shared hit=22
              ->  Index Scan using pk_partida on partida p  (cost=0.28..0.54 rows=1 width=6) (actual time=0.001..0.001 rows=1 loops=20)
                    Index Cond: (id = jg.partida_id)
                    Buffers: shared hit=60
        ->  Materialize  (cost=0.00..1.06 rows=4 width=10) (actual time=0.000..0.001 rows=4 loops=20)
              Buffers: shared hit=1
              ->  Seq Scan on regiao r  (cost=0.00..1.04 rows=4 width=10) (actual time=0.007..0.007 rows=4 loops=1)
                    Buffers: shared hit=1
Planning:
  Buffers: shared hit=20
Planning Time: 0.396 ms
Execution Time: 0.153 ms
```

### Experimento 2 — consulta 11

Sem índice:

```
Finalize GroupAggregate  (cost=4268.73..4275.49 rows=3 width=23) (actual time=24.251..27.658 rows=3 loops=1)
  Group Key: c.categoria
  Buffers: shared hit=1510
  ->  Gather Merge  (cost=4268.73..4275.44 rows=3 width=23) (actual time=24.192..27.647 rows=3 loops=1)
        Workers Planned: 1
        Workers Launched: 1
        Buffers: shared hit=1510
        ->  Partial GroupAggregate  (cost=3268.72..3275.09 rows=3 width=23) (actual time=9.713..9.756 rows=2 loops=2)
              Group Key: c.categoria
              Buffers: shared hit=1510
              ->  Sort  (cost=3268.72..3270.31 rows=634 width=9) (actual time=9.655..9.682 rows=573 loops=2)
                    Sort Key: c.categoria
                    Sort Method: quicksort  Memory: 102kB
                    Buffers: shared hit=1510
                    Worker 0:  Sort Method: quicksort  Memory: 25kB
                    ->  Hash Join  (cost=1.50..3239.21 rows=634 width=9) (actual time=0.555..9.455 rows=573 loops=2)
                          Hash Cond: (jg.carta_id = c.id)
                          Buffers: shared hit=1472
                          ->  Parallel Seq Scan on jogada jg  (cost=0.00..3235.73 rows=634 width=4) (actual time=0.535..9.337 rows=573 loops=2)
                                Filter: ((realizada_em >= '2026-05-10 00:00:00-03'::timestamp with time zone) AND (realizada_em < '2026-05-11 00:00:00-03'::timestamp with time zone))
                                Rows Removed by Filter: 99428
                                Buffers: shared hit=1471
                          ->  Hash  (cost=1.22..1.22 rows=22 width=9) (actual time=0.023..0.024 rows=22 loops=1)
                                Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                Buffers: shared hit=1
                                ->  Seq Scan on carta c  (cost=0.00..1.22 rows=22 width=9) (actual time=0.014..0.016 rows=22 loops=1)
                                      Buffers: shared hit=1
Planning:
  Buffers: shared hit=4
Planning Time: 0.182 ms
Execution Time: 27.733 ms
```

Com `CREATE INDEX idx_jogada_realizada_em ON jogada (realizada_em)`:

```
Sort  (cost=1538.10..1538.11 rows=3 width=23) (actual time=0.562..0.563 rows=3 loops=1)
  Sort Key: c.categoria
  Sort Method: quicksort  Memory: 25kB
  Buffers: shared hit=25
  ->  HashAggregate  (cost=1538.05..1538.08 rows=3 width=23) (actual time=0.555..0.557 rows=3 loops=1)
        Group Key: c.categoria
        Batches: 1  Memory Usage: 24kB
        Buffers: shared hit=25
        ->  Hash Join  (cost=30.68..1528.71 rows=1245 width=9) (actual time=0.067..0.369 rows=1146 loops=1)
              Hash Cond: (jg.carta_id = c.id)
              Buffers: shared hit=25
              ->  Bitmap Heap Scan on jogada jg  (cost=29.18..1523.31 rows=1245 width=4) (actual time=0.047..0.126 rows=1146 loops=1)
                    Recheck Cond: ((realizada_em >= '2026-05-10 00:00:00-03'::timestamp with time zone) AND (realizada_em < '2026-05-11 00:00:00-03'::timestamp with time zone))
                    Heap Blocks: exact=18
                    Buffers: shared hit=24
                    ->  Bitmap Index Scan on idx_jogada_realizada_em  (cost=0.00..28.87 rows=1245 width=0) (actual time=0.042..0.042 rows=1146 loops=1)
                          Index Cond: ((realizada_em >= '2026-05-10 00:00:00-03'::timestamp with time zone) AND (realizada_em < '2026-05-11 00:00:00-03'::timestamp with time zone))
                          Buffers: shared hit=6
              ->  Hash  (cost=1.22..1.22 rows=22 width=9) (actual time=0.014..0.015 rows=22 loops=1)
                    Buckets: 1024  Batches: 1  Memory Usage: 9kB
                    Buffers: shared hit=1
                    ->  Seq Scan on carta c  (cost=0.00..1.22 rows=22 width=9) (actual time=0.005..0.007 rows=22 loops=1)
                          Buffers: shared hit=1
Planning:
  Buffers: shared hit=4
Planning Time: 0.179 ms
Execution Time: 0.604 ms
```

### Experimento 3 — consulta 05

Sem índice:

```
Sort  (cost=4750.99..4751.12 rows=51 width=58) (actual time=52.212..55.937 rows=5 loops=1)
  Sort Key: (count(*)) DESC
  Sort Method: quicksort  Memory: 25kB
  Buffers: shared hit=1485
  ->  Finalize GroupAggregate  (cost=4727.86..4749.55 rows=51 width=58) (actual time=52.199..55.933 rows=5 loops=1)
        Group Key: c.id, ca.dano
        Filter: (count(*) > 10000)
        Rows Removed by Filter: 5
        Buffers: shared hit=1485
        ->  Gather Merge  (cost=4727.86..4745.57 rows=154 width=58) (actual time=52.190..55.916 rows=20 loops=1)
              Workers Planned: 1
              Workers Launched: 1
              Buffers: shared hit=1485
              ->  Sort  (cost=3727.85..3728.23 rows=154 width=58) (actual time=40.222..40.224 rows=10 loops=2)
                    Sort Key: c.id, ca.dano
                    Sort Method: quicksort  Memory: 26kB
                    Buffers: shared hit=1485
                    Worker 0:  Sort Method: quicksort  Memory: 26kB
                    ->  Partial HashAggregate  (cost=3720.71..3722.25 rows=154 width=58) (actual time=40.201..40.205 rows=10 loops=2)
                          Group Key: c.id, ca.dano
                          Batches: 1  Memory Usage: 40kB
                          Buffers: shared hit=1478
                          Worker 0:  Batches: 1  Memory Usage: 40kB
                          ->  Hash Join  (cost=2.72..3185.95 rows=53476 width=20) (actual time=0.558..30.680 rows=61232 loops=2)
                                Hash Cond: (j.carta_id = c.id)
                                Buffers: shared hit=1478
                                ->  Hash Join  (cost=1.23..3017.04 rows=53476 width=8) (actual time=0.289..21.500 rows=61232 loops=2)
                                      Hash Cond: (j.carta_id = ca.carta_id)
                                      Buffers: shared hit=1473
                                      ->  Parallel Seq Scan on jogada j  (cost=0.00..2647.49 rows=117649 width=4) (actual time=0.008..6.019 rows=100002 loops=2)
                                            Buffers: shared hit=1471
                                      ->  Hash  (cost=1.10..1.10 rows=10 width=4) (actual time=0.266..0.266 rows=10 loops=2)
                                            Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                            Buffers: shared hit=2
                                            ->  Seq Scan on carta_ataque ca  (cost=0.00..1.10 rows=10 width=4) (actual time=0.257..0.258 rows=10 loops=2)
                                                  Buffers: shared hit=2
                                ->  Hash  (cost=1.22..1.22 rows=22 width=16) (actual time=0.257..0.258 rows=22 loops=2)
                                      Buckets: 1024  Batches: 1  Memory Usage: 10kB
                                      Buffers: shared hit=2
                                      ->  Seq Scan on carta c  (cost=0.00..1.22 rows=22 width=16) (actual time=0.244..0.246 rows=22 loops=2)
                                            Buffers: shared hit=2
Planning:
  Buffers: shared hit=21
Planning Time: 0.312 ms
Execution Time: 56.033 ms
```

Com `CREATE INDEX idx_jogada_carta_exp ON jogada (carta_id)`:

```
Sort  (cost=4750.99..4751.12 rows=51 width=58) (actual time=51.616..55.188 rows=5 loops=1)
  Sort Key: (count(*)) DESC
  Sort Method: quicksort  Memory: 25kB
  Buffers: shared hit=1485
  ->  Finalize GroupAggregate  (cost=4727.86..4749.55 rows=51 width=58) (actual time=51.601..55.183 rows=5 loops=1)
        Group Key: c.id, ca.dano
        Filter: (count(*) > 10000)
        Rows Removed by Filter: 5
        Buffers: shared hit=1485
        ->  Gather Merge  (cost=4727.86..4745.57 rows=154 width=58) (actual time=51.591..55.165 rows=20 loops=1)
              Workers Planned: 1
              Workers Launched: 1
              Buffers: shared hit=1485
              ->  Sort  (cost=3727.85..3728.23 rows=154 width=58) (actual time=40.767..40.769 rows=10 loops=2)
                    Sort Key: c.id, ca.dano
                    Sort Method: quicksort  Memory: 26kB
                    Buffers: shared hit=1485
                    Worker 0:  Sort Method: quicksort  Memory: 26kB
                    ->  Partial HashAggregate  (cost=3720.71..3722.25 rows=154 width=58) (actual time=40.746..40.750 rows=10 loops=2)
                          Group Key: c.id, ca.dano
                          Batches: 1  Memory Usage: 40kB
                          Buffers: shared hit=1478
                          Worker 0:  Batches: 1  Memory Usage: 40kB
                          ->  Hash Join  (cost=2.72..3185.95 rows=53476 width=20) (actual time=0.637..31.184 rows=61232 loops=2)
                                Hash Cond: (j.carta_id = c.id)
                                Buffers: shared hit=1478
                                ->  Hash Join  (cost=1.23..3017.04 rows=53476 width=8) (actual time=0.255..21.757 rows=61232 loops=2)
                                      Hash Cond: (j.carta_id = ca.carta_id)
                                      Buffers: shared hit=1473
                                      ->  Parallel Seq Scan on jogada j  (cost=0.00..2647.49 rows=117649 width=4) (actual time=0.008..6.113 rows=100002 loops=2)
                                            Buffers: shared hit=1471
                                      ->  Hash  (cost=1.10..1.10 rows=10 width=4) (actual time=0.232..0.232 rows=10 loops=2)
                                            Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                            Buffers: shared hit=2
                                            ->  Seq Scan on carta_ataque ca  (cost=0.00..1.10 rows=10 width=4) (actual time=0.222..0.223 rows=10 loops=2)
                                                  Buffers: shared hit=2
                                ->  Hash  (cost=1.22..1.22 rows=22 width=16) (actual time=0.370..0.371 rows=22 loops=2)
                                      Buckets: 1024  Batches: 1  Memory Usage: 10kB
                                      Buffers: shared hit=2
                                      ->  Seq Scan on carta c  (cost=0.00..1.22 rows=22 width=16) (actual time=0.357..0.359 rows=22 loops=2)
                                            Buffers: shared hit=2
Planning:
  Buffers: shared hit=21
Planning Time: 0.372 ms
Execution Time: 55.285 ms
```
