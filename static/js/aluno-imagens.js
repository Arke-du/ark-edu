/* Plataforma Educacional: diagnóstico acessível para imagens de questões ausentes. */
(function () {
  'use strict';
  const seletor = '.aluno-enunciado img, .aluno-revisao-item img, .aluno-prova-coluna img';
  function indicarFalha(img) {
    if (!img || img.dataset.arkedusImagemErro) return;
    img.dataset.arkedusImagemErro = '1';
    img.hidden = true;
    img.style.display = 'none';
    const aviso = document.createElement('span');
    aviso.className = 'aluno-imagem-indisponivel';
    aviso.setAttribute('role', 'status');
    aviso.textContent = 'Imagem não disponível. Verifique se o arquivo da questão permanece salvo no servidor.';
    img.insertAdjacentElement('afterend', aviso);
  }
  function verificar(img) {
    if (!img || img.dataset.arkedusImagemVerificada) return;
    img.dataset.arkedusImagemVerificada = '1';
    img.addEventListener('error', () => indicarFalha(img));
    if (img.complete && !img.naturalWidth) indicarFalha(img);
  }
  function procurar() { document.querySelectorAll(seletor).forEach(verificar); }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', procurar, { once: true });
  } else procurar();
  new MutationObserver(registros => {
    if (registros.some(r => r.addedNodes.length)) procurar();
  }).observe(document.documentElement, { childList: true, subtree: true });
})();
