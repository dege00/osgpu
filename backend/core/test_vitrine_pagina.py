"""Vitrine, etapa 2: página pública feita pelo Django e link de prévia."""
import re
import time
from decimal import Decimal
from html import unescape
from pathlib import Path
from unittest import mock, skipUnless
from urllib.parse import parse_qs, urlsplit

from django.conf import settings
from django.test import SimpleTestCase, override_settings

from .apelidos import APELIDOS_RESERVADOS, erro_apelido
from .funcoes import MODELOS
from .models import Cliente, Loja, Peca, ProdutoVitrine, Servico, TemaLoja, Usuario, Vitrine
from .test_planos_travas import SENHA
from .test_vitrine import BaseVitrine
from .vitrine import gerar_token_previa
from .vitrine_pagina import _escapar_css

APELIDOS_JS = Path(settings.BASE_DIR).parent / "frontend" / "src" / "utils" / "apelidos.js"


@override_settings(FRONTEND_URL="", VITRINE_URL_BASE="https://vitrine.test")
class BasePagina(BaseVitrine):
    def setUp(self):
        super().setUp()
        for plano, loja in self.lojas.items():
            loja.slug, loja.telefone = f"loja-{plano}", "(86) 99999-0000"
            loja.save()
            Vitrine.objects.create(loja=loja, publicada=True)
        self.loja = self.lojas["basico"]

    def configurar(self, **campos):
        Vitrine.objects.filter(loja=self.loja).update(**campos)

    def abrir(self, apelido="loja-basico", **kw):
        r = self.client.get(f"/vitrine/{apelido}/", **kw)
        r.html = r.content.decode()
        return r

    def produto(self, nome="Capinha", **campos):
        return ProdutoVitrine.objects.create(loja=self.loja, nome=nome, **campos)

    def mensagens(self, html):
        """Textos dos links wa.me, na ordem da página (o primeiro é o botão do topo)."""
        links = [urlsplit(unescape(u)) for u in re.findall(r'href="(https://wa\.me/[^"]+)"', html)]
        self.assertEqual({u.path for u in links}, {"/5586999990000"})
        return [parse_qs(u.query)["text"][0] for u in links]

    def assert_estado(self, r, texto, status=200, noindex=True, cache="no-cache"):
        self.assertEqual(r.status_code, status)
        self.assertEqual(r["Content-Type"], "text/html; charset=utf-8")
        self.assertIn(texto, r.html)
        self.assertEqual('content="noindex"' in r.html, noindex)
        self.assertEqual(r["Cache-Control"], cache)


class EstadosTest(BasePagina):
    def test_loja_nao_encontrada(self):
        for apelido in ("naoexiste", "jo%C3%A3o", "a.b", "x%00y", "a%20b", "-x"):
            with self.subTest(apelido=apelido):
                r = self.abrir(apelido)
                self.assert_estado(r, "Loja não encontrada", status=404)
                self.assertIn('href="https://dukon.tech"', r.html)
        self.assertEqual(self.client.get("/vitrine/").status_code, 404)

    def test_indisponivel_por_plano_ou_por_nao_publicada(self):
        self.configurar(publicada=False)
        Vitrine.objects.filter(loja=self.lojas["completo"]).delete()  # nunca configurou
        self.produto("Item secreto")
        for plano in ("gratis", "basico", "completo"):
            with self.subTest(plano=plano):
                r = self.abrir(f"loja-{plano}")
                self.assert_estado(r, "Catálogo indisponível no momento")
                self.assertIn(f"Loja {plano}", r.html)
                self.assertEqual(len(self.mensagens(r.html)), 1)
                self.assertNotIn("Item secreto", r.html)
        Loja.objects.update(telefone="123")
        r = self.abrir()
        self.assert_estado(r, "Catálogo indisponível no momento")
        self.assertNotIn("wa.me", r.html)

    def test_publicada(self):
        self.configurar(sobre="Centro, das 8h às 18h")
        self.produto(foto="vitrine/x/y.webp", descricao="De silicone", destaque=True, categoria="Capas")
        Servico.objects.create(loja=self.loja, nome="Limpeza", preco=0, na_vitrine=True)
        r = self.abrir()
        self.assert_estado(r, "Capinha", noindex=False, cache="public, max-age=60")
        for texto in ("Loja basico", "Centro, das 8h às 18h", "De silicone", "Destaque", "Limpeza", "Serviços", "Consulte",
                      'src="http://testserver/media/vitrine/x/y.webp" alt="" loading="lazy"',
                      "Preços podem mudar. Confirme pelo WhatsApp.", "Catálogo feito com"):
            self.assertIn(texto, r.html)
        self.assertNotIn("Prévia", r.html)
        self.assertEqual(len(self.mensagens(r.html)), 3)

    def test_publicada_sem_whatsapp_valido(self):
        self.produto()
        Loja.objects.filter(pk=self.loja.pk).update(telefone="")
        r = self.abrir()
        self.assert_estado(r, "Capinha", noindex=False, cache="public, max-age=60")
        self.assertIn("Contato indisponível", r.html)
        self.assertNotIn("wa.me", r.html)

    def test_catalogo_vazio(self):
        self.assertIn("O catálogo ainda não tem itens", self.abrir().html)

    def test_maiusculas_redirecionam(self):
        for endereco, destino in (("LOJA-Basico/", "../loja-basico/"), ("LOJA-BASICO/?previa=x:y", "../loja-basico/?previa=x:y")):
            r = self.client.get(f"/vitrine/{endereco}")
            self.assertEqual((r.status_code, r["Location"]), (301, destino))
        r = self.client.get("/vitrine/LOJA-Basico/", follow=True)  # o navegador resolve o endereço relativo
        self.assertEqual((r.status_code, r.request["PATH_INFO"]), (200, "/vitrine/loja-basico/"))

    def test_qualquer_accept_e_head(self):
        for accept in ("image/png", "application/json", "coisa/estranha;q=x", ""):
            self.assertEqual(self.abrir(HTTP_ACCEPT=accept).status_code, 200)
        self.assertEqual(self.client.head("/vitrine/loja-basico/").status_code, 200)
        self.assertEqual(self.client.post("/vitrine/loja-basico/").status_code, 405)


