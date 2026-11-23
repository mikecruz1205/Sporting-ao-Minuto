"""Resultados dos jogos do Sporting lidos dos títulos (servidor, sem IA).

A football-data gratuita não tem as taças e a Wikipédia chega a demorar dias
(o Sporting–União da Serra de 21/11 ainda lá estava por jogar a 23/11). Os
jornais e o canal do clube dão o resultado minutos depois do apito:

  * os jornais que o site já junta (api/_noticias.recolher): título + resumo;
  * o canal oficial do Sporting no YouTube (feed público, sem chave): títulos
    como "Highlights | Taça de Portugal: Sporting CP 4-0 UD Serra".

Regras (nada se estima):
  * só jogos que começaram há mais de 100 minutos e há menos de 5 dias, e só
    textos publicados depois do início do jogo;
  * só textos com o Sporting, o adversário e um resultado junto do nome do
    adversário; fora as outras modalidades e os escalões de formação;
  * a ordem do resultado tem de estar escrita ("Sporting CP 4-0 UD Serra",
    "Sporting-União da Serra, 4-0") ou o texto tem de dizer quem ganhou
    ("vitória do Sporting ... (4-0)"); senão o texto não conta;
  * um resultado só fica com DUAS fontes diferentes a dar o mesmo e nenhum
    outro resultado com duas fontes.
"""
import json
import re
import time
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

CANAL_SPORTING = "UCnJj6L93JX3Jrhzv81ayywA"      # youtube.com/@SportingCP (Sporting Clube de Portugal)
URL_YOUTUBE = "https://www.youtube.com/feeds/videos.xml?channel_id=%s"
NOME_YOUTUBE = "Sporting CP (YouTube)"
MIN_DEPOIS = timedelta(minutes=100)
MAX_DEPOIS = timedelta(days=5)

GENERICAS = {"sporting", "clube", "club", "futebol", "football", "fc", "cf", "sc", "cd", "gd", "ud", "ad", "sl",
             "ac", "uniao", "uniao", "de", "da", "do", "dos", "das", "e", "the", "cp", "sad", "fk", "sk", "as",
             "ss", "afc", "united", "city", "real", "sport", "atletico", "desportivo", "associacao", "grupo"}
NOSSOS = r"(?:sporting|leoes|scp)"
OUTRAS = re.compile(r"\b(futsal|andebol|hoquei|basquet\w*|volei\w*|feminin\w*|femin|sub[- ]?\d\d|juniores|juvenis|"
                    r"iniciados|equipa b|sporting b|atletismo|ciclismo|natacao|rugby|bilhar|tenis de mesa|"
                    r"women|u\d\d)\b", re.I)
RESULTADO = re.compile(r"(?<![\d:/.,])(\d{1,2})\s*[-–]\s*(\d{1,2})(?![\d/%]|:\d)")   # "20:30" não; "2-1:" sim
GANHOU = re.compile(NOSSOS + r"\W+(?:\w+\W+){0,6}?(?:venc(?!id)|bate\b|bateu|bater\b|golei|derrot(?!ad)|"
                    r"elimin(?!ad)|triunf|garant|carimb|segue\b|seguiu|apur|passa\b|passou)|"
                    r"(?:vitori|triunf|goleada)\w*\s+(?:\w+\s+){0,2}?(?:do|dos|de)\s+" + NOSSOS)
PERDEU = re.compile(NOSSOS + r"\W+(?:\w+\W+){0,5}?(?:perd|cai\b|caiu|tropec|derrotad|eliminad|afastad|vencid)|"
                    r"(?:derrota|desaire)\w*\s+(?:\w+\s+){0,2}?(?:do|dos|de)\s+" + NOSSOS)


def normal(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"\s+", " ", s).strip()


def palavras_do_nome(nome):
    """As palavras que identificam um adversário: "União da Serra" → serra;
    "UD Serra" também tem serra. Se só sobrarem genéricas, fica o nome todo."""
    ps = [p for p in re.findall(r"[a-z0-9]+", normal(nome)) if p not in GENERICAS and len(p) >= 3]
    return ps or [normal(nome)]


