"""Sincronização diária dos resultados: football-data.org → Supabase.

Corre na Vercel (api/sincronizar.py), chamada pela tarefa agendada do
vercel.json, porque é lá que está o token da football-data
(FOOTBALL_DATA_TOKEN). Um só pedido à football-data:

    GET /v4/teams/498/matches?season=<ano>   (Sporting CP, Liga e Champions)

Os jogos normalizam-se para o modelo do site (prova, fase, casa/fora,
resultado só de jogos terminados) e entregam-se à função
desporto_sincronizar_fd do Supabase, que os encontra pela prova, pela
jornada e por o Sporting jogar em casa ou fora, e atualiza resultados,
horas e as jornadas da Fantasy. A função só aceita quem tiver o segredo
partilhado (SINCRONIZAR_SEGREDO aqui, 'sincronizar_segredo' no cofre).

O plano gratuito da football-data não tem as taças nem as estatísticas por
jogador: essas continuam a entrar pela importação manual.
"""
import json
import os
import urllib.request
from datetime import datetime, timedelta, timezone

from _calendario import CHAVE_PUBLICA, URL_PROJETO

SPORTING_FD = 498
EPOCA = "2026/27"
ANO_FD = 2026                     # a football-data nomeia a época pelo ano em que começa

PROVAS = {"PPL": "Liga Portugal", "CL": "Liga dos Campeões"}
FASES_CL = {"PLAYOFFS": "Play-off", "LAST_16": "Oitavos de final", "QUARTER_FINALS": "Quartos de final",
            "SEMI_FINALS": "Meias-finais", "FINAL": "Final"}

# os nomes que o site já usa (os da football-data são os oficiais, mais compridos)
NOMES = {
    "Sporting Clube de Portugal": "Sporting CP", "Sporting CP": "Sporting CP",
    "FC Porto": "FC Porto", "Sport Lisboa e Benfica": "Benfica", "SL Benfica": "Benfica",
    "Sporting Clube de Braga": "SC Braga", "SC Braga": "SC Braga", "Vitória SC": "V. Guimarães",
    "Vitória Sport Clube": "V. Guimarães", "Académico de Viseu FC": "Ac. Viseu", "Académico Viseu": "Ac. Viseu",
    "CD Santa Clara": "Santa Clara", "Moreirense FC": "Moreirense", "Rio Ave FC": "Rio Ave",
    "FC Famalicão": "Famalicão", "FC Arouca": "Arouca", "Casa Pia AC": "Casa Pia", "GD Estoril Praia": "Estoril",
    "Gil Vicente FC": "Gil Vicente", "CD Nacional": "Nacional", "CS Marítimo": "Marítimo",
    "CF Estrela da Amadora": "Estrela da Amadora", "FC Alverca": "Alverca",
}


def nome(equipa):
    if (equipa or {}).get("id") == SPORTING_FD:
        return "Sporting CP"
    n = (equipa or {}).get("name") or (equipa or {}).get("shortName") or "?"
    return NOMES.get(n, NOMES.get((equipa or {}).get("shortName") or "", n))


def fase(m):
    codigo = (m.get("competition") or {}).get("code")
    if codigo == "PPL":
        return "Jornada %d" % m["matchday"] if m.get("matchday") else None
    if codigo == "CL":
        if m.get("stage") in (None, "LEAGUE_STAGE") and m.get("matchday"):
            return "Fase de liga · jornada %d" % m["matchday"]
        return FASES_CL.get(m.get("stage"))
    return None


def _ultimo_domingo(ano, mes):
    d = datetime(ano, mes + 1, 1, tzinfo=timezone.utc) - timedelta(days=1)
    while d.weekday() != 6:
        d -= timedelta(days=1)
    return d.replace(hour=1)


def hora_do_jogo(m):
    """A football-data põe 00:00 UTC nos jogos que ainda só têm dia
    ("SCHEDULED"). Nesses fica a hora provisória que o site já usa, 18:00 de
    Lisboa, em vez de um jogo à meia-noite."""
    d = datetime.fromisoformat(m["utcDate"].replace("Z", "+00:00"))
    if m.get("status") != "SCHEDULED" or (d.hour, d.minute) != (0, 0):
        return m["utcDate"]
    verao = _ultimo_domingo(d.year, 3) <= d.replace(hour=12) < _ultimo_domingo(d.year, 10)
    return (d.replace(hour=18) - timedelta(hours=1 if verao else 0)).strftime("%Y-%m-%dT%H:%M:%SZ")


