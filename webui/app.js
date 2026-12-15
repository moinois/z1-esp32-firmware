const settings = document.querySelector('#settings');
const template = document.querySelector('#setting-template');
const status = document.querySelector('#save-status');
const summary = document.querySelector('#settings-summary');
const empty = document.querySelector('#empty-settings');
const save = document.querySelector('#save');
const rawEditor = document.querySelector('#raw-editor');
const rawSummary = document.querySelector('#raw-summary');
const rawStatus = document.querySelector('#raw-status');
const rawSave = document.querySelector('#save-raw');
const settingsForm = document.querySelector('#settings-form');
const rawSettings = document.querySelector('#raw-settings');
const advancedMode = document.querySelector('#advanced-mode');
const webUiVersionElement = document.querySelector('#webui-version');
const machineModelElement = document.querySelector('#machine-model');
const videoTab = document.querySelector('#video-tab');
const diagnosticsTab = document.querySelector('#diagnostics-tab');
const videoFullscreenButton = document.querySelector('#video-fullscreen');
const videoStage = document.querySelector('#video-stage');
const videoPlaceholder = document.querySelector('#video-placeholder');
const videoFrame = document.querySelector('#video-frame');
const videoStatus = document.querySelector('#video-status');
const machineStateElement = document.querySelector('#machine-state');
const machineConnection = document.querySelector('#machine-connection');
const controlStatus = document.querySelector('#control-status');
const jogButtons = [...document.querySelectorAll('.jog-button')];
const homeButton = document.querySelector('#home-machine');
const unlockButton = document.querySelector('#unlock-machine');
const unlockDialog = document.querySelector('#unlock-dialog');
const sleepButton = document.querySelector('#sleep-machine');
const resetButton = document.querySelector('#reset-machine');
const resetDialog = document.querySelector('#reset-dialog');
const coordinateSystemElement = document.querySelector('#coordinate-system');
const coordinateDisplayLabel = document.querySelector('#coordinate-display-label');
const coordinateModeButtons = Object.freeze({
  MCS: document.querySelector('#coordinate-mode-mcs'),
  WCS: document.querySelector('#coordinate-mode-wcs'),
});
const machineConsole = document.querySelector('#machine-console');
const mdiForm = document.querySelector('#mdi-form');
const mdiCommand = document.querySelector('#mdi-command');
const mdiSend = document.querySelector('#send-mdi');
const mdiStatus = document.querySelector('#mdi-status');
const consoleFilter = document.querySelector('#console-filter');
const consoleFilterQuestions = document.querySelector('#console-filter-questions');
const consoleFollowButton = document.querySelector('#console-follow');
const consolePauseIcon = consoleFollowButton.querySelector('[data-console-icon="pause"]');
const consoleEndIcon = consoleFollowButton.querySelector('[data-console-icon="end"]');
const positionElements = Object.freeze({
  x: document.querySelector('#position-x'),
  y: document.querySelector('#position-y'),
  z: document.querySelector('#position-z'),
  a: document.querySelector('#position-a'),
});
const secondaryPositionElements = Object.freeze({
  x: document.querySelector('#secondary-position-x'),
  y: document.querySelector('#secondary-position-y'),
  z: document.querySelector('#secondary-position-z'),
  a: document.querySelector('#secondary-position-a'),
});
const api = Object.freeze({
  firmwareInfo: '/api/firmware/info',
  machine: '/api/machine',
  console: '/api/console',
  configuration: '/api/config',
  configurationRaw: '/api/config/raw',
  settingsSchema: '/settings-schema.json',
  webUiVersion: '/version.json',
  wifiDiagnostics: '/api/wifi/diagnostics',
  diagnostics: '/api/diagnostics',
});
const tabs = [...document.querySelectorAll('.tabs [role="tab"]')];
let settingsSchema = {groups: {}, sections: [], settings: {}};
let settingLayout = new Map();
let configurationRecords = [];
let duplicateCount = 0;
let rawBaseline = null;
let rawLineEnding = '\n';
let activeSettingsView = 'table';
let suggestionSequence = 0;
let deviceIdentityDetails = [];
let deviceHostName = null;
let deviceIpAddress = null;
let motionFirmwareVersion = null;
let currentMachineState = 'Unavailable';
let currentMachineConnected = false;
let machineStatusRequestActive = false;
let machineConsoleRequestActive = false;
let diagnosticsRequestActive = false;
let machineConsoleSequence = 0;
let machineConsolePaused = false;
let unlockSequenceActive = false;
let currentBootId = null;
let selectedCoordinateMode = 'MCS';
let latestMachineStatus = null;
let videoSocket = null;
let videoObjectUrl = null;
let videoHasFrame = false;

/** Restores one opaque per-tab identity used only to label Web console events. */
function webConsoleSessionId() {
  const storageKey = 'z1-web-console-session';
  try {
    const stored = window.sessionStorage.getItem(storageKey);
    if (/^[A-Za-z0-9_-]{1,48}$/.test(stored ?? '')) return stored;
  } catch {
    // Continue with an in-memory identity when session storage is unavailable.
  }
  const generated = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 14)}`;
  try {
    window.sessionStorage.setItem(storageKey, generated);
  } catch {
    // The generated identity still remains valid for this page lifetime.
  }
  return generated;
}

const currentWebConsoleSession = webConsoleSessionId();

const normalizeKey = key => key.trim().toUpperCase();

/** Loads the independently versioned SPIFFS Web UI identity. */
async function loadWebUiVersion() {
  try {
    const response = await fetch(api.webUiVersion, {cache: 'no-store'});
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const payload = await response.json();
    if (!/^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$/.test(payload.version)) {
      throw new Error('invalid SemVer');
    }
    webUiVersionElement.textContent = `v${payload.version}`;
  } catch {
    webUiVersionElement.textContent = 'version unavailable';
  }
}

/** Keeps the compact header summary synchronized with device and machine data. */
function renderDeviceStatus() {
  const details = [...deviceIdentityDetails];
  // Browsers expose the hostname used for this request, but do not expose a
  // general reverse-DNS API. Preserve aliases such as cnc.away when present,
  // and fall back to the configured machine name when the page used an IP.
  const browserHost = window.location.hostname?.trim() || '';
  const browserUsesName = browserHost !== '' &&
    !/^\d{1,3}(?:\.\d{1,3}){3}$/.test(browserHost) && !browserHost.includes(':');
  const host = browserUsesName ? browserHost : (deviceHostName || 'unknown');
  const address = deviceIpAddress || 'IP unavailable';
  if (motionFirmwareVersion) details.push(`Motion firmware ${motionFirmwareVersion}`);
  details.push(`Host name: ${host} (${address})`);
  if (currentMachineState) details.push(currentMachineState);
  document.querySelector('#device-status').textContent = details.length
    ? details.join(' · ')
    : 'Device information unavailable';
}

/** Returns the dedicated video WebSocket endpoint for the current host. */
function videoWebSocketUrl() {
  const scheme = window.location.protocol === 'https:' ? 'wss' : 'ws';
  return `${scheme}://${window.location.hostname}:82/ws_video`;
}

/** Synchronizes the live-video controls with the current WebSocket state. */
function updateVideoControls() {
  videoFullscreenButton.disabled = !videoHasFrame;
  videoFrame.hidden = !videoHasFrame;
  videoPlaceholder.hidden = videoHasFrame;
}

/** Releases the live camera socket and every object URL owned by this page. */
function detachVideoStream(message = 'Camera detached') {
  const socket = videoSocket;
  videoSocket = null;
  if (socket && (socket.readyState === WebSocket.OPEN || socket.readyState === WebSocket.CONNECTING)) {
    if (socket.readyState === WebSocket.OPEN) socket.send('stop_stream');
    socket.close();
  }
  if (videoObjectUrl !== null) {
    URL.revokeObjectURL(videoObjectUrl);
    videoObjectUrl = null;
  }
  videoFrame.removeAttribute('src');
  videoHasFrame = false;
  videoStatus.textContent = message;
  updateVideoControls();
}

