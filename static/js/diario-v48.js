/* Plataforma Educacional V47 — frequência escolhida nos filtros e datas geradas; navegação assíncrona e persistência de lançamentos de classe.
   Os valores são validados novamente pelo servidor; jamais confiar apenas no JS. */
(() => {
  'use strict';
  let transition = null;
  let saveChain = Promise.resolve();
  const scheduled = new Map();
  let pendingCount = 0;
  let hadError = false;
  let consolidatedDirty = false;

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
    if (consolidatedDirty && !window.confirm('Há frequências consolidadas não salvas. Deseja descartá-las?')) return;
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
      consolidatedDirty = false;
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
    const form=byId('dc-consolidated-grid-form');
    if(!panel || !form)return;
    const month=byId('dc-consolidated-month');
    const headers=[...form.querySelectorAll('th[data-dc-date]')];
    const cells=[...form.querySelectorAll('button.dc-consolidated-cell')];
    const columns=[...form.querySelectorAll('.dc-consolidated-date-col')];
    const preview=byId('dc-consolidated-date-details');
    const feedback=byId('dc-consolidated-feedback');
    const progress=byId('dc-consolidated-progress');
    const submit=byId('dc-consolidated-submit');
    const range=byId('dc-consolidated-range');
    const prev=byId('dc-consolidated-prev');
    const next=byId('dc-consolidated-next');
    const allowJustified=root()?.dataset.justificada==='true';
    const cycle=allowJustified?['','P','F','J']:['','P','F'];
    const symbols={P:'✓',F:'F',J:'FJ',M:'!','':'·'};
    const descriptions={P:'Presente',F:'Falta',J:'Falta justificada',M:'Divergente entre disciplinas','':'Sem registro'};
    const pageSize=8;
    let first=0;
    let busy=false;
    const dirty=()=>cells.filter(c=>c.dataset.state!==c.dataset.original||c.dataset.forceSync==='true');
    function renderCell(btn) {
      const state=btn.dataset.state;
      btn.querySelector('span').textContent=symbols[state]??'·';
      const partial=btn.dataset.partial==='true' && state===btn.dataset.original && btn.dataset.forceSync!=='true';
      btn.classList.toggle('is-mixed',state==='M');
      btn.classList.toggle('is-partial',partial);
      btn.classList.toggle('is-changed',state!==btn.dataset.original||btn.dataset.forceSync==='true');
      const info=partial?` · PARCIAL: ${btn.dataset.registered} de ${btn.dataset.total} aulas registradas. Clique para completar as aulas vazias.`:'';
      btn.title=`${descriptions[state]||'Sem registro'}${info} · ${btn.dataset.date.split('-').reverse().join('/')} · Todas as aulas da data`;
      btn.setAttribute('aria-label',`${btn.dataset.date.split('-').reverse().join('/')} — ${descriptions[state]||'Sem registro'}${info}`);
    }
    function updateCount() {
      const n=dirty().length;
      consolidatedDirty=!!n;
      progress.textContent=n?`${n} marcação${n===1?'':'ões'} pendente${n===1?'':'s'}`:'Nenhuma alteração pendente';
      submit.disabled=busy||!n;
      if(!n && !busy) feedback.textContent='';
    }
    function state(btn,val){
      btn.dataset.state=val;
      btn.dataset.forceSync='false';
      renderCell(btn);
      updateCount();
    }
    function currentHeaders(){return headers.filter(h=>h.dataset.dcMonth===month.value);}
    function showPage(startIndex=0){
      const selected=currentHeaders();
      const max=Math.max(0,selected.length-pageSize);
      first=Math.max(0,Math.min(startIndex,max));
      // Não descarta alterações em outras páginas: apenas esconde as colunas.
      const shown=new Set(selected.slice(first,first+pageSize).map(h=>h.dataset.dcDate));
      columns.forEach(col=>{col.hidden=!shown.has(col.dataset.dcDate);});
      prev.disabled=first===0;
      next.disabled=first+pageSize>=selected.length;
      const visible=selected.filter(h=>shown.has(h.dataset.dcDate));
      const left=visible[0]?.dataset.dcDate||'';
      const right=visible[visible.length-1]?.dataset.dcDate||'';
      range.textContent=left ? `${left.slice(8,10)}/${left.slice(5,7)} — ${right.slice(8,10)}/${right.slice(5,7)} · ${selected.length} datas no mês` : 'Nenhuma data neste mês';
    }
    month?.addEventListener('change',()=>showPage(0));
    prev?.addEventListener('click',()=>showPage(first-pageSize));
    next?.addEventListener('click',()=>showPage(first+pageSize));
    cells.forEach(btn=>{
      renderCell(btn);
      btn.addEventListener('click',()=>{
        if(busy)return;
        const previous=btn.dataset.state;
        // Parcial não é divergência: primeiro clique mantém o estado e
        // solicita completar somente os períodos ainda não registrados.
        if(btn.dataset.partial==='true' && previous===btn.dataset.original && btn.dataset.forceSync!=='true'){
          btn.dataset.forceSync='true';
          renderCell(btn);
          updateCount();
          return;
        }
        // Divergência real continua exigindo escolha explícita e confirmação.
        const nextState=previous==='M'?'P':cycle[(cycle.indexOf(previous)+1)%cycle.length];
        state(btn,nextState);
      });
    });
    byId('dc-consolidated-fill')?.addEventListener('click',()=>{
      if(busy)return;
      let changed=0;
      for(const btn of cells) {
        if(!btn.closest('td')?.hidden && btn.dataset.state==='') { state(btn,'P'); changed++; }
      }
      if(changed) feedback.textContent=`${changed} campo(s) vazio(s) preenchidos nesta página. Clique em Salvar frequência.`;
    });
    const initialDate=new URLSearchParams(location.search).get('data_consolidada');
    const visibleMonth=currentHeaders();
    const index=visibleMonth.findIndex(h=>h.dataset.dcDate===initialDate);
    showPage(index>=0?Math.floor(index/pageSize)*pageSize:Math.max(0,visibleMonth.length-pageSize));

    // A data no cabeçalho permite conferir, sem navegar, quais aulas receberão
    // a mesma presença. O servidor revalida os vínculos no momento do salvamento.
    let requestId=0;
    form.querySelectorAll('[data-preview-date]').forEach(button=>button.addEventListener('click',async()=>{
      const id=++requestId;
      const data=button.dataset.previewDate;
      const params=new URLSearchParams({escola:form.elements.namedItem('escola').value,
        turma:form.elements.namedItem('turma').value,
        bimestre:form.elements.namedItem('bimestre').value,
        modo_frequencia:'consolidada',professor_consolidada:form.elements.namedItem('professor_consolidada').value,
        data_consolidada:data,tipo:'frequencia'});
      preview.hidden=false;
      preview.textContent='Consultando as aulas dessa data…';
      try {
        const response=await fetch('/diario-experimental/api/frequencia-consolidada/previa?'+params,{credentials:'same-origin',headers:{Accept:'application/json'}});
        const result=await response.json();
        if(id!==requestId)return;
        if(!response.ok||!result.ok)throw new Error(result.erro||'Não foi possível consultar as aulas.');
        preview.replaceChildren();
        const title=document.createElement('strong');
        title.textContent=`${data.split('-').reverse().join('/')} · ${result.aulas.length} aulas em ${result.disciplinas} disciplina(s)`;
        const list=document.createElement('ul');
        for(const aula of result.aulas){const li=document.createElement('li');li.textContent=`${aula.disciplina} — ${aula.periodo}º período`;list.append(li);}
        preview.append(title,list);
      } catch(error){if(id===requestId)preview.textContent=error.message;}
    }));
    async function save(overwrite=false){
      const changes=dirty().map(btn=>({data:btn.dataset.date,aluno:btn.dataset.aluno,valor:btn.dataset.state}));
      if(!changes.length)return;
      busy=true;updateCount();feedback.textContent='Salvando frequência…';
      const payload=new FormData(form);
      payload.set('alteracoes_json',JSON.stringify(changes));
      payload.set('sobrescrever_consolidada',overwrite?'1':'0');
      try {
        const response=await fetch(form.action,{method:'POST',body:payload,credentials:'same-origin',headers:{Accept:'application/json'}});
        let result={};
        try {result=await response.json();}catch(_err){}
        if(response.status===409 && result.conflito && !overwrite){
          busy=false;updateCount();
          feedback.textContent='Há frequências diferentes entre disciplinas.';
          if(confirm('Algumas aulas já têm frequência diferente. Deseja substituir apenas as marcações alteradas, em todas as disciplinas desse professor nas datas selecionadas?'))return save(true);
          return;
        }
        if(!response.ok||!result.ok)throw new Error(result.erro||`Erro HTTP ${response.status}.`);
        for(const btn of dirty()) {
          btn.dataset.original=btn.dataset.state;
          btn.dataset.partial='false';
          btn.dataset.forceSync='false';
          btn.dataset.registered=btn.dataset.total;
          renderCell(btn);
        }
        feedback.textContent=`✓ ${result.alteradas} marcações salvas em ${result.datas} data(s) e ${result.aulas} aula(s).`;
      } catch(error){feedback.textContent=`Não foi possível salvar: ${error.message}`;}
      finally {busy=false;updateCount();}
    }
    form.addEventListener('submit',ev=>{ev.preventDefault();if(!busy)save(false);});
    updateCount();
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
    if(scheduled.size||pendingCount||consolidatedDirty){ev.preventDefault();ev.returnValue='';}
  });
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',boot);else boot();
})();
