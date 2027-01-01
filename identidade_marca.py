"""Identidade visual global gerenciada exclusivamente pelo Administrador Geral.

Arquivos ficam no UPLOAD_FOLDER persistente (Render Persistent Disk); os caminhos
são registrados no SQLite da plataforma, nunca no repositório Git.
"""
from __future__ import annotations

from io import BytesIO
from contextlib import closing
from pathlib import Path
import json
import os
import secrets
import sqlite3
import uuid

from flask import abort, flash, jsonify, redirect, request, send_file, session, url_for
from PIL import Image, ImageOps, UnidentifiedImageError

CORES = {"roxo": "#140175", "laranja": "#3454D1", "verde": "#00CFFD", "ciano": "#00CFFD"}
CAMPOS = {
    "logo_plataforma": "Logo da plataforma",
    "logo_site": "Logo do site institucional",
    "icone_app": "Ícone do aplicativo",
}
LIMITE_BYTES = 5 * 1024 * 1024
LIMITE_PIXELS = 18_000_000


def init_identidade_marca(app, db_path, upload_folder):
    pasta = Path(upload_folder) / 'identidade_marca'
    pasta.mkdir(parents=True, exist_ok=True)
    static_default = Path(app.static_folder) / 'img'

    def conexao():
        db = sqlite3.connect(db_path, timeout=15)
        db.row_factory = sqlite3.Row
        return db

    # Migração aditiva: somente cria a tabela da marca, sem tocar em usuários.
    with closing(conexao()) as db:
        db.execute('''CREATE TABLE IF NOT EXISTS identidade_marca (
            tipo TEXT PRIMARY KEY, arquivo TEXT NOT NULL, atualizado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )''')
        db.commit()

    def caminho_atual(tipo):
        if tipo not in CAMPOS:
            return None
        with closing(conexao()) as db:
            registro = db.execute('SELECT arquivo FROM identidade_marca WHERE tipo=?', (tipo,)).fetchone()
        if registro:
            nome = registro['arquivo']
            # Nunca aceitar caminhos arbitrários vindos do banco.
            if nome == Path(nome).name and nome.endswith('.png'):
                caminho = pasta / nome
                if caminho.is_file():
                    return caminho
        defaults = {
            'logo_plataforma': 'plataforma-educacional-logo.png',
            'logo_site': 'plataforma-educacional-logo.png',
            'icone_app': 'plataforma-educacional-icone.png',
        }
        return static_default / defaults[tipo]

    def marca_url(tipo, size=None):
        if tipo not in CAMPOS:
            return ''
        valores = {'tipo': tipo}
        if size in (192, 512):
            valores['size'] = size
        return url_for('marca_publica', **valores)

    def csrf_marca():
        if not session.get('usuario_id') or session.get('usuario_cargo') != 'Administrador Geral':
            return ''
        if not session.get('_csrf_marca'):
            session['_csrf_marca'] = secrets.token_urlsafe(32)
        return session['_csrf_marca']

    @app.context_processor
    def contexto_marca():
        return {'marca_url': marca_url, 'csrf_marca': csrf_marca, 'cores_marca': CORES}

    @app.get('/marca/<tipo>')
    def marca_publica(tipo):
        if tipo not in CAMPOS:
            abort(404)
        caminho = caminho_atual(tipo)
        tamanho = request.args.get('size', type=int)
        if tipo == 'icone_app' and tamanho in (192, 512):
            try:
                maskable = request.args.get('maskable') == '1'
                with Image.open(caminho) as origem:
                    imagem = ImageOps.exif_transpose(origem).convert('RGBA')
                    lado = round(tamanho * .76) if maskable else tamanho
                    imagem.thumbnail((lado, lado), Image.Resampling.LANCZOS)
                    obter_paleta = app.extensions.get('tema_cores_atual')
                    cor_principal = (obter_paleta()['plataforma']['principal'] if obter_paleta else CORES['roxo'])
                    cor_rgb = tuple(int(cor_principal[i:i+2], 16) for i in (1, 3, 5))
                    canvas = Image.new('RGBA', (tamanho, tamanho), (*cor_rgb, 255) if maskable else (0, 0, 0, 0))
                    canvas.alpha_composite(imagem, ((tamanho-imagem.width)//2, (tamanho-imagem.height)//2))
                    buff = BytesIO()
                    canvas.save(buff, format='PNG', optimize=True)
                    buff.seek(0)
                resposta = send_file(buff, mimetype='image/png')
            except (OSError, ValueError):
                abort(404)
        else:
            resposta = send_file(caminho, mimetype='image/png')
        # Branding deve mudar imediatamente, mesmo após cache do navegador.
        resposta.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
        resposta.headers['X-Content-Type-Options'] = 'nosniff'
        return resposta

    @app.post('/admin/identidade-visual')
    def salvar_identidade_visual():
        if not session.get('usuario_id') or session.get('usuario_cargo') != 'Administrador Geral':
            abort(403)
        token = request.form.get('csrf_marca', '')
        esperado = session.get('_csrf_marca', '')
        if not token or not esperado or not secrets.compare_digest(token, esperado):
            abort(403)
        novos = {}
        criados = []
        try:
            # Valida todas as imagens antes de gravar no banco.
            for tipo in CAMPOS:
                arquivo = request.files.get(tipo)
                if not arquivo or not arquivo.filename:
                    continue
                if Path(arquivo.filename).suffix.lower() not in ('.png', '.jpg', '.jpeg', '.webp'):
                    raise ValueError(f'{CAMPOS[tipo]}: use PNG, JPG ou WEBP.')
                dados = arquivo.stream.read(LIMITE_BYTES + 1)
                if len(dados) > LIMITE_BYTES:
                    raise ValueError(f'{CAMPOS[tipo]}: limite de 5 MB por imagem.')
                with Image.open(BytesIO(dados)) as origem:
                    if origem.format not in ('PNG','JPEG','WEBP'):
                        raise ValueError(f'{CAMPOS[tipo]}: formato não reconhecido.')
                    if origem.width * origem.height > LIMITE_PIXELS:
                        raise ValueError(f'{CAMPOS[tipo]}: resolução muito grande.')
                    imagem = ImageOps.exif_transpose(origem)
                    imagem.load()
                    imagem.thumbnail((2600, 2600), Image.Resampling.LANCZOS)
                    if imagem.mode not in ('RGB','RGBA'):
                        imagem = imagem.convert('RGBA')
                    destino = f'{tipo}_{uuid.uuid4().hex}.png'
                    tmp = pasta / (destino + '.tmp')
                    imagem.save(tmp, format='PNG', optimize=True)
                    os.replace(tmp, pasta / destino)
                    criados.append(pasta / destino)
                    novos[tipo] = destino
            if not novos:
                raise ValueError('Selecione pelo menos uma imagem para atualizar.')
            antigos = []
            with closing(conexao()) as db:
                for tipo, nome in novos.items():
                    ant = db.execute('SELECT arquivo FROM identidade_marca WHERE tipo=?', (tipo,)).fetchone()
                    if ant:
                        antigos.append(ant['arquivo'])
                    db.execute('''INSERT INTO identidade_marca(tipo,arquivo,atualizado_em)
                        VALUES(?,?,CURRENT_TIMESTAMP) ON CONFLICT(tipo) DO UPDATE
                        SET arquivo=excluded.arquivo,atualizado_em=CURRENT_TIMESTAMP''', (tipo,nome))
                db.commit()
            # Remove versões antigas somente após commit, sem apagar padrões estáticos.
            for velho in antigos:
                if velho == Path(velho).name and velho not in novos.values():
                    try:
                        (pasta / velho).unlink(missing_ok=True)
                    except OSError:
                        app.logger.warning('Não foi possível limpar imagem anterior de marca')
            flash('Identidade visual atualizada. As alterações já aparecem nas páginas e materiais.', 'success')
        except (ValueError, UnidentifiedImageError, OSError, sqlite3.Error, Image.DecompressionBombError) as exc:
            for arquivo in criados:
                try:
                    arquivo.unlink(missing_ok=True)
                except OSError:
                    pass
            app.logger.warning('Falha ao atualizar identidade visual: %s', exc)
            flash(f'Não foi possível salvar a identidade: {exc}', 'erro')
        return redirect(url_for('meu_perfil') + '#marca-plataforma')

    # A rota de manifesto é registrada no app principal; esta função fornece o JSON.
    def manifesto():
        obter_paleta = app.extensions.get('tema_cores_atual')
        cor_principal = (obter_paleta()['plataforma']['principal'] if obter_paleta else CORES['roxo'])
        resposta = jsonify({
            'id': '/login', 'name': 'Plataforma Educacional', 'short_name': 'Plataforma',
            'description': 'Diário de Classe e Avaliações: frequência, conteúdos, notas, provas, correção e resultados escolares.',
            'lang':'pt-BR', 'start_url':'/login?origem=app', 'scope':'/',
            'display':'standalone','orientation':'any',
            'background_color':cor_principal, 'theme_color':cor_principal,
            'icons': [
                {'src':marca_url('icone_app',192),'sizes':'192x192','type':'image/png','purpose':'any'},
                {'src':marca_url('icone_app',512),'sizes':'512x512','type':'image/png','purpose':'any'},
                {'src':marca_url('icone_app',512) + '&maskable=1','sizes':'512x512','type':'image/png','purpose':'maskable'},
            ]
        })
        resposta.headers['Cache-Control'] = 'no-store'
        return resposta
    app.extensions['manifesto_identidade'] = manifesto
