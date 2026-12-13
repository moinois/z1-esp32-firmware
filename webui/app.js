const settings = document.querySelector('#settings');
const template = document.querySelector('#setting-template');
const status = document.querySelector('#save-status');
const summary = document.querySelector('#settings-summary');
const empty = document.querySelector('#empty-settings');
const save = document.querySelector('#save');
const api = Object.freeze({
  firmwareInfo: '/api/firmware/info',
  configuration: '/api/config',
  settingsSchema: '/settings-schema.json',
  wifiDiagnostics: '/api/wifi/diagnostics',
});
const tabs = [...document.querySelectorAll('[role="tab"]')];
let settingsSchema = {groups: {}, settings: {}};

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

/** Returns schema metadata for an exact configuration key, ignoring key case. */
function definitionFor(key) {
  return settingsSchema.settings?.[key.trim().toUpperCase()] ?? null;
}

/** Summarizes one schema-backed value type and its enforced bounds. */
function valueHelp(definition) {
  if (!definition) return 'Text · no schema metadata';
  const typeNames = {boolean: 'Boolean', integer: 'Integer', float: 'Decimal number', string: 'Text'};
  const parts = [typeNames[definition.type] ?? definition.type];
  if (definition.unit) parts.push(definition.unit);
  if (definition.options) parts.push(`${definition.options.length} choices`);
  if (definition.min !== undefined && definition.max !== undefined) parts.push(`${definition.min}–${definition.max}`);
  else if (definition.min !== undefined) parts.push(`minimum ${definition.min}`);
  else if (definition.max !== undefined) parts.push(`maximum ${definition.max}`);
  return parts.join(' · ');
}

/** Builds the value control selected by one setting definition. */
function replaceValueControl(item, definition, currentValue) {
  const container = item.querySelector('.value-control');
  const control = document.createElement(definition?.options ? 'select' : 'input');
  control.className = 'value';
  control.required = true;
  control.setAttribute('aria-label', `Value for ${definition?.label || item.querySelector('.key').value || 'setting'}`);

  if (definition?.options) {
    const known = definition.options.some(option => String(option.value) === currentValue);
    if (!known) {
      const current = document.createElement('option');
      current.value = currentValue;
      current.textContent = currentValue ? `Current value: ${currentValue}` : 'Select a value';
      current.disabled = currentValue === '';
      control.append(current);
    }
    for (const optionDefinition of definition.options) {
      const option = document.createElement('option');
      option.value = String(optionDefinition.value);
      option.textContent = optionDefinition.label;
      control.append(option);
    }
  } else {
    control.type = ['integer', 'float'].includes(definition?.type) ? 'number' : 'text';
    if (control.type === 'text') control.maxLength = 255;
    if (definition?.type === 'integer') control.step = String(definition.step ?? 1);
    if (definition?.type === 'float') control.step = String(definition.step ?? 'any');
    if (definition?.min !== undefined) control.min = String(definition.min);
    if (definition?.max !== undefined) control.max = String(definition.max);
  }

  control.value = currentValue;
  control.addEventListener('input', updateState);
  control.addEventListener('change', updateState);
  container.replaceChildren(control);
  item.querySelector('.value-help').textContent = valueHelp(definition);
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
  const remove = fragment.querySelector('.remove');
  const identity = fragment.querySelector('.setting-identity');
  const definition = definitionFor(setting.key);
  item.dataset.isNew = String(isNew);
  item.dataset.originalValue = setting.value;
  key.value = setting.key;
  identity.hidden = isNew;
  fragment.querySelector('.setting-control').hidden = !isNew;
  const label = fragment.querySelector('.setting-label');
  label.textContent = definition?.label ?? setting.key;
  if (!definition) label.title = setting.key;
  const description = fragment.querySelector('.setting-description');
  description.textContent = definition?.description ?? 'No user-facing description is available for this setting.';
  remove.hidden = !isNew;
  replaceValueControl(item, definition, setting.value);
  remove.addEventListener('click', () => {
    item.remove();
    if (!settings.querySelector('.setting-row[data-is-new="true"]')) {
      settings.querySelector('.setting-group[data-group="new"]')?.remove();
    }
    updateState();
  });
  key.addEventListener('input', () => {
    const currentValue = item.querySelector('.value').value;
    replaceValueControl(item, definitionFor(key.value), currentValue);
    updateState();
  });
  return fragment;
}

/** Appends one full-width group heading followed by its setting rows. */
function appendGroup(name, group, records, isNew = false) {
  if (records.length === 0) return;
  const heading = document.createElement('tr');
  heading.className = 'setting-group';
  heading.dataset.group = name;
  const cell = document.createElement('th');
  cell.colSpan = 2;
  cell.scope = 'rowgroup';
  const label = document.createElement('span');
  label.className = 'setting-group-title';
  label.textContent = group.label;
  const detail = document.createElement('span');
  detail.className = 'setting-group-description';
  detail.textContent = group.description;
  cell.append(label, detail);
  heading.append(cell);
  settings.append(heading);
  records.forEach(record => settings.append(row(record, isNew)));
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
  const [configuration, schema] = await Promise.all([
    json(api.configuration),
    json(api.settingsSchema).catch(() => ({groups: {}, settings: {}})),
  ]);
  if (!Array.isArray(configuration.settings)) throw new Error('Configuration response has no settings array');
  settingsSchema = schema;
  settings.replaceChildren();
  const ordered = [...configuration.settings].sort((left, right) => left.key.localeCompare(right.key));
  const fallbackGroups = {
    camera: {label: 'Camera Settings', description: 'Video stream and time-lapse recording.', order: 10},
    machine: {label: 'Machine Settings', description: 'Operation, motion, safety, accessories, and connectivity.', order: 20},
  };
  const groups = {...fallbackGroups, ...settingsSchema.groups};
  const grouped = new Map();
  for (const setting of ordered) {
    const name = definitionFor(setting.key)?.group ?? (setting.key.startsWith('*') ? 'camera' : 'machine');
    if (!grouped.has(name)) grouped.set(name, []);
    grouped.get(name).push(setting);
  }
  [...grouped.entries()]
    .sort(([left], [right]) => (groups[left]?.order ?? 100) - (groups[right]?.order ?? 100))
    .forEach(([name, records]) => appendGroup(name, groups[name] ?? {label: name, description: ''}, records));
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
  if (!settings.querySelector('.setting-group[data-group="new"]')) {
    appendGroup('new', {label: 'New Settings', description: 'Unsaved settings are classified after saving.'}, [{key: '', value: ''}], true);
  } else {
    settings.append(row({key: '', value: ''}, true));
  }
  updateState();
  settings.querySelector('.setting-row:last-child .key')?.focus();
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
