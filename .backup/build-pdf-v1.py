#!/usr/bin/env python3
"""Gera portfolio-soraya-oliveira.pdf a partir de index.html.

O PDF e o mesmo conteudo do site, adaptado para papel:
  - cada video vira a sua capa, clicavel, abrindo o reel no Instagram
  - as fontes do Google sao baixadas e embutidas (sem isso o PDF perde acentos)
  - a paginacao evita cortar card no meio da folha

Uso:  python3 build-pdf.py
"""

import glob
import hashlib
import os
import re
import shutil
import subprocess
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(AQUI, ".build")
FONTES = os.path.join(BUILD, "fontes")
SAIDA = os.path.join(AQUI, "portfolio-soraya-oliveira.pdf")

CSS_GOOGLE = ("https://fonts.googleapis.com/css2?family=Anton&family=Caveat:wght@600;700"
              "&family=DM+Mono:wght@400;500&family=Fraunces:ital,opsz,wght@0,9..144,600;"
              "1,9..144,500;1,9..144,600&family=Karla:wght@400;500;700&display=swap")

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"

CHROMES = [
    os.environ.get("CHROME", ""),
    # o numero da versao muda, entao procura por padrao
    *sorted(glob.glob("/opt/pw-browsers/chromium*/chrome-linux*/chrome"), reverse=True),
    "/usr/bin/chromium", "/usr/bin/chromium-browser", "/usr/bin/google-chrome",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
]


def buscar(cmd, *args):
    r = subprocess.run([cmd, *args], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"falhou: {cmd} {' '.join(args)}\n{r.stderr[:400]}")
    return r.stdout


def achar_chrome():
    for c in CHROMES:
        if c and os.path.exists(c):
            return c
    for nome in ("chromium", "chromium-browser", "google-chrome", "chrome"):
        c = shutil.which(nome)
        if c:
            return c
    raise SystemExit("Chrome/Chromium nao encontrado. Defina CHROME=/caminho/do/chrome.")


def baixar_fontes():
    """Baixa o CSS do Google e os .woff2, reescrevendo as URLs para arquivos locais."""
    os.makedirs(os.path.join(FONTES, "f"), exist_ok=True)
    css = buscar("curl", "-sS", "-A", UA, CSS_GOOGLE)
    if "@font-face" not in css:
        raise SystemExit("o CSS do Google Fonts voltou vazio — sem rede?")
    for url in sorted(set(re.findall(r"url\((https://fonts\.gstatic\.com/[^)]+)\)", css))):
        nome = hashlib.md5(url.encode()).hexdigest()[:10] + ".woff2"
        destino = os.path.join(FONTES, "f", nome)
        if not os.path.exists(destino):
            buscar("curl", "-sS", "-A", UA, "-o", destino, url)
        # o caminho e relativo ao proprio CSS, que fica em .build/fontes/
        css = css.replace(url, "f/" + nome)
    with open(os.path.join(FONTES, "fontes.css"), "w", encoding="utf-8") as f:
        f.write(css)


def virar_capa(m):
    """<video> vira a capa clicavel que abre o reel."""
    tag = m.group(0)
    capa = re.search(r'poster="([^"]+)"', tag)
    rotulo = re.search(r'aria-label="([^"]+)"', tag)
    if not capa:
        return ""
    alt = rotulo.group(1) if rotulo else "Video UGC"
    return f'<img class="capa" src="{capa.group(1)}" alt="{alt}">'


def montar_html():
    with open(os.path.join(AQUI, "index.html"), encoding="utf-8") as f:
        s = f.read()

    s = re.sub(r'<link rel="preconnect"[^>]*>\s*', "", s)
    s = re.sub(r'<link rel="stylesheet" href="https://fonts\.googleapis\.com[^"]*">',
               '<link rel="stylesheet" href=".build/fontes/fontes.css">', s)

    s = re.sub(r"<video\b[^>]*>\s*</video>", virar_capa, s, flags=re.S)
    s = re.sub(r"<script\b[^>]*>.*?</script>", "", s, flags=re.S)
    s = re.sub(r'<button class="play".*?</button>', "", s, flags=re.S)
    # rodape da secao de videos: no papel nao ha play
    s = re.sub(r'<p class="reel-foot">.*?</p>', "", s, flags=re.S)
    # cada capa abre o reel: o link ja existe na legenda do clipe
    s = envolver_capas(s)
    # as fotos da galeria ficam no site no arquivo original, em resolucao
    # cheia; no papel elas sao impressas num quadrinho de ~3 cm, entao o PDF
    # leva uma copia do tamanho certo — mesma aparencia, arquivo tres vezes
    # menor para a marca baixar
    s = aliviar_imagens(s)

    with open(os.path.join(AQUI, "print.css"), encoding="utf-8") as f:
        s = s.replace("</body>", "<style>\n" + f.read() + "\n</style>\n</body>")

    # fica na pasta do portfolio (e nao em .build) para que os caminhos
    # relativos das imagens — soraya.jpg, *-capa.jpg — continuem valendo
    caminho = os.path.join(AQUI, ".print.html")
    with open(caminho, "w", encoding="utf-8") as f:
        f.write(s)
    return caminho


