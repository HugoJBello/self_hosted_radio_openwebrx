(() => {
  const revisionKey = 'yamcha-ssb-filter-reset';
  const revision = '20261222-1';

  function restoreSsbFilters() {
    ['lsb', 'usb'].forEach((mode) => LS.delete('bp-' + mode));
    const modulation = UI.getModulation();
    if (modulation === 'lsb' || modulation === 'usb') {
      const frequency = UI.getFrequency();
      const defaults = Modes.findByModulation(modulation).bandpass;
      UI.getDemodulator().setBandpass({
        low_cut: defaults.low_cut,
        high_cut: defaults.high_cut
      });
      UI.setFrequency(frequency, false);
    }
    UI.showBubble('Filtro LSB/USB restaurado');
  }

  const controls = document.querySelector('#openwebrx-section-controls + .openwebrx-section');
  if (!controls || document.getElementById('yamcha-restore-ssb-filter')) return;

  const row = document.createElement('div');
  row.className = 'openwebrx-panel-line';
  const button = document.createElement('button');
  button.id = 'yamcha-restore-ssb-filter';
  button.type = 'button';
  button.className = 'openwebrx-button';
  button.textContent = 'Restaurar filtro LSB/USB';
  button.title = 'Recuperar el ancho original sin cambiar la frecuencia';
  button.style.cssText = 'width:100%;min-height:32px;height:auto;padding:6px;border:0;color:inherit;font:inherit;';
  button.disabled = true;
  button.addEventListener('click', restoreSsbFilters);
  row.appendChild(button);
  controls.appendChild(row);

  // Wait for the receiver configuration before touching this browser's saved filters.
  let attempts = 0;
  const timer = setInterval(() => {
    if (++attempts > 150) { clearInterval(timer); return; }
    if (!UI.getDemodulator() || !UI.getModulation()) return;
    clearInterval(timer);
    button.disabled = false;
    if (localStorage.getItem(revisionKey) !== revision) {
      restoreSsbFilters();
      localStorage.setItem(revisionKey, revision);
    }
  }, 200);
})();
