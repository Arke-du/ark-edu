(function () {
  'use strict';
  if (!('serviceWorker' in navigator) || !window.isSecureContext) return;
  window.addEventListener('load', function () {
    navigator.serviceWorker.register('/service-worker.js', { scope:'/' }).catch(function (err) {
      console.warn('Plataforma Educacional: service worker indisponível.', err);
    });
  }, {once:true});
  // Só mostre orientações de instalação em celular, fora do app.
  var standalone = window.matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;
  if (standalone || !/Android|iPhone|iPad|iPod/i.test(navigator.userAgent)) return;
  // Não usar em scanner, para evitar sobreposição na câmera.
  if (window.location.pathname.indexOf('/scanner') >= 0) return;
  var deferredPrompt = null;
  var isIOS = /iPad|iPhone|iPod/i.test(navigator.userAgent);
  var shown = false;
  var dismissKey = 'arkedus_pwa_install_dismiss_v1';
  try { if (window.localStorage.getItem(dismissKey) === '1') return; } catch (e) {}
  function show() {
    if (shown || (!deferredPrompt && !isIOS)) return;
    shown = true;
    var panel = document.createElement('aside');
    panel.className = 'arkedus-install';
    panel.setAttribute('aria-label', 'Instalar aplicativo Plataforma Educacional');
    panel.innerHTML = '<button type="button" class="arkedus-install-close" aria-label="Fechar">×</button>' +
      '<strong class="arkedus-install-title">Plataforma Educacional no seu celular</strong>' +
      '<p class="arkedus-install-desc"></p>' +
      '<div class="arkedus-install-actions"><button type="button" class="arkedus-install-primary"></button></div>';
    var desc = panel.querySelector('.arkedus-install-desc');
    var btn = panel.querySelector('.arkedus-install-primary');
    if (isIOS) {
      desc.textContent = 'No Safari, toque em Compartilhar e selecione Adicionar à Tela de Início.';
      btn.textContent = 'Entendi';
    } else {
      desc.textContent = 'Instale o aplicativo e abra a plataforma pela tela inicial.';
      btn.textContent = 'Instalar app';
    }
    function close() { panel.remove(); shown = false; try { window.localStorage.setItem(dismissKey,'1'); } catch(e) {} }
    panel.querySelector('.arkedus-install-close').addEventListener('click', close);
    btn.addEventListener('click', function () {
      if (isIOS) { close(); return; }
      if (!deferredPrompt) return;
      var active = deferredPrompt;
      deferredPrompt = null;
      active.prompt();
      Promise.resolve(active.userChoice).then(function(){ panel.remove(); }).catch(function(){ panel.remove(); });
    });
    document.body.appendChild(panel);
  }
  window.addEventListener('beforeinstallprompt', function (e) {
    e.preventDefault();
    deferredPrompt = e;
    show();
  });
  if (isIOS) {
    window.addEventListener('DOMContentLoaded', function () {setTimeout(show, 1400);}, {once:true});
  }
  window.addEventListener('appinstalled', function () {
    var panel = document.querySelector('.arkedus-install');
    if (panel) panel.remove();
  });
})();
