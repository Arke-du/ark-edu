/* ARK PLAY V26 - associação acessível a teclado, mouse e toque. */
(function(){'use strict';
  const form=document.getElementById('apx-answer-form');
  if(!form)return;
  const selectFields=[...form.querySelectorAll('.apx-pair-drop select')];
  const chips=[...form.querySelectorAll('.apx-pair-chip')];
  const targets=[...form.querySelectorAll('.apx-pair-drop')];
  let chosen=null;
  function markChip(value){
    chosen=String(value);
    chips.forEach(c=>{let on=c.dataset.pair===chosen;c.classList.toggle('is-active',on);c.setAttribute('aria-pressed',String(on));});
  }
  function assign(target,value){
    if(value==null)return;
    const sel=target.querySelector('select'); if(!sel)return;
    const previous=selectFields.find(s=>s!==sel && s.value===String(value));
    if(previous){previous.value='';previous.dispatchEvent(new Event('change',{bubbles:true}));}
    sel.value=String(value);sel.dispatchEvent(new Event('change',{bubbles:true}));
    markChip(null);
  }
  chips.forEach(chip=>{
    chip.setAttribute('role','button');chip.setAttribute('aria-pressed','false');
    chip.addEventListener('click',()=>markChip(chip.dataset.pair));
    chip.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();markChip(chip.dataset.pair);}});
    chip.addEventListener('dragstart',e=>{e.dataTransfer.setData('text/plain',chip.dataset.pair);e.dataTransfer.effectAllowed='move';markChip(chip.dataset.pair);});
  });
  targets.forEach(target=>{
    target.addEventListener('dragover',e=>{e.preventDefault();target.classList.add('is-over');});
    target.addEventListener('dragleave',()=>target.classList.remove('is-over'));
    target.addEventListener('drop',e=>{e.preventDefault();target.classList.remove('is-over');assign(target,e.dataTransfer.getData('text/plain'));});
    target.addEventListener('click',e=>{if(chosen!==null && e.target.tagName!=='SELECT' && e.target.tagName!=='OPTION')assign(target,chosen);});
  });
  selectFields.forEach(select=>select.addEventListener('change',()=>{
    select.closest('.apx-pair-drop').classList.toggle('is-filled',Boolean(select.value));
  }));
  // Impede duplicidade de envio ao clicar repetidamente; o servidor ainda valida tudo.
  form.addEventListener('submit',e=>{
    if(selectFields.length && new Set(selectFields.map(s=>s.value)).size!==selectFields.length){
      e.preventDefault();alert('Associe cada conceito a uma resposta diferente.');return;
    }
    const submit=form.querySelector('button[type=submit]');if(submit){submit.disabled=true;submit.textContent='Registrando resposta…';}
  });
})();
