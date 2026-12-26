/* ARK PLAY V28 — filtros client-side, seleção acessível e calendário brasileiro. */
(()=>{'use strict';
 const norm=s=>String(s||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLocaleLowerCase('pt-BR').trim();
 // Filtros de missões da equipe pedagógica.
 const missions=[...document.querySelectorAll('.apx-prof-mission')];
 if(missions.length){
   const fields=['search','class','subject','status','school'].map(n=>document.getElementById('apx-mf-'+n));
   const count=document.getElementById('apx-mf-count'),empty=document.getElementById('apx-mf-empty');
   const filter=()=>{
     let visible=0;
     missions.forEach(card=>{
       const keep=(!fields[0].value||norm(card.dataset.titulo).includes(norm(fields[0].value)))&&
                  (!fields[1].value||card.dataset.turma===fields[1].value)&&
                  (!fields[2].value||card.dataset.disciplina===fields[2].value)&&
                  (!fields[3].value||card.dataset.situacao===fields[3].value)&&
                  (!fields[4]?.value||card.dataset.escola===fields[4].value);
       card.hidden=!keep;if(keep)visible++;
     });
     if(count)count.textContent=`${visible} de ${missions.length} missões exibidas`;
     if(empty)empty.hidden=visible!==0;
   };
   fields.forEach(f=>f&&f.addEventListener('input',filter));
   document.getElementById('apx-mf-clear')?.addEventListener('click',()=>{fields.forEach(f=>{if(f)f.value='';});filter();});
   filter();
 }
 // Filtros da página do estudante.
 const missionButtons=[...document.querySelectorAll('[data-missao-filtro]')];
 const alunoMissions=[...document.querySelectorAll('.apx-missao-filtravel')];
 if(missionButtons.length){
   const update=state=>{
     let visible=0;
     alunoMissions.forEach(card=>{const show=card.dataset.estado===state;card.hidden=!show;if(show)visible++;});
     missionButtons.forEach(b=>{const active=b.dataset.missaoFiltro===state;b.classList.toggle('is-current',active);b.setAttribute('aria-pressed',String(active));});
     const title=document.getElementById('apx-titulo-filtro');if(title)title.textContent={pendente:'Missões pendentes',concluida:'Missões concluídas',perdida:'Missões perdidas',agendada:'Missões programadas'}[state];
     const empty=document.getElementById('apx-missoes-vazio');if(empty){empty.hidden=visible!==0;const h=empty.querySelector('h3');if(h)h.textContent='Nenhuma missão '+{pendente:'pendente',concluida:'concluída',perdida:'perdida',agendada:'programada'}[state];}
   };
   missionButtons.forEach(b=>b.addEventListener('click',()=>update(b.dataset.missaoFiltro)));
   update('pendente');
 }
 const rows=[...document.querySelectorAll('.apx-qitem')];
 if(rows.length){
   const ids=['search','source','level','discipline','subject','skill','descriptor','compatible'];
   const fields=Object.fromEntries(ids.map(id=>[id,document.getElementById('apx-q-'+id)]));
   const counter=document.getElementById('apx-q-contagem'),selected=document.getElementById('apx-q-selecionadas'),empty=document.getElementById('apx-q-vazio');
   const filter=()=>{
     let shown=0;
     rows.forEach(row=>{
       const show=(!fields.search?.value||norm(row.dataset.busca).includes(norm(fields.search.value)))&&
         (!fields.source?.value||row.dataset.origem===fields.source.value)&&
         (!fields.level?.value||row.dataset.dificuldade===fields.level.value)&&
         (!fields.discipline?.value||row.dataset.disciplina===fields.discipline.value)&&
         (!fields.subject?.value||row.dataset.assunto===fields.subject.value)&&
         (!fields.skill?.value||row.dataset.habilidade===fields.skill.value)&&
         (!fields.descriptor?.value||row.dataset.descritor===fields.descriptor.value)&&
         (!fields.compatible?.value||row.dataset.compativel===fields.compatible.value);
       row.hidden=!show;if(show)shown++;
     });
     const checked=rows.filter(r=>r.querySelector('input[type=checkbox]')?.checked).length;
     if(selected)selected.textContent=String(checked);
     if(counter){const node=counter.firstChild;if(node)node.textContent=`${shown} de ${rows.length} questões exibidas · `;}
     if(empty)empty.hidden=shown!==0;
   };
   Object.values(fields).forEach(el=>el?.addEventListener('input',filter));
   rows.forEach(row=>row.querySelector('input[type=checkbox]')?.addEventListener('change',e=>{
     const checked=rows.filter(r=>r.querySelector('input[type=checkbox]')?.checked).length;
     if(checked>12){e.target.checked=false;alert('Escolha no máximo 12 questões.');} filter();
   }));
   filter();
 }
 const post=document.querySelector('.apx-v28 form[method="post"]');
 if(post){
   const brFields=[...post.querySelectorAll('[name="abertura_data"],[name="encerramento_data"]')];
   brFields.forEach(input=>{
     input.addEventListener('input',()=>{
       let v=input.value.replace(/\D/g,'').slice(0,8);
       if(v.length>4)v=v.slice(0,2)+'/'+v.slice(2,4)+'/'+v.slice(4);
       else if(v.length>2)v=v.slice(0,2)+'/'+v.slice(2);
       input.value=v;
     });
   });
   ['abertura_hora','encerramento_hora'].forEach(name=>{
     const field=post.querySelector(`[name="${name}"]`);
     field?.addEventListener('input',()=>{
       const digits=field.value.replace(/\D/g,'').slice(0,4);
       field.value=digits.length>2?digits.slice(0,2)+':'+digits.slice(2):digits;
     });
   });
   post.addEventListener('submit',e=>{
     const chosen=rows.filter(r=>r.querySelector('input[type=checkbox]')?.checked).length;
     if(chosen<1||chosen>12){e.preventDefault();alert('Selecione entre 1 e 12 questões.');return;}
     const a=post.querySelector('[name="abertura_data"]')?.value.trim()||'';
     const b=post.querySelector('[name="encerramento_data"]')?.value.trim()||'';
     if(Boolean(a)!==Boolean(b)){e.preventDefault();alert('Informe as duas datas ou deixe ambas em branco.');return;}
     if(a && (!/^\d{2}\/\d{2}\/\d{4}$/.test(a)||!/^\d{2}\/\d{2}\/\d{4}$/.test(b))){
       e.preventDefault();alert('Use a data no formato DD/MM/AAAA.');
     }
   });
 }
})();