def normalizar(resposta):
    """Resposta de /teams/498/matches → jogos para desporto_sincronizar_fd.
    Fica de fora o que não se sabe pôr no sítio certo (prova ou fase
    desconhecida); um resultado só segue com o jogo terminado."""
    jogos, ignorados = [], []
    for m in resposta.get("matches") or []:
        codigo = (m.get("competition") or {}).get("code")
        f = fase(m)
        casa, fora = m.get("homeTeam") or {}, m.get("awayTeam") or {}
        sporting_casa = casa.get("id") == SPORTING_FD
        if codigo not in PROVAS or not f or not (sporting_casa or fora.get("id") == SPORTING_FD) or not m.get("utcDate"):
            ignorados.append(m.get("id"))
            continue
        final = (m.get("score") or {}).get("fullTime") or {}
        terminado = m.get("status") == "FINISHED" and final.get("home") is not None and final.get("away") is not None
        jogos.append({
            "fd_id": m.get("id"),
            "competicao": PROVAS[codigo], "fase": f,
            "data": hora_do_jogo(m),
            "casa": nome(casa), "fora": nome(fora), "sporting_casa": sporting_casa,
            "golos_casa": final.get("home") if terminado else None,
            "golos_fora": final.get("away") if terminado else None,
        })
    return jogos, ignorados


def ler_football_data(token):
    pedido = urllib.request.Request(
        "https://api.football-data.org/v4/teams/%d/matches?season=%d" % (SPORTING_FD, ANO_FD),
        headers={"X-Auth-Token": token})
    with urllib.request.urlopen(pedido, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def enviar(segredo, jogos, fonte="football-data"):
    corpo = json.dumps({"p_segredo": segredo, "p": {"epoca": EPOCA, "jogos": jogos, "fonte": fonte}}).encode("utf-8")
    pedido = urllib.request.Request(URL_PROJETO + "/rest/v1/rpc/desporto_sincronizar_fd", data=corpo, method="POST",
                                    headers={"apikey": CHAVE_PUBLICA, "Content-Type": "application/json"})
    with urllib.request.urlopen(pedido, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def resultados_noticias():
    """Os jogos por fechar cujo resultado os títulos confirmam (duas fontes;
    api/_resultados.py), no formato de desporto_sincronizar_fd. É assim que as
    taças, que a football-data gratuita não tem, chegam à base de dados."""
    import _resultados
    _resultados._CACHE["t"] = 0.0
    saida = []
    for c in _resultados.obter():
        j = c["jogo"]
        saida.append({"competicao": j.get("competicao"), "fase": j.get("fase"),
                      "data": j["data"].strftime("%Y-%m-%dT%H:%M:%SZ"), "casa": j["casa"], "fora": j["fora"],
                      "sporting_casa": _resultados.normal(j["casa"]).startswith("sporting"),
                      "golos_casa": c["casa"], "golos_fora": c["fora"]})
    return saida


def resposta(autorizacao, ambiente=None, ler=ler_football_data, gravar=enviar, noticias=None):
    """(código, corpo). Só corre com o CRON_SECRET da Vercel no cabeçalho."""
    amb = os.environ if ambiente is None else ambiente
    cron, token, segredo = amb.get("CRON_SECRET", ""), amb.get("FOOTBALL_DATA_TOKEN", ""), amb.get("SINCRONIZAR_SEGREDO", "")
    if not cron or autorizacao != "Bearer " + cron:
        return 403, {"erro": "proibido"}
    if not token or not segredo:
        return 503, {"erro": "faltam FOOTBALL_DATA_TOKEN ou SINCRONIZAR_SEGREDO na Vercel"}
    try:
        jogos, ignorados = normalizar(ler(token))
    except Exception as e:
        return 502, {"erro": "a football-data não respondeu", "detalhe": type(e).__name__}
    if not jogos:
        return 502, {"erro": "a football-data não devolveu jogos"}
    try:
        r = gravar(segredo, jogos)
    except Exception as e:
        return 502, {"erro": "o Supabase não aceitou", "detalhe": type(e).__name__}
    # depois da football-data, os resultados que só os jornais já têm (taças)
    if noticias is None:
        noticias = resultados_noticias if ambiente is None else (lambda: [])
    extra = None
    try:
        dos_titulos = noticias()
        if dos_titulos:
            extra = gravar(segredo, dos_titulos, "noticias")
    except Exception as e:
        extra = {"erro": type(e).__name__}
    return 200, {"ok": True, "lidos": len(jogos), "ignorados": len(ignorados), "supabase": r, "noticias": extra,
                 "quando": datetime.now(timezone.utc).isoformat(timespec="seconds")}