/** Opens the live camera only from the selected Video tab. */
function attachVideoStream() {
  if (videoSocket || videoTab.getAttribute('aria-selected') !== 'true') return;
  videoStatus.textContent = 'Connecting to the camera…';
  const socket = new WebSocket(videoWebSocketUrl());
  socket.binaryType = 'blob';
  videoSocket = socket;
  updateVideoControls();
  socket.addEventListener('open', () => {
    if (videoSocket !== socket) return;
    socket.send('start_stream');
    videoStatus.textContent = 'Camera attached';
    updateVideoControls();
  });
  socket.addEventListener('message', event => {
    if (videoSocket !== socket) return;
    if (typeof event.data === 'string') {
      videoStatus.textContent = event.data;
      return;
    }
    const blob = event.data instanceof Blob
      ? event.data
      : new Blob([event.data], {type: 'image/jpeg'});
    if (videoObjectUrl !== null) URL.revokeObjectURL(videoObjectUrl);
    videoObjectUrl = URL.createObjectURL(blob);
    videoFrame.src = videoObjectUrl;
    videoHasFrame = true;
    updateVideoControls();
  });
  socket.addEventListener('error', () => {
    if (videoSocket === socket) videoStatus.textContent = 'Camera connection failed';
  });
  socket.addEventListener('close', () => {
    if (videoSocket !== socket) return;
    videoSocket = null;
    videoStatus.textContent = 'Camera detached';
    updateVideoControls();
  });
}

/** Enters browser fullscreen for the live video stage; Escape exits natively. */
async function toggleVideoFullscreen() {
  if (!videoHasFrame) return;
  if (document.fullscreenElement === videoStage) {
    await document.exitFullscreen();
  } else {
    await videoStage.requestFullscreen();
  }
}

