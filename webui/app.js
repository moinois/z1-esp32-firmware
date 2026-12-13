const settings = document.querySelector('#settings');
const template = document.querySelector('#setting-template');
const status = document.querySelector('#save-status');
const summary = document.querySelector('#settings-summary');
const empty = document.querySelector('#empty-settings');
const save = document.querySelector('#save');
const api = Object.freeze({
  firmwareInfo: '/api/firmware/info',
  configuration: '/api/config',
  wifiDiagnostics: '/api/wifi/diagnostics',
});
const tabs = [...document.querySelectorAll('[role="tab"]')];

/** Selects one management tab and keeps its ARIA state synchronized. */
function selectTab(selected) {
  for (const tab of tabs) {
    const active = tab === selected;
    tab.setAttribute('aria-selected', String(active));
    tab.tabIndex = active ? 0 : -1;
    document.querySelector(`#${tab.getAttribute('aria-controls')}`).hidden = !active;
  }
}

tabs.forEach((tab, index) => {
  tab.addEventListener('click', () => selectTab(tab));
  tab.addEventListener('keydown', event => {
    if (!['ArrowLeft', 'ArrowRight'].includes(event.key)) return;
    event.preventDefault();
    const offset = event.key === 'ArrowRight' ? 1 : -1;
    const next = tabs[(index + offset + tabs.length) % tabs.length];
    selectTab(next);
    next.focus();
  });
});

/** Recomputes dirty state, empty-state visibility, and the settings summary. */
function updateState() {
  const rows = [...settings.querySelectorAll('.setting-row')];
  const changed = rows.filter(item => item.dataset.originalValue !== item.querySelector('.value').value || item.dataset.isNew === 'true');
  save.disabled = changed.length === 0;
  empty.hidden = rows.length !== 0;
  summary.textContent = `${rows.filter(item => item.dataset.isNew !== 'true').length} existing setting${rows.filter(item => item.dataset.isNew !== 'true').length === 1 ? '' : 's'} loaded${changed.length ? ` · ${changed.length} unsaved change${changed.length === 1 ? '' : 's'}` : ''}`;
}

/**
 * Appends one editable configuration row while retaining its original value.
 * @param {{key: string, value: string}} setting Current key/value pair.
 * @param {boolean} isNew Whether the key exists only in this browser session.
 */
function row(setting = {key: '', value: ''}, isNew = false) {
  const fragment = template.content.cloneNode(true);
  const item = fragment.querySelector('.setting-row');
  const key = fragment.querySelector('.key');
  const value = fragment.querySelector('.value');
  const kind = fragment.querySelector('.setting-kind');
  const remove = fragment.querySelector('.remove');
  item.dataset.isNew = String(isNew);
  item.dataset.originalValue = setting.value;
  key.value = setting.key;
  key.readOnly = !isNew;
  value.value = setting.value;
  kind.textContent = isNew ? 'New' : 'Existing';
  kind.classList.toggle('new', isNew);
  remove.hidden = !isNew;
  remove.addEventListener('click', () => {
    item.remove();
    updateState();
  });
  value.addEventListener('input', updateState);
  key.addEventListener('input', updateState);
  settings.append(fragment);
}

/**
 * Fetches and decodes one JSON API resource with consistent HTTP failures.
 * @param {string} path Absolute API path on the current device.
 * @returns {Promise<object>} Parsed response document.
 */
async function json(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error(`${path} returned HTTP ${response.status}`);
  return response.json();
}

/** Reloads the authoritative config.txt settings without depending on diagnostics. */
async function loadConfiguration() {
  summary.textContent = 'Loading current settings…';
  const configuration = await json(api.configuration);
  if (!Array.isArray(configuration.settings)) throw new Error('Configuration response has no settings array');
  settings.replaceChildren();
  configuration.settings.sort((left, right) => left.key.localeCompare(right.key)).forEach(setting => row(setting, false));
  updateState();
}

