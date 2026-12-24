(()=>{'use strict';const modal=document.getElementById('ark-h-excluir-modal');if(!modal)return;
const input=document.getElementById('ark-h-palavra'),btn=document.getElementById('ark-h-confirmar');
document.querySelectorAll('[data-excluir-turno]').forEach(b=>b.addEventListener('click',()=>{
if(Number(b.dataset.ocupado)>0){alert('Este turno possui aulas alocadas. Remova-as primeiro.');return;}
document.getElementById('ark-h-turno-excluir').value=b.dataset.excluirTurno;
document.getElementById('ark-h-turno-label').textContent=b.dataset.excluirTurno;input.value='';btn.disabled=true;modal.showModal();input.focus();}));
input.addEventListener('input',()=>btn.disabled=input.value.trim().toUpperCase()!=='EXCLUIR');
for(const id of ['ark-h-cancelar','ark-h-cancelar-topo'])document.getElementById(id).addEventListener('click',()=>modal.close());
document.getElementById('ark-h-excluir-form').addEventListener('submit',e=>{if(input.value.trim().toUpperCase()!=='EXCLUIR'){e.preventDefault();}});
})();