def envolver_capas(s):
    """Usa o link do Instagram da legenda para tornar a capa clicavel."""
    def por_clipe(m):
        bloco = m.group(0)
        link = re.search(r'<a class="clip-link" href="([^"]+)"', bloco)
        if not link:
            return bloco
        return re.sub(r'<img class="capa"([^>]*)>',
                      lambda i: f'<a class="shot" href="{link.group(1)}" target="_blank" '
                                f'rel="noopener"><img class="capa"{i.group(1)}></a>',
                      bloco)
    # o figure pode trazer um id (ancora de uma marca da faixa), entao o
    # padrao precisa aceitar atributos depois da classe
    return re.sub(r'<figure class="clip"[^>]*>.*?</figure>', por_clipe, s, flags=re.S)


# a A4 tem 794px de largura. Medindo o HTML de impressao, a polaroid da
# capa sai com 294px e cada foto da galeria com 105px; cerca de tres vezes
# isso ja cobre os 300dpi da impressao, e o resto so engorda o arquivo
LARGURA_PRINT = 900
LARGURA_GALERIA = 420


def aliviar_imagens(s):
    """Troca as imagens grandes por copias do tamanho em que serao impressas."""
    try:
        from PIL import Image
    except ImportError:
        print("   (Pillow nao instalado: as imagens vao em tamanho cheio)")
        return s

    saida = os.path.join(BUILD, "img")
    os.makedirs(saida, exist_ok=True)

    galeria = re.search(r'<div class="galeria">.*?</div>\s*</section>', s, flags=re.S)
    faixa = (galeria.start(), galeria.end()) if galeria else (-1, -1)

    def por_imagem(m):
        largura = LARGURA_GALERIA if faixa[0] <= m.start() < faixa[1] else LARGURA_PRINT
        src = m.group(1)
        if src.startswith(("http:", "https:", "data:")):
            return m.group(0)

        origem = os.path.join(AQUI, src)
        if not os.path.exists(origem):
            return m.group(0)

        # o que pesa no PDF nao e o arquivo e sim o numero de pixels: o
        # Chrome descompacta tudo antes de embutir
        with Image.open(origem) as medir:
            if medir.width <= largura:
                return m.group(0)

        nome = re.sub(r"[^A-Za-z0-9_.-]", "_", src).rsplit(".", 1)[0] + "-%d.jpg" % largura
        destino = os.path.join(saida, nome)

        if not os.path.exists(destino) or os.path.getmtime(destino) < os.path.getmtime(origem):
            im = Image.open(origem)
            # o perfil de cor vai junto: sem ele as fotos HDR do celular
            # saem com as cores trocadas
            icc = im.info.get("icc_profile")
            im = im.convert("RGB")
            if im.width > largura:
                altura = round(im.height * largura / im.width)
                im = im.resize((largura, altura), Image.LANCZOS)
            im.save(destino, quality=90, optimize=True, progressive=True,
                    **({"icc_profile": icc} if icc else {}))

        return m.group(0).replace('src="%s"' % src, 'src=".build/img/%s"' % nome)

    return re.sub(r'<img\b[^>]*\bsrc="([^"]+)"[^>]*>', por_imagem, s)


def main():
    os.makedirs(BUILD, exist_ok=True)
    print("1/3 fontes...")
    baixar_fontes()
    print("2/3 html de impressao...")
    pagina = montar_html()
    print("3/3 pdf...")
    subprocess.run([achar_chrome(), "--headless", "--disable-gpu", "--no-sandbox",
                    "--no-pdf-header-footer", "--run-all-compositor-stages-before-draw",
                    "--virtual-time-budget=8000", f"--print-to-pdf={SAIDA}", pagina],
                   cwd=AQUI, capture_output=True, text=True)
    if not os.path.exists(SAIDA):
        raise SystemExit("o Chrome nao gerou o PDF")
    print(f"pronto: {SAIDA} ({os.path.getsize(SAIDA)//1024} KB)")


if __name__ == "__main__":
    sys.exit(main())
