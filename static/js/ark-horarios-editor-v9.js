/* Plataforma Educacional V11 — grade semanal unificada, com visual mais claro e opção de tela ampliada. */
(() => {
'use strict';
const d = window.ARK_HORARIO_V9;
if (!d) return;
const DIAS = ['Segunda','Terça','Quarta','Quinta','Sexta'];
const TURNO_SIGLA = {Matutino:'M', Vespertino:'V', Noturno:'N', Integral:'I'};
const TURNOS_PADRAO = ['Matutino','Vespertino','Noturno','Integral'];
const $ = id => document.getElementById(id);
const esc = value => String(value ?? '').replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
const findTurma = id => d.turmas.find(t => Number(t.id) === Number(id));
const findPeriodo = id => d.periodos.find(p => Number(p.id) === Number(id));
const trim = value => String(value || '').replace(/\s+/g, ' ').trim();
const curtaTurma = name => trim(name).replace(/\b(Ano|Série|Serie)\b/giu,'').replace(/\s+/g,' ').trim().slice(0,8);
const curtoProfessor = name => trim(name).replace(/^(Prof\.?|Professor[a]?)\s*/iu,'').split(/\s+/)[0].slice(0,10) || '—';
const formatProfessorRow = name => {
  const words = trim(name).replace(/^(Prof\.?|Professor[a]?)\s*/iu,'').split(/\s+/).filter(Boolean);
  if (words.length <= 2) return words.join(' ');
  return `${words[0]} ${words[words.length-1]}`;
};
const abrev = value => {
  const name = trim(value);
  const special = {'LÍNGUA PORTUGUESA':'LP','LINGUA PORTUGUESA':'LP','MATEMÁTICA':'MAT','MATEMATICA':'MAT','EDUCAÇÃO FÍSICA':'EF','EDUCACAO FISICA':'EF','ENSINO RELIGIOSO':'ER','LÍNGUA INGLESA':'ING','LINGUA INGLESA':'ING','HISTÓRIA':'HIS','HISTORIA':'HIS','GEOGRAFIA':'GEO','CIÊNCIAS':'CIE','CIENCIAS':'CIE','ARTE':'ART','PRODUÇÃO TEXTUAL':'PT','PRODUCAO TEXTUAL':'PT','FILOSOFIA':'FIL','SOCIOLOGIA':'SOC','BIOLOGIA':'BIO','QUÍMICA':'QUI','QUIMICA':'QUI','FÍSICA':'FIS','FISICA':'FIS'};
  const key = name.toLocaleUpperCase('pt-BR');
  if (special[key]) return special[key];
  const words = name.replace(/[^\p{L}\p{N}\s]/gu,'').split(/\s+/).filter(Boolean);
  return words.length > 1 ? words.map(w => w[0]).join('').slice(0,5).toUpperCase() : name.slice(0,5).toUpperCase();
};
function toneForComponent(name, id) {
  const key = trim(name).toLocaleUpperCase('pt-BR');
  const fixed = {
    'LÍNGUA PORTUGUESA': 'amarelo', 'LINGUA PORTUGUESA': 'amarelo',
    'MATEMÁTICA': 'laranja', 'MATEMATICA': 'laranja',
    'CIÊNCIAS': 'rosa', 'CIENCIAS': 'rosa',
    'HISTÓRIA': 'verde', 'HISTORIA': 'verde',
    'GEOGRAFIA': 'ciano',
    'ENSINO RELIGIOSO': 'azul',
    'EDUCAÇÃO FÍSICA': 'lilas', 'EDUCACAO FISICA': 'lilas',
    'ARTE': 'magenta',
    'LÍNGUA INGLESA': 'menta', 'LINGUA INGLESA': 'menta',
    'PRODUÇÃO TEXTUAL': 'coral', 'PRODUCAO TEXTUAL': 'coral'
  };
  if (fixed[key]) return fixed[key];
  const extras = ['amarelo','laranja','rosa','verde','ciano','azul','lilas','magenta','menta','coral'];
  return extras[Math.abs(Number(id) || 0) % extras.length];
}
let visao = 'turma';
let turmaAtiva = d.turmas.length ? Number(d.turmas[0].id) : null;
let todasPendentes = new URLSearchParams(location.search).get("pendentes") === "1";
let selecionado = null;
let origemSelecionada = null;
let ocupado = false;
const board = $('board'), modal = $('ark-p-confirmar');
const modalState = {resolver:null};
function notify(message, error = false) {
  const target = $('msg');
  target.hidden = !error;
  target.textContent = message;
  target.className = 'ark-t-notice ' + (error ? 'error' : 'success');
}
function turnosSelecionados(){
  const set = [...new Set(d.periodos.map(p => p.turno))];
  return (d.turno === 'todos' ? set : [d.turno]).sort((a,b)=>{
    const ia = TURNOS_PADRAO.indexOf(a), ib = TURNOS_PADRAO.indexOf(b);
    return (ia<0?99:ia) - (ib<0?99:ib) || a.localeCompare(b,'pt-BR');
  });
}
function buildColumns(turnos) {
  const cols = [];
  for (let dia = 1; dia <= 5; dia++) {
    for (const turno of turnos) {
      const ps = d.periodos
        .filter(p => p.turno === turno && Number(p.dia) === dia)
        .sort((a,b) => Number(a.ordem) - Number(b.ordem));
      let aula = 0;
      for (const p of ps) {
        if (p.tipo !== 'intervalo') aula += 1;
        cols.push({ ...p, dia, turno, numeroAula: aula });
      }
    }
  }
  return cols;
}
function kpis(){
  const total=d.matriz.filter(m=>d.turmas.some(t=>Number(t.id)===Number(m.turma_id)))
    .reduce((sum,m)=>sum+Math.max(0,Number(m.aulas_semanais)||0),0);
  $('mTurmas').textContent=d.turmas.length;
  $('mCargas').textContent=total;
  $('mAlocadas').textContent=d.alocacoes.length;
  $('mPendentes').textContent=Math.max(0,total-d.alocacoes.length);
}
function perClass(tid){
  const max=d.matriz.filter(m=>Number(m.turma_id)===tid).reduce((s,m)=>s+Math.max(0,Number(m.aulas_semanais)||0),0);
  const count=d.alocacoes.filter(a=>Number(a.turma_id)===tid).length;
  return {max,count};
}
function selectTurma(id){
  const valid=d.turmas.some(t=>Number(t.id)===Number(id));
  if(!valid)return;
  todasPendentes=false;turmaAtiva=Number(id);selecionado=null;origemSelecionada=null;marcarOrigem();
  $('filtroTurma').value=String(id);
  bandeja();linhaAtiva();
}
function linhaAtiva(){
  board.querySelectorAll('tr[data-turma]').forEach(row=>row.classList.toggle('ark-t-row-active',Number(row.dataset.turma)===turmaAtiva&&visao==='turma'));
}
function bandeja(){
 const target=$('chips');target.replaceChildren();
 const tid=turmaAtiva;if(tid==null && !todasPendentes){target.innerHTML='<div class="ark-t-hint">Nenhuma turma neste turno.</div>';return;}
 const {count,max}=todasPendentes?d.turmas.reduce((r,t)=>{const p=perClass(Number(t.id));return {count:r.count+p.count,max:r.max+p.max};},{count:0,max:0}):perClass(tid);
 $('progressLabel').textContent=todasPendentes?'Progresso geral':'Progresso desta turma';
 $('turmaProgress').textContent=`${count}/${max}`;
 $('turmaProgressFill').style.width=`${max?Math.min(100,count/max*100):0}%`;
 $('resumoRodape').textContent=`${Math.max(0,max-count)} aula(s) ainda não distribuída(s)`;
 const cards=d.vinculos.filter(v=>(todasPendentes||Number(v.turma_id)===tid) && d.matriz.some(m=>Number(m.turma_id)===Number(v.turma_id)&&Number(m.componente_id)===Number(v.componente_id)&&Number(m.aulas_semanais)>0));
 if(!cards.length){target.innerHTML='<div class="ark-t-hint">Não há componentes com carga semanal positiva para esta turma. Confira a matriz curricular.</div>';return;}
 for(const v of cards){
   const tid=Number(v.turma_id);
   const limit=Number((d.matriz.find(m=>Number(m.turma_id)===tid&&Number(m.componente_id)===Number(v.componente_id))||{}).aulas_semanais||0);
   const used=d.alocacoes.filter(a=>Number(a.turma_id)===tid&&Number(a.componente_id)===Number(v.componente_id)).length;
   const remaining=Math.max(0,limit-used);
   if(todasPendentes && !remaining)continue;
   const button=document.createElement('button');button.type='button';button.className='ark-t-chip';button.dataset.tone=toneForComponent(v.componente, v.componente_id);
   const active=selecionado&&Number(selecionado.turma_id)===tid&&Number(selecionado.componente_id)===Number(v.componente_id)&&Number(selecionado.professor_id)===Number(v.professor_id);
   button.classList.toggle('active',!!active);button.disabled=!d.editavel||!limit;
   button.innerHTML=`<span class="ark-t-chip-abbr">${esc(abrev(v.componente))}</span><span class="ark-t-chip-name">${esc(v.componente)}</span><span class="ark-t-chip-count">${remaining} restante(s) · ${used}/${limit} · ${esc(v.professor)}${todasPendentes?` · ${esc(findTurma(tid)?.rotulo)}`:""}</span>`;
   button.title=`${v.componente} — ${v.professor}. ${remaining} aula(s) disponíveis. ${used} de ${limit} semanais.`;
   if(d.editavel){
     button.addEventListener('click',()=>{if(todasPendentes)selectTurma(tid);origemSelecionada=null;marcarOrigem();selecionado={...v};bandeja();notify(`Selecionado: ${v.componente} (${v.professor}). Clique em um horário na linha da turma.`);});
     button.draggable=remaining>0;
     button.addEventListener('dragstart',e=>{
       if(remaining<=0){e.preventDefault();return;}
       const payload={kind:'chip',turma_id:Number(v.turma_id),componente_id:Number(v.componente_id),professor_id:Number(v.professor_id)||0};
       e.dataTransfer.setData('application/x-arkedus',JSON.stringify(payload));e.dataTransfer.setData('text/plain',JSON.stringify(payload));e.dataTransfer.effectAllowed='copy';
     });
   }
   target.append(button);
 }
 if(todasPendentes&&!target.children.length)target.textContent="Nenhuma aula pendente nos turnos exibidos.";
}
function professores(turno){
 const seen=new Map();
 for(const v of [...d.vinculos,...d.alocacoes]) {
   if(turno!=='todos' && findTurma(v.turma_id)?.turno!==turno) continue;
   if(Number(v.professor_id)<=0)continue;
   if(!seen.has(Number(v.professor_id)))seen.set(Number(v.professor_id),{id:Number(v.professor_id),rotulo:v.professor||`Professor ${v.professor_id}`});
 }
 return [...seen.values()].sort((a,b)=>a.rotulo.localeCompare(b.rotulo,'pt-BR'));
}
function allocationOf(row, p){
 if(!p || p.tipo==='intervalo')return null;
 if(visao==='turma')return d.alocacoes.find(a=>Number(a.turma_id)===Number(row.id)&&Number(a.periodo_id)===Number(p.id));
 return d.alocacoes.find(a=>Number(a.professor_id)===Number(row.id)&&Number(a.periodo_id)===Number(p.id));
}
function rowList(turno){
  return visao === 'turma'
    ? d.turmas.filter(t => turno==='todos' ? true : t.turno===turno).sort((a,b)=>String(a.rotulo).localeCompare(String(b.rotulo),'pt-BR',{numeric:true}))
    : professores(turno);
}
function rowSubLabel(row, turno){
  const tid=Number(row.id);
  if (visao === 'turma') {
    const count = perClass(tid);
    return `${count.count}/${count.max} aulas · ${row.turno || turno}`;
  }
  const total = d.alocacoes.filter(a => Number(a.professor_id)===tid && (turno==='todos' ? true : findTurma(a.turma_id)?.turno===turno)).length;
  const nomes = [...new Set(d.vinculos.filter(v => Number(v.professor_id)===tid).map(v => findTurma(v.turma_id)?.turno).filter(Boolean))];
  const sinais = nomes.map(v => TURNO_SIGLA[v] || v[0]).join('/');
  return `${total} aulas${sinais?' · '+sinais:''}`;
}
function rowTitle(row){
  return visao === 'professor' ? formatProfessorRow(row.rotulo) : row.rotulo;
}
function renderCell(row, p, isUnified=false){
  const tid = Number(row.id);
  const turma = visao === 'turma' ? row : null;
  const atuaNoTurno = visao==='professor' && d.vinculos.some(v => Number(v.professor_id)===tid && findTurma(v.turma_id)?.turno===p.turno);
  const temAulaNoTurno = visao==='professor' && d.alocacoes.some(a => Number(a.professor_id)===tid && findTurma(a.turma_id)?.turno===p.turno);
  const blocked = isUnified && ((visao==='turma' && turma && row.turno !== p.turno) || (visao==='professor' && !atuaNoTurno && !temAulaNoTurno));
  let cls = '';
  if (blocked) {
    return `<td><button class="ark-t-slot blocked" type="button" disabled title="Sem aula neste turno"><span class="ark-t-free">×</span></button></td>`;
  }
  if (p.tipo === 'intervalo') {
    return `<td class="ark-t-interval" title="Intervalo ${esc(p.inicio)} – ${esc(p.fim)}">≋</td>`;
  }
  const a = allocationOf(row, p);
  const title = a
    ? `${p.turno} · ${DIAS[Number(p.dia)-1]} · ${p.inicio}–${p.fim} · ${a.componente} · ${a.professor}${findTurma(a.turma_id) ? ' · ' + findTurma(a.turma_id).rotulo : ''}`
    : `${p.turno} · ${DIAS[Number(p.dia)-1]} ${p.ordem}º período (${p.inicio}–${p.fim}) · Livre`;
  if (!a) {
    return `<td><button class="ark-t-slot empty" type="button" data-pid="${Number(p.id)}" data-tid="${visao==='turma' ? tid : 0}" title="${esc(title)}" aria-label="${esc(title)}"><span class="ark-t-free">×</span></button></td>`;
  }
  const tone = toneForComponent(a.componente, a.componente_id);
  const primary = visao === 'turma' ? abrev(a.componente) : abrev(a.componente);
  const nomeTurma = findTurma(a.turma_id)?.rotulo || '';
  const turmaCurta = nomeTurma.replace(/[\"“”]/g, '').replace(/\b(Ano|Série|Serie)\b/giu,'').replace(/\s+/g,'').slice(0,6);
  const secondary = visao === 'turma' ? curtoProfessor(a.professor) : turmaCurta;
  const targetTid = visao === 'turma' ? tid : Number(a.turma_id || 0);
  return `<td><button class="ark-t-slot occupied" type="button" data-pid="${Number(p.id)}" data-tid="${targetTid}" data-tone="${tone}" data-allocated="1" ${a.bloqueada?'data-locked="1"':''} ${visao==='turma'&&d.editavel?'draggable="true"':''} title="${esc(title)}" aria-label="${esc(title)}"><span class="ark-t-abbr">${esc(primary)}${a.bloqueada?'<svg class="ark-lock-icon" viewBox="0 0 24 24"><rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/></svg>':''}</span><span class="ark-t-slot-sub">${esc(secondary)}</span></button></td>`;
}
function headerHtml(columns, totalRows) {
  let html = `<tr><th class="ark-t-corner" rowspan="3">${visao==='turma'?'TURMAS':'PROFESSORES'}<small>${totalRows} linha(s) · Mat./Vesp.</small></th>`;
  DIAS.forEach((dia, idx) => {
    const count=columns.filter(c=>Number(c.dia)===idx+1).length;
    html+=`<th class="ark-t-day" colspan="${Math.max(1,count)}">${dia}</th>`;
  });
  html+='</tr><tr class="ark-t-shift-row">';
  for (let dia=1; dia<=5; dia++) {
    for (const turno of turnosSelecionados()) {
      const n=columns.filter(c=>Number(c.dia)===dia && c.turno===turno).length;
      if(!n)continue;
      const sigla=TURNO_SIGLA[turno]||turno.slice(0,1);
      html+=`<th class="ark-t-shift-label" data-turno="${esc(sigla)}" colspan="${n}">${esc(turno)}</th>`;
    }
  }
  html+='</tr><tr class="ark-t-hour-row">';
  let previousDay=null, previousTurno=null;
  for (const c of columns) {
    const inicioDia=previousDay!==c.dia;
    const inicioTurno=previousTurno!==c.turno || inicioDia;
    const classe=`ark-t-period-head${inicioDia?' ark-t-start-day':''}${inicioTurno?' ark-t-start-turno':''}`;
    const rotulo=c.tipo==='intervalo'?'I':c.numeroAula;
    html+=`<th class="${classe}" title="${esc(c.turno)} · ${esc(c.inicio)} às ${esc(c.fim)}">${rotulo}</th>`;
    previousDay=c.dia;previousTurno=c.turno;
  }
  return html+'</tr>';
}
function tableHtml(turno, busca){
  const turnos = turno === 'todos' ? turnosSelecionados() : [turno];
  const rows = rowList(turno).filter(r => !busca || String(r.rotulo).toLocaleLowerCase('pt-BR').includes(busca));
  const columns = buildColumns(turnos);
  if (!columns.length) return `<div class="ark-t-empty">Configure os períodos dos turnos para montar a grade.</div>`;
  if (!rows.length) return `<div class="ark-t-empty">${busca?'Nenhum nome encontrado.':'Não há turmas ou professores cadastrados.'}</div>`;
  let html = `<table><thead>${headerHtml(columns, rows.length)}</thead><tbody>`;
  for (const row of rows) {
    const id = Number(row.id);
    const ativo = visao==='turma' && id===turmaAtiva;
    const turnoBadge=visao==='turma'?`<span class="ark-t-row-turno">${esc(TURNO_SIGLA[row.turno]||row.turno?.slice(0,1)||'')}</span>`:'';
    html += `<tr ${visao==='turma'?`data-turma="${id}"`:''} class="${ativo?'ark-t-row-active':''}"><th ${visao==='turma'?`data-choose="${id}"`:''} title="${esc(row.rotulo)}"><span class="ark-t-row-title">${esc(rowTitle(row))}${turnoBadge}</span><span class="ark-t-row-sub">${esc(rowSubLabel(row, turno))}</span></th>`;
    let previous=null;
    for (const col of columns) {
      const cls=(previous?.dia!==col.dia?'ark-t-start-day ':'')+(previous?.turno!==col.turno?'ark-t-start-turno':'');
      const cel=renderCell(row,col,turnos.length>1);
      html+=cel.replace(/^<td(\s|>)/, (m,tail)=>`<td data-start="${cls.trim()}"${tail}`);
      previous=col;
    }
    html += '</tr>';
  }
  html += '</tbody></table>';
  return html;
}
function render(){
  const busca=$('filtroBusca').value.trim().toLocaleLowerCase('pt-BR');
  const allTurnos = d.turno === 'todos';

  $('bandeja').style.display=visao==='turma'?'':'none';
  const visibleTurnos = turnosSelecionados();
  if(!visibleTurnos.length){board.innerHTML='<div class="ark-t-empty">Configure os períodos dos turnos para montar a grade.</div>';kpis();return;}
  if (allTurnos) {
    board.innerHTML = `<section class="ark-t-shift-panel ark-t-shift-panel-unified"><header class="ark-t-shift-header"><strong>Todos os turnos</strong><span>Matutino, Vespertino e demais turnos no mesmo quadro</span></header><div class="ark-t-shift-board" data-turno="todos" tabindex="0" role="region" aria-label="Horários de todos os turnos">${tableHtml('todos', busca)}</div></section>`;
  } else {
    board.innerHTML=visibleTurnos.map(turno=>`<section class="ark-t-shift-panel"><header class="ark-t-shift-header"><strong>${esc(turno)}</strong><span>Quadro semanal · ${visao==='turma'?'turmas':'professores'}</span></header><div class="ark-t-shift-board" data-turno="${esc(turno)}" tabindex="0" role="region" aria-label="Horários do turno ${esc(turno)}">${tableHtml(turno,busca)}</div></section>`).join('');
  }
  board.querySelectorAll('th[data-choose]').forEach(th=>th.addEventListener('click',()=>selectTurma(th.dataset.choose)));
  board.querySelectorAll('.ark-t-slot').forEach(slot=>{
    if (slot.classList.contains('blocked')) return;
    slot.addEventListener('click',()=>clickCell(slot));
    if(visao==='turma' && d.editavel && !slot.disabled){
      slot.addEventListener('dragover',e=>{e.preventDefault();e.dataTransfer.dropEffect=slot.dataset.allocated?'none':'move';slot.classList.add('ark-t-drop-target');});
      slot.addEventListener('dragleave',()=>slot.classList.remove('ark-t-drop-target'));
      slot.addEventListener('drop',e=>{e.preventDefault();slot.classList.remove('ark-t-drop-target');dropCell(e,slot);});
      if(slot.dataset.allocated)slot.addEventListener('dragstart',e=>{
        const payload={kind:'allocation',turma_id:Number(slot.dataset.tid),periodo_id:Number(slot.dataset.pid)};
        e.dataTransfer.setData('application/x-arkedus',JSON.stringify(payload));e.dataTransfer.setData('text/plain',JSON.stringify(payload));e.dataTransfer.effectAllowed='move';slot.classList.add('dragging');
      });
      slot.addEventListener('dragend',()=>slot.classList.remove('dragging'));
    }
  });
  kpis();linhaAtiva();marcarOrigem();
  requestAnimationFrame(ajustarGrade);
}
function endModal(result=false){if(modal.open)modal.close();if(modalState.resolver){const callback=modalState.resolver;modalState.resolver=null;callback(result);}}
function confirmacao(title,text,needsWord=false){
  return new Promise(resolve=>{
    modalState.resolver=resolve;$('modalTitulo').textContent=title;$('modalTexto').textContent=text;
    $('modalConfirmLabel').hidden=!needsWord;$('modalPalavra').value='';$('modalOk').disabled=needsWord;
    $('modalOk').textContent=needsWord?'Excluir aula':'Confirmar';$('modalOk').classList.toggle('delete',needsWord);
    modal.showModal();if(needsWord)$('modalPalavra').focus();
  });
}
$('modalPalavra').addEventListener('input',()=>$('modalOk').disabled=$('modalPalavra').value.trim().toUpperCase()!=='EXCLUIR');
$('modalOk').addEventListener('click',()=>endModal(true));$('modalCancelar').addEventListener('click',()=>endModal(false));$('modalFecharTopo').addEventListener('click',()=>endModal(false));
modal.addEventListener('cancel',e=>{e.preventDefault();endModal(false)});
async function post(url,fields){
  const fd=new FormData();fd.append('escola_id',String(d.escola));fd.append('csrf_token',d.csrf);
  for(const [key,value] of Object.entries(fields))fd.append(key,String(value));
  const response=await fetch(url,{method:'POST',credentials:'same-origin',body:fd,headers:{Accept:'application/json'}});
  const data=(response.headers.get('content-type')||'').includes('application/json')?await response.json():{erro:'O servidor retornou uma página inesperada. Verifique a sessão.'};
  if(!response.ok)throw Error(data.erro||'Erro ao salvar o horário.');return data;
}
function updateLocal(tid,pid,cid,uid){
  d.alocacoes=d.alocacoes.filter(a=>!(Number(a.turma_id)===tid&&Number(a.periodo_id)===pid));
  if(cid){const p=findPeriodo(pid);const v=d.vinculos.find(v=>Number(v.turma_id)===tid&&Number(v.componente_id)===cid&&Number(v.professor_id)===uid);
    const m=d.matriz.find(m=>Number(m.turma_id)===tid&&Number(m.componente_id)===cid);
    d.alocacoes.push({turma_id:tid,periodo_id:pid,componente_id:cid,professor_id:uid,dia:p?.dia,ordem:p?.ordem,componente:v?.componente||m?.componente||'Disciplina',professor:v?.professor||'A definir'});
  }
  render();bandeja();
}
async function alocarChip(tid,pid,v){
  if(ocupado)return;
  const slot=d.alocacoes.find(a=>Number(a.turma_id)===tid&&Number(a.periodo_id)===pid);
  const cid=Number(v.componente_id),uid=Number(v.professor_id)||0;
  if(slot&&Number(slot.componente_id)===cid&&Number(slot.professor_id)===uid){notify('Esta aula já está posicionada neste horário.');return;}
  if(slot){const ok=await confirmacao('Substituir aula',`Trocar ${slot.componente} por ${v.componente} neste horário?`);if(!ok)return;}
  try{ocupado=true;await post(d.alocarUrl,{turma_id:tid,periodo_id:pid,componente_id:cid,professor_id:uid});updateLocal(tid,pid,cid,uid);notify(`Horário salvo: ${v.componente}.`);}
  catch(e){notify(e.message,true);}finally{ocupado=false;}
}
function marcarOrigem(){
 const info=$('ark-v15-selection');const a=origemSelecionada&&d.alocacoes.find(x=>Number(x.turma_id)===origemSelecionada.tid&&Number(x.periodo_id)===origemSelecionada.pid);if(info){info.hidden=!a;info.textContent=a?`${a.componente} · ${a.professor} — escolha um horário livre ou devolva à bandeja.`:'';}
 board.querySelectorAll('.ark-t-slot').forEach(b=>{b.classList.toggle('ark-v15-destination',!!origemSelecionada&&!b.dataset.allocated&&!b.disabled&&!b.classList.contains('blocked')&&Number(b.dataset.tid)===origemSelecionada.tid);const active=!!origemSelecionada&&Number(b.dataset.tid)===origemSelecionada.tid&&Number(b.dataset.pid)===origemSelecionada.pid;b.classList.toggle('ark-t-selected-origin',active);b.setAttribute('aria-pressed',String(active));});
}
async function clickCell(el){
 if(ocupado||!d.editavel||visao!=='turma')return;
 const tid=Number(el.dataset.tid),pid=Number(el.dataset.pid);if(!tid||!pid)return;
 const current=d.alocacoes.find(a=>Number(a.turma_id)===tid&&Number(a.periodo_id)===pid);
 if(origemSelecionada){
   if(tid!==origemSelecionada.tid){notify('Escolha um horário da mesma turma.',true);return;}
   if(pid===origemSelecionada.pid){origemSelecionada=null;marcarOrigem();return;}
   if(current){notify('Escolha um horário livre.',true);return;}
   try{ocupado=true;await post(d.moverUrl,{turma_id:tid,origem_periodo_id:origemSelecionada.pid,destino_periodo_id:pid});const a=d.alocacoes.find(a=>Number(a.turma_id)===tid&&Number(a.periodo_id)===origemSelecionada.pid);a.periodo_id=pid;a.dia=findPeriodo(pid)?.dia;a.ordem=findPeriodo(pid)?.ordem;origemSelecionada=null;render();bandeja();notify('Aula movida com sucesso.');}catch(e){notify(e.message,true);}finally{ocupado=false;}return;
 }
 if(tid!==turmaAtiva)selectTurma(tid);
 if(selecionado&&!current){await alocarChip(tid,pid,selecionado);return;}
 if(current){selecionado=null;origemSelecionada={tid,pid};bandeja();marcarOrigem();notify('Aula selecionada. Clique em um horário livre da mesma turma ou devolva à bandeja.');return;}
 notify('Escolha uma aula ou cartão da bandeja.');
}
async function dropCell(e,el){
 if(ocupado||visao!=='turma'||!d.editavel)return;
 let drag;
 try{drag=JSON.parse(e.dataTransfer.getData('application/x-arkedus')||e.dataTransfer.getData('text/plain'));}catch{return;}
 const tid=Number(el.dataset.tid),pid=Number(el.dataset.pid);
 if(!tid || !pid) return;
 if(tid!==Number(drag.turma_id)){notify('Solte o cartão na linha da mesma turma. Para outra turma, selecione-a na bandeja.',true);return;}
 if(d.alocacoes.some(a=>Number(a.turma_id)===tid&&Number(a.periodo_id)===pid)){notify('O horário de destino já está ocupado. Remova ou substitua a aula antes.',true);return;}
 if(drag.kind==='chip'){
   const v=d.vinculos.find(v=>Number(v.turma_id)===tid&&Number(v.componente_id)===Number(drag.componente_id)&&Number(v.professor_id)===Number(drag.professor_id));
   if(!v){notify('Disciplina indisponível nesta turma.',true);return;}
   await alocarChip(tid,pid,v);
 }else if(drag.kind==='allocation'){
   if(Number(drag.periodo_id)===pid)return;
   const source=d.alocacoes.find(a=>Number(a.turma_id)===tid&&Number(a.periodo_id)===Number(drag.periodo_id));
   if(!source){notify('Aula de origem não encontrada.',true);return;}
   try{ocupado=true;await post(d.moverUrl,{turma_id:tid,origem_periodo_id:Number(drag.periodo_id),destino_periodo_id:pid});
     const original=d.alocacoes.find(a=>Number(a.turma_id)===tid&&Number(a.periodo_id)===Number(drag.periodo_id));
     original.periodo_id=pid;original.dia=findPeriodo(pid)?.dia;original.ordem=findPeriodo(pid)?.ordem;
     origemSelecionada=null;render();bandeja();notify(`Aula de ${source.componente} movida para outro horário.`);
   }catch(err){notify(err.message,true);}finally{ocupado=false;}
 }
}
const tray=$('bandeja');
tray.addEventListener('dragover',e=>{if(d.editavel&&visao==='turma'&&e.dataTransfer.types.includes('application/x-arkedus')){e.preventDefault();tray.style.outline='2px dashed #07999e';}});
tray.addEventListener('dragleave',e=>{if(!tray.contains(e.relatedTarget))tray.style.outline='';});
tray.addEventListener('drop',async e=>{
 e.preventDefault();tray.style.outline='';if(ocupado||!d.editavel||visao!=='turma')return;
 let a;try{a=JSON.parse(e.dataTransfer.getData('application/x-arkedus'));}catch{return;}
 if(a.kind!=='allocation')return;
 const tid=Number(a.turma_id),pid=Number(a.periodo_id);
 if(!d.alocacoes.some(x=>Number(x.turma_id)===tid&&Number(x.periodo_id)===pid))return;
 try{ocupado=true;await post(d.alocarUrl,{turma_id:tid,periodo_id:pid,componente_id:'',professor_id:0,confirmacao:'EXCLUIR'});selectTurma(tid);updateLocal(tid,pid,null,0);notify('Aula devolvida à bandeja.');}catch(err){notify(err.message,true);}finally{ocupado=false;}
});
const dlg=$('disponibilidadeDialog');let dispData,dispUid,dispStates;
function dispList(){
 dispUid=null;$('dispTitulo').textContent='Disponibilidade dos professores';$('dispVoltar').hidden=true;$('dispSalvar').hidden=true;
 $('dispConteudo').innerHTML='<input id="dispBusca" type="search" placeholder="Buscar professor" class="ark-d-search"><div id="dispLista" class="ark-d-list"></div>';
 const draw=()=>{$('dispLista').innerHTML=dispData.professores.filter(p=>p.nome.toLowerCase().includes($('dispBusca').value.toLowerCase())).map(p=>`<button type="button" class="ark-d-prof" data-uid="${Number(p.id)}"><span class="ark-d-avatar">${esc(p.nome.slice(0,2).toUpperCase())}</span><span>${esc(p.nome)}</span><span class="ark-d-arrow">›</span></button>`).join('');$('dispLista').querySelectorAll('button').forEach(b=>b.onclick=()=>dispGrid(Number(b.dataset.uid)));};$('dispBusca').oninput=draw;draw();
}
function dispGrid(uid){
 dispUid=uid;dispStates=Object.fromEntries(dispData.periodos.map(p=>[p.id,0]));dispData.estados.filter(x=>x.professor_id===uid).forEach(x=>{if(x.periodo_id in dispStates)dispStates[x.periodo_id]=x.estado;});
 $('dispTitulo').textContent=dispData.professores.find(p=>p.id===uid).nome;$('dispVoltar').hidden=false;$('dispSalvar').hidden=false;
 const root=$('dispConteudo');root.innerHTML='<p>✓ Disponível · ? Condicional · ✕ Indisponível. Clique para alternar. Fundo cinza: aula já alocada.</p><div class="ark-d-actions"><button type="button" id="dispLiberar">Liberar todos</button><button type="button" id="dispBloquear">Bloquear todos</button></div><div id="dispQuadros" class="ark-d-boards"></div>';
 const paint=()=>{ $('dispQuadros').innerHTML=dispData.turnos.map(t=>{const ps=dispData.periodos.filter(p=>p.turno===t);if(!ps.length)return '';const ord=[...new Set(ps.map(p=>p.ordem))].sort((a,b)=>a-b);return `<h3>${esc(t)}</h3><table class="ark-d-table"><thead><tr><th>Dia</th>${ord.map((o,i)=>`<th>${i+1}º<br><small>${esc(ps.find(p=>p.ordem===o).inicio)}</small></th>`).join('')}</tr></thead><tbody>${DIAS.map((day,i)=>`<tr><th>${day}</th>${ord.map(o=>{const p=ps.find(p=>p.dia===i+1&&p.ordem===o);if(!p)return '<td>—</td>';const v=dispStates[p.id];const busy=dispData.ocupados.some(x=>x.professor_id===uid&&x.periodo_id===p.id);return `<td><button type="button" data-pid="${p.id}" aria-label="${['Disponível','Condicional','Indisponível'][v]}" class="ark-d-state state-${v} ${busy?'busy':''}">${['✓','?','✕'][v]}</button></td>`;}).join('')}</tr>`).join('')}</tbody></table>`;}).join('');$('dispQuadros').querySelectorAll('button').forEach(b=>b.onclick=()=>{dispStates[b.dataset.pid]=(dispStates[b.dataset.pid]+1)%3;paint();});};paint();
 $('dispLiberar').onclick=()=>{Object.keys(dispStates).forEach(k=>dispStates[k]=0);paint();};$('dispBloquear').onclick=()=>{Object.keys(dispStates).forEach(k=>dispStates[k]=2);paint();};
}
$('abrirDisponibilidade')?.addEventListener('click',async()=>{try{const r=await fetch(d.disponibilidadeUrl,{credentials:'same-origin'});if(!r.ok)throw Error('Não foi possível carregar a disponibilidade.');dispData=await r.json();$('dispMsg').textContent='';dispList();dlg.showModal();}catch(e){notify(e.message,true);}});
$('dispFechar').onclick=()=>dlg.close();$('dispVoltar').onclick=()=>{$('dispMsg').textContent='';dispList();};
$('dispSalvar').onclick=async()=>{const uid=dispUid;const states={...dispStates};$('dispSalvar').disabled=true;try{await post(d.disponibilidadeUrl,{professor_id:uid,estados:JSON.stringify(states)});dispData.estados=dispData.estados.filter(x=>x.professor_id!==uid).concat(Object.entries(states).filter(([k,v])=>v).map(([k,v])=>({professor_id:uid,periodo_id:Number(k),estado:v})));$('dispMsg').textContent='Disponibilidade salva. Aulas existentes são preservadas.';}catch(e){$('dispMsg').textContent=e.message;}finally{$('dispSalvar').disabled=false;}};
$('visao').querySelectorAll('[data-visao]').forEach(b=>b.addEventListener('click',()=>{
  visao=b.dataset.visao;selecionado=null;origemSelecionada=null;
  $('visao').querySelectorAll('button').forEach(x=>{const active=x===b;x.classList.toggle('active',active);x.setAttribute('aria-pressed',String(active));});
  render();bandeja();notify(visao==='turma'?'Visualizando o quadro completo por turmas.':'Visualização por professores: cada célula mostra a disciplina e a turma atendida.');
}));
$('turno').addEventListener('change',()=>{
  const url = new URL(d.editorUrl, window.location.origin);
  url.searchParams.set('turno', $('turno').value);
  if (d.standalone) url.searchParams.set('janela','1');
  window.location.href = url.toString();
});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!document.querySelector('dialog[open]')&&(origemSelecionada||selecionado)){selecionado=null;origemSelecionada=null;marcarOrigem();bandeja();notify('Seleção cancelada.');}});
$('filtroBusca').addEventListener('input',render);
$('filtroTurma').addEventListener('change',()=>{if($('filtroTurma').value==='pendentes'){todasPendentes=true;selecionado=null;origemSelecionada=null;marcarOrigem();bandeja();}else selectTurma($('filtroTurma').value);});
$('limparCartao').addEventListener('click',()=>{selecionado=null;origemSelecionada=null;marcarOrigem();bandeja();notify('Seleção limpa.');});
$('limparGrade')?.addEventListener('click',async()=>{if(ocupado)return;const ok=await confirmacao('Limpar grade de horários',`Remover todas as aulas dos turnos exibidos (${d.turno})? A matriz e a disponibilidade serão preservadas.`,true);if(!ok)return;try{ocupado=true;await post(d.limparUrl,{turno:d.turno,confirmacao:'EXCLUIR'});d.alocacoes=[];origemSelecionada=null;selecionado=null;render();bandeja();notify('Grade limpa. Aulas devolvidas à bandeja.');}catch(e){notify(e.message,true);}finally{ocupado=false;}});
$('devolverSelecionada')?.addEventListener('click',async()=>{if(ocupado||!origemSelecionada)return;const {tid,pid}=origemSelecionada;try{ocupado=true;await post(d.alocarUrl,{turma_id:tid,periodo_id:pid,componente_id:'',confirmacao:'EXCLUIR'});origemSelecionada=null;updateLocal(tid,pid,null,0);notify('Aula devolvida à bandeja.');}catch(e){notify(e.message,true);}finally{ocupado=false;}});
$('ark-p-reload').addEventListener('click',()=>window.location.reload());
const printDialog=$('ark-p-imprimir');
$('ark-p-print').addEventListener('click',()=>{
  $('imprimirModo').value=visao==='turma'?'turmas':'professores';
  $('imprimirTurno').value=d.turno==='todos'?'todos':d.turno;
  printDialog.showModal();
});
$('fecharImpressao').addEventListener('click',()=>printDialog.close());
$('fecharImpressaoTopo').addEventListener('click',()=>printDialog.close());
$('abrirPreviaImpressao').addEventListener('click',()=>{
  const url=new URL(d.imprimirUrl,window.location.origin);
  url.searchParams.set('modo',$('imprimirModo').value);
  url.searchParams.set('turno',$('imprimirTurno').value);
  printDialog.close();
  const aba=window.open(url.toString(),'_blank');
  if(aba){aba.opener=null;}else{window.location.assign(url.toString());}
});
let gradeManual=false;
function ajustarGrade(){
  if (gradeManual) return;
  const tabela=board.querySelector('.ark-t-shift-board table');
  const viewport=board.querySelector('.ark-t-shift-board');
  if(!tabela||!viewport)return;
  const total=tabela.querySelectorAll('thead tr.ark-t-hour-row th').length;
  if(!total)return;
  const row=window.innerWidth < 800 ? 134 : 156;
  const disponivel=viewport.clientWidth-row-8;
  const largura=Math.max(window.innerWidth<800?22:17,Math.min(48,Math.floor(disponivel/total)));
  document.documentElement.style.setProperty('--ark-cell',largura+'px');
  const scale=$('escalaGrade');if(scale)scale.value=String(Math.min(54,Math.max(18,largura)));
  const pequeno=largura<23;
  board.classList.toggle('ark-t-ultra-compact',pequeno);
  const hint=$('ark-t-view-hint');
  if(hint)hint.textContent=largura>=17&&largura*total+row<=viewport.clientWidth?'Semana inteira ajustada à tela':'Grade compacta · role para os demais períodos em telas menores';
}
$('escalaGrade').addEventListener('input',e=>{gradeManual=true;document.documentElement.style.setProperty('--ark-cell',`${e.target.value}px`);board.classList.toggle('ark-t-ultra-compact',Number(e.target.value)<23);});
$('ajustarGrade')?.addEventListener('click',()=>{gradeManual=false;ajustarGrade();notify('Grade reajustada para mostrar a semana inteira.');});
window.addEventListener('resize',()=>{if(!gradeManual)ajustarGrade();});
$('autoGerar')?.addEventListener('click',async()=>{
  if(ocupado)return;
  const turnoAlvo=d.turno;
  if(!turnoAlvo){notify('Selecione uma turma para escolher o turno da distribuição.',true);return;}
  const ok=await confirmacao('Distribuição assistida',`Gerar novo horário (${turnoAlvo})? Todas as aulas não bloqueadas serão redistribuídas. A distribuição não garante uma solução ótima.`);if(!ok)return;
  try{ocupado=true;const result=await post(d.gerarUrl,{turno:turnoAlvo});notify(`Distribuição concluída: ${result.adicionadas} aula(s) inserida(s); ${result.pendentes} pendência(s). Recarregando...`);const url=new URL(location.href);url.searchParams.set("pendentes","1");location.assign(url.toString());}
  catch(e){notify(e.message,true);}finally{ocupado=false;}
});
$('lockMode')?.addEventListener('change',()=>{$('lockDay').hidden=$('lockMode').value!=='dia';});
async function lockApply(estado){
 if(ocupado)return;const modo=$('lockMode').value;
 if(modo==='aula'&&!origemSelecionada){notify('Selecione uma aula na grade.',true);return;}
 const tid=modo==='aula'?origemSelecionada.tid:turmaAtiva,pid=origemSelecionada?.pid||0,dia=Number($('lockDay').value);
 try{ocupado=true;await post(d.bloquearUrl,{modo,estado,turno:d.turno,turma_id:tid,periodo_id:pid,dia});for(const a of d.alocacoes){if(modo==='grade'||(modo==='turma'&&Number(a.turma_id)===tid)||(modo==='aula'&&Number(a.turma_id)===tid&&Number(a.periodo_id)===pid)||(modo==='dia'&&Number(a.dia)===dia))a.bloqueada=estado;}render();bandeja();}catch(e){notify(e.message,true);}finally{ocupado=false;}
}
$('lockOn')?.addEventListener('click',()=>lockApply(1));$('lockOff')?.addEventListener('click',()=>lockApply(0));
$('filtroTurma').add(new Option('Todas as pendências','pendentes'));
for(const turma of d.turmas)$('filtroTurma').add(new Option(turma.rotulo,turma.id));
if(turmaAtiva!=null)$('filtroTurma').value=todasPendentes?'pendentes':String(turmaAtiva);
render();bandeja();
})();