def _tem(palavras, texto):
    return any(re.search(r"\b%s\b" % re.escape(p), texto) for p in palavras)


def _perto(palavras, texto, ini, fim, raio=70):
    return _tem(palavras, texto[max(0, ini - raio):fim + raio])


def ler_texto(texto, adversario, sporting_casa):
    """(golos_casa, golos_fora) ou None. Conservador: em dúvida, None."""
    t = normal(texto)
    adv = palavras_do_nome(adversario)
    if OUTRAS.search(t) or not re.search(r"\b" + NOSSOS + r"\b", t) or not _tem(adv, t):
        return None
    marcas = [m for m in RESULTADO.finditer(t) if _perto(adv, t, m.start(), m.end())]
    valores = {(int(m.group(1)), int(m.group(2))) for m in marcas}
    if len(valores) != 1:
        return None
    m = marcas[0]
    a, b = int(m.group(1)), int(m.group(2))
    antes, depois = t[max(0, m.start() - 45):m.start()], t[m.end():m.end() + 45]
    nos = None                       # golos do Sporting
    # 1. "Sporting CP 4-0 UD Serra" / "FC Porto 1-2 Sporting CP"
    if re.search(r"\b" + NOSSOS + r"(?: cp)?\s*$", antes) and _tem(adv, depois[:30]):
        nos = a
    elif _tem(adv, antes[-30:]) and re.match(r"\s*(?:sporting|scp)\b", depois):
        nos = b
    # 2. "Sporting-União da Serra, 4-0" / "Porto-Sporting (2-1)"
    if nos is None:
        par = re.search(r"\b" + NOSSOS + r"(?: cp)?\s*[-–]\s*([a-z .]+?)[,:(\s]*$", antes)
        par2 = re.search(r"([a-z .]+?)\s*[-–]\s*" + NOSSOS + r"(?: cp)?[,:(\s]*$", antes)
        if par and _tem(adv, par.group(1)):
            nos = a
        elif par2 and _tem(adv, par2.group(1)):
            nos = b
    # 3. o texto diz quem ganhou: "vitória do Sporting frente ao União da Serra (4-0)"
    if nos is None:
        if a == b:
            nos = a
        else:
            ganhou, perdeu = bool(GANHOU.search(t)), bool(PERDEU.search(t))
            if ganhou == perdeu:
                return None
            nos = max(a, b) if ganhou else min(a, b)
    deles = b if nos == a else a
    return (nos, deles) if sporting_casa else (deles, nos)


def resultados(jogos, itens, agora=None):
    """jogos: [{data (datetime), casa, fora, ...}] por fechar; itens: [{texto,
    fonte, titulo, link, data (datetime)}]. Devolve os jogos com resultado
    confirmado por duas fontes: [{jogo, casa, fora, fontes:[...]}]."""
    agora = agora or datetime.now(timezone.utc)
    saida = []
    for j in jogos:
        if not (MIN_DEPOIS <= agora - j["data"] <= MAX_DEPOIS):
            continue
        sporting_casa = normal(j["casa"]).startswith("sporting")
        adversario = j["fora"] if sporting_casa else j["casa"]
        votos = {}
        for it in itens:
            if not it.get("data") or it["data"] < j["data"]:
                continue
            r = ler_texto(it["texto"], adversario, sporting_casa)
            if r:
                votos.setdefault(r, {}).setdefault(it["fonte"].strip().lower(), it)
        bons = [(r, fontes) for r, fontes in votos.items() if len(fontes) >= 2]
        if len(bons) == 1:
            r, fontes = bons[0]
            saida.append({"jogo": j, "casa": r[0], "fora": r[1],
                          "fontes": [{"jornal": f["fonte"], "titulo": f["titulo"], "url": f["link"]}
                                     for f in fontes.values()]})
    return saida


