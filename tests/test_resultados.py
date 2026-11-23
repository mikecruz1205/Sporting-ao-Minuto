"""Resultados lidos dos títulos (api/_resultados.py): textos reais do
Sporting–União da Serra (Taça de Portugal, 21/11/2026) e casos de dúvida."""
import os
import sys
import unittest
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "api"))
import _resultados as R  # noqa: E402

INICIO = datetime(2026, 11, 21, 18, 0, tzinfo=timezone.utc)
AGORA = datetime(2026, 11, 23, 12, 0, tzinfo=timezone.utc)
JOGO = {"data": INICIO, "casa": "Sporting CP", "fora": "União da Serra",
        "competicao": "Taça de Portugal", "fase": "4.ª eliminatória"}


def item(texto, fonte, hora=21):
    return {"texto": texto, "fonte": fonte, "titulo": texto[:60], "link": "https://exemplo.pt/" + fonte,
            "data": datetime(2026, 11, 21, hora, 30, tzinfo=timezone.utc)}


class LerTexto(unittest.TestCase):

    def test_textos_reais_do_jogo(self):
        textos = [
            "Highlights | Taça de Portugal: Sporting CP 4-0 UD Serra",
            "Nos oitavos da Taça! Sporting resolve na segunda parte e bate União da Serra (4-0). "
            "O Sporting garantiu um lugar nos oitavos de final ao vencer o União da Serra, por 4-0",
            "Noite de bis: o Sporting carimbou a passagem com uma vitória por 4-0 frente ao União da Serra",
            "Irankunda marca e Sporting de Fonseca goleia União da Serra na Taça. O Sporting venceu o União da Serra por 4-0",
        ]
        for t in textos:
            self.assertEqual(R.ler_texto(t, "União da Serra", True), (4, 0), t)

    def test_fora_de_casa_e_derrota(self):
        self.assertEqual(R.ler_texto("FC Porto 1-2 Sporting CP", "FC Porto", False), (1, 2))
        self.assertEqual(R.ler_texto("Porto-Sporting, 2-1: leões caem no Dragão", "FC Porto", False), (2, 1))
        self.assertEqual(R.ler_texto("Sporting eliminado da Taça pelo Benfica (1-2)", "Benfica", True), (1, 2))

    def test_em_duvida_nao_conta(self):
        # sem dizer quem ganhou nem a ordem
        self.assertIsNone(R.ler_texto("União da Serra e Sporting: 4-0 em Alvalade", "União da Serra", True))
        # outra modalidade
        self.assertIsNone(R.ler_texto("Futsal | Sporting CP 4-5 Benfica", "Benfica", True))
        # dois resultados diferentes junto do adversário
        self.assertIsNone(R.ler_texto("Sporting venceu o União da Serra (4-0) depois do 0-0 ao intervalo frente ao União",
                                      "União da Serra", True))


class DuasFontes(unittest.TestCase):

    def test_duas_fontes_diferentes_confirmam(self):
        itens = [item("Highlights | Taça de Portugal: Sporting CP 4-0 UD Serra", "Sporting CP (YouTube)"),
                 item("Sporting bate União da Serra (4-0) e segue na Taça", "Leonino")]
        r = R.resultados([JOGO], itens, AGORA)
        self.assertEqual([(x["casa"], x["fora"]) for x in r], [(4, 0)])
        self.assertEqual(len(r[0]["fontes"]), 2)

    def test_uma_fonte_ou_texto_antigo_nao_chega(self):
        um_jornal = [item("Sporting bate União da Serra (4-0)", "Leonino"),
                     item("Sporting goleia União da Serra por 4-0", "Leonino")]
        self.assertEqual(R.resultados([JOGO], um_jornal, AGORA), [])
        antes_do_jogo = [item("Sporting CP 4-0 UD Serra", "A", hora=10), item("Sporting CP 4-0 UD Serra", "B", hora=11)]
        self.assertEqual(R.resultados([JOGO], antes_do_jogo, AGORA), [])

    def test_conflito_entre_fontes_nao_fecha(self):
        itens = [item("Sporting CP 4-0 UD Serra", "A"), item("Sporting CP 4-0 UD Serra", "B"),
                 item("Sporting CP 3-0 UD Serra", "C"), item("Sporting CP 3-0 UD Serra", "D")]
        self.assertEqual(R.resultados([JOGO], itens, AGORA), [])

    def test_vira_facto_valido(self):
        sys.path.insert(0, os.path.dirname(R.__file__))
        import _factos
        itens = [item("Highlights | Taça de Portugal: Sporting CP 4-0 UD Serra", "Sporting CP (YouTube)"),
                 item("Sporting bate União da Serra (4-0)", "Leonino")]
        factos = _factos.validar({"jogos": R.como_factos(R.resultados([JOGO], itens, AGORA))}, AGORA)["jogos"]
        self.assertEqual(factos[0]["data"], "2026-11-21")
        self.assertEqual((factos[0]["resultado"]["casa"], factos[0]["resultado"]["fora"]), (4, 0))


if __name__ == "__main__":
    unittest.main()
