(()=>{
'use strict';
const d=window.ARK_HORARIO_V8, dias=['Segunda','Terça','Quarta','Quinta','Sexta'];
let selecionado=null;
const $=id=>document.getElementById(id);
const board=$('board'), filtro=$('filtroTurma'), chips=$('chips'),modal=$('ark-p-confirmar');
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const short=v=>String(v||'').split(/\s+/).filter(Boolean).map(s=>s[0]).join('').slice(0,6).toUpperCase();
const tone=id=>Number(id)%8;
const totals=()=>{
 const planned=d.matriz.filter(m=>d.turmas.some(t=>t.id===m.turma_id)).reduce((s,m)=>s+Math.max(0,Number(m.aulas_semanais)||0),0);
 $('mCargas').textContent=planned;
 $('mAlocadas').textContent=d.alocacoes.length;
 $('mPendentes').textContent=Math.max(0,planned-d.alocacoes.length);
};
function notify(text,error=false){let m=$('msg');m.textContent=text;m.className='ark-p-notice '+(error?'error':'success');}
function chipsRender(){
 const tid=Number(filtro.value);chips.replaceChildren();
 const total=d.matriz.filter(m=>m.turma_id===tid).reduce((s,m)=>s+Math.max(0,Number(m.aulas_semanais)||0),0);
 const usados=d.alocacoes.filter(a=>a.turma_id===tid).length;
 $('turmaProgress').textContent=`${usados}/${total}`;
 $('turmaProgressFill').style.width=`${total?Math.min(100,100*usados/total):0}%`;
 if(!d.editavel){chips.textContent='Perfil somente leitura.';return;}
 const cards=d.vinculos.filter(v=>v.turma_id===tid);
 for(const v of cards){
   const max=Number((d.matriz.find(m=>m.turma_id===tid&&m.componente_id===v.componente_id)||{}).aulas_semanais||0);
   const usados=d.alocacoes.filter(a=>a.turma_id===tid&&a.componente_id===v.componente_id).length;
   const b=document.createElement('button');b.type='button';b.className='ark-p-chip';
   if(selecionado&&selecionado.turma_id===v.turma_id&&selecionado.componente_id===v.componente_id&&selecionado.professor_id===v.professor_id)b.classList.add('active');
   b.innerHTML=esc(v.componente)+`<small>${esc(v.professor)} · ${usados}/${max} aulas semanais${usados>=max?' · editar aula existente':''}</small>`;
   b.disabled=!max;
   b.addEventListener('click',()=>{selecionado={...v};chipsRender();notify(`Selecionado: ${v.componente} (${v.professor}). Clique no horário para alocar.`);});
   chips.append(b);
 }
 if(!cards.length){const e=document.createElement('div');e.className='ark-p-info';e.textContent='Esta turma ainda não possui componentes com carga semanal positiva. Configure a matriz curricular na instituição.';chips.append(e);}
 const reset=document.createElement('button');reset.type='button';reset.className='ark-p-chip';reset.textContent='✕ Desmarcar cartão selecionado';reset.disabled=!selecionado;
 reset.addEventListener('click',()=>{selecionado=null;chipsRender();notify('Cartão desmarcado. Clique numa aula existente para removê-la.');});chips.append(reset);
}
function render(){
 const visao=$('visao').value;
 const linhas=visao==='turma'?d.turmas:[...new Map(d.vinculos.filter(v=>v.professor_id).map(v=>[v.professor_id,{id:v.professor_id,rotulo:v.professor}])).values()];
 const periodosDia=d.periodos.filter(p=>p.dia===1);
 if(!d.turmas.length){board.innerHTML='<div class="ark-p-empty">Nenhuma turma do ano ativo para este turno. Cadastre ou progrida as turmas na instituição.</div>';chipsRender();totals();return;}
 if(!periodosDia.length){board.innerHTML='<div class="ark-p-empty">Configure os períodos deste turno antes de distribuir as aulas.</div>';chipsRender();totals();return;}
 const aloc=new Map(d.alocacoes.map(a=>[`${a.turma_id}:${a.periodo_id}`,a]));
 let html='<table><thead><tr><th>Turma / horário</th>'+dias.map(x=>'<th>'+x+'</th>').join('')+'</tr></thead><tbody>';
 for(const linha of linhas){for(const [i,p0] of periodosDia.entries()){
   html+=`<tr class="${i===0?'ark-p-divider':''}"><td><span class="line-class">${esc(linha.rotulo)}</span><span class="line-time">${p0.tipo==='intervalo'?'Intervalo':`${esc(p0.inicio)} – ${esc(p0.fim)}`}</span></td>`;
   for(let dia=1;dia<=5;dia++){
     const p=d.periodos.find(x=>x.dia===dia&&x.ordem===p0.ordem);
     if(!p){html+='<td></td>';continue;}
     if(p.tipo==='intervalo'){html+='<td class="ark-p-interval">Intervalo</td>';continue;}
     const a=visao==='turma'?aloc.get(`${linha.id}:${p.id}`):d.alocacoes.find(x=>x.professor_id===linha.id&&x.periodo_id===p.id);
     let inner='<span aria-hidden="true">+</span>';
     if(a){const turma=d.turmas.find(t=>t.id===a.turma_id);
       const descr=visao==='turma'?a.componente:turma?.rotulo||'Turma';
       const sub=visao==='turma'?a.professor:a.componente;
       inner=`<span class="ark-p-slot ark-p-slot-tone-${tone(a.componente_id)}">${esc(descr)}<small>${esc(sub)}</small></span>`;
     }
     html+=`<td><button class="ark-p-cell" type="button" data-tid="${visao==='turma'?linha.id:(a?.turma_id||0)}" data-pid="${p.id}" data-view="${visao}" aria-label="${esc(linha.rotulo)}, ${dias[dia-1]}, ${esc(p.inicio)}${a?`, ${esc(a.componente)}`:', livre'}">${inner}</button></td>`;
   }
   html+='</tr>';
 }}
 html+='</tbody></table>';board.innerHTML=html;
 board.querySelectorAll('[data-pid]').forEach(b=>b.addEventListener('click',()=>onCell(b)));
 chipsRender();totals();
}
const diálogo={resolve:null};
function fechar(res=false){if(modal.open)modal.close();if(diálogo.resolve){const cb=diálogo.resolve;diálogo.resolve=null;cb(res);}}
function confirmacao(titulo,texto,excluir=false){return new Promise(resolve=>{
 diálogo.resolve=resolve;$('modalTitulo').textContent=titulo;$('modalTexto').textContent=texto;
 $('modalConfirmLabel').hidden=!excluir;$('modalPalavra').value='';$('modalOk').disabled=excluir;
 $('modalOk').classList.toggle('delete',excluir);$('modalOk').textContent=excluir?'Excluir aula':'Confirmar';
 modal.showModal();if(excluir)$('modalPalavra').focus();
 });}
$('modalPalavra').addEventListener('input',()=>$('modalOk').disabled=$('modalPalavra').value.trim().toUpperCase()!=='EXCLUIR');
$('modalOk').addEventListener('click',()=>fechar(true));$('modalCancelar').addEventListener('click',()=>fechar(false));
$('modalFecharTopo').addEventListener('click',()=>fechar(false));modal.addEventListener('cancel',e=>{e.preventDefault();fechar(false)});
async function enviar(url,fields){const form=new FormData();form.append('csrf_token',d.csrf);form.append('escola_id',String(d.escola));
 for(const [k,v] of Object.entries(fields))form.append(k,String(v));
 const r=await fetch(url,{method:'POST',credentials:'same-origin',body:form});const ct=r.headers.get('content-type')||'';
 const data=ct.includes('application/json')?await r.json():{erro:'Sessão expirada ou falha no servidor.'};
 if(!r.ok)throw Error(data.erro||'Não foi possível salvar.');return data;}
async function onCell(el){
 if(!d.editavel){notify('Visualização somente leitura.',true);return;}
 if(el.dataset.view!=='turma'){notify('Altere para “Por turma” para editar.',true);return;}
 const tid=Number(el.dataset.tid),pid=Number(el.dataset.pid);
 const existente=d.alocacoes.find(a=>a.turma_id===tid&&a.periodo_id===pid);
 if(selecionado&&selecionado.turma_id!==tid){filtro.value=tid;selecionado=null;chipsRender();notify('Selecione uma disciplina da turma escolhida.',true);return;}
 if(!selecionado&&!existente){filtro.value=tid;chipsRender();notify('Selecione primeiro uma disciplina na lateral.');return;}
 const dados={turma_id:tid,periodo_id:pid,componente_id:selecionado?.componente_id||'',professor_id:selecionado?.professor_id??0};
 if(!selecionado){const ok=await confirmacao('Remover esta aula?',`A aula de ${existente.componente} será removida da grade, sem excluir a disciplina, a turma nem a carga horária da instituição.`,true);if(!ok)return;dados.confirmacao='EXCLUIR';}
 else if(existente){const ok=await confirmacao('Substituir aula?',`Trocar ${existente.componente} por ${selecionado.componente} nesta célula da grade?`);if(!ok)return;}
 try{await enviar(d.alocarUrl,dados);notify('Horário salvo. Atualizando grade.');location.reload();}
 catch(e){notify(e.message,true);}
}
$('autoGerar')?.addEventListener('click',async()=>{
 const ok=await confirmacao('Distribuição assistida',`Preencher horários livres de ${d.turno} com base na matriz, nos vínculos e nos conflitos de professores? As aulas já distribuídas serão preservadas. Não é um gerador de otimização completo.`);if(!ok)return;
 try{const r=await enviar(d.gerarUrl,{turno:d.turno});notify(`Distribuição: ${r.adicionadas} aula(s) inserida(s); ${r.pendentes} pendência(s).`);location.reload();}
 catch(e){notify(e.message,true);}
});
$('turno').addEventListener('change',()=>{location.href=d.editorUrl+'&turno='+encodeURIComponent($('turno').value);});
$('visao').addEventListener('change',()=>{selecionado=null;render();});
$('filtroTurma').addEventListener('change',()=>{selecionado=null;chipsRender();});
$('ark-p-reload').addEventListener('click',()=>location.reload());$('ark-p-print').addEventListener('click',()=>window.print());
for(const t of d.turmas)filtro.add(new Option(t.rotulo,t.id));
render();
})();