# ---------------------------------------------------------------------------
# leitura das fontes (com rede)
# ---------------------------------------------------------------------------
def _data(texto):
    try:
        d = datetime.fromisoformat(str(texto).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def itens_noticias():
    import _noticias
    corpo, _ = _noticias.recolher()
    lista = json.loads(corpo.decode("utf-8")).get("noticias") or []
    return [{"texto": "%s. %s" % (n.get("titulo") or "", n.get("resumo") or ""), "fonte": n.get("fonte") or "?",
             "titulo": n.get("titulo"), "link": n.get("link"), "data": _data(n.get("data"))} for n in lista]


def itens_youtube(abrir=None):
    pedido = urllib.request.Request(URL_YOUTUBE % CANAL_SPORTING, headers={"User-Agent": "SportingAoMinuto/1.0"})
    with (abrir or urllib.request.urlopen)(pedido, timeout=5) as r:
        raiz = ET.fromstring(r.read())
    ns = {"a": "http://www.w3.org/2005/Atom"}
    saida = []
    for e in raiz.findall("a:entry", ns):
        titulo = (e.findtext("a:title", "", ns) or "").strip()
        link = e.find("a:link", ns)
        url = link.get("href") if link is not None else ""
        # só os resumos e pós-jogos da equipa principal ("Highlights | Taça…: A 4-0 B")
        if not re.match(r"(highlights|resumo|pos-jogo|pós-jogo)\s*\|", titulo, re.I) or not url.startswith("https://"):
            continue
        saida.append({"texto": titulo, "fonte": NOME_YOUTUBE, "titulo": titulo, "link": url,
                      "data": _data(e.findtext("a:published", "", ns))})
    return saida


def jogos_por_fechar(ler=None):
    import _calendario
    jogos = []
    for j in (ler or _calendario.ler_jogos)():
        d = _data(j.get("data"))
        if d and j.get("golos_casa") is None:
            jogos.append({**j, "data": d})
    return jogos


_CACHE = {"t": 0.0, "dados": []}


def obter(validade=300):
    """Resultados confirmados dos jogos por fechar (guardados `validade` s).
    Sem jogos por fechar no período, não se lê nada (caminho rápido)."""
    if time.time() - _CACHE["t"] < validade:
        return _CACHE["dados"]
    agora = datetime.now(timezone.utc)
    dados = []
    try:
        jogos = [j for j in jogos_por_fechar() if MIN_DEPOIS <= agora - j["data"] <= MAX_DEPOIS]
        if jogos:
            itens = []
            for fonte in (itens_noticias, itens_youtube):
                try:
                    itens += fonte()
                except Exception:
                    pass
            dados = resultados(jogos, itens, agora)
    except Exception:
        dados = _CACHE["dados"]
    _CACHE.update(t=time.time(), dados=dados)
    return dados


def dia_lisboa(d):
    """Dia do jogo em Lisboa (hora de verão da UE entre o último domingo de
    março e o último de outubro)."""
    def ultimo_domingo(ano, mes):
        x = datetime(ano, mes + 1, 1, tzinfo=timezone.utc) - timedelta(days=1)
        return x - timedelta(days=(x.weekday() + 1) % 7)
    verao = ultimo_domingo(d.year, 3).replace(hour=1) <= d < ultimo_domingo(d.year, 10).replace(hour=1)
    return (d + timedelta(hours=1 if verao else 0)).strftime("%Y-%m-%d")


def como_factos(confirmados):
    """No formato de dados/jogos_noticias.json, para passar pelas mesmas regras
    de api/_factos.py."""
    saida = []
    for c in confirmados:
        j = c["jogo"]
        fontes = {"r%d" % i: f for i, f in enumerate(c["fontes"])}
        saida.append({"data": dia_lisboa(j["data"]), "casa": j["casa"], "fora": j["fora"],
                      "competicao": j.get("competicao"), "fase": j.get("fase"), "estado": "terminado",
                      "minuto": None, "atualizado_em": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                      "resultado": {"casa": c["casa"], "fora": c["fora"], "fontes": list(fontes)},
                      "eventos": [], "estatisticas": {"linhas": [], "notas": []}, "fontes": fontes})
    return saida
