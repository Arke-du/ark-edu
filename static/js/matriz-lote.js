/* Configuração em lote da matriz curricular — Plataforma Educacional. */
(() => {
  'use strict';
  const root = document.getElementById('ark-matriz');
  if (!root) return;
  const form = document.getElementById('ark-matriz-form');
  if (!form) return;
  const $ = (selector) => root.querySelector(selector);
  const $$ = (selector) => Array.from(root.querySelectorAll(selector));
  const turmaChecks = $$('.ark-matriz-check-turma');
  const cargaInputs = $$('.ark-matriz-componente input[type="number"]');
  const etapaFiltro = $('#matriz-filtro-etapa');
  const turnoFiltro = $('#matriz-filtro-turno');
  const submit = $('#matriz-salvar');

  function atualizarFiltros() {
    const etapa = etapaFiltro.value;
    const turno = turnoFiltro.value;
    $$('.ark-matriz-turma').forEach(el => {
      el.hidden = !!((etapa && el.dataset.etapa !== etapa) || (turno && el.dataset.turno !== turno));
    });
    $$('.ark-matriz-grupo').forEach(el => {
      el.hidden = !Array.from(el.querySelectorAll('.ark-matriz-turma')).some(t => !t.hidden);
    });
  }
  function atualizarResumo() {
    const selecionadas = turmaChecks.filter(c => c.checked);
    const etapas = new Set(selecionadas.map(c => c.closest('.ark-matriz-turma').dataset.etapa));
    const preenchidas = cargaInputs.filter(c => c.value.trim() !== '');
    $('#matriz-contagem-turmas').textContent = `${selecionadas.length} turma${selecionadas.length === 1 ? '' : 's'} selecionada${selecionadas.length === 1 ? '' : 's'}`;
    $('#matriz-resumo-etapas').textContent = selecionadas.length
      ? `${etapas.size} etapa${etapas.size === 1 ? '' : 's'} · ${preenchidas.length} componente${preenchidas.length === 1 ? '' : 's'} preenchido${preenchidas.length === 1 ? '' : 's'}`
      : 'Selecione as turmas para continuar.';
    $('#matriz-revisao').textContent = `${selecionadas.length} turma${selecionadas.length === 1 ? '' : 's'} e ${preenchidas.length} carga${preenchidas.length === 1 ? '' : 's'} preenchida${preenchidas.length === 1 ? '' : 's'}.`;
    $$('.ark-matriz-componente-grupo').forEach(grupo => {
      // Mostra todos os componentes se ainda não há turmas selecionadas.
      grupo.hidden = etapas.size > 0 && !etapas.has(grupo.dataset.componenteEtapa);
    });
    submit.disabled = !selecionadas.length || !preenchidas.length;
  }
  etapaFiltro.addEventListener('change', atualizarFiltros);
  turnoFiltro.addEventListener('change', atualizarFiltros);
  $('#matriz-marcar-visiveis').addEventListener('click', () => {
    $$('.ark-matriz-turma').filter(el => !el.hidden).forEach(el => {
      el.querySelector('input').checked = true;
    }); atualizarResumo();
  });
  $('#matriz-limpar').addEventListener('click', () => {
    turmaChecks.forEach(c => { c.checked = false; }); atualizarResumo();
  });
  $$('[data-selecionar-grupo]').forEach(botao => botao.addEventListener('click', () => {
    const grupo = botao.closest('.ark-matriz-grupo');
    grupo.querySelectorAll('.ark-matriz-turma').forEach(el => { el.querySelector('input').checked = true; });
    atualizarResumo();
  }));
  turmaChecks.forEach(input => input.addEventListener('change', atualizarResumo));
  cargaInputs.forEach(input => input.addEventListener('input', atualizarResumo));
  $('#matriz-preencher-padrao').addEventListener('click', () => {
    const etapas = new Set(turmaChecks.filter(c => c.checked).map(c => c.closest('.ark-matriz-turma').dataset.etapa));
    cargaInputs.forEach(c => {
      const grupo = c.closest('.ark-matriz-componente-grupo');
      const padrao = Number(c.dataset.padrao || '0');
      if (padrao > 0 && c.value === '' && (!etapas.size || etapas.has(grupo.dataset.componenteEtapa))) c.value = padrao;
    }); atualizarResumo();
  });
  $('#matriz-limpar-cargas').addEventListener('click', () => {
    cargaInputs.forEach(c => { c.value = ''; }); atualizarResumo();
  });
  const erroBox = $('#matriz-erro');
  const confirmar = $('#matriz-confirmacao');
  let substituicaoConfirmada = false;
  function mostrarErro(mensagem) {
    erroBox.textContent = mensagem;
    erroBox.hidden = false;
    erroBox.scrollIntoView({block: 'nearest', behavior: 'smooth'});
  }
  form.addEventListener('submit', event => {
    erroBox.hidden = true;
    const selecionadas = turmaChecks.filter(c => c.checked);
    const preenchidas = cargaInputs.filter(c => c.value.trim() !== '');
    const etapas = new Set(selecionadas.map(c => c.closest('.ark-matriz-turma').dataset.etapa));
    const compativeis = preenchidas.filter(c => etapas.has(c.closest('.ark-matriz-componente-grupo').dataset.componenteEtapa));
    if (!selecionadas.length || !compativeis.length) {
      event.preventDefault();
      mostrarErro('Selecione turmas e preencha ao menos uma carga horária da mesma etapa de ensino.');
      return;
    }
    if (preenchidas.some(c => !c.checkValidity())) {
      event.preventDefault();
      mostrarErro('Confira as cargas horárias: informe números inteiros entre 0 e 40.');
      return;
    }
    const substituir = form.querySelector('input[name="politica"]:checked').value === 'substituir';
    if (substituir && !substituicaoConfirmada) {
      event.preventDefault();
      $('#matriz-confirmacao-texto').textContent = `Você selecionou ${selecionadas.length} turma(s) e ${compativeis.length} componente(s).`;
      confirmar.showModal();
    }
  });
  $('#matriz-cancelar').addEventListener('click', () => confirmar.close());
  $('#matriz-confirmar').addEventListener('click', () => {
    confirmar.close();
    substituicaoConfirmada = true;
    form.requestSubmit(submit);
  });
  const selectIndividual = $('#matriz-componente-individual');
  const cargaIndividual = $('#matriz-carga-individual');
  if (selectIndividual && cargaIndividual) {
    const sincronizar = () => {
      const option = selectIndividual.selectedOptions[0];
      cargaIndividual.value = option ? option.dataset.atual : '';
    };
    selectIndividual.addEventListener('change', sincronizar);
    sincronizar();
  }
  atualizarFiltros();
  atualizarResumo();
})();
