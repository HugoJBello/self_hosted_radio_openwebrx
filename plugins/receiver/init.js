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

  const contrastRow = document.createElement('div');
  contrastRow.id = 'yamcha-waterfall-contrast';
  contrastRow.style.cssText = 'display:flex;align-items:center;gap:8px;margin:6px 0;font-size:14px;';
  contrastRow.innerHTML = `
    <button id="yamcha-waterfall-auto-now" type="button" title="Ajustar colores a las señales visibles, sin cambiar la ganancia RF" style="min-height:32px;padding:4px 8px;border:1px solid #999;border-radius:4px;background:#333;color:#fff;font:inherit">Auto contraste</button>
    <label style="display:flex;align-items:center;gap:5px"><input id="yamcha-waterfall-auto-follow" type="checkbox">Continuo</label>`;
  const followContrast = contrastRow.querySelector('#yamcha-waterfall-auto-follow');
  contrastRow.querySelector('#yamcha-waterfall-auto-now').addEventListener('click', () => Waterfall.setAutoRange());
  followContrast.addEventListener('change', () => {
    Waterfall.toggleContinuousRange(followContrast.checked);
    if (followContrast.checked) Waterfall.setAutoRange();
  });
  controls.appendChild(contrastRow);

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

  const dspTitle = document.createElement('div');
  dspTitle.id = 'yamcha-dsp-title';
  dspTitle.className = 'openwebrx-section-divider';
  dspTitle.textContent = '▾ DSP · Audio';
  dspTitle.tabIndex = 0;
  dspTitle.setAttribute('role', 'button');
  dspTitle.setAttribute('aria-expanded', 'true');
  const dsp = document.createElement('section');
  dsp.id = 'yamcha-dsp-panel';
  dsp.setAttribute('aria-label', 'Procesamiento DSP del audio');
  dsp.style.cssText = 'display:grid;gap:8px;padding:8px 0;font-size:14px;';
  dsp.innerHTML = `
    <label style="display:flex;align-items:center;gap:8px">
      <input id="yamcha-dsp-nr" type="checkbox"> Reducción de ruido
    </label>
    <label>Nivel NR: <output id="yamcha-dsp-nr-value"></output>
      <input id="yamcha-dsp-nr-level" aria-label="Nivel de reducción de ruido" type="range" min="-20" max="20" step="1" style="width:100%">
    </label>
    <div style="display:flex;gap:5px">
      <button type="button" data-nr="-10">Suave</button>
      <button type="button" data-nr="-5">Media</button>
      <button type="button" data-nr="0">Fuerte</button>
    </div>
    <label style="display:flex;align-items:center;justify-content:space-between;gap:8px">Ancho de voz
      <select id="yamcha-dsp-width" aria-label="Ancho del filtro de voz">
        <option value="custom">Personalizado</option>
        <option value="1800">1,8 kHz</option>
        <option value="2400">2,4 kHz</option>
        <option value="2600">2,6 kHz · original</option>
        <option value="3000">3,0 kHz</option>
      </select>
    </label>
    <button id="yamcha-dsp-reset" type="button">Restaurar filtro LSB/USB</button>
    <small id="yamcha-dsp-status" aria-live="polite"></small>
    <small>Estos controles solo cambian tu audio. Un NR excesivo puede deformar la voz.</small>`;
  dsp.querySelectorAll('button,select').forEach((el) => {
    el.style.cssText = 'min-height:32px;border:1px solid #999;border-radius:4px;padding:4px 6px;background:#333;color:#fff;font:inherit;';
  });
  dspTitle.addEventListener('click', () => {
    const expanded = dspTitle.getAttribute('aria-expanded') === 'true';
    dsp.style.display = expanded ? 'none' : 'grid';
    dspTitle.setAttribute('aria-expanded', String(!expanded));
    dspTitle.textContent = (expanded ? '▸' : '▾') + ' DSP · Audio';
  });
  dspTitle.addEventListener('keydown', (event) => {
    if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); dspTitle.click(); }
  });
  controls.after(dspTitle, dsp);
  // Keep the receiver's frequency/profile controls reachable on a phone.
  if (window.matchMedia('(max-width: 700px)').matches) dspTitle.click();
  const nrEnabled = dsp.querySelector('#yamcha-dsp-nr');
  const nrLevel = dsp.querySelector('#yamcha-dsp-nr-level');
  const width = dsp.querySelector('#yamcha-dsp-width');
  const passbands = {
    1800: [300, 2100], 2400: [300, 2700],
    2600: [150, 2750], 3000: [150, 3150]
  };
  let ready = false;
  nrEnabled.addEventListener('change', () => { if (ready) UI.toggleNR(nrEnabled.checked); });
  nrLevel.addEventListener('input', () => {
    if (ready) { UI.setNR(Number(nrLevel.value)); UI.toggleNR(true); }
  });
  dsp.querySelectorAll('[data-nr]').forEach((preset) => preset.addEventListener('click', () => {
    if (ready) { UI.setNR(Number(preset.dataset.nr)); UI.toggleNR(true); }
  }));
  width.addEventListener('change', () => {
    const mode = UI.getModulation();
    const limits = passbands[width.value];
    if (!ready || !limits || !['lsb', 'usb'].includes(mode)) return;
    UI.getDemodulator().moveBandpass(
      mode === 'lsb' ? -limits[1] : limits[0],
      mode === 'lsb' ? -limits[0] : limits[1]
    );
  });
  dsp.querySelector('#yamcha-dsp-reset').addEventListener('click', () => { if (ready) restoreSsbFilters(); });
  let lastWaterfallProfile = null;
  function syncDsp() {
    if (!ready) return;
    followContrast.checked = !!Waterfall.measure_minmax_continuous;
    const profile = currentprofile.toString();
    if (profile !== lastWaterfallProfile) {
      lastWaterfallProfile = profile;
      if (Waterfall.measure_minmax_continuous) Waterfall.setAutoRange();
    }
    const mode = UI.getModulation();
    const demodulator = UI.getDemodulator();
    nrEnabled.checked = UI.nrEnabled;
    nrLevel.value = UI.nrThreshold;
    dsp.querySelector('#yamcha-dsp-nr-value').textContent = UI.nrThreshold + ' dB';
    width.disabled = !['lsb', 'usb'].includes(mode);
    const bp = demodulator.getBandpass();
    const match = Object.keys(passbands).find((key) => {
      const limits = passbands[key];
      return mode === 'lsb'
        ? bp.low_cut === -limits[1] && bp.high_cut === -limits[0]
        : mode === 'usb' && bp.low_cut === limits[0] && bp.high_cut === limits[1];
    });
    width.value = match || 'custom';
    dsp.querySelector('#yamcha-dsp-status').textContent = width.disabled
      ? 'El selector de ancho de voz se utiliza en LSB o USB.'
      : mode.toUpperCase() + ' · ' + (bp.high_cut - bp.low_cut) + ' Hz · NR ' + (UI.nrEnabled ? 'activo' : 'apagado');
  }
  setInterval(syncDsp, 300);

  // Wait for the receiver configuration before touching this browser's saved filters.
  let attempts = 0;
  const timer = setInterval(() => {
    if (++attempts > 150) { clearInterval(timer); return; }
    if (!UI.getDemodulator() || !UI.getModulation()) return;
    clearInterval(timer);
    button.disabled = false;
    ready = true;
    syncDsp();
    if (localStorage.getItem(revisionKey) !== revision) {
      restoreSsbFilters();
      localStorage.setItem(revisionKey, revision);
    }
  }, 200);
})();