/** Reloads firmware and Wi-Fi information without blocking configuration access. */
async function loadDeviceDetails() {
  const [firmwareResult, wifiResult] = await Promise.allSettled([
    json(api.firmwareInfo),
    json(api.wifiDiagnostics),
  ]);
  const firmware = firmwareResult.status === 'fulfilled' ? firmwareResult.value : null;
  const wifi = wifiResult.status === 'fulfilled' ? wifiResult.value : null;
  const details = [];
  if (firmware) details.push(`Firmware ${firmware.version}`);
  if (wifi) details.push(wifi.ipv4_address || 'no network address');
  document.querySelector('#device-status').textContent = details.length ? details.join(' · ') : 'Device information unavailable';
  const diagnostics = document.querySelector('#wifi');
  diagnostics.replaceChildren();
  const records = wifi
    ? [['Connected', wifi.connected ? 'Yes' : 'No'], ['RSSI', `${wifi.rssi_dbm} dBm`], ['Channel', wifi.channel], ['Security', wifi.authentication]]
    : [['Status', 'Unavailable']];
  for (const [label, value] of records) {
    const group = document.createElement('div');
    const term = document.createElement('dt'); term.textContent = label;
    const detail = document.createElement('dd'); detail.textContent = value;
    group.append(term, detail); diagnostics.append(group);
  }
}

/** Loads independent page regions while retaining useful partial results. */
async function load() {
  status.textContent = '';
  await Promise.all([
    loadConfiguration().catch(error => { summary.textContent = `Could not load settings: ${error.message}`; }),
    loadDeviceDetails(),
  ]);
}

document.querySelector('#reload-settings').addEventListener('click', () => load());
document.querySelector('#add-setting').addEventListener('click', () => {
  row({key: '', value: ''}, true);
  updateState();
  settings.querySelector('.setting-row:last-child .key').focus();
});
document.querySelector('#settings-form').addEventListener('submit', async event => {
  event.preventDefault();
  status.textContent = 'Saving…';
  const records = [...settings.querySelectorAll('.setting-row')]
    .filter(item => item.dataset.isNew === 'true' || item.dataset.originalValue !== item.querySelector('.value').value)
    .map(item => ({key:item.querySelector('.key').value.trim(),value:item.querySelector('.value').value}));
  try {
    for (const record of records) {
      const response = await fetch(api.configuration, {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(record)});
      if (!response.ok) throw new Error(await response.text());
    }
    await loadConfiguration();
    status.textContent = `${records.length} change${records.length === 1 ? '' : 's'} saved`;
  } catch (error) { status.textContent = `Save failed: ${error.message}`; }
});

/** Uploads one selected firmware image with progress and explicit confirmation. */
function upload(form) {
  const file = form.querySelector('.update-file').files[0];
  const progress = form.querySelector('progress');
  const message = form.querySelector('.update-status');
  const button = form.querySelector('button[type="submit"]');
  const kind = form.dataset.kind;
  if (!file) return;
  if (!window.confirm(`Install ${file.name} as the new ${kind}? The ESP32 will restart.`)) return;

  const data = new FormData();
  data.append(form.dataset.field, file, file.name);
  const request = new XMLHttpRequest();
  request.open('POST', form.dataset.endpoint, true);
  request.timeout = 120000;
  button.disabled = true;
  progress.value = 0;
  message.textContent = `Uploading ${file.name}…`;
  request.upload.onprogress = event => {
    if (!event.lengthComputable) return;
    progress.value = Math.round((event.loaded / event.total) * 100);
  };
  request.onload = () => {
    if (request.status >= 200 && request.status < 300) {
      progress.value = 100;
      message.textContent = `${kind} installed. Waiting for the ESP32 to restart…`;
      return;
    }
    button.disabled = false;
    message.textContent = `Install failed: ${request.responseText || `HTTP ${request.status}`}`;
  };
  request.onerror = () => {
    button.disabled = false;
    message.textContent = 'Install failed: connection error';
  };
  request.ontimeout = () => {
    button.disabled = false;
    message.textContent = 'Install failed: request timed out';
  };
  request.send(data);
}

document.querySelectorAll('.update-card').forEach(form => {
  form.addEventListener('submit', event => {
    event.preventDefault();
    upload(form);
  });
});

load();