/** Selects one management tab and keeps its ARIA state synchronized. */
function selectTab(selected) {
  if (selected !== videoTab && videoSocket !== null) {
    detachVideoStream('Camera detached when leaving the Video tab');
  }
  for (const tab of tabs) {
    const active = tab === selected;
    tab.setAttribute('aria-selected', String(active));
    tab.tabIndex = active ? 0 : -1;
    document.querySelector(`#${tab.getAttribute('aria-controls')}`).hidden = !active;
  }
  if (selected === videoTab) attachVideoStream();
  if (selected === diagnosticsTab) loadDiagnostics();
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

videoFullscreenButton.addEventListener('click', () => {
  toggleVideoFullscreen().catch(() => {
    videoStatus.textContent = 'Fullscreen is not available in this browser';
  });
});
document.addEventListener('fullscreenchange', () => {
  videoStage.classList.toggle('is-fullscreen', document.fullscreenElement === videoStage);
  videoFullscreenButton.textContent = document.fullscreenElement === videoStage
    ? 'Exit fullscreen'
    : 'Fullscreen';
});

/** Returns schema metadata for an exact configuration key, ignoring key case. */
function definitionFor(key) {
  return settingsSchema.settings?.[normalizeKey(key)] ?? null;
}

/** Indexes source-ordered config.txt sections for grouping and advanced mode. */
function rebuildLayoutIndex() {
  settingLayout = new Map();
  for (const [sectionIndex, section] of (settingsSchema.sections ?? []).entries()) {
    for (const [settingIndex, key] of (section.settings ?? []).entries()) {
      settingLayout.set(normalizeKey(key), {
        id: section.id ?? `section-${sectionIndex}`,
        label: section.label ?? section.id ?? 'Settings',
        order: section.order ?? sectionIndex,
        settingOrder: settingIndex,
        advanced: section.advanced === true,
      });
    }
  }
}

/** Returns source-file layout metadata for one effective key. */
function layoutFor(key) {
  return settingLayout.get(normalizeKey(key)) ?? {
    id: 'unclassified',
    label: 'Other',
    order: 1000,
    settingOrder: 1000,
    advanced: false,
  };
}

/** Returns user-facing bounds and units without changing stored-value metadata. */
function presentationFor(definition) {
  return definition?.presentation ? {...definition, ...definition.presentation} : definition;
}

/** Formats calculated numeric values without floating-point tails. */
function formatNumber(value) {
  return Number.isFinite(value) ? String(Number(value.toFixed(9))) : '';
}

/** Converts one stored value to its user-facing representation. */
function displayValue(key, storedValue, intervalSeconds) {
  const definition = definitionFor(key);
  const presentation = definition?.presentation;
  if (!presentation) return storedValue;
  const numeric = Number(storedValue);
  if (!Number.isFinite(numeric)) return storedValue;
  if (presentation.transform === 'frame-duration') {
    return formatNumber(Math.max(1, numeric) * intervalSeconds);
  }
  if (presentation.storageMultiplier) {
    return formatNumber(numeric / presentation.storageMultiplier);
  }
  return storedValue;
}

/** Converts a user-facing value back to the exact persisted unit. */
function storedFromDisplay(definition, displayedValue, intervalSeconds) {
  const presentation = definition?.presentation;
  if (!presentation) return displayedValue;
  const numeric = Number(displayedValue);
  if (!Number.isFinite(numeric)) return displayedValue;
  if (presentation.transform === 'frame-duration') {
    return String(Math.max(1, Math.floor(numeric / intervalSeconds)));
  }
  if (presentation.storageMultiplier) {
    return formatNumber(numeric * presentation.storageMultiplier);
  }
  return displayedValue;
}

/** Normalizes numeric values for dirty comparison while retaining text exactly. */
function canonicalStoredValue(definition, value) {
  if (!definition || !['integer', 'float'].includes(definition.type)) return value;
  const numeric = Number(value);
  return Number.isFinite(numeric) ? formatNumber(numeric) : value;
}

/** Returns the persisted text representation of one editable value control. */
function controlValue(control) {
  return control instanceof HTMLInputElement && control.type === 'checkbox'
    ? (control.checked ? 'true' : 'false')
    : control.value;
}

/** Applies a persisted text value to one editable value control. */
function setControlValue(control, value) {
  if (control instanceof HTMLInputElement && control.type === 'checkbox') {
    control.checked = ['true', '1', 'yes', 'on'].includes(String(value).trim().toLowerCase());
  } else {
    control.value = value;
  }
}

/** Returns the currently displayed time-lapse interval in seconds. */
function currentIntervalSeconds() {
  const item = [...settings.querySelectorAll('.setting-row')]
    .find(candidate => normalizeKey(candidate.querySelector('.key').value) === '*MAINBOARD.TIME_INTERVAL_FRAMES');
  const interval = Number(item?.querySelector('.value').value);
  return Number.isFinite(interval) && interval > 0 ? interval : 1;
}

/** Converts one row's displayed value to its persisted representation. */
function storedRowValue(item) {
  const key = item.querySelector('.key').value;
  return storedFromDisplay(definitionFor(key), controlValue(item.querySelector('.value')), currentIntervalSeconds());
}

/** Reports whether one row differs from its authoritative loaded value. */
function rowIsDirty(item) {
  if (item.dataset.isNew === 'true') return true;
  return canonicalStoredValue(definitionFor(item.querySelector('.key').value), storedRowValue(item)) !==
    item.dataset.originalCanonicalStored;
}

function tableIsDirty() {
  return [...settings.querySelectorAll('.setting-row')].some(rowIsDirty);
}

function rawIsDirty() {
  return rawBaseline !== null && rawEditor.value !== rawBaseline;
}

/** Recomputes dirty markers, save buttons, summaries, and raw-editor state. */
function updateState() {
  const rows = [...settings.querySelectorAll('.setting-row')];
  const showAdvanced = advancedMode.checked;
  for (const element of settings.querySelectorAll('[data-advanced="true"]')) {
    element.hidden = !showAdvanced;
  }
  const changed = rows.filter(item => {
    const dirty = rowIsDirty(item);
    item.classList.toggle('is-modified', dirty);
    item.querySelector('.reset').hidden = !dirty || item.dataset.isNew === 'true';
    return dirty;
  });
  const existing = rows.filter(item => item.dataset.isNew !== 'true').length;
  // Keep the action reachable even if a browser misses an input/change event.
  // saveTableChanges() recomputes the dirty rows at click time and reports when
  // there is nothing to persist.
  save.disabled = false;
  save.setAttribute('aria-disabled', String(changed.length === 0));
  empty.hidden = rows.length !== 0;
  const duplicateText = duplicateCount
    ? ` · ${duplicateCount} duplicate entr${duplicateCount === 1 ? 'y' : 'ies'} collapsed; latest values shown`
    : '';
  const hiddenAdvanced = showAdvanced ? 0 : rows.filter(item => item.dataset.advanced === 'true').length;
  const advancedText = hiddenAdvanced ? ` · ${hiddenAdvanced} advanced settings hidden` : '';
  summary.textContent = `${existing} existing setting${existing === 1 ? '' : 's'} loaded${duplicateText}${advancedText}${changed.length ? ` · ${changed.length} unsaved change${changed.length === 1 ? '' : 's'}` : ''}`;

  const dirtyRaw = rawIsDirty();
  rawEditor.classList.toggle('is-modified', dirtyRaw);
  rawSave.disabled = rawBaseline === null || !dirtyRaw;
  if (rawBaseline !== null) {
    const lineCount = rawEditor.value === '' ? 0 : rawEditor.value.split('\n').length;
    rawSummary.textContent = `${lineCount} line${lineCount === 1 ? '' : 's'} loaded${dirtyRaw ? ' · unsaved changes' : ''}`;
  }
}

/** Summarizes one schema-backed value type and its enforced display bounds. */
function valueHelp(definition) {
  if (!definition) return 'Text · no schema metadata';
  const shown = presentationFor(definition);
  const typeNames = {boolean: 'Boolean', integer: 'Integer', float: 'Decimal number', string: 'Text'};
  const parts = [typeNames[definition.type] ?? definition.type];
  if (shown.unit) parts.push(shown.unit);
  if (definition.options && definition.type !== 'boolean') parts.push(`${definition.options.length} choices`);
  if (shown.min !== undefined && shown.max !== undefined) parts.push(`${shown.min}–${shown.max}`);
  else if (shown.min !== undefined) parts.push(`minimum ${shown.min}`);
  else if (shown.max !== undefined) parts.push(`maximum ${shown.max}`);
  return parts.join(' · ');
}

/** Keeps the derived recording-duration control valid for the selected interval. */
function synchronizeFrameDuration() {
  const item = [...settings.querySelectorAll('.setting-row')]
    .find(candidate => normalizeKey(candidate.querySelector('.key').value) === '*MAINBOARD.FRAMES_OF_ONE_FILE');
  if (!item) return;
  const control = item.querySelector('.value');
  const minimum = currentIntervalSeconds();
  control.min = String(minimum);
  if (Number(control.value) < minimum) control.value = String(minimum);
}

/** Builds the value control selected by one setting definition. */
function replaceValueControl(item, definition, currentValue) {
  const container = item.querySelector('.value-control');
  const shown = presentationFor(definition);
  const isBoolean = definition?.type === 'boolean';
  const control = document.createElement(
    isBoolean ? 'input' : definition?.options ? 'select' : 'input',
  );
  control.className = 'value';
  control.required = definition?.type !== 'boolean';
  control.setAttribute('aria-label', `Value for ${definition?.label || item.querySelector('.key').value || 'setting'}`);

  let renderedControl = control;
  if (isBoolean) {
    control.type = 'checkbox';
    control.classList.add('boolean-toggle-input');
    const toggle = document.createElement('label');
    toggle.className = 'boolean-toggle';
    const surface = document.createElement('span');
    surface.className = 'boolean-toggle-surface';
    surface.setAttribute('aria-hidden', 'true');
    const off = document.createElement('span');
    off.className = 'boolean-toggle-state boolean-toggle-off';
    off.textContent = 'OFF';
    off.setAttribute('aria-hidden', 'true');
    const on = document.createElement('span');
    on.className = 'boolean-toggle-state boolean-toggle-on';
    on.textContent = 'ON';
    on.setAttribute('aria-hidden', 'true');
    const knob = document.createElement('span');
    knob.className = 'boolean-toggle-knob';
    knob.setAttribute('aria-hidden', 'true');
    toggle.append(control, surface, off, on, knob);
    renderedControl = toggle;
  } else if (definition?.options) {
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
    if (definition?.type === 'integer') control.step = String(shown?.step ?? 1);
    if (definition?.type === 'float') control.step = String(shown?.step ?? 'any');
    if (shown?.min !== undefined) control.min = String(shown.min);
    if (shown?.max !== undefined) control.max = String(shown.max);
  }

  container.replaceChildren(renderedControl);
  if (shown?.suggestions?.length && control instanceof HTMLInputElement) {
    const list = document.createElement('datalist');
    list.id = `setting-suggestions-${++suggestionSequence}`;
    for (const value of shown.suggestions) {
      const option = document.createElement('option');
      option.value = String(value);
      list.append(option);
    }
    control.setAttribute('list', list.id);
    container.append(list);
  }
  setControlValue(control, currentValue);
  const changed = () => {
    if (normalizeKey(item.querySelector('.key').value) === '*MAINBOARD.TIME_INTERVAL_FRAMES') {
      synchronizeFrameDuration();
    }
    updateState();
  };
  control.addEventListener('input', changed);
  control.addEventListener('change', changed);
  item.querySelector('.value-help').textContent = valueHelp(definition);
}

/** Appends one editable configuration row while retaining its saved value. */
function row(setting = {key: '', value: ''}, isNew = false, intervalSeconds = 1) {
  const fragment = template.content.cloneNode(true);
  const item = fragment.querySelector('.setting-row');
  const key = fragment.querySelector('.key');
  const remove = fragment.querySelector('.remove');
  const reset = fragment.querySelector('.reset');
  const identity = fragment.querySelector('.setting-identity');
  const definition = definitionFor(setting.key);
  const layout = layoutFor(setting.key);
  const displayed = displayValue(setting.key, setting.value, intervalSeconds);
  item.dataset.isNew = String(isNew);
  item.dataset.advanced = String(!isNew && layout.advanced);
  item.dataset.originalStored = setting.value;
  item.dataset.originalCanonicalStored = canonicalStoredValue(
    definition,
    storedFromDisplay(definition, displayed, intervalSeconds),
  );
  key.value = setting.key;
  identity.hidden = isNew;
  fragment.querySelector('.setting-control').hidden = !isNew;
  const label = fragment.querySelector('.setting-label');
  label.textContent = definition?.label ?? setting.key;
  label.title = setting.key;
  const description = fragment.querySelector('.setting-description');
  description.textContent = definition?.description ?? 'No user-facing description is available for this setting.';
  remove.hidden = !isNew;
  replaceValueControl(item, definition, displayed);

  reset.addEventListener('click', () => {
    setControlValue(item.querySelector('.value'), displayValue(
      key.value,
      item.dataset.originalStored,
      currentIntervalSeconds(),
    ));
    synchronizeFrameDuration();
    updateState();
  });
  remove.addEventListener('click', () => {
    item.remove();
    if (!settings.querySelector('.setting-row[data-is-new="true"]')) {
      settings.querySelector('.setting-group[data-group="new"]')?.remove();
    }
    updateState();
  });
  key.addEventListener('input', () => {
    const currentValue = controlValue(item.querySelector('.value'));
    replaceValueControl(item, definitionFor(key.value), currentValue);
    updateState();
  });
  return fragment;
}

/** Appends one source-defined subgroup heading within Machine Settings. */
function appendSubgroup(section) {
  const heading = document.createElement('tr');
  heading.className = 'setting-subgroup';
  heading.dataset.advanced = String(section.advanced);
  const cell = document.createElement('th');
  cell.colSpan = 2;
  cell.scope = 'rowgroup';
  cell.textContent = section.label;
  if (section.advanced) {
    const badge = document.createElement('span');
    badge.className = 'advanced-badge';
    badge.textContent = 'Advanced';
    cell.append(badge);
  }
  heading.append(cell);
  settings.append(heading);
}

/** Appends one full-width group heading followed by its setting rows. */
function appendGroup(name, group, records, isNew = false, intervalSeconds = 1) {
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
  let priorSection = null;
  for (const record of records) {
    const section = layoutFor(record.key);
    if (name === 'machine' && section.id !== priorSection) {
      appendSubgroup(section);
      priorSection = section.id;
    }
    settings.append(row(record, isNew, intervalSeconds));
  }
}

/** Collapses duplicate keys case-insensitively while retaining the last value. */
function effectiveSettings(records) {
  const effective = new Map();
  for (const record of records) effective.set(normalizeKey(record.key), record);
  duplicateCount = records.length - effective.size;
  return [...effective.values()];
}

/** Renders the last loaded structured records without making a network request. */
function renderTable() {
  settings.replaceChildren();
  const effectiveRecords = effectiveSettings(configurationRecords);
  const records = effectiveRecords.filter(record => definitionFor(record.key)?.visible !== false);
  const storedInterval = records.find(record => normalizeKey(record.key) === '*MAINBOARD.TIME_INTERVAL_FRAMES');
  const intervalSeconds = Math.max(1, Number(storedInterval?.value) / 1000 || 1);
  const ordered = [...records].sort((left, right) => {
    const leftLayout = layoutFor(left.key);
    const rightLayout = layoutFor(right.key);
    return leftLayout.order - rightLayout.order ||
      leftLayout.settingOrder - rightLayout.settingOrder ||
      left.key.localeCompare(right.key);
  });
  const fallbackGroups = {
    camera: {label: 'Camera Settings', description: 'Video stream and time-lapse recording.', order: 10},
    machine: {label: 'Machine Settings', description: 'Operation, motion, safety, accessories, and connectivity.', order: 20},
    other: {label: 'Other Settings', description: 'Optional hardware, forward-compatible features, and configuration markers.', order: 30},
  };
  const groups = {...fallbackGroups, ...settingsSchema.groups};
  const grouped = new Map();
  for (const setting of ordered) {
    const name = definitionFor(setting.key)?.group ?? 'other';
    if (!grouped.has(name)) grouped.set(name, []);
    grouped.get(name).push(setting);
  }
  [...grouped.entries()]
    .sort(([left], [right]) => (groups[left]?.order ?? 100) - (groups[right]?.order ?? 100))
    .forEach(([name, groupRecords]) => appendGroup(
      name,
      groups[name] ?? {label: name, description: ''},
      groupRecords,
      false,
      intervalSeconds,
    ));
  synchronizeFrameDuration();
  updateState();
}

/** Fetches and decodes one JSON API resource with consistent HTTP failures. */
async function json(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error(`${path} returned HTTP ${response.status}`);
  return response.json();
}

/** Fetches one exact text resource and includes server diagnostics in failures. */
async function text(path) {
  const response = await fetch(path);
  const body = await response.text();
  if (!response.ok) throw new Error(body || `${path} returned HTTP ${response.status}`);
  return body;
}

/** Normalizes browser editing while remembering an ordinary source line ending. */
function loadRawEditor(content) {
  const withoutCrLf = content.replace(/\r\n/g, '');
  rawLineEnding = content.includes('\r\n') && !withoutCrLf.includes('\n') && !withoutCrLf.includes('\r') ? '\r\n' : '\n';
  rawBaseline = content.replace(/\r\n/g, '\n').replace(/\r/g, '\n');
  rawEditor.value = rawBaseline;
  rawEditor.disabled = false;
  rawStatus.textContent = '';
}

/** Reloads the authoritative config.txt through both structured and raw APIs. */
async function loadConfiguration() {
  summary.textContent = 'Loading current settings…';
  rawSummary.textContent = 'Loading the raw configuration file…';
  const [configuration, schema, rawResult] = await Promise.all([
    json(api.configuration),
    json(api.settingsSchema).catch(() => ({groups: {}, sections: [], settings: {}})),
    text(api.configurationRaw).then(value => ({value})).catch(error => ({error})),
  ]);
  if (!Array.isArray(configuration.settings)) throw new Error('Configuration response has no settings array');
  settingsSchema = schema;
  rebuildLayoutIndex();
  configurationRecords = configuration.settings;
  const machineNameRecord = effectiveSettings(configurationRecords)
    .find(record => normalizeKey(record.key) === 'WIFI.MACHINE_NAME');
  deviceHostName = machineNameRecord?.value?.trim() || null;
  renderDeviceStatus();
  renderTable();
  if (rawResult.error) {
    rawBaseline = null;
    rawEditor.value = '';
    rawEditor.disabled = true;
    rawSummary.textContent = `Could not load raw config.txt: ${rawResult.error.message}`;
  } else {
    loadRawEditor(rawResult.value);
  }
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
  currentBootId = typeof firmware?.boot_id === 'string' ? firmware.boot_id : null;
  deviceIdentityDetails = [];
  if (firmware) deviceIdentityDetails.push(`Communication firmware ${firmware.version}`);
  deviceIpAddress = wifi?.ipv4_address || null;
  renderDeviceStatus();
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

/** Formats controller coordinates for the physical precision shown by the UI. */
function formatPosition(value) {
  const numeric = Number(value);
  if (!Number.isFinite(numeric)) return '—';
  return (Math.abs(numeric) < 0.0005 ? 0 : numeric).toFixed(3);
}

/** Updates the primary coordinate selector without changing the retained status. */
function updateCoordinateModeButtons() {
  for (const [mode, button] of Object.entries(coordinateModeButtons)) {
    button.setAttribute('aria-pressed', String(mode === selectedCoordinateMode));
  }
}

/** Renders both coordinate systems while keeping the selected one prominent. */
function renderPositions(machine) {
  const connected = machine?.connected === true;
  const machinePosition = connected && machine?.machine_position && typeof machine.machine_position === 'object'
    ? machine.machine_position
    : {};
  const workPosition = connected && machine?.work_position && typeof machine.work_position === 'object'
    ? machine.work_position
    : {};
  const primary = selectedCoordinateMode === 'MCS' ? machinePosition : workPosition;
  const secondary = selectedCoordinateMode === 'MCS' ? workPosition : machinePosition;
  const secondaryMode = selectedCoordinateMode === 'MCS' ? 'WCS' : 'MCS';
  coordinateDisplayLabel.textContent = `${selectedCoordinateMode} coordinates`;
  coordinateSystemElement.textContent = !connected
    ? '—'
    : selectedCoordinateMode === 'MCS'
      ? 'MCS'
      : (typeof machine.coordinate_system === 'string' && machine.coordinate_system
        ? `WCS (${machine.coordinate_system})`
        : 'WCS');
  for (const [axis, element] of Object.entries(positionElements)) {
    element.textContent = formatPosition(primary[axis]);
    secondaryPositionElements[axis].textContent = `${secondaryMode}: ${formatPosition(secondary[axis])}`;
  }
}

/** Selects the prominent coordinate system shown on the Control panel. */
function selectCoordinateMode(mode) {
  if (mode !== 'MCS' && mode !== 'WCS') return;
  selectedCoordinateMode = mode;
  updateCoordinateModeButtons();
  renderPositions(latestMachineStatus ?? {connected: false});
}

/** Applies one server-authoritative controller state to both control surfaces. */
function applyMachineStatus(machine) {
  latestMachineStatus = machine;
  const connected = machine?.connected === true;
  currentMachineConnected = connected;
  const state = connected && typeof machine.state === 'string' ? machine.state : 'Unavailable';
  const stateToken = state.trim().toLowerCase().split(/[^a-z0-9]+/, 1)[0] || 'unknown';
  currentMachineState = state;
  motionFirmwareVersion = typeof machine?.motion_firmware_version === 'string'
    && machine.motion_firmware_version
    ? machine.motion_firmware_version
    : null;
  if (typeof machine?.model_name === 'string' && machine.model_name) {
    machineModelElement.textContent = machine.model_name;
    document.title = `${machine.model_name} | Community Edition`;
  }
  machineStateElement.textContent = state;
  machineStateElement.dataset.state = stateToken;
  machineConnection.textContent = connected ? 'Controller connected' : 'Waiting for controller status';
  const jogAvailable = connected && machine.jog_available === true;
  jogButtons.forEach(button => { button.disabled = !jogAvailable; });
  homeButton.disabled = !(connected && machine.home_available === true);
  const unlockAvailable = connected && machine.unlock_available === true;
  unlockButton.disabled = !unlockAvailable || unlockSequenceActive;
  const sleeping = state === 'Sleep';
  sleepButton.textContent = sleeping ? 'Wake up' : 'Sleep';
  sleepButton.disabled = !(connected && (sleeping
    ? machine.wake_available === true
    : machine.sleep_available === true));
  resetButton.disabled = !(connected && machine.reset_available === true);
  renderPositions(machine);
  updateMdiAvailability();
  renderDeviceStatus();
}

/** Requests the source-grounded LPC model once without affecting motion state. */
async function requestMachineIdentity() {
  const response = await fetch(api.machine, {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({action: 'identify', session_id: currentWebConsoleSession}),
  });
  if (!response.ok) throw new Error(await response.text());
}

/** Polls the non-consuming controller snapshot without overlapping requests. */
async function loadMachineStatus() {
  if (machineStatusRequestActive) return;
  machineStatusRequestActive = true;
  try {
    applyMachineStatus(await json(api.machine));
  } catch {
    applyMachineStatus({connected: false, state: 'Unavailable', jog_available: false, unlock_available: false});
  } finally {
    machineStatusRequestActive = false;
  }
}

/** Formats one optional diagnostic value without implying a measurement. */
function diagnosticValue(value, suffix = '', missing = 'Not available') {
  return value === null || value === undefined ? missing : `${value}${suffix}`;
}

/** Formats a bounded byte count for the human-facing diagnostics table. */
function formatDiagnosticBytes(value) {
  if (value === null || value === undefined) return 'Not available';
  const numeric = Number(value);
  if (!Number.isFinite(numeric)) return 'Not available';
  if (numeric >= 1024 * 1024) return `${(numeric / (1024 * 1024)).toFixed(1)} MiB`;
  return `${Math.round(numeric / 1024)} KiB`;
}

/** Formats controller temperatures with the precision carried by status frames. */
function formatDiagnosticTemperature(value) {
  if (value === null || value === undefined) return 'Not available';
  const numeric = Number(value);
  return Number.isFinite(numeric) ? `${numeric.toFixed(1)} °C` : 'Not available';
}

/** Renders the low-cost communication and motion-board diagnostics snapshot. */
function renderDiagnostics(payload) {
  const setText = (id, value) => { document.querySelector(`#${id}`).textContent = value; };
  const core0 = payload?.communication_core_0_available
    ? diagnosticValue(payload.communication_core_0_busy_percent, '%')
    : 'Not available';
  const core1 = payload?.communication_core_1_available
    ? diagnosticValue(payload.communication_core_1_busy_percent, '%')
    : 'Not available';
  setText('diagnostic-communication-core-0', core0);
  setText('diagnostic-communication-core-1', core1);
  setText('diagnostic-communication-free-heap', formatDiagnosticBytes(payload?.communication_free_heap_bytes));
  setText('diagnostic-communication-minimum-heap', formatDiagnosticBytes(payload?.communication_minimum_free_heap_bytes));
  setText('diagnostic-communication-tasks', diagnosticValue(payload?.communication_task_count));
  setText('diagnostic-communication-window', diagnosticValue(payload?.communication_sample_window_ms, ' ms'));
  setText('diagnostic-motion-core', payload?.motion_core_available
    ? diagnosticValue(payload.motion_core_busy_percent, '%')
    : 'Not Implemented');
  const pending = payload?.motion_queue_pending;
  const capacity = payload?.motion_queue_capacity;
  setText('diagnostic-motion-queue', pending === null || pending === undefined || capacity === null || capacity === undefined
    ? 'Not available'
    : `${pending} / ${capacity}`);
  const statusAge = payload?.motion_status_age_ms;
  const numericStatusAge = Number(statusAge);
  setText('diagnostic-motion-status-age', Number.isFinite(numericStatusAge)
    ? `${Math.max(0, Math.round(numericStatusAge))} ms`
    : 'Not available');
  setText('diagnostic-motion-uart-overflows', diagnosticValue(
    payload?.motion_uart_overflows, '', 'Not Implemented'));
  setText('diagnostic-motion-slowticker-last', diagnosticValue(
    payload?.motion_slowticker_last_us, ' µs', 'Not Implemented'));
  setText('diagnostic-motion-slowticker-max', diagnosticValue(
    payload?.motion_slowticker_max_us, ' µs', 'Not Implemented'));
  setText('diagnostic-power-temperature',
    formatDiagnosticTemperature(payload?.power_temperature_c));
  setText('diagnostic-spindle-temperature',
    formatDiagnosticTemperature(payload?.spindle_temperature_c));
  document.querySelector('#diagnostics-status').textContent = payload
    ? 'Online'
    : 'Offline';
}

/** Polls diagnostics only while the Diagnostics tab is visible. */
async function loadDiagnostics() {
  if (diagnosticsTab.getAttribute('aria-selected') !== 'true' || diagnosticsRequestActive) return;
  diagnosticsRequestActive = true;
  try {
    renderDiagnostics(await json(api.diagnostics));
  } catch {
    renderDiagnostics(null);
  } finally {
    diagnosticsRequestActive = false;
  }
}

const consoleSourcePresentation = Object.freeze({
  tcp: {
    label: 'TCP',
    paths: ['M2.5 3.25h11v7.5h-11z', 'M5.25 13h5.5', 'M8 10.75V13'],
  },
  usb: {
    label: 'USB',
    paths: ['M8 13V3', 'M8 6.25l-3-2.5', 'M8 9l3-2.25', 'M5 3.75h-2v-2', 'M11 5.75l2 1-2 1z'],
    circles: [[8, 13, 1]],
  },
  web: {
    label: 'Web',
    paths: ['M2.25 3h11.5v10h-11.5z', 'M2.25 6h11.5'],
    circles: [[4.25, 4.5, .45], [6, 4.5, .45]],
  },
  controller: {
    label: 'LPC',
    paths: ['M4 4h8v8H4z', 'M6.25 6.25h3.5v3.5h-3.5z', 'M1.75 5.5H4', 'M1.75 8H4', 'M1.75 10.5H4', 'M12 5.5h2.25', 'M12 8h2.25', 'M12 10.5h2.25', 'M5.5 1.75V4', 'M8 1.75V4', 'M10.5 1.75V4', 'M5.5 12v2.25', 'M8 12v2.25', 'M10.5 12v2.25'],
  },
});

/** Creates one dependency-free source icon from the local 16 px visual system. */
function createConsoleSourceIcon(source) {
  const namespace = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(namespace, 'svg');
  svg.setAttribute('viewBox', '0 0 16 16');
  svg.setAttribute('aria-hidden', 'true');
  svg.setAttribute('focusable', 'false');
  for (const data of source.paths ?? []) {
    const path = document.createElementNS(namespace, 'path');
    path.setAttribute('d', data);
    svg.append(path);
  }
  for (const [cx, cy, radius] of source.circles ?? []) {
    const circle = document.createElementNS(namespace, 'circle');
    circle.setAttribute('cx', cx);
    circle.setAttribute('cy', cy);
    circle.setAttribute('r', radius);
    svg.append(circle);
  }
  return svg;
}

/** Describes only the source and session evidence carried by a console event. */
function consoleSourceDetails(event) {
  if (event.source === 'tcp') {
    const address = event.peer_address ? `IP ${event.peer_address}` : 'IP unavailable';
    return `TCP client · ${address} · connection slot ${Number(event.slot) + 1} · session ${event.generation}`;
  }
  if (event.source === 'usb') return 'USB client · fixed USB transport session';
  if (event.source === 'controller') return 'Controller response · broadcast to connected clients';
  const address = event.peer_address ? `IP ${event.peer_address}` : 'IP unavailable';
  const session = event.session_id === currentWebConsoleSession
    ? 'this browser tab'
    : event.session_id ? `Web session ${event.session_id}` : 'unidentified Web session';
  return `Web UI · ${address} · ${session}`;
}

/** Identifies events explicitly originating from this browser tab. */
function isCurrentWebSessionEvent(event) {
  return event.source === 'web' && event.session_id === currentWebConsoleSession;
}

/** Keeps the selected session filter from retaining hidden entries in the bounded log. */
function discardOtherSessionEntries() {
  if (consoleFilter.value !== 'current') return;
  machineConsole.querySelectorAll('.console-entry')
    .forEach(entry => {
      if (entry.dataset.currentSessionEvent !== 'true') entry.remove();
    });
}

/** Identifies the periodic status request without hiding controller responses. */
function isQuestionRequest(event) {
  return event.direction !== 'response' && (event.text ?? '').trim() === '?';
}

/** Stops filtered status requests from consuming the bounded browser log. */
function discardQuestionEntries() {
  if (!consoleFilterQuestions.checked) return;
  machineConsole.querySelectorAll('.console-entry[data-question-request="true"]')
    .forEach(entry => {
      if (entry.dataset.currentSessionEvent !== 'true') entry.remove();
    });
}

/** Decides whether an event may consume the browser's bounded console history. */
function shouldAppendMachineConsoleEvent(event) {
  if (machineConsolePaused) return false;
  const currentSessionEvent = isCurrentWebSessionEvent(event);
  if (consoleFilter.value === 'current' && !currentSessionEvent) return false;
  return !(consoleFilterQuestions.checked && isQuestionRequest(event) && !currentSessionEvent);
}

/** Adds one cross-transport event without interpreting acceptance as execution. */
function appendMachineConsoleEvent(event) {
  if (!shouldAppendMachineConsoleEvent(event)) return false;
  const source = consoleSourcePresentation[event.source] ?? consoleSourcePresentation.controller;
  const currentSessionEvent = isCurrentWebSessionEvent(event);
  const entry = document.createElement('div');
  entry.className = `console-entry console-source-${event.source in consoleSourcePresentation ? event.source : 'controller'}`;
  entry.dataset.sessionId = typeof event.session_id === 'string' ? event.session_id : '';
  entry.dataset.currentSessionEvent = String(currentSessionEvent);
  entry.dataset.questionRequest = isQuestionRequest(event) ? 'true' : 'false';
  if (event.source === 'web' && entry.dataset.sessionId !== currentWebConsoleSession) {
    entry.classList.add('console-other-web-session');
  }
  const marker = document.createElement('span');
  marker.className = 'console-source-icon';
  marker.append(createConsoleSourceIcon(source));
  marker.title = consoleSourceDetails(event);
  marker.setAttribute('role', 'img');
  marker.setAttribute('aria-label', marker.title);
  marker.tabIndex = 0;

  const label = document.createElement('span');
  label.className = 'console-source-label';
  label.textContent = source.label;
  const direction = document.createElement('span');
  direction.className = 'console-direction';
  direction.textContent = event.direction === 'response' ? '←' : '→';
  const payload = document.createElement('span');
  payload.className = 'console-text';
  payload.textContent = `${event.type ?? ''} ${event.text ?? ''}`.trimEnd();
  if (event.truncated === true) {
    const notice = document.createElement('span');
    notice.className = 'console-truncated';
    notice.textContent = ' … [truncated]';
    payload.append(notice);
  }
  entry.append(marker, label, direction, payload);
  machineConsole.append(entry);
  return true;
}

/** Polls the ESP32's bounded, non-persistent machine activity history. */
async function loadMachineConsole() {
  if (machineConsoleRequestActive) return;
  machineConsoleRequestActive = true;
  try {
    const result = await json(`${api.console}?after=${machineConsoleSequence}`);
    const events = Array.isArray(result.events) ? result.events : [];
    const latest = Number(result.latest_sequence);
    if (Number.isFinite(latest)) machineConsoleSequence = Math.max(machineConsoleSequence, latest);
    const appendableEvents = events.filter(shouldAppendMachineConsoleEvent);
    if (appendableEvents.length > 0 && machineConsole.querySelector('.console-empty')) {
      machineConsole.replaceChildren();
    }
    for (const event of appendableEvents) appendMachineConsoleEvent(event);
    if (appendableEvents.length > 0) {
      while (machineConsole.children.length > 120) machineConsole.firstElementChild?.remove();
      machineConsole.scrollTop = machineConsole.scrollHeight;
    }
  } catch {
    if (machineConsole.querySelector('.console-empty')) {
      machineConsole.querySelector('.console-empty').textContent = 'Machine activity is temporarily unavailable.';
    }
  } finally {
    machineConsoleRequestActive = false;
  }
}

function setMachineConsolePaused(paused) {
  machineConsolePaused = paused;
  consolePauseIcon.hidden = paused;
  consoleEndIcon.hidden = !paused;
  const description = paused
    ? 'Go to the latest console entry and resume scrolling'
    : 'Pause console scrolling';
  consoleFollowButton.setAttribute('aria-label', description);
  consoleFollowButton.title = description;
  consoleFollowButton.classList.toggle('is-paused', paused);
  if (!paused) {
    machineConsole.scrollTop = machineConsole.scrollHeight;
    loadMachineConsole();
  }
}

function updateMdiAvailability() {
  const command = mdiCommand.value.trim();
  const localCommand = ['?', 'version', 'diagnose'].includes(command);
  mdiSend.disabled = command.length === 0
    || (!currentMachineConnected && !localCommand);
}

/** Sends one line through protocol-aware ESP32 or controller routing. */
async function sendMdiCommand() {
  const command = mdiCommand.value;
  mdiStatus.textContent = 'Sending command…';
  mdiSend.disabled = true;
  try {
    const response = await fetch(api.console, {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({command, session_id: currentWebConsoleSession}),
    });
    const body = await response.text();
    if (!response.ok) throw new Error(body || `HTTP ${response.status}`);
    const result = JSON.parse(body);
    mdiCommand.value = '';
    mdiStatus.textContent = result.route === 'esp32'
      ? 'Command handled by the ESP32'
      : 'Command accepted for controller output';
    await loadMachineConsole();
  } catch (error) {
    mdiStatus.textContent = `Command rejected: ${error.message}`;
  } finally {
    updateMdiAvailability();
  }
}

/** Sends one bounded control request and reports controller admission failures. */
async function sendMachineControl(request, pendingMessage, acceptedMessage) {
  controlStatus.textContent = pendingMessage;
  jogButtons.forEach(button => { button.disabled = true; });
  let accepted = false;
  try {
    const response = await fetch(api.machine, {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({...request, session_id: currentWebConsoleSession}),
    });
    const body = await response.text();
    if (!response.ok) throw new Error(body || `HTTP ${response.status}`);
    controlStatus.textContent = acceptedMessage;
    accepted = true;
  } catch (error) {
    controlStatus.textContent = `Command rejected: ${error.message}`;
  } finally {
    await Promise.all([loadMachineStatus(), loadMachineConsole()]);
  }
  return accepted;
}

const wait = milliseconds => new Promise(resolve => window.setTimeout(resolve, milliseconds));

/** Waits for a fresh controller Idle state before admitting the optional Z move. */
async function waitForMachineIdle(timeoutMilliseconds = 10000) {
  const deadline = Date.now() + timeoutMilliseconds;
  while (Date.now() < deadline) {
    await loadMachineStatus();
    if (currentMachineState === 'Idle') return true;
    await wait(250);
  }
  return false;
}

/** Unlocks an alarm and optionally raises Z only after Idle has been observed. */
async function unlockMachine(moveToSafeZ) {
  if (unlockSequenceActive) return;
  unlockSequenceActive = true;
  unlockButton.disabled = true;
  try {
    const unlocked = await sendMachineControl(
      {action: 'unlock'},
      'Unlocking machine…',
      'Unlock accepted',
    );
    if (!unlocked || !moveToSafeZ) return;

    controlStatus.textContent = 'Waiting for the controller to report Idle…';
    if (!await waitForMachineIdle()) {
      controlStatus.textContent = 'The controller did not report Idle; Z was not moved.';
      return;
    }
    await sendMachineControl(
      {action: 'safe-z'},
      'Moving Z to the configured safe location…',
      'Safe Z move accepted',
    );
  } finally {
    unlockSequenceActive = false;
    await loadMachineStatus();
  }
}

/** Persists only dirty table values through comment-preserving key updates. */
async function saveTableChanges() {
  const dirtyRows = [...settings.querySelectorAll('.setting-row')].filter(rowIsDirty);
  if (dirtyRows.length === 0) {
    status.textContent = 'No changes to save';
    return true;
  }
  for (const item of dirtyRows) {
    const keyControl = item.querySelector('.key');
    const valueControl = item.querySelector('.value');
    const invalidControl = !keyControl.checkValidity()
      ? keyControl
      : !valueControl.checkValidity() ? valueControl : null;
    if (invalidControl) {
      invalidControl.reportValidity();
      invalidControl.focus();
      status.textContent = `Cannot save “${keyControl.value || 'new setting'}”: enter a valid value`;
      return false;
    }
  }
  status.textContent = 'Saving…';
  const records = dirtyRows
    .map(item => ({
      key: item.querySelector('.key').value.trim(),
      value: storedRowValue(item),
    }));
  try {
    for (const record of records) {
      const response = await fetch(api.configuration, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(record),
      });
      const responseText = await response.text();
      let result;
      try { result = JSON.parse(responseText); } catch { result = null; }
      if (!response.ok || result?.ok !== true) {
        throw new Error(responseText || `HTTP ${response.status}`);
      }
    }
    await loadConfiguration();
    status.textContent = `${records.length} change${records.length === 1 ? '' : 's'} saved`;
    return true;
  } catch (error) {
    status.textContent = `Save failed: ${error.message}`;
    return false;
  }
}

/** Replaces the complete raw file after server-side parser validation. */
async function saveRawChanges(alreadyConfirmed = false) {
  if (!alreadyConfirmed && !window.confirm('Replace the complete config.txt with the raw editor contents?')) return false;
  rawStatus.textContent = 'Validating and saving…';
  const source = rawLineEnding === '\r\n' ? rawEditor.value.replace(/\n/g, '\r\n') : rawEditor.value;
  try {
    const response = await fetch(api.configurationRaw, {
      method: 'POST',
      headers: {'Content-Type': 'text/plain; charset=utf-8'},
      body: source,
    });
    const responseText = await response.text();
    let result;
    try { result = JSON.parse(responseText); } catch { result = {status: 'error', error: responseText}; }
    if (!response.ok || result.status !== 'valid' || result.saved !== true) {
      const line = result.line ? `Line ${result.line}: ` : '';
      throw new Error(`${line}${result.error || `HTTP ${response.status}`}`);
    }
    await loadConfiguration();
    rawStatus.textContent = 'Raw config.txt validated and saved';
    return true;
  } catch (error) {
    rawStatus.textContent = `Save failed: ${error.message}`;
    return false;
  }
}

/** Opens the required three-way decision before leaving a dirty editor. */
function unsavedChoice() {
  const dialog = document.querySelector('#unsaved-dialog');
  return new Promise(resolve => {
    dialog.addEventListener('close', () => resolve(dialog.returnValue || 'stay'), {once: true});
    dialog.showModal();
  });
}

/** Switches between table and raw views without silently losing changes. */
async function switchSettingsView(nextView) {
  if (nextView === activeSettingsView) return;
  const dirty = activeSettingsView === 'table' ? tableIsDirty() : rawIsDirty();
  if (dirty) {
    const choice = await unsavedChoice();
    if (choice === 'stay') return;
    if (choice === 'save') {
      const saved = activeSettingsView === 'table'
        ? await saveTableChanges()
        : await saveRawChanges(true);
      if (!saved) return;
    } else if (activeSettingsView === 'table') {
      renderTable();
    } else {
      rawEditor.value = rawBaseline;
      updateState();
    }
  }
  activeSettingsView = nextView;
  settingsForm.hidden = nextView !== 'table';
  rawSettings.hidden = nextView !== 'raw';
  document.querySelector('#table-view-button').setAttribute('aria-pressed', String(nextView === 'table'));
  document.querySelector('#raw-view-button').setAttribute('aria-pressed', String(nextView === 'raw'));
  document.querySelector('#table-view-button').classList.toggle('secondary', nextView !== 'table');
  document.querySelector('#raw-view-button').classList.toggle('secondary', nextView !== 'raw');
  document.querySelector('#reload-settings').hidden = nextView !== 'table';
  document.querySelector('#add-setting').hidden = nextView !== 'table';
  advancedMode.closest('.advanced-toggle').hidden = nextView !== 'table';
  if (nextView === 'raw') rawEditor.focus();
}

/** Loads independent page regions while retaining useful partial results. */
async function load() {
  status.textContent = '';
  rawStatus.textContent = '';
  await Promise.all([
    loadConfiguration().catch(error => {
      summary.textContent = `Could not load settings: ${error.message}`;
      rawSummary.textContent = `Could not load config.txt: ${error.message}`;
    }),
    loadDeviceDetails(),
    requestMachineIdentity().catch(() => {}),
    loadMachineStatus(),
    loadMachineConsole(),
  ]);
}

jogButtons.forEach(button => {
  button.addEventListener('click', () => {
    const step = document.querySelector('#jog-step').value;
    const axis = button.dataset.axis;
    const direction = Number(button.dataset.direction);
    sendMachineControl(
      {action: 'jog', axis, direction, step},
      `Jogging ${axis}${direction > 0 ? '+' : '−'} by ${step}…`,
      `Jog ${axis}${direction > 0 ? '+' : '−'} accepted`,
    );
  });
});

document.querySelector('#emergency-stop').addEventListener('click', () => {
  sendMachineControl(
    {action: 'emergency-stop'},
    'Sending emergency stop…',
    'Emergency stop accepted',
  );
});

homeButton.addEventListener('click', () => {
  sendMachineControl(
    {action: 'home'},
    'Starting the homing cycle…',
    'Homing accepted',
  );
});

unlockButton.addEventListener('click', () => {
  unlockDialog.returnValue = 'cancel';
  unlockDialog.showModal();
});
unlockDialog.addEventListener('close', () => {
  if (unlockDialog.returnValue === 'unlock') unlockMachine(false);
  if (unlockDialog.returnValue === 'safe-z') unlockMachine(true);
});

sleepButton.addEventListener('click', () => {
  const waking = currentMachineState === 'Sleep';
  sendMachineControl(
    {action: waking ? 'wake' : 'sleep'},
    waking ? 'Waking up the controller…' : 'Putting the machine to sleep…',
    waking ? 'Wake up accepted; the controller will restart' : 'Sleep accepted',
  );
});

resetButton.addEventListener('click', () => {
  resetDialog.returnValue = 'cancel';
  resetDialog.showModal();
});
resetDialog.addEventListener('close', () => {
  if (resetDialog.returnValue !== 'reset') return;
  sendMachineControl(
    {action: 'reset'},
    'Scheduling machine restart…',
    'Restart accepted; the controller will reboot in about three seconds',
  );
});

mdiCommand.addEventListener('input', updateMdiAvailability);
coordinateModeButtons.MCS.addEventListener('click', () => selectCoordinateMode('MCS'));
coordinateModeButtons.WCS.addEventListener('click', () => selectCoordinateMode('WCS'));
mdiForm.addEventListener('submit', event => {
  event.preventDefault();
  if (!mdiSend.disabled) sendMdiCommand();
});
document.querySelector('#clear-console').addEventListener('click', () => {
  machineConsole.replaceChildren();
  const emptyMessage = document.createElement('p');
  emptyMessage.className = 'console-empty';
  emptyMessage.textContent = 'Display cleared. Waiting for new machine activity…';
  machineConsole.append(emptyMessage);
});
consoleFilter.addEventListener('change', () => {
  discardOtherSessionEntries();
  discardQuestionEntries();
});
consoleFilterQuestions.addEventListener('change', () => {
  discardQuestionEntries();
});
consoleFollowButton.addEventListener('click', () => {
  setMachineConsolePaused(!machineConsolePaused);
});

document.querySelector('#table-view-button').addEventListener('click', () => switchSettingsView('table'));
document.querySelector('#raw-view-button').addEventListener('click', () => switchSettingsView('raw'));
advancedMode.addEventListener('change', updateState);
document.querySelector('#reload-settings').addEventListener('click', async () => {
  if (tableIsDirty() && !window.confirm('Discard unsaved table changes and reload config.txt?')) return;
  await loadConfiguration();
});
document.querySelector('#reload-raw').addEventListener('click', () => {
  if (rawIsDirty() && !window.confirm('Discard unsaved raw-file changes?')) return;
  rawEditor.value = rawBaseline ?? '';
  rawStatus.textContent = '';
  updateState();
});
document.querySelector('#add-setting').addEventListener('click', () => {
  if (!settings.querySelector('.setting-group[data-group="new"]')) {
    appendGroup('new', {label: 'New Settings', description: 'Unsaved settings are classified after saving.'}, [{key: '', value: ''}], true, currentIntervalSeconds());
  } else {
    settings.append(row({key: '', value: ''}, true, currentIntervalSeconds()));
  }
  updateState();
  settings.querySelector('.setting-row:last-child .key')?.focus();
});
settingsForm.addEventListener('submit', async event => {
  event.preventDefault();
  await saveTableChanges();
});
save.addEventListener('click', event => {
  event.preventDefault();
  void saveTableChanges();
});
rawSave.addEventListener('click', () => saveRawChanges());
rawEditor.addEventListener('input', updateState);
window.addEventListener('beforeunload', event => {
  if (!tableIsDirty() && !rawIsDirty()) return;
  event.preventDefault();
  event.returnValue = '';
});

/** Enables installation only while a file is selected and no upload is active. */
function updateUploadAvailability(form) {
  const fileInput = form.querySelector('.update-file');
  const button = form.querySelector('button[type="submit"]');
  const uploading = form.dataset.uploading === 'true';
  fileInput.disabled = uploading;
  button.disabled = uploading || !fileInput.files[0];
}

/** Confirms a binary installation with the same in-page modal style as Reset. */
function uploadChoice(fileName, kind) {
  const dialog = document.querySelector('#upload-dialog');
  document.querySelector('#upload-dialog-title').textContent = `Install ${kind}`;
  document.querySelector('#upload-dialog-message').textContent =
    `Install ${fileName} as the new ${kind}? The ESP32 will restart and this page will disconnect temporarily.`;
  dialog.returnValue = 'cancel';
  return new Promise(resolve => {
    dialog.addEventListener('close', () => resolve(dialog.returnValue === 'install'), {once: true});
    dialog.showModal();
  });
}

/** Bounds one restart probe so a stale browser connection cannot stall polling. */
async function restartProbe(probe, timeoutMilliseconds = 2000) {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), timeoutMilliseconds);
  try {
    return await probe(controller.signal);
  } finally {
    window.clearTimeout(timeout);
  }
}

