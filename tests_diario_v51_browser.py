"""Isolated in-browser validation of V51 monthly consolidated attendance (no database writes)."""
from pathlib import Path
from playwright.sync_api import sync_playwright

here = Path(__file__).resolve().parent

def header(month, dates):
    return ''.join(f'''<th class="dc-a-day dc-consolidated-date-col" data-dc-date="{month}-{d:02d}" data-dc-month="{month}"><button class="dc-consolidated-date-head" type="button" data-preview-date="{month}-{d:02d}"><span>SEG</span><strong>{d:02d}</strong><small>4a</small></button></th>''' for d in dates)

def body_cells(name, month, dates, index):
    return ''.join(f'''<td class="dc-a-cell dc-consolidated-date-col" data-dc-date="{month}-{d:02d}" data-dc-month="{month}"><button type="button" class="dc-presence-cell dc-consolidated-cell" data-state="" data-original="" data-needs-review="false" data-incomplete="false" data-total="4" data-date="{month}-{d:02d}" data-aluno="{index}" data-student-name="{name}"><span>·</span></button></td>''' for d in dates)

month1 = list(range(1,24)); month2 = [1,2,3,4,5]
cols = header('2026-11',month2)+header('2026-12',month1)
rows=''.join(f'''<tr data-student="aluno {i}"><td class="dc-a-num">{i:02d}</td><td class="dc-a-student">Aluno {i}</td>{body_cells('Aluno '+str(i),'2026-11',month2,i)}{body_cells('Aluno '+str(i),'2026-12',month1,i)}</tr>''' for i in range(1,31))
html=f'''<!DOCTYPE html><html><head><meta charset="UTF-8"><link rel="stylesheet" href="static/css/diario-v51.css"><style>body{{margin:0;background:#f3f7fa}}.content{{max-width:1300px;margin:0 auto;padding:20px}}.dc-root{{width:100%}}.dc-attend-matrix td{{height:44px}}</style></head><body><div class="content"><section class="dc-root" data-justificada="true"><div style="height:160px">Filtros de teste</div><section class="dc-attend-pane dc-consolidated-matrix-panel" id="dc-consolidated-panel"><header class="dc-matrix-head dc-consolidated-header"><div><h2>Frequência por data</h2></div><div class="dc-consolidated-month-nav"><button class="dc-icon-button" type="button" id="dc-consolidated-month-prev">‹</button><label class="dc-consolidated-month-label dc-consolidated-month-header">Mês de referência<select id="dc-consolidated-month"><option value="2026-11">Novembro 2026</option><option selected value="2026-12">Dezembro 2026</option></select></label><button class="dc-icon-button" type="button" id="dc-consolidated-month-next">›</button><span id="dc-consolidated-month-count"></span></div></header><form id="dc-consolidated-grid-form" action="/api/save"><input name="csrf_token" value="x"><input name="escola" value="1"><input name="turma" value="15"><input name="bimestre" value="4"><input name="professor_consolidada" value="11"><div class="dc-consolidated-toolbar"><label>Buscar <input id="dc-search-student" type="search"></label></div><div class="dc-matrix-scroll dc-consolidated-scroll" tabindex="0"><table class="dc-attend-matrix dc-consolidated-attend-matrix"><thead><tr><th class="dc-a-num">Nº</th><th class="dc-a-student">Estudante</th>{cols}</tr></thead><tbody>{rows}</tbody></table></div><span id="dc-consolidated-progress"></span><span id="dc-consolidated-feedback"></span><button type="button" id="dc-consolidated-fill">Preencher vazios</button><button type="submit" id="dc-consolidated-submit" disabled>Salvar</button><div id="dc-consolidated-date-details" hidden></div></form></section><div style="height:600px">Footer</div></section></div><script src="static/js/diario-v51.js"></script></body></html>'''
fixture=here/'_v51_browser_fixture.html'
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
        page.add_style_tag(content=css_tree(here/'static/css/diario-v51.css'))
        page.add_script_tag(path=str(here/'static/js/diario-v51.js'))
        page.wait_for_timeout(180)
        assert page.locator('th.dc-consolidated-date-col:visible').count()==23, 'All 23 dates must be present in December'
        assert '23 datas' in page.locator('#dc-consolidated-month-count').inner_text()
        assert page.locator('#dc-consolidated-month-next').is_disabled()
        # The full month fits horizontally; the 30 students remain in the page flow.
        matrix=page.locator('.dc-consolidated-scroll')
        metrics=page.evaluate("""() => {
          const m=document.querySelector('.dc-consolidated-scroll');
          const t=document.querySelector('.dc-consolidated-attend-matrix');
          return {sw:m.scrollWidth,cw:m.clientWidth,sh:m.scrollHeight,ch:m.clientHeight,
                  tw:t.getBoundingClientRect().width,mw:m.getBoundingClientRect().width,
                  mode:getComputedStyle(m).overflowY,rows:t.querySelectorAll('tbody tr').length};
        }""")
        print('V51 browser metrics',metrics)
        assert metrics['sw']<=metrics['cw']+2,metrics
        assert metrics['tw']<=metrics['mw']+2,metrics
        assert metrics['sh']<=metrics['ch']+2,metrics
        assert metrics['rows']==30,metrics
        assert metrics['mode']=='visible',metrics
        page.evaluate('window.scrollTo(0,0)')
        rect=matrix.bounding_box()
        assert rect
        page.mouse.move(rect['x']+min(680,rect['width']-20),rect['y']+115)
        before=page.evaluate('window.scrollY')
        page.mouse.wheel(0,330)
        page.wait_for_timeout(200)
        after=page.evaluate('window.scrollY')
        assert after>before,(before,after)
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
        page.screenshot(path=str(here/'_v51_preview.png'),full_page=False)
        browser.close()
    print('V51 browser OK: full month fits; students expanded; page scroll works; month navigation and cycle work.')
finally:
    fixture.unlink(missing_ok=True)