class PreviaTest(BasePagina):
    def setUp(self):
        super().setUp()
        self.configurar(publicada=False)
        self.produto()

    def previa(self, token, apelido="loja-basico"):
        return self.abrir(apelido, data={"previa": token})

    def test_link_do_endpoint_mostra_a_nao_publicada(self):
        self.entrar("basico")
        r = self.client.get("/api/vitrine/previa/")
        self.assertEqual((r.status_code, r.data["validade_minutos"]), (200, 30))
        self.client.force_authenticate(user=None)
        pagina = self.client.get(r.data["link"])
        pagina.html = pagina.content.decode()
        self.assert_estado(pagina, "Prévia: só você está vendo", cache="no-store")
        self.assertIn("Capinha", pagina.html)

    def test_token_vencido_errado_ou_de_outra_loja_nao_vale(self):
        token, agora = gerar_token_previa(self.loja), time.time()
        with mock.patch("django.core.signing.time.time", return_value=agora + 29 * 60):
            self.assertIn("Capinha", self.previa(token).html)
        with mock.patch("django.core.signing.time.time", return_value=agora + 31 * 60):
            self.assert_estado(self.previa(token), "Catálogo indisponível")
        for ruim in (gerar_token_previa(self.lojas["completo"]), "lixo", token + "x", "", "é:\0:x"):
            with self.subTest(token=ruim):
                self.assert_estado(self.previa(ruim), "Catálogo indisponível")
        # Publicada com token inválido: página normal.
        self.configurar(publicada=True)
        self.assert_estado(self.previa("lixo"), "Capinha", noindex=False, cache="public, max-age=60")

    def test_gratis_com_token_continua_indisponivel(self):
        self.assert_estado(self.previa(gerar_token_previa(self.lojas["gratis"]), "loja-gratis"), "Catálogo indisponível")

    def test_permissao_do_endpoint(self):
        url = "/api/vitrine/previa/"
        self.assertEqual(self.client.get(url).status_code, 401)
        self.entrar("gratis")
        self.assert_plano(self.client.get(url))
        atendente = Usuario.objects.create_user("atend", password=SENHA, loja=self.lojas["completo"], cargo="atendente",
                                                funcoes=MODELOS["atendente"])
        self.client.force_authenticate(user=atendente)
        self.assertEqual(self.client.get(url).status_code, 403)
        Loja.objects.filter(pk=self.loja.pk).update(slug=None)
        self.entrar("basico")
        self.assert_code(self.client.get(url), 400, "sem_apelido")