/** Reads the current boot marker without accepting a cached API response. */
async function readBootId() {
  const identity = await restartProbe(async signal => {
    const response = await fetch(api.firmwareInfo, {cache: 'no-store', signal});
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return response.json();
  });
  return typeof identity.boot_id === 'string' ? identity.boot_id : null;
}

/** Verifies that both the Web UI document and its application script are served. */
async function webUiIsReady() {
  const [documentText, scriptText] = await Promise.all([
    restartProbe(async signal => {
      const response = await fetch('/', {cache: 'no-store', signal});
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      return response.text();
    }),
    restartProbe(async signal => {
      const response = await fetch('/app.js', {cache: 'no-store', signal});
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      return response.text();
    }),
  ]);
  return documentText.includes('<script src="/app.js" defer>')
    && scriptText.includes('const api = Object.freeze');
}

/** Waits for a reboot and a stable, complete Web UI before reloading the page. */
async function waitForWebServerRestart(previousBootId, timeoutMilliseconds = 90000) {
  const deadline = Date.now() + timeoutMilliseconds;
  let outageObserved = false;
  let restartObserved = false;
  let readySince = null;

  while (Date.now() < deadline) {
    try {
      const bootId = await readBootId();
      if (previousBootId !== null) {
        restartObserved = bootId !== null && bootId !== previousBootId;
      } else if (outageObserved) {
        restartObserved = true;
      }

      if (restartObserved && await webUiIsReady()) {
        readySince ??= Date.now();
        if (Date.now() - readySince >= 1500) return bootId;
      } else {
        readySince = null;
      }
    } catch {
      outageObserved = true;
      readySince = null;
    }
    await new Promise(resolve => window.setTimeout(resolve, 500));
  }
  throw new Error('automatic reconnection timed out');
}

