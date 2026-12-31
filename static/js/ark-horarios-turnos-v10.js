/* Plataforma Educacional V10: preenche formulário de edição de turnos sem apagar horários. */
(() => {
  'use strict';
  const form=document.getElementById('ark-config-form');
  if(!form) return;
  const dados=window.ARK_TURNOS_CONFIGURADOS||[];
  const select=form.querySelector('[name="turno"]');
  const banner=document.getElementById('ark-h-edit-banner');
  const botao=document.getElementById('ark-h-salvar-turno');
  const minutos=hora=>{const [h,m]=(hora||'00:00').split(':').map(Number);return h*60+m;};
  function carregar(turno,irAoFormulario=false){
    if(!turno)return;
    select.value=turno;
    const periodos=dados.filter(p=>p.turno===turno).sort((a,b)=>a.ordem-b.ordem);
    const aulas=periodos.filter(p=>p.tipo==='aula');
    const intervalo=periodos.find(p=>p.tipo==='intervalo');
    if(aulas.length){
      form.querySelector('[name="inicio"]').value=aulas[0].inicio;
      form.querySelector('[name="aulas"]').value=aulas.length;
      form.querySelector('[name="duracao"]').value=minutos(aulas[0].fim)-minutos(aulas[0].inicio);
      form.querySelector('[name="intervalo"]').value=intervalo?minutos(intervalo.fim)-minutos(intervalo.inicio):0;
      form.querySelector('[name="apos"]').value=intervalo?aulas.filter(a=>a.ordem<intervalo.ordem).length:0;
      botao.textContent='Salvar alterações do turno';
      banner.textContent=`Editando ${turno}: os períodos existentes serão atualizados e as aulas preservadas, quando a estrutura e as restrições permitirem.`;
      banner.classList.add('visible');
    }else{
      botao.textContent='Salvar configuração do turno';
      banner.classList.remove('visible');
    }
    if(irAoFormulario){form.scrollIntoView({behavior:'smooth',block:'center'});form.querySelector('[name="inicio"]').focus({preventScroll:true});}
  }
  document.querySelectorAll('[data-editar-turno]').forEach(button=>{
    button.addEventListener('click',()=>carregar(button.dataset.editarTurno,true));
  });
  select.addEventListener('change',()=>carregar(select.value));
  carregar(select.value);
})();
