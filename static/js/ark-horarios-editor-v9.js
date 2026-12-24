/* ArkEdus V9 — grade em matriz, inspirada na organização de quadros escolares.
   Fonte de verdade: matriz e horario_grade no servidor. Não elimina validações do backend. */
(() => {
'use strict';
const d = window.ARK_HORARIO_V9;
if (!d) return;
const DIAS = ['Segunda','Terça','Quarta','Quinta','Sexta'];
const $ = id => document.getElementById(id);
const esc = value => String(value ?? '').replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
const findTurma = id => d.turmas.find(t => Number(t.id) === Number(id));
const findPeriodo = id => d.periodos.find(p => Number(p.id) === Number(id));
const tons = n => Math.abs(Number(n) || 0) % 10;
const curtaTurma = name => String(name||'').replace(/\b(Ano|Série|Serie)\b/giu,'').replace(/\s+/g,' ').trim().slice(0,8);
const curtoProfessor = name => String(name||'A definir').replace(/^(Prof\.?|Professor[a]?)\s*/iu,'').trim().split(/\s+/)[0].slice(0,9);
const abrev = value => {
  const name = String(value||'').trim();
  const special = {'LÍNGUA PORTUGUESA':'LP','LINGUA PORTUGUESA':'LP','MATEMÁTICA':'MAT','MATEMATICA':'MAT','EDUCAÇÃO FÍSICA':'EF','EDUCACAO FISICA':'EF','ENSINO RELIGIOSO':'ER','LÍNGUA INGLESA':'ING','LINGUA INGLESA':'ING','HISTÓRIA':'HIS','HISTORIA':'HIS','GEOGRAFIA':'GEO','CIÊNCIAS':'CIE','CIENCIAS':'CIE','ARTE':'ART','PRODUÇÃO TEXTUAL':'PT','PRODUCAO TEXTUAL':'PT','FILOSOFIA':'FIL','SOCIOLOGIA':'SOC','BIOLOGIA':'BIO','QUÍMICA':'QUI','QUIMICA':'QUI','FÍSICA':'FIS','FISICA':'FIS'};
  const key = name.toLocaleUpperCase('pt-BR');
  if (special[key]) return special[key];
  const words = name.replace(/[^\p{L}\p{N}\s]/gu,'').split(/\s+/).filter(Boolean);
  return words.length > 1 ? words.map(w => w[0]).join('').slice(0,5).toUpperCase() : name.slice(0,5).toUpperCase();
};
let visao = 'turma';
let turmaAtiva = d.turmas.length ? Number(d.turmas[0].id) : null;
let selecionado = null;
let ocupado = false;
let transferido = null;
const board = $('board'), modal = $('ark-p-confirmar');
const modalState = {resolver:null};
function notify(message, error = false) {
  const target = $('msg');target.textContent=message;target.className='ark-t-notice '+(error?'error':'success');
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
  turmaAtiva=Number(id);selecionado=null;
  $('filtroTurma').value=String(id);
  bandeja();linhaAtiva();
}
function linhaAtiva(){
  board.querySelectorAll('tr[data-turma]').forEach(row=>row.classList.toggle('ark-t-row-active',Number(row.dataset.turma)===turmaAtiva&&visao==='turma'));
}
function bandeja(){
 const target=$('chips');target.replaceChildren();
 const tid=turmaAtiva;if(tid==null){target.innerHTML='<div class="ark-t-hint">Nenhuma turma neste turno.</div>';return;}
 const {count,max}=perClass(tid);
 $('turmaProgress').textContent=`${count}/${max}`;
 $('turmaProgressFill').style.width=`${max?Math.min(100,count/max*100):0}%`;
 $('resumoRodape').textContent=`${Math.max(0,max-count)} aula(s) ainda não distribuída(s)`;
 const cards=d.vinculos.filter(v=>Number(v.turma_id)===tid && d.matriz.some(m=>Number(m.turma_id)===tid&&Number(m.componente_id)===Number(v.componente_id)&&Number(m.aulas_semanais)>0));
 if(!cards.length){target.innerHTML='<div class="ark-t-hint">Não há componentes com carga semanal positiva para esta turma. Confira a matriz curricular.</div>';return;}
 for(const v of cards){
   const limit=Number((d.matriz.find(m=>Number(m.turma_id)===tid&&Number(m.componente_id)===Number(v.componente_id))||{}).aulas_semanais||0);
   const used=d.alocacoes.filter(a=>Number(a.turma_id)===tid&&Number(a.componente_id)===Number(v.componente_id)).length;
   const remaining=Math.max(0,limit-used);
   const button=document.createElement('button');button.type='button';button.className='ark-t-chip';button.dataset.tone=String(tons(v.componente_id));
   const active=selecionado&&Number(selecionado.turma_id)===tid&&Number(selecionado.componente_id)===Number(v.componente_id)&&Number(selecionado.professor_id)===Number(v.professor_id);
   button.classList.toggle('active',!!active);button.disabled=!d.editavel||!limit;
   button.innerHTML=`<span class="ark-t-chip-abbr">${esc(abrev(v.componente))}</span><span class="ark-t-chip-name">${esc(v.componente)}</span><span class="ark-t-chip-count">${remaining} restante(s) · ${used}/${limit} · ${esc(v.professor)}</span>`;
   button.title=`${v.componente} — ${v.professor}. ${remaining} aula(s) disponíveis. ${used} de ${limit} semanais.`;
   if(d.editavel){
     button.addEventListener('click',()=>{selecionado={...v};bandeja();notify(`Selecionado: ${v.componente} (${v.professor}). Clique em um horário na linha da turma.`);});
     button.draggable=remaining>0;
     button.addEventListener('dragstart',e=>{
       if(remaining<=0){e.preventDefault();return;}
       const payload={kind:'chip',turma_id:Number(v.turma_id),componente_id:Number(v.componente_id),professor_id:Number(v.professor_id)||0};
       e.dataTransfer.setData('application/x-arkedus',JSON.stringify(payload));e.dataTransfer.setData('text/plain',JSON.stringify(payload));e.dataTransfer.effectAllowed='copy';
     });
   }
   target.append(button);
 }
}
function professores(turno){
 const seen=new Map();
 for(const v of [...d.vinculos,...d.alocacoes]) {
   if(findTurma(v.turma_id)?.turno!==turno || Number(v.professor_id)<=0)continue;
   if(!seen.has(Number(v.professor_id)))seen.set(Number(v.professor_id),{id:Number(v.professor_id),rotulo:v.professor||`Professor ${v.professor_id}`});
 }
 return [...seen.values()].sort((a,b)=>a.rotulo.localeCompare(b.rotulo,'pt-BR'));
}
function allocationOf(row, p){
 if(!p || p.tipo==='intervalo')return null;
 if(visao==='turma')return d.alocacoes.find(a=>Number(a.turma_id)===Number(row.id)&&Number(a.periodo_id)===Number(p.id));
 return d.alocacoes.find(a=>Number(a.professor_id)===Number(row.id)&&Number(a.periodo_id)===Number(p.id));
}
function tabelaTurno(turno, busca){
  const ps=d.periodos.filter(p=>p.turno===turno);
  const ordens=[...new Set(ps.map(p=>Number(p.ordem)))].sort((a,b)=>a-b);
  const periodos=new Map(ps.map(p=>[`${p.dia}:${p.ordem}`,p]));
  const candidatos=visao==='turma'
    ?d.turmas.filter(t=>t.turno===turno).sort((a,b)=>String(a.rotulo).localeCompare(String(b.rotulo),'pt-BR',{numeric:true}))
    :professores(turno);
  const linhas=candidatos.filter(r=>!busca || String(r.rotulo).toLocaleLowerCase('pt-BR').includes(busca));
  if(!ps.length)return `<div class="ark-t-empty">O turno ${esc(turno)} ainda não tem períodos configurados.</div>`;
  if(!linhas.length)return `<div class="ark-t-empty">${busca?'Nenhum nome encontrado neste turno.':'Não há turmas ou professores cadastrados neste turno.'}</div>`;
  let html=`<table><thead><tr><th class="ark-t-corner" rowspan="2">${visao==='turma'?'TURMAS':'PROFESSORES'}<small>${esc(turno)} · ${linhas.length} linha(s)</small></th>`;
  for(const dia of DIAS)html+=`<th class="ark-t-day" colspan="${ordens.length}">${dia}</th>`;
  html+='</tr><tr>';
  for(let dia=1;dia<=5;dia++)for(const ordem of ordens){
    const p=periodos.get(`${dia}:${ordem}`);
    html+=`<th class="ark-t-period-head" title="${esc(p?p.inicio+' às '+p.fim:'Período indisponível')}">${p?.tipo==='intervalo'?'I':ordem}<small>${p?.tipo==='intervalo'?'–':p?.inicio||'–'}</small></th>`;
  }
  html+='</tr></thead><tbody>';
  for(const row of linhas){
    const tid=Number(row.id), ativo=visao==='turma'&&tid===turmaAtiva;
    const count=visao==='turma'?perClass(tid):{count:d.alocacoes.filter(a=>Number(a.professor_id)===tid&&findTurma(a.turma_id)?.turno===turno).length,max:0};
    const label=visao==='turma'?`${count.count}/${count.max} aulas`:`${count.count} aulas`;
    html+=`<tr ${visao==='turma'?`data-turma="${tid}"`:''} class="${ativo?'ark-t-row-active':''}"><th ${visao==='turma'?`data-choose="${tid}" title="Selecionar turma ${esc(row.rotulo)}"`:''}><span class="ark-t-row-title">${esc(row.rotulo)}</span><span class="ark-t-row-sub">${esc(label)}</span></th>`;
    for(let dia=1;dia<=5;dia++)for(const [i,ordem] of ordens.entries()){
      const p=periodos.get(`${dia}:${ordem}`);
      let cls=i===0?'ark-t-first-day':'';
      if(!p){html+=`<td class="${cls} ark-t-interval" title="Sem período configurado">—</td>`;continue;}
      if(p.tipo==='intervalo'){html+=`<td class="${cls} ark-t-interval" title="Intervalo ${esc(p.inicio)} – ${esc(p.fim)}">≋</td>`;continue;}
      const a=allocationOf(row,p);
      const sub=visao==='turma'?a?.professor:(a?findTurma(a.turma_id)?.rotulo:null);
      const texto=visao==='turma'?a?.componente:(a?findTurma(a.turma_id)?.rotulo:null);
      const title=a?`${p.inicio}–${p.fim} · ${a.componente} · ${a.professor} · ${findTurma(a.turma_id)?.rotulo||''}`:`${DIAS[dia-1]} ${ordem}º período (${p.inicio}–${p.fim}) · Livre`;
      const celula=a?`<span class="ark-t-abbr">${esc(visao==='turma'?abrev(texto):curtaTurma(texto))}</span><span class="ark-t-slot-sub">${esc(visao==='turma'?curtoProfessor(sub):abrev(sub))}</span>`:'<span class="ark-t-free">×</span>';
      html+=`<td class="${cls}"><button class="ark-t-slot ${a?'occupied':'empty'}" type="button" data-pid="${Number(p.id)}" data-tid="${visao==='turma'?tid:Number(a?.turma_id||0)}" ${a?`data-tone="${tons(a.componente_id)}" data-allocated="1"`:''} ${visao==='turma'&&a&&d.editavel?'draggable="true"':''} title="${esc(title)}" aria-label="${esc(title)}">${celula}</button></td>`;
    }
    html+='</tr>';
  }
  return html+'</tbody></table>';
}
function render(){
  const scrolls=[...board.querySelectorAll('.ark-t-shift-board')].map(e=>[e.dataset.turno,e.scrollLeft,e.scrollTop]);
  const busca=$('filtroBusca').value.trim().toLocaleLowerCase('pt-BR');
  $('tituloGrade').textContent=`Grade geral por ${visao==='turma'?'turmas':'professores'}`;
  $('bandeja').style.display=visao==='turma'?'':'none';
  const selecionados=d.turno==='todos'?[...new Set(d.periodos.map(p=>p.turno))]:[d.turno];
  if(!selecionados.length){board.innerHTML='<div class="ark-t-empty">Configure os períodos dos turnos para montar a grade.</div>';kpis();return;}
  board.innerHTML=selecionados.map(turno=>`<section class="ark-t-shift-panel"><header class="ark-t-shift-header"><strong>${esc(turno)}</strong><span>Quadro semanal · ${visao==='turma'?'turmas':'professores'}</span></header><div class="ark-t-shift-board" data-turno="${esc(turno)}" tabindex="0" role="region" aria-label="Horários do turno ${esc(turno)}">${tabelaTurno(turno,busca)}</div></section>`).join('');
  board.querySelectorAll('th[data-choose]').forEach(th=>th.addEventListener('click',()=>selectTurma(th.dataset.choose)));
  board.querySelectorAll('.ark-t-slot').forEach(slot=>{
    slot.addEventListener('click',()=>clickCell(slot));
    if(visao==='turma' && d.editavel){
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
  scrolls.forEach(([name,x,y])=>{const section=[...board.querySelectorAll('.ark-t-shift-board')].find(e=>e.dataset.turno===name);if(section){section.scrollLeft=x;section.scrollTop=y;}});
  kpis();linhaAtiva();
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
async function clickCell(el){
 if(!d.editavel){notify('Este perfil tem acesso somente à visualização da grade.',true);return;}
 if(visao!=='turma'){notify('Para distribuir aulas, selecione a visualização “Turmas”.',true);return;}
 const tid=Number(el.dataset.tid),pid=Number(el.dataset.pid);
 if(tid!==turmaAtiva){selectTurma(tid);notify('Turma selecionada. Escolha a disciplina na bandeja inferior.');return;}
 const current=d.alocacoes.find(a=>Number(a.turma_id)===tid&&Number(a.periodo_id)===pid);
 if(selecionado){await alocarChip(tid,pid,selecionado);return;}
 if(!current){notify('Escolha um cartão de disciplina na bandeja inferior ou arraste um cartão até esta célula.');return;}
 const ok=await confirmacao('Remover aula da grade',`Remover ${current.componente} do horário? O componente e sua carga na matriz serão preservados.`,true);
 if(!ok)return;
 try{ocupado=true;await post(d.alocarUrl,{turma_id:tid,periodo_id:pid,componente_id:'',professor_id:0,confirmacao:'EXCLUIR'});updateLocal(tid,pid,null,0);notify('Aula removida da grade.');}
 catch(e){notify(e.message,true);}finally{ocupado=false;}
}
async function dropCell(e,el){
 if(ocupado||visao!=='turma'||!d.editavel)return;
 let drag;
 try{drag=JSON.parse(e.dataTransfer.getData('application/x-arkedus')||e.dataTransfer.getData('text/plain'));}catch{return;}
 const tid=Number(el.dataset.tid),pid=Number(el.dataset.pid);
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
     render();bandeja();notify(`Aula de ${source.componente} movida para outro horário.`);
   }catch(err){notify(err.message,true);}finally{ocupado=false;}
 }
}
$('visao').querySelectorAll('[data-visao]').forEach(b=>b.addEventListener('click',()=>{
  visao=b.dataset.visao;selecionado=null;
  $('visao').querySelectorAll('button').forEach(x=>{const active=x===b;x.classList.toggle('active',active);x.setAttribute('aria-pressed',String(active));});
  render();bandeja();notify(visao==='turma'?'Visualizando o quadro completo por turmas.':'Visualização por professores: a edição é realizada no modo Turmas.');
}));
$('turno').addEventListener('change',()=>{window.location.href=d.editorUrl+'&turno='+encodeURIComponent($('turno').value);});
$('filtroBusca').addEventListener('input',render);
$('filtroTurma').addEventListener('change',()=>{selectTurma($('filtroTurma').value);});
$('limparCartao').addEventListener('click',()=>{selecionado=null;bandeja();notify('Seleção limpa. Clique em uma aula existente para removê-la, com confirmação.');});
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
$('escalaGrade').addEventListener('input',e=>document.documentElement.style.setProperty('--ark-cell',`${e.target.value}px`));
$('autoGerar')?.addEventListener('click',async()=>{
  if(ocupado)return;
  const turnoAlvo=d.turno==='todos'?findTurma(turmaAtiva)?.turno:d.turno;
  if(!turnoAlvo){notify('Selecione uma turma para escolher o turno da distribuição.',true);return;}
  const ok=await confirmacao('Distribuição assistida',`Preencher os horários livres do turno ${turnoAlvo} respeitando a matriz e os conflitos de professores conhecidos? Aulas existentes serão preservadas. A distribuição não garante uma solução ótima.`);if(!ok)return;
  try{ocupado=true;const result=await post(d.gerarUrl,{turno:turnoAlvo});notify(`Distribuição concluída: ${result.adicionadas} aula(s) inserida(s); ${result.pendentes} pendência(s). Recarregando...`);window.location.reload();}
  catch(e){notify(e.message,true);}finally{ocupado=false;}
});
for(const turma of d.turmas)$('filtroTurma').add(new Option(turma.rotulo,turma.id));
if(turmaAtiva!=null)$('filtroTurma').value=String(turmaAtiva);
render();bandeja();
})();
