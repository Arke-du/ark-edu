'use strict';
(function(){
  const seletor = document.querySelector('[data-select-turma]');
  if(seletor) seletor.addEventListener('change',function(){
    const url=new URL(this.dataset.destino,window.location.origin);
    if(this.value) url.searchParams.set('turma_id',this.value);
    window.location.assign(url.toString());
  });
  const busca=document.getElementById('jornada-busca');
  if(busca){
    const cards=[...document.querySelectorAll('[data-jornada-busca]')];
    const aviso=document.getElementById('jornada-sem-resultados');
    busca.addEventListener('input',()=>{
      const q=busca.value.toLocaleLowerCase('pt-BR').trim();
      let visiveis=0;
      cards.forEach(c=>{c.hidden=!c.dataset.jornadaBusca.includes(q);if(!c.hidden)visiveis++;});
      if(aviso)aviso.hidden=visiveis>0;
    });
  }
})();
