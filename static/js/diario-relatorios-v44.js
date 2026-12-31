/* Plataforma Educacional V44 — navegação assíncrona e pré-visualização de relatórios. */
(() => {
  'use strict';
  let controller = null;
  let seq = 0;
  function root() { return document.getElementById('dc-report-root'); }
  function bind() {
    const r = root(), f = r?.querySelector('#dc-report-filter');
    if (!f) return;
    const selects = [...f.querySelectorAll('select')];
    const fields = ['escola','turma','componente'];
    const setStatus = (txt,isLoading) => {
      const status = r.querySelector('#dc-report-loading');
      if (status) {status.textContent=txt;status.dataset.loading=String(isLoading);}
    };
    const load = async (changed) => {
      if (controller) controller.abort();
      controller = new AbortController();
      const current = ++seq;
      const params = new URLSearchParams(new FormData(f));
      if (changed && fields.includes(changed)) {
        // Quando a escola ou a turma muda, não reaproveitar seleções de outro vínculo.
        fields.slice(fields.indexOf(changed)+1).forEach(key=>params.delete(key));
      }
      const url = f.action + '?' + params.toString();
      setStatus('Atualizando pré-visualização…',true);
      try {
        const response=await fetch(url,{credentials:'same-origin',headers:{'X-Requested-With':'XMLHttpRequest'},signal:controller.signal});
        if (!response.ok) throw new Error(`Não foi possível consultar (HTTP ${response.status}).`);
        const doc=new DOMParser().parseFromString(await response.text(),'text/html');
        const incoming=doc.querySelector('#dc-report-root');
        if (!incoming) throw new Error('A resposta não contém o relatório esperado.');
        if (current !== seq) return;
        r.replaceWith(document.importNode(incoming,true));
        history.pushState({arkedusReport:true},'',url);
        document.title=doc.title||document.title;
        bind();
        root()?.querySelector('#dc-report-loading')?.replaceChildren(document.createTextNode('Pré-visualização atualizada'));
      } catch (error) {
        if(error.name==='AbortError')return;
        setStatus(error.message||'Erro ao atualizar.',false);
      }
    };
    selects.forEach(select=>select.addEventListener('change',()=>load(select.name)));
    f.addEventListener('submit',event=>{event.preventDefault();load(null);});
    r.querySelector('#dc-report-print')?.addEventListener('click',()=>window.print());
    r.querySelector('#dc-print-preview')?.addEventListener('click',()=>{
      const preview=r.querySelector('#dc-print');
      if (!preview) return;
      preview.classList.toggle('dc-report-print-preview');
      preview.scrollIntoView({behavior:'smooth',block:'start'});
    });
  }
  window.addEventListener('popstate',()=>{if(root())window.location.reload();});
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',bind);else bind();
})();