/** Uploads one selected firmware image with progress and explicit confirmation. */
async function upload(form) {
  const file = form.querySelector('.update-file').files[0];
  const progress = form.querySelector('progress');
  const message = form.querySelector('.update-status');
  const button = form.querySelector('button[type="submit"]');
  const kind = form.dataset.kind;
  if (!file) return;
  if (!await uploadChoice(file.name, kind)) return;
  form.dataset.uploading = 'true';
  updateUploadAvailability(form);

  let previousBootId = currentBootId;
  try {
    previousBootId = await readBootId();
    currentBootId = previousBootId;
  } catch {
    // Legacy firmware may not expose a boot marker; outage detection remains available.
  }

  const data = new FormData();
  data.append(form.dataset.field, file, file.name);
  const request = new XMLHttpRequest();
  request.open('POST', form.dataset.endpoint, true);
  request.timeout = 120000;
  progress.value = 0;
  message.textContent = `Uploading ${file.name}…`;
  request.upload.onprogress = event => {
    if (!event.lengthComputable) return;
    progress.value = Math.round((event.loaded / event.total) * 100);
  };
  request.onload = async () => {
    if (request.status >= 200 && request.status < 300) {
      progress.value = 100;
      message.textContent = `${kind} installed. Waiting for the ESP32 to restart…`;
      try {
        currentBootId = await waitForWebServerRestart(previousBootId);
        message.textContent = `${kind} installed. Web server ready; reloading…`;
        window.location.reload();
        return;
      } catch {
        form.dataset.uploading = 'false';
        updateUploadAvailability(form);
        message.textContent = `${kind} installed, but automatic reconnection timed out. Reload this page manually.`;
        return;
      }
    }
    form.dataset.uploading = 'false';
    updateUploadAvailability(form);
    message.textContent = `Install failed: ${request.responseText || `HTTP ${request.status}`}`;
  };
  request.onerror = () => {
    form.dataset.uploading = 'false';
    updateUploadAvailability(form);
    message.textContent = 'Install failed: connection error';
  };
  request.ontimeout = () => {
    form.dataset.uploading = 'false';
    updateUploadAvailability(form);
    message.textContent = 'Install failed: request timed out';
  };
  request.send(data);
}

document.querySelectorAll('.update-card').forEach(form => {
  form.querySelector('.update-file').addEventListener('change', () => {
    updateUploadAvailability(form);
  });
  form.addEventListener('submit', event => {
    event.preventDefault();
    upload(form);
  });
  updateUploadAvailability(form);
});

loadWebUiVersion();
load();
window.setInterval(loadMachineStatus, 1000);
window.setInterval(loadMachineConsole, 750);
window.setInterval(loadDiagnostics, 1000);