class ConteudoTest(BasePagina):
    def test_texto_do_lojista_aparece_escapado(self):
        ruim = "<script>alert(1)</script>"
        Loja.objects.filter(pk=self.loja.pk).update(nome=ruim)
        self.configurar(sobre=f'"{ruim}', saudacao=ruim)
        self.produto(ruim, descricao=ruim, categoria=ruim, mensagem=ruim)
        html = self.abrir().html
        self.assertNotIn(ruim, html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html)
        self.assertEqual(html.count("<script"), 1)  # só o da própria página
        self.assertIn('content="&quot;&lt;script', html)

    def test_corte_depois_de_baixar_de_plano(self):
        loja = self.lojas["completo"]
        self.produtos(loja, 40, com_foto=40)
        self.assertEqual(self.abrir("loja-completo").html.count("<li "), 40)
        Loja.objects.filter(pk=loja.pk).update(plano="basico")
        html = self.abrir("loja-completo").html
        self.assertEqual((html.count("<li "), html.count('<img class="foto"')), (30, 20))
        self.assertNotIn("Produto 030", html)

    def test_mensagens_do_whatsapp(self):
        self.produto("A & B #1", preco=Decimal("1234.56"))
        self.produto("B", mensagem="Quero este:")
        self.produto("C", esgotado=True, mensagem="Quero este:")
        html = self.abrir().html
        self.assertEqual(self.mensagens(html), [
            "Olá! Vi o catálogo da Loja basico.",
            "Olá! Vi no catálogo da Loja basico: A & B #1 – R$ 1.234,56",
            "Quero este: B – Consulte",
            "Olá! Vi no catálogo: C. Está esgotado, tem previsão de chegar?",
        ])
        self.assertIn('<p class="preco">R$ 1.234,56</p>', html)
        self.assertIn(">Esgotado<", html)
        self.assertEqual(html.count('target="_blank" rel="noopener"'), 4)
        self.configurar(saudacao="Oi, tudo bem?")
        self.assertEqual(self.mensagens(self.abrir().html)[:2],
                         ["Oi, tudo bem?", "Oi, tudo bem? A & B #1 – R$ 1.234,56"])

    def test_nao_vaza_dados_internos(self):
        Loja.objects.filter(pk=self.loja.pk).update(documento="12345678000199", endereco="Rua Secreta, 123")
        Usuario.objects.filter(loja=self.loja).update(email="dono@segredo.test", first_name="Fulano")
        Cliente.objects.create(loja=self.loja, nome="Cliente Sigiloso", telefone="86977776666")
        Peca.objects.create(loja=self.loja, nome="Peça Interna", custo=Decimal("43.21"), preco=90, quantidade=765432)
        Servico.objects.create(loja=self.loja, nome="Serviço interno")
        ProdutoVitrine.objects.create(pk=918273, loja=self.loja, nome="Visível")
        self.produto("Produto oculto", mostrar=False)
        ProdutoVitrine.objects.create(loja=self.lojas["completo"], nome="De outra loja")
        html = self.abrir().html
        self.assertIn("Visível", html)
        for segredo in ("12345678000199", "Rua Secreta", "segredo.test", "Fulano", "admin_basico", "Sigiloso", "86977776666",
                        "Peça Interna", "43,21", "43.21", "765432", "Serviço interno", "Produto oculto", "De outra loja",
                        "918273", "99999-0000"):
            with self.subTest(segredo=segredo):
                self.assertNotIn(segredo, html)
        # O número só existe dentro dos links wa.me.
        self.assertNotIn("86999990000", re.sub(r'href="https://wa\.me/[^"]+"', "", html))

    def test_foto_enviada_nao_expoe_o_id_da_loja(self):
        produto = self.produto()
        self.entrar("basico")
        foto = self.enviar_foto(produto).data["foto"]
        self.assertNotIn(f"/{self.loja.pk}/", foto)
        self.assertIn(f"http://testserver{foto}", self.abrir().html)

    def test_open_graph(self):
        html = self.abrir().html
        for campo, valor in (("title", "Loja basico"), ("description", "Produtos e serviços"),
                             ("url", "https://vitrine.test/loja-basico")):
            self.assertIn(f'<meta property="og:{campo}" content="{valor}">', html)
        self.assertNotIn("og:image", html)
        self.assertIn(">LB</div>", html)  # sem logo: iniciais
        Loja.objects.filter(pk=self.loja.pk).update(logo="logos/a.png")
        self.configurar(sobre="Rua A, 10")
        with override_settings(FRONTEND_URL="https://osgpu.test"):
            r = self.abrir()
        self.assertIn('<meta property="og:image" content="https://osgpu.test/media/logos/a.png">', r.html)
        self.assertIn('<meta property="og:description" content="Rua A, 10">', r.html)
        self.assertIn("img-src 'self' https://osgpu.test;", r["Content-Security-Policy"])

    def test_csp_com_nonce_novo_a_cada_resposta(self):
        self.produto()
        nonces = set()
        for _ in range(2):
            r = self.abrir()
            nonce = re.search(r"script-src 'nonce-([^']+)'", r["Content-Security-Policy"])[1]
            self.assertIn("default-src 'none'", r["Content-Security-Policy"])
            self.assertIn(f'<script nonce="{nonce}">', r.html)
            self.assertIn(f'<style nonce="{nonce}">', r.html)
            self.assertNotRegex(r.html, r'\s(style|on\w+)="')
            self.assertNotRegex(r.html, r'(<link[^>]+stylesheet|<script[^>]+src=)')
            nonces.add(nonce)
        self.assertEqual(len(nonces), 2)

    def test_cores_da_loja(self):
        tema = TemaLoja.objects.create(loja=self.loja, cor_menu="#FFFFFF", cor_destaque="#20A060")
        html = self.abrir().html
        self.assertIn("--topo:#FFFFFF;--sobre-topo:#111111;--destaque:#20A060", html)
        TemaLoja.objects.filter(pk=tema.pk).update(cor_destaque="}b{x:y", cor_menu="")
        self.assertIn("--topo:#13201C;--sobre-topo:#FFFFFF;--destaque:#1F6F54", self.abrir().html)


