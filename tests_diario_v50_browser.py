"""Isolated in-browser validation of V50 monthly consolidated attendance (no database writes)."""
from pathlib import Path
from playwright.sync_api import sync_playwright

here = Path(__file__).resolve().parent

def header(month, dates):
    return ''.join(f'''<th class="dc-a-day dc-consolidated-date-col" data-dc-date="{month}-{d:02d}" data-dc-month="{month}"><button class="dc-consolidated-date-head" type="button" data-preview-date="{month}-{d:02d}"><span>SEG</span><strong>{d:02d}/{month[-2:]}</strong><small>4 aulas</small></button></th>''' for d in dates)

def body_cells(name, month, dates, index):
    return ''.join(f'''<td class="dc-a-cell dc-consolidated-date-col" data-dc-date="{month}-{d:02d}" data-dc-month="{month}"><button type="button" class="dc-presence-cell dc-consolidated-cell" data-state="" data-original="" data-needs-review="false" data-incomplete="false" data-total="4" data-date="{month}-{d:02d}" data-aluno="{index}" data-student-name="{name}"><span>·</span></button></td>''' for d in dates)

month1 = list(range(1,24)); month2 = [1,2,3,4,5]
cols = header('2026-11',month2)+header('2026-12',month1)
rows=''.join(f'''<tr data-student="aluno {i}"><td class="dc-a-num">{i:02d}</td><td class="dc-a-student">Aluno {i}</td>{body_cells('Aluno '+str(i),'2026-11',month2,i)}{body_cells('Aluno '+str(i),'2026-12',month1,i)}</tr>''' for i in range(1,31))
html=f'''<!DOCTYPE html><html><head><meta charset="UTF-8"><link rel="stylesheet" href="static/css/diario-v50.css"><style>body{{margin:0;background:#f3f7fa}}.content{{max-width:1220px;margin:0 auto;padding:20px}}.dc-root{{width:100%}}.dc-attend-matrix{{width:max-content}}.dc-attend-matrix td{{height:44px}}</style></head><body><div class="content"><section class="dc-root" data-justificada="true"><div style="height:160px">Filtros de teste</div><section class="dc-attend-pane dc-consolidated-matrix-panel" id="dc-consolidated-panel"><header class="dc-matrix-head dc-consolidated-header"><div><h2>Frequência por data</h2></div><div class="dc-consolidated-month-nav"><button class="dc-icon-button" type="button" id="dc-consolidated-month-prev">‹</button><label class="dc-consolidated-month-label dc-consolidated-month-header">Mês de referência<select id="dc-consolidated-month"><option value="2026-11">Novembro 2026</option><option selected value="2026-12">Dezembro 2026</option></select></label><button class="dc-icon-button" type="button" id="dc-consolidated-month-next">›</button><span id="dc-consolidated-month-count"></span></div></header><form id="dc-consolidated-grid-form" action="/api/save"><input name="csrf_token" value="x"><input name="escola" value="1"><input name="turma" value="15"><input name="bimestre" value="4"><input name="professor_consolidada" value="11"><div class="dc-consolidated-toolbar"><label>Buscar <input id="dc-search-student" type="search"></label></div><div class="dc-consolidated-horizontal-control"><span>Datas do mês ↔</span><input id="dc-consolidated-hslider" class="dc-consolidated-hslider" type="range" min="0" max="100" value="0"></div><div class="dc-matrix-scroll dc-consolidated-scroll" tabindex="0"><table class="dc-attend-matrix dc-consolidated-attend-matrix"><thead><tr><th class="dc-a-num">Nº</th><th class="dc-a-student">Estudante</th>{cols}</tr></thead><tbody>{rows}</tbody></table></div><span id="dc-consolidated-progress"></span><span id="dc-consolidated-feedback"></span><button type="button" id="dc-consolidated-fill">Preencher vazios</button><button type="submit" id="dc-consolidated-submit" disabled>Salvar</button><div id="dc-consolidated-date-details" hidden></div></form></section><div style="height:600px">Footer</div></section></div><script src="static/js/diario-v50.js"></script></body></html>'''
fixture=here/'_v50_browser_fixture.html'
fixture.write_text(html,encoding='utf-8')
try:
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True,executable_path='/usr/bin/chromium',args=['--no-sandbox','--disable-dev-shm-usage'])
        page=browser.new_page(viewport={'width':1250,'height':820},device_scale_factor=1)
        page.set_content(html)
        # Browser sandbox blocks file://; add local assets through Playwright APIs.
        import re
        def css_tree(file, seen=None):
            seen=seen or set()
            if file in seen:return ''
            seen.add(file)
            raw=file.read_text()
            deps=re.findall(r'@import url\([\'\"]([^\'\"]+)[\'\"]\);',raw)
            for dep in deps:raw=raw.replace(f"@import url('{dep}');",css_tree(file.parent/dep,seen))
            return raw
        page.add_style_tag(content=css_tree(here/'static/css/diario-v50.css'))
        page.add_script_tag(path=str(here/'static/js/diario-v50.js'))
        page.wait_for_timeout(180)
        assert page.locator('th.dc-consolidated-date-col:visible').count()==23, 'All 23 dates must be present in December'
        assert '23 datas' in page.locator('#dc-consolidated-month-count').inner_text()
        assert page.locator('#dc-consolidated-month-next').is_disabled()
        bar=page.locator('#dc-consolidated-hslider')
        matrix=page.locator('.dc-consolidated-scroll')
        assert bar.is_visible()
        metrics=page.evaluate('''() => {const m=document.querySelector('.dc-consolidated-scroll');const b=document.querySelector('.dc-consolidated-hslider');return {sw:m.scrollWidth,cw:m.clientWidth,sh:m.scrollHeight,ch:m.clientHeight,bar:b.max,barw:b.clientWidth};}''')
        assert metrics['sw']>metrics['cw'],metrics
        assert metrics['sh']>metrics['ch'],metrics
        # Show the internal scroll behavior, not page movement.
        matrix.scroll_into_view_if_needed()
        page.evaluate('''() => { const g=document.querySelector('.dc-consolidated-scroll'); g.scrollTop=0; window.scrollTo(0,0) }''')
        rect=matrix.bounding_box()
        assert rect, 'matrix visible'
        page.mouse.move(rect['x']+min(680,rect['width']-20),min(810,rect['y']+140))
        before=page.evaluate('''() => ({inner:document.querySelector('.dc-consolidated-scroll').scrollTop,outer:window.scrollY})''')
        page.mouse.wheel(0,300)
        page.wait_for_timeout(180)
        after=page.evaluate('''() => ({inner:document.querySelector('.dc-consolidated-scroll').scrollTop,outer:window.scrollY})''')
        assert after['inner']>before['inner'],(before,after)
        assert after['outer']==before['outer'],(before,after)
        # Visible top scrollbar controls same x offset as the matrix itself.
        page.locator('#dc-consolidated-hslider').evaluate("el => {el.value='420';el.dispatchEvent(new Event('input',{bubbles:true}))}")
        page.wait_for_timeout(100)
        offsets=page.evaluate("[document.querySelector('.dc-consolidated-scroll').scrollLeft, Number(document.querySelector('#dc-consolidated-hslider').value)]")
        assert abs(offsets[0]-offsets[1])<2,offsets
        # Month controls replace old period navigation and show whole new month.
        page.locator('#dc-consolidated-month-prev').click()
        page.wait_for_timeout(100)
        assert page.locator('th.dc-consolidated-date-col:visible').count()==5
        assert '5 datas' in page.locator('#dc-consolidated-month-count').inner_text()
        assert page.locator('#dc-consolidated-month-prev').is_disabled()
        page.locator('#dc-consolidated-month-next').click()
        assert page.locator('th.dc-consolidated-date-col:visible').count()==23
        # Cell cycle, including justified absence.
        first=page.locator('button.dc-consolidated-cell:visible').first
        for state in ['P','F','J','P']:
            first.click()
            assert first.get_attribute('data-state')==state
        page.screenshot(path=str(here/'_v50_preview.png'),full_page=False)
        browser.close()
    print('V50 browser OK: all month columns, month header, bar synchronization, vertical internal wheel and cell cycle.')
finally:
    fixture.unlink(missing_ok=True)
