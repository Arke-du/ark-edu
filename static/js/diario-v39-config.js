/* Plataforma Educacional V39 — calendário experimental por escola e ano letivo. */
window.ArkDiarioConfigInit = function () {
 'use strict';
 const form=document.getElementById('dc-calendar-settings');
 if(!form || form.dataset.dcInitialized==='yes')return;
 form.dataset.dcInitialized='yes';
 const hidden=document.getElementById('dc-exceptions-json');
 const list=document.getElementById('dc-exceptions-list');
 const grid=document.getElementById('dc-calendar-grid');
 const label=document.getElementById('dc-month-label');
 const dateField=document.getElementById('dc-date-exception');
 const typeField=document.getElementById('dc-type-exception');
 const refField=document.getElementById('dc-ref-exception');
 const refLabel=document.getElementById('dc-ref-label');
 const year=Number(dateField.min.slice(0,4));
 const monthNames=['Janeiro','Fevereiro','Março','Abril','Maio','Junho','Julho','Agosto','Setembro','Outubro','Novembro','Dezembro'];
 const dias=['Dom','Seg','Ter','Qua','Qui','Sex','Sáb'];
 let entries;
 try{entries=JSON.parse(hidden.value||'[]')}catch(_){entries=[]}
 if(!Array.isArray(entries))entries=[];
 entries=entries.map(x=>({data:String(x.data||''),tipo:x.tipo,dia_referencia:x.dia_referencia}));
 let month=(new Date().getFullYear()===year?new Date().getMonth():1);
 const format=iso=>iso.split('-').reverse().join('/');
 const makeISO=(m,d)=>`${year}-${String(m+1).padStart(2,'0')}-${String(d).padStart(2,'0')}`;
 function render(){
  entries.sort((a,b)=>a.data.localeCompare(b.data));
  hidden.value=JSON.stringify(entries);
  list.replaceChildren();
  if(!entries.length){const empty=document.createElement('li');empty.className='dc-exception-empty';empty.textContent='Nenhuma exceção cadastrada. Dias letivos seguem os dias da semana acima.';list.append(empty)}
  entries.forEach(item=>{
   const li=document.createElement('li');
   const left=document.createElement('span');
   const tipo=item.tipo==='reposicao'?`Reposição · grade de ${['','segunda','terça','quarta','quinta','sexta','sábado'][item.dia_referencia]||''}`:'Sem aula';
   left.textContent=`${format(item.data)} · ${tipo}`;
   left.className=item.tipo==='reposicao'?'dc-exception-makeup':'dc-exception-off';
   const remove=document.createElement('button');remove.type='button';remove.className='dc-small-remove';remove.textContent='Remover';remove.setAttribute('aria-label',`Remover exceção de ${format(item.data)}`);
   remove.addEventListener('click',()=>{entries=entries.filter(x=>x.data!==item.data);render()});
   li.append(left,remove);list.append(li);
  });
  renderCalendar();
 }
 function renderTotals(){
  const working=new Set([...form.querySelectorAll('input[name="dias_semana"]:checked')].map(x=>Number(x.value)));
  const exceptions=new Map(entries.map(x=>[x.data,x.tipo]));
  const total=new Set();
  for(let n=1;n<=4;n++){
   const start=form.elements['inicio_'+n].value,end=form.elements['fim_'+n].value;
   let count=0;
   if(start && end && start<=end){
    for(let d=new Date(start+'T12:00:00Z');d<=new Date(end+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+1)){
     if(d.getUTCFullYear()!==year)continue;
     const iso=d.toISOString().slice(0,10),ex=exceptions.get(iso);
     if(ex==='reposicao'||(ex!=='sem_aula'&&working.has(d.getUTCDay()||7))){count++;total.add(iso);}
    }
   }
   document.getElementById('dc-days-'+n).textContent=count;
  }
  document.getElementById('dc-year-days').textContent=total.size;
 }
 form.querySelectorAll('input[name^="inicio_"],input[name^="fim_"]').forEach(x=>x.addEventListener('change',renderCalendar));
 function renderCalendar(){
  renderTotals();
  label.textContent=monthNames[month]+' de '+year;
  grid.replaceChildren();
  dias.forEach(x=>{const th=document.createElement('span');th.className='dc-cal-dayname';th.textContent=x;grid.append(th)});
  const first=new Date(year,month,1).getDay();
  const count=new Date(year,month+1,0).getDate();
  for(let i=0;i<first;i++){const s=document.createElement('span');grid.append(s)}
  const working=new Set([...form.querySelectorAll('input[name="dias_semana"]:checked')].map(x=>Number(x.value)));
  for(let d=1;d<=count;d++){
   const iso=makeISO(month,d);
   const ex=entries.find(x=>x.data===iso);
   const dow=new Date(year,month,d).getDay();const isoDow=dow===0?7:dow;
   const btn=document.createElement('button');btn.type='button';btn.className='dc-cal-cell';btn.textContent=d;
   if(ex)btn.classList.add(ex.tipo==='reposicao'?'dc-cal-reposicao':'dc-cal-sem-aula');
   else if(working.has(isoDow))btn.classList.add('dc-cal-letivo');
   btn.title=ex?(ex.tipo==='reposicao'?'Reposição · dia letivo':'Sem aula'):'Selecionar esta data';
   btn.setAttribute('aria-label',format(iso)+ (ex?', '+btn.title:''));
   btn.addEventListener('click',()=>{dateField.value=iso;dateField.focus();});
   grid.append(btn);
  }
 }
 const add=document.getElementById('dc-add-exception');
 add.addEventListener('click',()=>{
  const iso=dateField.value;
  if(!/^\d{4}-\d{2}-\d{2}$/.test(iso)||Number(iso.slice(0,4))!==year){alert('Escolha uma data válida do ano letivo.');return;}
  const end=typeField.value==='reposicao'?iso:(document.getElementById('dc-date-exception-end').value||iso);
  const firstDate=new Date(iso+'T12:00:00Z'),lastDate=new Date(end+'T12:00:00Z');
  const days=Math.round((lastDate-firstDate)/86400000);
  if(days<0||days>61||Number(end.slice(0,4))!==year){alert('O intervalo precisa estar no ano selecionado e ter até 62 dias.');return;}
  if(typeField.value==='reposicao'&&days>0){alert('Reposição de aula deve ser cadastrada por data.');return;}
  const novas=[];
  for(let i=0;i<=days;i++){
   const day=new Date(firstDate.getTime()+i*86400000).toISOString().slice(0,10);
   novas.push({data:day,tipo:typeField.value,dia_referencia:typeField.value==='reposicao'?Number(refField.value):null});
  }
  const replaced=new Set(novas.map(x=>x.data));
  entries=entries.filter(x=>!replaced.has(x.data)).concat(novas);
  if(entries.length>366){alert('O número de datas especiais excede o máximo do ano.');return;}
  render();
 });
 typeField.addEventListener('change',()=>{refLabel.hidden=typeField.value!=='reposicao';const end=document.getElementById('dc-date-exception-end');end.disabled=typeField.value==='reposicao';if(end.disabled)end.value='';});
 document.getElementById('dc-month-prev').addEventListener('click',()=>{month=(month+11)%12;renderCalendar()});
 document.getElementById('dc-month-next').addEventListener('click',()=>{month=(month+1)%12;renderCalendar()});
 form.querySelectorAll('input[name="dias_semana"]').forEach(c=>c.addEventListener('change',renderCalendar));
 form.addEventListener('submit',ev=>{
  hidden.value=JSON.stringify(entries);
  if(!form.querySelector('input[name="dias_semana"]:checked')){ev.preventDefault();alert('Selecione pelo menos um dia da semana com aula.');}
 });
 render();
};
if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", window.ArkDiarioConfigInit);
else window.ArkDiarioConfigInit();
