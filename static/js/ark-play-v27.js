/* ARK PLAY V27: filtros progressivos; não altera questões nem dados do servidor. */
(()=>{'use strict';
 const filterButtons=[...document.querySelectorAll('[data-missao-filtro]')];
 const cards=[...document.querySelectorAll('.apx-missao-filtravel')];
 if(filterButtons.length){
   function filter(state){
     let count=0;
     cards.forEach(c=>{const show=c.dataset.estado===state;c.hidden=!show;if(show)count++;});
     filterButtons.forEach(b=>{const active=b.dataset.missaoFiltro===state;b.classList.toggle('is-current',active);b.setAttribute('aria-pressed',String(active));});
     const title=document.getElementById('apx-titulo-filtro');
     if(title)title.textContent={'pendente':'Missões pendentes','concluida':'Missões concluídas','perdida':'Missões perdidas'}[state];
     const empty=document.getElementById('apx-missoes-vazio');if(empty){empty.hidden=count!==0;empty.querySelector('h3').textContent='Nenhuma missão '+({'pendente':'pendente','concluida':'concluída','perdida':'perdida'}[state]);}
   }
   filterButtons.forEach(b=>b.addEventListener('click',()=>filter(b.dataset.missaoFiltro)));
   filter('pendente');
 }
 const rows=[...document.querySelectorAll('.apx-qitem')];if(!rows.length)return;
 const search=document.getElementById('apx-q-search'),source=document.getElementById('apx-q-source'),level=document.getElementById('apx-q-level'),subject=document.getElementById('apx-q-subject');
 const selected=document.getElementById('apx-q-selecionadas');const count=document.getElementById('apx-q-contagem');const empty=document.getElementById('apx-q-vazio');
 const normalize=t=>(t||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLocaleLowerCase('pt-BR');
 function update(){
   let shown=0;
   rows.forEach(r=>{const visible=(!search.value||normalize(r.dataset.busca).includes(normalize(search.value)))&&(!source.value||r.dataset.origem===source.value)&&(!level.value||r.dataset.dificuldade===level.value)&&(!subject.value||r.dataset.assunto===subject.value);r.hidden=!visible;if(visible)shown++;});
   const num=rows.filter(r=>r.querySelector('input[type=checkbox]').checked).length;
   if(selected)selected.textContent=num;if(count)count.firstChild.textContent=shown+' de '+rows.length+' questões exibidas · ';
   if(empty)empty.hidden=shown!==0;
 }
 [search,source,level,subject].forEach(el=>el.addEventListener('input',update));
 rows.forEach(r=>r.querySelector('input[type=checkbox]').addEventListener('change',e=>{
   const checked=rows.filter(x=>x.querySelector('input[type=checkbox]').checked).length;
   if(checked>12){e.target.checked=false;alert('Selecione no máximo 12 questões por missão.');}update();
 }));
 const form=document.querySelector('form[method=post]');if(form)form.addEventListener('submit',e=>{
   const chosen=rows.filter(r=>r.querySelector('input[type=checkbox]').checked).length;
   if(chosen<1||chosen>12){e.preventDefault();alert('Selecione entre 1 e 12 questões.');return;}
   const start=form.querySelector('[name=inicio_br]').value.trim(),end=form.querySelector('[name=fim_br]').value.trim();
   if(Boolean(start)!==Boolean(end)){e.preventDefault();alert('Informe a abertura e o encerramento ou deixe ambos em branco.');}
 });
 update();
})();
