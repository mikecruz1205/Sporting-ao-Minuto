# ANEXO TÉCNICO — o que já existe (ler antes da Fase 1)

## 1. Como o projeto atual é feito
- Site atual: **JavaScript simples (sem framework)** + **funções em Python na Vercel** + **Supabase**. Repositório: github.com/mikecruz1205/Sporting-ao-Minuto. Publicado em https://sporting-fan-ao-minuto.vercel.app
- **Trabalha num repositório novo**, não neste. O site atual tem de continuar no ar e a funcionar até a versão nova ser aprovada. Não escrevas no repositório atual nem mudes a configuração da Vercel.
- Existe uma **app Android** (APK) que abre `https://sporting-fan-ao-minuto.vercel.app`. Se o domínio mudar, a APK tem de ser refeita. Não mexas em `/.well-known/assetlinks.json` nem em `/app/`.

## 2. APIs que já funcionam — reutiliza-as (não as refaças)
Todas aceitam pedidos de outros domínios (CORS aberto) e só leem dados:
- `GET https://sporting-fan-ao-minuto.vercel.app/api/noticias` → `{ noticias: [{titulo, link, resumo, imagem, data, fonte, canal}], falharam, lido_em }`. As notícias dos **12 jornais**, agregadas no servidor (cache de 60 s). Liga sempre para o artigo original.
- `GET /api/factos` → `{ jogos: [{data, casa, fora, estado, resultado{casa, fora, fontes}, eventos[{tipo, minuto, jogador, assistencia, detalhe, fontes[{jornal, url}]}], estatisticas{linhas, notas}}] }`. Golos, lances e estatísticas tirados de notícias, sempre com a fonte. O resultado e os golos só aparecem quando confirmados por dois jornais.
- `GET /api/jogo?data=<ISO UTC>&casa=<nome>&fora=<nome>` → dados do Centro de jogo num só formato: `estado`, `resultado`, `eventos`, `estatisticas`, `equipas`, com a fonte e a hora de cada bloco. Se não houver dados, devolve `disponivel: false` e o motivo.
- `GET /api/tempo?estadio=<nome>&hora=<ISO>` → previsão do tempo no estádio (Open-Meteo).
- `GET /api/fd?p=competitions/PPL/standings` → classificação da Liga (football-data).
- `GET /calendario.ics` → calendário dos jogos para subscrever.

## 3. Supabase (projeto existente — o único)
- Tabelas `desporto_*`: `desporto_jogos` (calendário e resultados, sincronizados automaticamente duas vezes por dia pela Vercel), `desporto_jogadores`, `desporto_estatisticas_epoca`, `desporto_estatisticas_jogo`, `desporto_sincronizacoes`, `desporto_jogador_ids`.
- **Fantasy**: `fantasy_*` (equipas, jornadas, escolhas, ligas, preços, pontos, histórico, transferências, admins, config).
- **Comunidade e contas**: `perfis`, `chat_mensagens`, `contas_recuperacao*`, `prognosticos`, `homem_do_jogo_votos`, `quiz_*`.
- **As escritas fazem-se por funções (RPC `security definer`)**, nunca diretamente nas tabelas. Exemplos: `fantasy_guardar_onze`, `fantasy_guardar_equipa`, `fantasy_criar_liga`, `fantasy_entrar_liga`, `prognostico_guardar`, `homem_do_jogo_votar`, `quiz_semanal_responder`, `conta_recuperar`. As regras de acesso (RLS) já estão em vigor.
- `desporto_sincronizar_fd(p_segredo, p)` é chamada pela Vercel com um segredo: **não alteres a assinatura dela**.
- Regras: não alteres nem apagues tabelas, funções ou políticas que já existem. Se precisares de tabelas novas, usa o prefixo `lv_`. Nenhuma migração é executada sem eu aprovar o SQL e os efeitos dele. A chave de serviço nunca vai para o frontend.

## 4. Dados que não existem — mostrar "sem dados", nunca inventar
Não há fonte gratuita para: assistências, minutos e cartões por jogador; onzes e substituições em direto; posse de bola e remates em todos os jogos. Só aparecem quando `/api/factos` ou `/api/jogo` os trouxerem, sempre com a fonte. Os pontos da Fantasy dependem destes dados.

## 5. Identidade
Projeto independente de adeptos, **não oficial**, sem ligação ao Sporting Clube de Portugal. Cada número, resultado ou notícia mostra de onde veio.
