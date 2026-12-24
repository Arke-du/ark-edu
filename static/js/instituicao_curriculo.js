/* Currículo da instituição: carga horária e vínculo de turmas por componente. */
(function () {
  'use strict';
  const initial = window.ARKEDUS_CURRICULO_DADOS || {modo:'novo',turmas:[],componentes:[]};
  const key = (etapa, nome) => JSON.stringify([String(etapa).trim().toLocaleLowerCase('pt-BR'),String(nome).trim().toLocaleLowerCase('pt-BR')]);
  const cache = new Map();
  (initial.componentes || []).forEach(c => cache.set(key(c.etapa,c.nome), {
    carga_semanal: String(c.carga_semanal ?? 0),
    carga_anual: String(c.carga_anual ?? 0),
    turmas: new Set((c.turmas || []).map(String))
  }));
  const turmasNovas = [];
  let contadorTurmas = 0;
  function elt(tag, cls, texto) {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    if (texto !== undefined) el.textContent = texto;
    return el;
  }
  function etapasMarcadas() {
    return [...document.querySelectorAll('.etapa-checkbox:checked')].map(el => el.dataset.etapa);
  }
  function capturarCampos() {
    document.querySelectorAll('#ark-lista-curriculo .ark-ct-item').forEach(row => {
      const current = cache.get(row.dataset.chave) || {carga_semanal:'0',carga_anual:'0',turmas:new Set()};
      current.carga_semanal = row.querySelector('[data-campo="semanal"]').value;
      current.carga_anual = row.querySelector('[data-campo="anual"]').value;
      // Guarda apenas turmas visíveis; preserva vínculos do histórico não exibido
      // para que salvar a instituição não apague configurações de anos anteriores.
      const visiveis = [...row.querySelectorAll('[data-turma]')].map(e => e.value);
      visiveis.forEach(id => current.turmas.delete(id));
      row.querySelectorAll('[data-turma]:checked').forEach(e => current.turmas.add(e.value));
      cache.set(row.dataset.chave, current);
    });
  }
  function classesDisponiveis() {
    const existentes = (initial.turmas || []).map(t => ({
      id:String(t.id),nome:String(t.nome),ano:String(t.ano || ''),
      turno:String(t.turno || ''),etapa:String(t.etapa || '')
    }));
    return existentes.concat(turmasNovas.map(t => ({...t,id:t.temp_id})));
  }
  function atualizarOpcoesDeEtapa(el, escolha) {
    const etapas = etapasMarcadas();
    el.replaceChildren();
    el.appendChild(new Option('Selecione a etapa',''));
    etapas.forEach(nome => el.appendChild(new Option(nome,nome)));
    if (etapas.includes(escolha)) el.value = escolha;
  }
  function pintarTurmas() {
    const div = document.getElementById('ark-lista-turmas-iniciais');
    if (!div) return;
    div.replaceChildren();
    turmasNovas.forEach(t => {
      const linha = elt('div','ark-ct-turma-nova');
      function campo(titulo, valor, tipo, attr) {
        const wrap = elt('div','ark-ct-campo');
        const lab = elt('label',null,titulo);
        const input = elt(tipo);
        if (tipo === 'input') { input.type='text'; input.maxLength=120; input.value=valor; }
        input.required=true;
        input.addEventListener('input', () => {t[attr] = input.value;});
        input.addEventListener('change',() => {t[attr] = input.value; if(attr==='etapa') pintarComponentes();});
        wrap.append(lab,input); linha.append(wrap);
        return input;
      }
      campo('Nome da turma',t.nome,'input','nome').placeholder='Ex.: 1º Ano A';
      const serie = campo('Série/Ano',t.ano,'input','ano'); serie.placeholder='Ex.: 1º Ano'; serie.maxLength=60;
      const etapa = campo('Etapa de ensino',t.etapa,'select','etapa');
      atualizarOpcoesDeEtapa(etapa,t.etapa);
      const turno = campo('Turno',t.turno,'select','turno');
      ['Matutino','Vespertino','Noturno','Integral'].forEach(x => turno.appendChild(new Option(x,x)));
      turno.value=t.turno;
      const remover = elt('button','ark-ct-remover','Remover'); remover.type='button';
      remover.setAttribute('aria-label','Remover turma '+t.nome);
      remover.addEventListener('click',() => {
        turmasNovas.splice(turmasNovas.indexOf(t),1);
        for(const item of cache.values()) item.turmas.delete(t.temp_id);
        pintarTurmas();pintarComponentes();
      });
      linha.append(remover); div.append(linha);
    });
    document.getElementById('ark-turmas-vazias').hidden = !!turmasNovas.length;
  }
  function componentesAtuais() {
    const result = [];
    document.querySelectorAll('#componentes-container .componente-checkbox:checked').forEach(input => {
      try {
        const val = JSON.parse(input.value);
        if(val.etapa && val.nome) result.push({etapa:String(val.etapa),nome:String(val.nome)});
      } catch (_) { /* Ignora input inválido gerado fora do formulário */ }
    });
    return result;
  }
  function pintarComponentes() {
    capturarCampos();
    const div = document.getElementById('ark-lista-curriculo');
    const componentes = componentesAtuais();
    div.replaceChildren();
    document.getElementById('ark-sem-componentes').hidden=componentes.length>0;
    const grupos = new Map();
    componentes.forEach(c => {
      if(!grupos.has(c.etapa))grupos.set(c.etapa,[]);
      grupos.get(c.etapa).push(c);
    });
    grupos.forEach((lista, etapa) => {
      const sec = elt('section','ark-ct-grupo');
      sec.appendChild(elt('h3',null,etapa));
      lista.forEach(c => {
        const k = key(c.etapa,c.nome);
        if(!cache.has(k))cache.set(k,{carga_semanal:'0',carga_anual:'0',turmas:new Set()});
        const dados = cache.get(k);
        const row=elt('div','ark-ct-item'); row.dataset.chave=k;
        row.appendChild(elt('div','ark-ct-item-nome',c.nome));
        function numero(rotulo, field, max, valor) {
          const wrap=elt('div','ark-ct-campo');
          const lab=elt('label',null,rotulo);
          const input=elt('input');
          input.type='number';input.min='0';input.max=String(max);input.step='1';
          input.value=valor;input.dataset.campo=field;input.setAttribute('aria-label',rotulo+' de '+c.nome);
          wrap.append(lab,input);row.append(wrap);
        }
        numero('Aulas por semana','semanal',40,dados.carga_semanal);
        numero('Horas por ano','anual',5000,dados.carga_anual);
        const classes=classesDisponiveis().filter(t => t.etapa===etapa);
        const detail=elt('details','ark-ct-dropdown');
        const selecionadas=classes.filter(t=>dados.turmas.has(t.id)).length;
        const summary=elt('summary',null,classes.length ? `Turmas vinculadas: ${selecionadas} de ${classes.length}`:'Nenhuma turma cadastrada');
        detail.appendChild(summary);
        const body=elt('div','ark-ct-links');
        if(classes.length){
          const todos=elt('label','ark-ct-select-all');
          const checkAll=elt('input');checkAll.type='checkbox';
          checkAll.checked=selecionadas===classes.length;
          checkAll.indeterminate=selecionadas>0 && selecionadas<classes.length;
          todos.append(checkAll,document.createTextNode('Selecionar todas as turmas'));
          body.append(todos);
          classes.forEach(t => {
            const label=elt('label');
            const input=elt('input');input.type='checkbox';input.value=t.id;input.dataset.turma='1';
            input.checked=dados.turmas.has(t.id);
            label.append(input,document.createTextNode(`${t.nome} · ${t.ano} · ${t.turno}`));
            body.append(label);
            input.addEventListener('change',()=>{
              const cks=[...body.querySelectorAll('[data-turma]')];
              const qtd=cks.filter(x=>x.checked).length;
              checkAll.checked=qtd===cks.length;checkAll.indeterminate=qtd>0 && qtd<cks.length;
              summary.textContent=`Turmas vinculadas: ${qtd} de ${cks.length}`;
            });
          });
          checkAll.addEventListener('change',()=>{
            body.querySelectorAll('[data-turma]').forEach(x => {x.checked=checkAll.checked;});
            checkAll.indeterminate=false;
            summary.textContent=`Turmas vinculadas: ${checkAll.checked ? classes.length : 0} de ${classes.length}`;
          });
        } else {body.appendChild(elt('p','ark-ct-sem-turma',initial.modo==='novo'?'Cadastre uma turma inicial acima para vinculá-la.':'Cadastre uma turma no menu Turmas para vinculá-la.'));}
        detail.appendChild(body);
        row.appendChild(detail);
        sec.appendChild(row);
      });
      div.appendChild(sec);
    });
  }
  function prepararForm() {
    const form=document.getElementById('form-instituicao');
    if(!form || !document.getElementById('ark-config-curriculo'))return;
    const add=document.getElementById('ark-adicionar-turma');
    if(add) add.addEventListener('click',()=>{
      const etapa=etapasMarcadas()[0] || '';
      if(!etapa){window.alert('Selecione primeiro a etapa de ensino da instituição.');return;}
      turmasNovas.push({temp_id:'nova_'+(++contadorTurmas),nome:'',ano:'',etapa,turno:'Matutino'});
      pintarTurmas();pintarComponentes();
    });
    const origem=document.getElementById('componentes-container');
    if(origem) {
      origem.addEventListener('change', () => {setTimeout(pintarComponentes,0);});
      new MutationObserver(() => {setTimeout(pintarComponentes,0);}).observe(origem,{childList:true,subtree:true});
    }
    document.querySelectorAll('.etapa-checkbox').forEach(x=>x.addEventListener('change',()=>{
      for(const t of turmasNovas) if(!etapasMarcadas().includes(t.etapa)) t.etapa=etapasMarcadas()[0] || '';
      pintarTurmas();setTimeout(pintarComponentes,0);
    }));
    form.addEventListener('submit',function(event){
      capturarCampos();
      const componentes=componentesAtuais();
      const lista=componentes.map(c=>{
        const obj=cache.get(key(c.etapa,c.nome)) || {carga_semanal:'0',carga_anual:'0',turmas:new Set()};
        // Turmas de anos históricos são preservadas em cache, mas não são
        // enviadas para esta tela; só transmite as turmas do ano ativo.
        const atuais=new Set(classesDisponiveis().map(t=>t.id));
        return {...c,carga_semanal:obj.carga_semanal || '0',carga_anual:obj.carga_anual || '0',
          turmas:[...obj.turmas].filter(id=>atuais.has(id))};
      });
      document.getElementById('ark-curriculo-json').value=JSON.stringify(lista);
      const draft=document.getElementById('ark-turmas-json');
      if(draft)draft.value=JSON.stringify(turmasNovas);
      for(const c of lista){
        for (const [desc, val, max] of [['aulas semanais',c.carga_semanal,40],['horas anuais',c.carga_anual,5000]]) {
          if(!/^\d+$/.test(String(val)) || +val>max) {
            event.preventDefault();window.alert(`Preencha ${desc} de ${c.nome} com número inteiro de 0 a ${max}.`);return;
          }
        }
      }
    });
    pintarTurmas();pintarComponentes();
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',prepararForm);
  else prepararForm();
})();
