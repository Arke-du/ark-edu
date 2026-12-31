/* Plataforma Educacional V46 — frequência escolhida nos filtros e datas geradas; navegação assíncrona e persistência de lançamentos de classe.
   Os valores são validados novamente pelo servidor; jamais confiar apenas no JS. */
(() => {
  'use strict';
  let transition = null;
  let saveChain = Promise.resolve();
  const scheduled = new Map();
  let pendingCount = 0;
  let hadError = false;

  const root = () => document.querySelector('.dc-root');
  const byId = id => document.getElementById(id);
  const query = (name) => root()?.querySelector(`[name="${name}"]`)?.value || '';
  const csrf = () => document.querySelector('.dc-root input[name="csrf_token"]')?.value || '';
  const formatNumber = v => v === null || v === undefined ? '—' : Number(v).toLocaleString('pt-BR', {minimumFractionDigits:1, maximumFractionDigits:2});

  function status(text, mode='') {
    const el = byId('dc-autosave-status');
    if (el) {
      el.textContent = text;
      el.dataset.state = mode;
    }
  }
  function applyProgress(summary) {
    if (!summary) return;
    const percent = byId('dc-progress-percent'), pend = byId('dc-progress-pending'), track = byId('dc-progress-track'), detail = byId('dc-progress-description');
    if (percent) percent.textContent = `${summary.percentual}% concluído`;
    if (pend) {
      pend.textContent = `${summary.pendentes} pendência${summary.pendentes === 1 ? '' : 's'}`;
      pend.classList.toggle('dc-pending', !!summary.pendentes);
      pend.classList.toggle('dc-complete', !summary.pendentes);
    }
    if (track) { track.setAttribute('aria-valuenow', summary.percentual); track.querySelector('span').style.width = summary.percentual + '%'; }
    if (detail) detail.textContent = `${summary.preenchidos} de ${summary.total} ${summary.unidade} preenchidas` + (summary.aulas ? ` · ${summary.aulas} aulas previstas` : '');
  }

  function enqueue(fn) {
    pendingCount++;
    status('Salvando alterações…', 'saving');
    const task = saveChain.then(fn, fn);
    saveChain = task.catch(() => {}).finally(() => {
      pendingCount--;
      if (!pendingCount && !scheduled.size && !hadError) status('✓ Salvo automaticamente', 'saved');
    });
    return task;
  }
  function schedule(el, fn, delay=550) {
    const previous = scheduled.get(el);
    if (previous) clearTimeout(previous.timer);
    const timer = setTimeout(() => { scheduled.delete(el); enqueue(fn); }, delay);
    scheduled.set(el, {fn, timer});
    status('Alterações aguardando gravação…', 'waiting');
  }
  function flush(el) {
    const entry = scheduled.get(el);
    if (entry) {
      clearTimeout(entry.timer); scheduled.delete(el); enqueue(entry.fn);
    }
  }
  async function drain() {
    for (const el of [...scheduled.keys()]) flush(el);
    await saveChain;
    if (hadError) {
      // Em caso de erro real, não descartar silenciosamente os textos digitados.
      status('Erro ao salvar. Confira os lançamentos antes de sair.', 'error');
      return false;
    }
    return true;
  }
  async function post(url, payload) {
    const data = new FormData();
    for (const [key,value] of Object.entries(payload)) data.append(key, String(value));
    const response = await fetch(url, {method:'POST', body:data, credentials:'same-origin', headers:{Accept:'application/json'}});
    if (!response.ok) throw new Error(`Não foi possível salvar (HTTP ${response.status}). Verifique o prazo e tente novamente.`);
    const result = await response.json();
    if (!result.ok) throw new Error('O servidor não confirmou a gravação.');
    return result;
  }
  function scope() {
    const r = root();
    return {
      csrf_token: csrf(),
      escola: r?.querySelector('#dc-grades [name="escola"]')?.value || query('escola'),
      ano: r?.querySelector('#dc-grades [name="ano"]')?.value || query('ano'),
      turma: r?.querySelector('#dc-grades [name="turma"]')?.value || query('turma'),
      componente: r?.querySelector('#dc-grades [name="componente"]')?.value || query('componente'),
      bimestre: r?.querySelector('input[name="bimestre"]')?.value || r?.dataset.bimestre || '',
      modo_frequencia: r?.querySelector('#dc-mode-filter')?.value || 'disciplina',
    };
  }

  async function saveGrade(field) {
    const original = field.dataset.persisted ?? '';
    const value = field.value.trim();
    const targetSelect = field.dataset.avaliacao==='0' ? root()?.querySelector(`.dc-recovery-target[data-aluno="${field.dataset.aluno}"]`) : null;
    const target = targetSelect?.value || '';
    if (value === original && (!targetSelect || target === (targetSelect.dataset.persisted||''))) return;
    if (targetSelect && value && !target) {
      hadError=true; targetSelect.classList.add('dc-save-error');
      status('Escolha qual avaliação será substituída antes de informar a recuperação.','error');
      return;
    }
    if (targetSelect) targetSelect.classList.remove('dc-save-error');
    const normalized = value.replace(',', '.');
    const max = Number(root()?.dataset.notaMaxima || '10');
    if (value && (!/^\d{1,3}(?:[.,]\d{1,2})?$/.test(value) || Number(normalized) < 0 || Number(normalized) > max)) {
      hadError = true; field.classList.add('dc-save-error');
      status(`Nota inválida: utilize um valor de 0 a ${max}.`, 'error');
      return;
    }
    field.classList.remove('dc-save-error');
    const requestValue = value;
    try {
      const result = await post('/diario-experimental/api/salvar-nota', {...scope(), aluno:field.dataset.aluno, avaliacao:field.dataset.avaliacao, valor:requestValue, substituir:target});
      field.dataset.persisted = requestValue;
      if (targetSelect) targetSelect.dataset.persisted = target;
      field.classList.add('dc-saved-flash');
      setTimeout(() => field.classList.remove('dc-saved-flash'), 900);
      const aid = field.dataset.aluno;
      const avg = root()?.querySelector(`.dc-average[data-aluno="${aid}"]`);
      const state = root()?.querySelector(`.dc-row-state[data-aluno="${aid}"]`);
      if (avg) {
        avg.textContent = result.media===null && result.previa!==null ? formatNumber(result.previa) + '*' : formatNumber(result.media);
        avg.title = result.substituida ? `Recuperação substituiu N${result.substituida}; nota original preservada.` :
                    (result.completa ? 'Resultado da fórmula cadastrada' : result.previa!==null ? 'Prévia pela fórmula com lacunas iguais a 0; não é média final' : 'Aguardando as notas exigidas pela fórmula');
        avg.classList.toggle('is-partial',result.media===null && result.previa!==null);
      }
      if (state) {
        state.textContent = result.situacao;
        state.classList.toggle('ok', result.situacao==='Aprovado');
        state.classList.toggle('dc-failed', result.situacao==='Reprovado');
        state.classList.toggle('partial', result.situacao==='Pendente');
      }
      applyProgress(result.resumo);
      hadError = false;
    } catch (error) {
      hadError = true;
      field.classList.add('dc-save-error');
      status(error.message || 'Erro de conexão. Tente novamente.', 'error');
    }
  }
  async function saveContent(field) {
    const value = field.value;
    if (value === field.dataset.persisted) return;
    try {
      const result = await post('/diario-experimental/api/salvar-conteudo', {...scope(), chave:field.dataset.lesson, texto:value});
      field.dataset.persisted = value;
      const line = field.closest('.dc-content-line');
      if (line) {
        line.dataset.pending = result.preenchido ? 'false' : 'true';
        line.querySelector('.dc-content-line-status').textContent = result.preenchido ? 'Registrado' : 'Pendente';
      }
      applyProgress(result.resumo);
      hadError = false;
    } catch(error) {
      hadError = true;
      const line = field.closest('.dc-content-line');
      if (line) line.querySelector('.dc-content-line-status').textContent = 'Erro ao salvar';
      status(error.message || 'Não foi possível salvar o conteúdo.', 'error');
    }
  }

  async function load(url, push=true) {
    if (transition) return transition;
    transition = (async () => {
      if (!(await drain())) return;
      const target = typeof url === 'string' ? url : url.href;
      const response = await fetch(target, {credentials:'same-origin',headers:{'X-Requested-With':'XMLHttpRequest'}});
      if (!response.ok) throw new Error('Não foi possível atualizar os filtros.');
      const html = await response.text();
      const doc = new DOMParser().parseFromString(html, 'text/html');
      const incoming = doc.querySelector('.dc-root');
      if (!incoming) { window.location.assign(response.url); return; }
      const current = root();
      if (!current) { window.location.assign(response.url); return; }
      current.replaceWith(document.importNode(incoming,true));
      if (push) history.pushState({diario:true},'',response.url);
      document.title = doc.title || document.title;
      hadError = false;
      boot();
    })().catch(err => {status(err.message, 'error');}).finally(() => {transition=null;});
    return transition;
  }

  function initFilters() {
    const form = byId('dc-filter');
    if (!form) return;
    const cascade = [...form.querySelectorAll('select[data-cascade]')];
    const mode = form.querySelector('#dc-mode-filter');
    const teacher = form.querySelector('#dc-professor-filter');
    function filteredParams(changed=null) {
      const args=new URLSearchParams();
      for(const name of ['escola','turma']) {
        const field=form.elements.namedItem(name);
        if(field?.value) args.set(name,field.value);
        if(changed==='escola' && name==='escola')break;
      }
      if(form.elements.namedItem('tipo')?.value)args.set('tipo',form.elements.namedItem('tipo').value);
      if(form.elements.namedItem('bimestre')?.value)args.set('bimestre',form.elements.namedItem('bimestre').value);
      if(mode)args.set('modo_frequencia',mode.value);
      if(changed!=='escola' && changed!=='turma') {
        if(mode?.value==='consolidada') {
          if(changed!=='modo_frequencia' && teacher?.value)args.set('professor_consolidada',teacher.value);
          if(!teacher && form.elements.namedItem('professor_consolidada')?.value)args.set('professor_consolidada',form.elements.namedItem('professor_consolidada').value);
        } else {
          if(form.elements.namedItem('componente')?.value)args.set('componente',form.elements.namedItem('componente').value);
        }
      }
      return args;
    }
    const navigate=(changed=null)=>load(form.action.split('?')[0]+'?'+filteredParams(changed).toString());
    cascade.forEach(el=>el.addEventListener('change',()=>navigate(el.name)));
    mode?.addEventListener('change',()=>navigate('modo_frequencia'));
    teacher?.addEventListener('change',()=>navigate('professor_consolidada'));
    form.addEventListener('submit',ev=>{ev.preventDefault();navigate();});
  }
  function initLinks() {
    root()?.querySelector('[data-dc-month]')?.addEventListener('change',ev=>{
      const target=new URL(location.href);
      target.searchParams.set('mes',ev.target.value);
      target.searchParams.delete('semana');
      target.searchParams.delete('chave');
      target.searchParams.delete('data');
      load(target.pathname+target.search);
    });
    root()?.querySelectorAll('a[data-dc-ajax]').forEach(link => {
      link.addEventListener('click', ev => {
        if (ev.ctrlKey || ev.metaKey || ev.shiftKey || ev.altKey || ev.button !== 0) return;
        ev.preventDefault(); load(link.href);
      });
    });
    // Seletor de bimestres atualiza o Diário sem recarregar todo o navegador.
    root()?.querySelectorAll('.dc-bi-chip').forEach(link => {
      link.addEventListener('click', ev => {if (ev.button===0 && !ev.ctrlKey && !ev.metaKey) {ev.preventDefault(); load(link.href);}});
    });
  }
  async function saveGradeBatch(fields) {
    if (!(await drain())) return;
    const items = fields.map(el => ({aluno:el.dataset.aluno, avaliacao:el.dataset.avaliacao, valor:el.value.trim(),
      substituir:el.dataset.avaliacao==='0'?root()?.querySelector(`.dc-recovery-target[data-aluno="${el.dataset.aluno}"]`)?.value||'':''}));
    try {
      const result = await enqueue(() => post('/diario-experimental/api/salvar-notas-lote', {
        ...scope(), alteracoes_json:JSON.stringify(items)
      }));
      fields.forEach(el => {el.dataset.persisted=el.value.trim();el.classList.remove('dc-save-error');});
      Object.entries(result.medias).forEach(([id,average]) => {
        const a=root()?.querySelector(`.dc-average[data-aluno="${id}"]`);
        const state=root()?.querySelector(`.dc-row-state[data-aluno="${id}"]`);
        if(a){a.textContent=average===null && result.previas[id]!==null?formatNumber(result.previas[id])+'*':formatNumber(average);a.classList.toggle('is-partial',average===null && result.previas[id]!==null);a.title=result.substituidas[id]?`Recuperação substituiu N${result.substituidas[id]}; nota original preservada.`:(average===null?'Prévia pela fórmula, lacunas consideradas 0; não é média final':'Resultado da fórmula cadastrada');}
        if(state){state.textContent=result.situacoes[id];state.classList.toggle('ok',result.situacoes[id]==='Aprovado');state.classList.toggle('dc-failed',result.situacoes[id]==='Reprovado');state.classList.toggle('partial',result.situacoes[id]==='Pendente');}
      });
      applyProgress(result.resumo);
      hadError=false;status(`✓ ${result.atualizadas} nota(s) salvas automaticamente`, 'saved');
    } catch(error) {
      hadError=true;fields.forEach(el=>el.classList.add('dc-save-error'));
      status(error.message||'Erro no lançamento em lote.','error');
    }
  }
  function initGrades() {
    const form = byId('dc-grades'); if(!form)return;
    form.addEventListener('submit', ev => ev.preventDefault());
    const inputs = [...form.querySelectorAll('.dc-grade-input')];
    inputs.forEach(el => {
      el.dataset.persisted = el.value.trim();
      if (el.readOnly) return;
      el.addEventListener('input', () => schedule(el,()=>saveGrade(el)));
      el.addEventListener('blur', () => flush(el));
    });
    const max=Number(root().dataset.notaMaxima||10), qtd=Number(root().dataset.quantidadeNotas||1);
    byId('dc-bulk-notes')?.addEventListener('click',async()=>{
      const idx=Number(prompt(`Preencher campos vazios de qual avaliação? (1 a ${qtd})`));
      if(!Number.isInteger(idx)||idx<1||idx>qtd)return;
      const value=prompt(`Nota para N${idx}, de 0 a ${max}:`); if(value===null)return;
      if(!/^\d{1,3}(?:[.,]\d{1,2})?$/.test(value)||Number(value.replace(',','.'))>max){alert('Nota inválida.');return;}
      const fields=inputs.filter(x=>x.dataset.avaliacao===String(idx)&&!x.value.trim()&&!x.readOnly);
      if(!fields.length) {alert('Não há campos vazios na avaliação.');return;}
      if(!confirm(`Preencher ${fields.length} campos vazios, sem alterar notas já registradas?`))return;
      fields.forEach(x=>{x.value=value;});saveGradeBatch(fields);
    });
    form.querySelectorAll('.dc-recovery-target').forEach(select => {
      select.dataset.persisted=select.value;
      if(select.disabled)return;
      select.addEventListener('change',()=>{
        const field=form.querySelector(`.dc-recovery-input[data-aluno="${select.dataset.aluno}"]`);
        if(field && field.value.trim()) schedule(field,()=>saveGrade(field),100);
        else select.dataset.persisted=select.value;
      });
    });
  }
  function initContents() {
    root()?.querySelectorAll('.dc-content-autosave').forEach(field => {
      field.dataset.persisted = field.value;
      if (field.readOnly) return;
      field.addEventListener('input', () => schedule(field,()=>saveContent(field),700));
      field.addEventListener('blur', () => flush(field));
    });
    root()?.querySelectorAll('[data-dc-content-filter]').forEach(btn => {
      btn.addEventListener('click', () => {
        root().querySelectorAll('[data-dc-content-filter]').forEach(other=>other.classList.toggle('is-active',other===btn));
        root().querySelectorAll('.dc-content-line').forEach(line=>{line.hidden=btn.dataset.dcContentFilter==='pending'&&line.dataset.pending==='false';});
      });
    });
  }
  function initAttendance() {
    const legend={P:'Presente',F:'Falta',J:'Falta justificada','':'Sem registro'};
    const allowed = root()?.dataset.justificada==='true'?['','P','F','J']:['','P','F'];
    const cells=[...document.querySelectorAll('.dc-presence-cell:not(:disabled)')];
    const draw=(btn,value)=>{
      btn.dataset.state=value;btn.querySelector('span').textContent=({P:'✓',F:'F',J:'FJ','':'·'})[value];
      btn.title=legend[value];
    };
    cells.forEach(btn=>btn.addEventListener('click',()=>draw(btn,allowed[(allowed.indexOf(btn.dataset.state)+1)%allowed.length])));
    byId('dc-fill-present')?.addEventListener('click',()=>cells.filter(b=>!b.dataset.state).forEach(b=>draw(b,'P')));
    byId('dc-attendance-grid')?.addEventListener('submit',()=>{
      const changes={};cells.forEach(btn=>{
        if(btn.dataset.state===btn.dataset.original)return;
        if(!changes[btn.dataset.lesson])changes[btn.dataset.lesson]={};
        changes[btn.dataset.lesson][btn.dataset.aluno]=btn.dataset.state;
      });
      byId('dc-grade-json').value=JSON.stringify(changes);
    });
  }
  function initSearch() {
    const search=byId('dc-search-student');
    if(search) search.addEventListener('input',()=>{
      const phrase=search.value.trim().toLocaleLowerCase('pt-BR');
      root().querySelectorAll('tr[data-student]').forEach(row=>row.hidden=!row.dataset.student.includes(phrase));
    });
  }

  function initConsolidatedFrequency() {
    const panel=byId('dc-consolidated-panel');
    if(!panel)return;
    const form=byId('dc-consolidated-form');
    if(!form)return;
    const date=form.querySelector('[name="data_consolidada"]');
    const month=byId('dc-consolidated-month');
    const days=[...panel.querySelectorAll('[data-dc-date]')];
    const professor=form.querySelector('[name="professor_consolidada"]');
    const targets=byId('dc-consolidated-targets');
    const submit=byId('dc-consolidated-submit');
    const rows=[...form.querySelectorAll('.dc-consolidated-student[data-aluno]')];
    const progress=byId('dc-consolidated-progress');
    let previewValid=false, previewKey='', requestId=0;
    const key=()=>`${date.value}|${professor?.value||''}`;
    function updateStatus(){
      const marked=rows.filter(row=>row.dataset.state).length;
      progress.textContent=`${marked} de ${rows.length} estudantes marcados`;
      submit.disabled=!previewValid||!rows.length||marked!==rows.length;
    }
    function mark(row,val){
      row.dataset.state=val;
      row.querySelectorAll('[data-state-choice]').forEach(b=>{
        const on=b.dataset.stateChoice===val;
        b.classList.toggle('is-selected',on);b.setAttribute('aria-pressed',String(on));
      });
      updateStatus();
    }
    rows.forEach(row=>row.querySelectorAll('[data-state-choice]').forEach(button=>button.addEventListener('click',()=>mark(row,button.dataset.stateChoice===row.dataset.state?'':button.dataset.stateChoice))));
    byId('dc-consolidated-fill')?.addEventListener('click',()=>rows.forEach(row=>mark(row,'P')));
    byId('dc-consolidated-clear')?.addEventListener('click',()=>rows.forEach(row=>mark(row,'')));
    function invalidate(){
      previewValid=false;previewKey='';submit.disabled=true;
      targets.textContent='Confirme a data e o professor para consultar as aulas.';
      targets.classList.remove('is-valid');
    }
    async function preview(){
      const id=++requestId;
      invalidate();
      if(!date.value||!professor?.value){targets.textContent='Informe a data e o professor para conferir a grade.';return;}
      targets.textContent='Consultando aulas da grade...';
      const {csrf_token: _omitCsrf, ...publicScope}=scope();
      const args=new URLSearchParams({...publicScope, data_consolidada:date.value, professor_consolidada:professor.value});
      try {
        const response=await fetch(`/diario-experimental/api/frequencia-consolidada/previa?${args}`,{credentials:'same-origin',headers:{Accept:'application/json'}});
        if(id!==requestId)return;
        const result=await response.json();
        if(!response.ok||!result.ok)throw new Error(result.erro||'Nenhuma aula foi identificada para esta data.');
        targets.replaceChildren();
        const info=document.createElement('strong');
        info.textContent=`${result.aulas.length} aula(s) encontradas em ${result.disciplinas} disciplina(s)`;
        targets.append(info);
        const list=document.createElement('ul');
        for(const aula of result.aulas){const li=document.createElement('li');li.textContent=`${aula.disciplina} · ${aula.periodo}º período${aula.inicio?' · '+aula.inicio:''}`;list.append(li);}
        targets.append(list);
        previewValid=true;previewKey=key();targets.classList.add('is-valid');updateStatus();
      }catch(error){
        if(id!==requestId)return;
        targets.textContent=error.message||'Não foi possível consultar aulas. Tente novamente.';
        submit.disabled=true;
      }
    }
    function selectDate(day){
      if(day.dataset.dcDate!==date.value){
        date.value=day.dataset.dcDate;
        // Evita usar por engano as marcações feitas para outra data.
        rows.forEach(row=>mark(row,''));
      }
      days.forEach(button=>{
        const active=button===day;
        button.classList.toggle('is-selected',active);
        button.setAttribute('aria-pressed',String(active));
      });
      preview();
    }
    days.forEach(day=>day.addEventListener('click',()=>selectDate(day)));
    month?.addEventListener('change',()=>{
      days.forEach(day=>{day.hidden=day.dataset.dcMonth!==month.value;});
      const chosen=days.find(day=>day.dataset.dcDate===date.value);
      if(!chosen || chosen.hidden){
        const first=days.find(day=>!day.hidden);
        if(first) selectDate(first);
      }
    });
    // Ao abrir Consolidada, as datas e a chamada já aparecem; sem segunda aba.
    if(date.value && professor?.value)preview();
    form.addEventListener('submit',ev=>{
      if(!previewValid || key()!==previewKey || rows.some(row=>!row.dataset.state)){
        ev.preventDefault();alert('Confira as aulas e preencha a frequência de todos os estudantes.');return;
      }
      const values={};rows.forEach(row=>values[row.dataset.aluno]=row.dataset.state);
      byId('dc-consolidated-json').value=JSON.stringify(values);
      if(!confirm(`Aplicar esta chamada nas aulas de ${date.value.split('-').reverse().join('/')} do professor selecionado?`))ev.preventDefault();
    });
    updateStatus();
  }

  function boot() {
    const r=root(); if(!r)return;
    initFilters();initLinks();initGrades();initContents();initAttendance();initConsolidatedFrequency();initSearch();
    r.querySelectorAll('[data-select-all]').forEach(el=>el.addEventListener('change',()=>r.querySelectorAll(`input[name="${el.dataset.selectAll}"]:not(:disabled)`).forEach(field=>field.checked=el.checked)));
    r.querySelectorAll('[data-dc-option-search]').forEach(input=>input.addEventListener('input',()=>{
      const key=input.dataset.dcOptionSearch;
      const rows=[...r.querySelectorAll(`input[name="${key}"]`)];
      const term=input.value.trim().toLocaleLowerCase('pt-BR');
      rows.forEach(box=>{const label=box.closest('label');if(label)label.hidden=!label.textContent.toLocaleLowerCase('pt-BR').includes(term);});
    }));
    const count = byId('dc-count-grades'),formula = byId('dc-formula');
    if(count&&formula)count.addEventListener('change',()=>{
      const quantity=Number(count.value);
      if(!formula.dataset.custom && quantity>=1&&quantity<=8)formula.value=quantity===1?'N1':`(${Array.from({length:quantity},(_,i)=>`N${i+1}`).join('+')})/${quantity}`;
    });
    if(formula)formula.addEventListener('input',()=>{formula.dataset.custom='yes';});
    r.querySelectorAll('[data-dc-rule-search]').forEach(search => {
      search.addEventListener('input',() => {
        const term=search.value.trim().toLocaleLowerCase('pt-BR');
        search.closest('.dc-rule-expanded')?.querySelectorAll('[data-rule-row]').forEach(row => {
          row.hidden=!row.textContent.toLocaleLowerCase('pt-BR').includes(term);
        });
      });
    });
    r.querySelectorAll('[data-dc-confirm]').forEach(form=>form.addEventListener('submit',ev=>{
      if(!confirm(form.dataset.dcConfirm||'Confirmar esta operação?'))ev.preventDefault();
    }));
    r.querySelectorAll('[data-dc-rule-edit]').forEach(button=>button.addEventListener('click',()=>{
      const editor=r.querySelector(`[data-dc-edit-form="${button.dataset.dcRuleEdit}"]`);
      if(editor)editor.hidden=!editor.hidden;
    }));
    window.ArkDiarioConfigInit?.();
  }
  window.addEventListener('popstate',()=>{if(root())load(location.href,false);});
  window.addEventListener('beforeunload',ev=>{
    if(scheduled.size||pendingCount){ev.preventDefault();ev.returnValue='';}
  });
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',boot);else boot();
})();