class AparenciaPaginaTest(BasePagina):
    CAPA = "vitrine/0123456789abcdef/a.webp"
    FUNDO = ('.topo{background-image:linear-gradient(rgba(0,0,0,.55),rgba(0,0,0,.65)),'
             'url("http://testserver/media/vitrine/0123456789abcdef/a.webp");')

    def setUp(self):
        super().setUp()
        self.loja = self.lojas["completo"]

    def abrir(self, apelido="loja-completo", **kw):
        return super().abrir(apelido, **kw)

    def topo(self, html):
        """(regras do topo no CSS, HTML do topo)"""
        return (re.search(r"^\.topo\{.*?(?=^h1\{)", html, re.S | re.M)[0], re.search(r"<header.*?</header>", html, re.S)[0])

    def test_sem_capa_e_sem_cor_o_topo_e_o_de_antes(self):
        css, html = self.topo(self.abrir().html)
        # Copiado da versão anterior à personalização.
        self.assertEqual(css, """.topo{background:var(--topo);color:var(--sobre-topo);padding:1.75rem 1rem 1.5rem;text-align:center}
.logo{display:block;width:88px;height:88px;margin:0 auto .75rem;border-radius:50%;object-fit:contain;background:#fff;
border:3px solid #fff}
.iniciais{display:flex;align-items:center;justify-content:center;background:var(--destaque);color:var(--sobre-destaque);
font-size:1.9rem;font-weight:700}
""")
        self.assertIn("""<header class="topo">
  <div class="logo iniciais" aria-hidden="true">LC</div>
  <h1>Loja completo</h1>""", html)
        pagina = self.abrir().html
        self.assertIn("--topo:#13201C;--sobre-topo:#FFFFFF;--destaque:#1F6F54", pagina)
        self.assertIn('<meta name="theme-color" content="#13201C">', pagina)

    def test_cor_do_topo_vence_a_do_tema(self):
        TemaLoja.objects.create(loja=self.loja, cor_menu="#101010", cor_destaque="#20A060")
        self.configurar(cor_topo="#FFEE00")
        html = self.abrir().html
        self.assertIn("--topo:#FFEE00;--sobre-topo:#111111;--destaque:#20A060", html)
        self.assertIn('<meta name="theme-color" content="#FFEE00">', html)
        self.configurar(cor_topo="")
        self.assertIn("--topo:#101010;--sobre-topo:#FFFFFF", self.abrir().html)

    def test_cor_invalida_nunca_aparece_no_html(self):
        self.entrar("completo")
        for cor in ("javascript:alert(1)", "url(x)", "#GGG", "cor solta"):
            with self.subTest(cor=cor):
                self.assertEqual(self.config(cor_topo=cor).status_code, 400)
                self.assertNotIn(cor, self.abrir().html)
        for cor in ("url(x)", "#GGG", "}b{x:y", "red"):  # gravada direto no banco, sem passar pela API
            with self.subTest(banco=cor):
                self.configurar(cor_topo=cor)
                html = self.abrir().html
                self.assertIn("--topo:#13201C;", html)
                self.assertNotIn(cor, html)

    def test_capa_no_style_com_camada_escura_e_csp(self):
        self.configurar(capa=self.CAPA, cor_topo="#FFFFFF")
        r = self.abrir()
        estilo = re.search(r'<style nonce="([^"]+)">(.*?)</style>', r.html, re.S)
        self.assertIn(self.FUNDO, estilo[2])
        self.assertIn("background-size:cover;background-position:center", estilo[2])
        self.assertIn("--topo:#FFFFFF;--sobre-topo:#FFFFFF", estilo[2])  # sobre a camada escura, texto branco
        self.assertEqual(r.html.count("a.webp"), 1)
        self.assertNotRegex(r.html, r'\sstyle="')
        csp = r["Content-Security-Policy"]
        self.assertIn(f"style-src 'nonce-{estilo[1]}'; img-src 'self' http://testserver;", csp)
        self.assertNotIn("unsafe", csp)

    def test_url_da_capa_escapada_para_css(self):
        self.assertEqual(_escapar_css("http://a.test:8000/media/x-1_2~.webp"), "http://a.test:8000/media/x-1_2~.webp")
        self.assertEqual(_escapar_css('a")}<\\\n&'), r"a\22 \29 \7d \3c \5c \a \26 ")
        self.configurar(capa='vitrine/x")}</style><script>.webp')
        html = self.abrir().html
        self.assertEqual((html.count("</style>"), html.count("<script>")), (1, 0))

    def test_logo_sem_circulo_e_fundo_branco_opcional(self):
        Loja.objects.filter(pk=self.loja.pk).update(logo="logos/a.png")
        for ligado in (False, True, False):
            with self.subTest(ligado=ligado):
                self.configurar(logo_fundo_branco=ligado)
                css, html = self.topo(self.abrir().html)
                self.assertIn('<img class="logo" src="http://testserver/media/logos/a.png"', html)
                self.assertIn("height:110px", css)
                self.assertIn("object-fit:contain", css)
                self.assertNotIn("border-radius:50%", css)
                self.assertEqual(".logo{padding:10px;border-radius:16px;background:#fff}" in css, ligado)
                self.assertEqual("#fff" in css, ligado)

    def test_mesmo_topo_nos_tres_estados(self):
        self.configurar(capa=self.CAPA, cor_topo="#AA0011", logo_fundo_branco=True)
        Loja.objects.filter(pk=self.loja.pk).update(logo="logos/a.png")
        catalogo = self.abrir().html
        self.configurar(publicada=False)
        indisponivel, previa = self.abrir().html, self.abrir(data={"previa": gerar_token_previa(self.loja)}).html
        self.assertIn("Catálogo indisponível", indisponivel)
        self.assertIn("Prévia: só você", previa)
        for html in (indisponivel, previa):
            self.assertIn(self.FUNDO, html)
            self.assertIn('<meta name="theme-color" content="#AA0011">', html)
            self.assertEqual(self.topo(html)[0], self.topo(catalogo)[0])

    def test_basico_barrado_continua_com_o_topo_padrao(self):
        antes = self.topo(self.abrir("loja-basico").html)
        self.entrar("basico")
        for r in (self.config(cor_topo="#AA0011"), self.config(logo_fundo_branco=True), self.enviar_capa()):
            self.assert_plano(r)
        html = self.abrir("loja-basico").html
        self.assertEqual(self.topo(html), antes)
        self.assertNotIn("#AA0011", html)

    def test_cair_para_o_basico_mantem_o_visual(self):
        self.configurar(capa=self.CAPA, cor_topo="#AA0011")
        antes = self.topo(self.abrir().html)
        Loja.objects.filter(pk=self.loja.pk).update(plano="basico")
        html = self.abrir().html
        self.assertEqual(self.topo(html), antes)
        self.assertIn("--topo:#AA0011;", html)

    def test_capa_enviada_aparece_na_pagina(self):
        self.entrar("completo")
        capa = self.enviar_capa().data["capa"]
        self.assertIn(f'url("http://testserver{capa}")', self.abrir().html)


class ApelidoReservadoTest(SimpleTestCase):
    def test_vitrine_e_reservado(self):
        self.assertIn("reservado", erro_apelido("vitrine"))

    @skipUnless(APELIDOS_JS.exists(), "sem a pasta frontend (container do backend)")
    def test_mesma_lista_no_frontend(self):
        lista = re.search(r"APELIDOS_RESERVADOS = \[(.*?)\]", APELIDOS_JS.read_text(encoding="utf-8"), re.S)[1]
        self.assertEqual(tuple(re.findall(r"'([^']+)'", lista)), APELIDOS_RESERVADOS)
