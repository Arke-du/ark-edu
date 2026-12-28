"""Teste de interface local V49 sem executar o servidor nem escrever no banco."""
from pathlib import Path
from playwright.sync_api import sync_playwright

here=Path(__file__).resolve().parent
cols=''.join(f'<th class="dc-consolidated-date-col" data-dc-date="2026-12-{d:02}" data-dc-month="2026-12"><button type="button" data-preview-date="2026-12-{d:02}">Dia {d}</button></th>' for d in range(1,11))
cells=''.join(f'<td class="dc-consolidated-date-col" data-dc-date="2026-12-{d:02}" data-dc-month="2026-12"><button type="button" class="dc-presence-cell dc-consolidated-cell" data-state="" data-original="" data-incomplete="false" data-needs-review="false" data-total="2" data-date="2026-12-{d:02}" data-aluno="500" data-student-name="Teste"><span>·</span></button></td>' for d in range(1,11))
html=f'''<!DOCTYPE html><html><body style="min-height:2500px"><section class="dc-root" data-justificada="true">
<form id="dc-consolidated-grid-form" action="/api/save"><input name="csrf_token" value="t"><input name="escola" value="1"><input name="turma" value="100"><input name="bimestre" value="4"><input name="professor_consolidada" value="5">
<select id="dc-consolidated-month"><option value="2026-12">Dezembro de 2026</option></select>
<span id="dc-consolidated-month-count"></span><span id="dc-consolidated-progress"></span><span id="dc-consolidated-feedback"></span>
<button id="dc-consolidated-fill" type="button">Preencher vazios</button><button id="dc-consolidated-submit" type="submit" disabled>Salvar</button>
<div id="dc-consolidated-panel"><div class="dc-consolidated-scroll" style="overflow-x:auto;width:500px;max-height:none;"><table><thead><tr><th>Nome</th>{cols}</tr></thead><tbody><tr data-student="teste"><td>Teste</td>{cells}</tr></tbody></table></div></div>
<div id="dc-consolidated-date-details" hidden></div></form></section></body></html>'''
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True, executable_path='/usr/bin/chromium',args=['--no-sandbox','--disable-dev-shm-usage'])
    page=browser.new_page(viewport={'width':1280,'height':800})
    page.set_content(html)
    page.evaluate('''window.fetch=async()=>({ok:true,status:200,json:async()=>({ok:true,aulas:[{disciplina:"Matemática",periodo:1},{disciplina:"História",periodo:2}],disciplinas:2,alteradas:1,datas:1})})''')
    page.add_script_tag(path=str(here/'static/js/diario-v49.js'))
    assert page.locator('th.dc-consolidated-date-col:visible').count()==10,'mês deve exibir todas as dez datas e não apenas oito'
    assert '10 datas' in page.locator('#dc-consolidated-month-count').inner_text()
    cell=page.locator('button.dc-consolidated-cell').first
    for expected in ['P','F','J','P']:
        cell.click()
        assert cell.get_attribute('data-state')==expected,(expected,cell.get_attribute('data-state'))
    assert page.locator('#dc-consolidated-submit').is_enabled()
    # Um clique abre a pequena janela e lista as aulas sem mudar de rota.
    page.locator('button[data-preview-date]').first.click()
    page.wait_for_function("document.getElementById('dc-consolidated-date-details').textContent.includes('Matemática')")
    pop=page.locator('#dc-consolidated-date-details')
    assert pop.is_visible()
    assert 'História' in pop.inner_text()
    page.locator('.dc-date-popover-close').click()
    assert not pop.is_visible()
    # Célula antiga parcialmente preenchida tem clique normal P -> F, sem marcador extra.
    cell.evaluate("el=>{el.dataset.original='P';el.dataset.state='P';el.dataset.incomplete='true';el.querySelector('span').textContent='✓'}")
    cell.click()
    assert cell.get_attribute('data-state')=='F'
    # A roda do mouse sobre a grade deve rolar verticalmente o documento.
    page.evaluate('window.scrollTo(0,0)')
    page.locator('.dc-consolidated-scroll').scroll_into_view_if_needed()
    page.mouse.move(400,150)
    old=page.evaluate('window.scrollY')
    page.mouse.wheel(0,260)
    page.wait_for_timeout(120)
    assert page.evaluate('window.scrollY')>old,'a roda sobre a grade deve rolar a página'
    browser.close()
print('V49 OK: mês inteiro, ciclo P→F→J, popover e rolagem vertical.')
