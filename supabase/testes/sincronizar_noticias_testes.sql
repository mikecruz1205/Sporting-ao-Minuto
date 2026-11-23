-- Testes da migração 20261123120000_sincronizar_noticias.sql.
-- Correm num bloco que acaba em exceção: tudo o que fazem é desfeito.
-- Esperado: RELATORIO ... falhas=0
do $$
declare
  seg text; r jsonb; passos int := 0; falhas int := 0; msgs text := '';
  g public.desporto_jogos; n_antes int; n_depois int; s record;
begin
  select decrypted_secret into seg from vault.decrypted_secrets where name = 'sincronizar_segredo';
  insert into public.desporto_jogos (epoca, competicao, fase, data, casa, fora, sporting_casa, estado, fonte, id_externo)
  values ('2026/27', 'Taça Teste', 'Ronda T', now() - interval '3 hours', 'Sporting CP', 'Equipa T', true,
          'agendado', 'wikipedia', 'teste|ronda-t')
  returning * into g;
  select count(*) into n_antes from public.desporto_jogos;

  -- 1 e 2. resultado das notícias fecha o jogo e o registo diz a fonte
  r := public.desporto_sincronizar_fd(seg, jsonb_build_object('epoca', '2026/27', 'fonte', 'noticias', 'jogos', jsonb_build_array(
         jsonb_build_object('competicao', 'Taça Teste', 'fase', 'Ronda T', 'data', g.data, 'casa', 'Sporting CP',
                            'fora', 'Equipa T', 'sporting_casa', true, 'golos_casa', 4, 'golos_fora', 0))));
  passos := passos + 1;
  select * into g from public.desporto_jogos where id = g.id;
  if not (g.golos_casa = 4 and g.golos_fora = 0 and g.estado = 'terminado') then
    falhas := falhas + 1; msgs := msgs || ' [1 resultado]'; end if;
  passos := passos + 1;
  select * into s from public.desporto_sincronizacoes order by id desc limit 1;
  if s.fonte <> 'noticias' then falhas := falhas + 1; msgs := msgs || ' [2 fonte]'; end if;

  -- 3. das notícias nunca se cria um jogo
  r := public.desporto_sincronizar_fd(seg, jsonb_build_object('epoca', '2026/27', 'fonte', 'noticias', 'jogos', jsonb_build_array(
         jsonb_build_object('competicao', 'Taça Inexistente', 'fase', 'X', 'data', now(), 'casa', 'Sporting CP',
                            'fora', 'Ninguém', 'sporting_casa', true, 'golos_casa', 1, 'golos_fora', 0))));
  passos := passos + 1;
  select count(*) into n_depois from public.desporto_jogos;
  if n_depois <> n_antes then falhas := falhas + 1; msgs := msgs || ' [3 criou jogo]'; end if;

  -- 4. fonte desconhecida é recusada
  passos := passos + 1;
  begin
    perform public.desporto_sincronizar_fd(seg, '{"epoca":"2026/27","fonte":"outra","jogos":[]}'::jsonb);
    falhas := falhas + 1; msgs := msgs || ' [4 aceitou fonte desconhecida]';
  exception when sqlstate '22023' then null;
  end;

  -- 5. sem fonte, tudo como antes (football-data)
  passos := passos + 1;
  r := public.desporto_sincronizar_fd(seg, '{"epoca":"2026/27","jogos":[]}'::jsonb);
  select * into s from public.desporto_sincronizacoes order by id desc limit 1;
  if s.fonte <> 'football-data' then falhas := falhas + 1; msgs := msgs || ' [5 fonte por omissão]'; end if;

  raise exception 'RELATORIO passos=% falhas=% %', passos, falhas, msgs;
end $$;
