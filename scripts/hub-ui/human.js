'use strict';

const $ = id => document.getElementById(id);
const edit = $('edit');
const compare = $('compare');
const drafts = new Map();
const commentDrafts = new Map();
const suggestionDrafts = new Map();
const publishingPanels = new Map();
let publishingProject = null;
let catalog = [], notes = [], historicalNotes = null, cut, issue, cues = [];
let speedRanges = [], activeSpeedRange = null;
let mode = 'original', compareUrl, sourceAudio = false, context = false;
let loop = null, saving = false, revision = 0, originalMute = false, routedAudio = false;

function node(tag, value, className) {
  const el = document.createElement(tag);
  if (value != null) el.textContent = value;
  if (className) el.className = className;
  return el;
}

function mediaUrl(value, external = false) {
  try {
    const url = new URL(value, location.origin);
    if (value && ['http:', 'https:'].includes(url.protocol) && (external || url.origin === location.origin)) return url.href;
  } catch {}
  return null;
}

// Keep the queue mounted so collapsing it preserves draft fields and expanded cases.
function setupQueueToggle() {
  const sidebar = document.querySelector('.sidebar');
  const heading = sidebar.querySelector('h1');
  const bar = node('div', null, 'queue-bar');
  const toggle = node('button');
  toggle.type = 'button';
  toggle.id = 'queue-toggle';
  toggle.setAttribute('aria-controls', 'queue totals');
  heading.before(bar);
  bar.append(heading, toggle);
  const narrow = matchMedia('(max-width: 850px)');
  const key = () => 'studio.queue.' + (narrow.matches ? 'narrow' : 'wide');
  let previousScroll = 0;
  function setCollapsed(collapsed) {
    if (collapsed) previousScroll = sidebar.scrollTop;
    sidebar.parentElement.classList.toggle('compact-queue', collapsed);
    toggle.setAttribute('aria-expanded', String(!collapsed));
    toggle.textContent = collapsed ? 'Show queue' : 'Hide';
    toggle.title = collapsed ? 'Show review queue' : 'Hide review queue';
    toggle.setAttribute('aria-label', toggle.title);
    if (!collapsed) sidebar.scrollTop = previousScroll;
  }
  function restore() {
    let saved;
    try { saved = localStorage.getItem(key()); } catch {}
    setCollapsed(saved == null ? narrow.matches : saved === 'hidden');
  }
  toggle.onclick = () => {
    const collapsed = toggle.getAttribute('aria-expanded') === 'true';
    setCollapsed(collapsed);
    try { localStorage.setItem(key(), collapsed ? 'hidden' : 'open'); } catch {}
  };
  narrow.addEventListener('change', restore);
  restore();
}
setupQueueToggle();

const focusButton = $('focus-mode');
const focusRoot = document.documentElement;
function showReviewVideo() {
  if (!focusRoot.classList.contains('focus-mode')) edit.scrollIntoView({block:'center'});
}
function measurePinnedVideo() {
  const pinned = matchMedia('(max-width: 560px)').matches ? $('players').firstElementChild : $('players');
  focusRoot.style.setProperty('--pinned-height', Math.ceil(pinned.getBoundingClientRect().height) + 'px');
}
const focusObserver = new ResizeObserver(measurePinnedVideo);
focusButton.onclick = () => {
  const enabled = focusRoot.classList.toggle('focus-mode');
  focusButton.setAttribute('aria-pressed', String(enabled));
  focusButton.textContent = enabled ? 'Exit focus' : 'Focus mode';
  focusButton.title = enabled ? 'Return to normal scrolling' : 'Keep video visible while you scroll';
  if (enabled) {
    focusObserver.observe($('players'));
    focusObserver.observe($('players').firstElementChild);
    measurePinnedVideo();
  } else {
    focusObserver.disconnect();
    focusRoot.style.removeProperty('--pinned-height');
  }
};

async function api(path, options) {
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || 'Request failed');
  return data;
}

function clock(seconds) {
  if (seconds == null || !Number.isFinite(seconds)) return '—';
  const whole = Math.max(0, Math.floor(seconds));
  const pad = value => String(value).padStart(2, '0');
  const minutes = Math.floor(whole / 60);
  return (minutes >= 60 ? Math.floor(minutes / 60) + ':' : '') + pad(minutes % 60) + ':' + pad(whole % 60);
}

const actionNames = {approve: 'Approved', fix: 'Needs fix', skip: 'Skipped', flag: 'Flagged', resolve: 'Resolved', escalate: 'Escalated', reopen: 'Reopened'};
const thumbnailNote = '[thumbnail-choice:v3]';
const isThumbnailNote = note => note.action === 'flag' && !note.issue && /^\[thumbnail-choice:v[123]\] /.test(note.text);
const cutNotes = item => notes.filter(note => note.cut === item.id &&
  (!note.revision || note.revision === item.revision) && (!note.sha256 || note.sha256 === item.sha256));
const latest = (item, id) => cutNotes(item).filter(note => note.issue === id).at(-1);
function playbackInfo(note) {
  if (note?.issue !== '__cut__' || note.action !== 'approve') return null;
  return /^\[studio-playback-v1 (confirm|override) ([a-f0-9]{64}|none)\](?: |$)/.exec(note.text);
}
function bindingFor(item) {
  const b = item.playbackBinding;
  return !item.withheld && b && b.sha256 === item.sha256 && b.revision === item.revision &&
    b.gallery === item.thumbnailOptions?.filter(option => !option.priorRevision).length ? b : null;
}
function playbackStatus(item) {
  const match = playbackInfo(latest(item,'__cut__'));
  if (item.withheld) return 'Withheld from approval';
  if (!match) return 'Playback unconfirmed';
  const binding = bindingFor(item);
  if (match[1] === 'override' && match[2] !== binding?.token)
    return 'Privacy override expired · Review approval';
  if (!binding && item.thumbnailOptions?.some(option => option.origin === 'gemini'))
    return 'Edit playback confirmed · Artwork review pending';
  if (match[2] !== (binding?.token || 'none')) return 'Review package changed · confirm again';
  return 'Playback confirmed · ' + (match[1] === 'override' ? '4.5 override recorded' : 'No override');
}
const decision = item => actionNames[latest(item, '__cut__')?.action] || 'Pending';
function privacyFollowup(item) {
  const note = latest(item, '__cut__');
  const match = playbackInfo(note);
  if (match?.[1] !== 'override' || match[2] !== bindingFor(item)?.token) return [];
  return [{
    id: 'privacy-override:' + note.id, findingId: 'privacy-override', time: 0,
    end: item.duration, status: 'Needs human attention', topic: 'Privacy review under override',
    text: 'Both independent passes were replaced by an override for this export and its bound artwork. Review the entire cut with sound and inspect the companion cover and gallery. Use the timestamped findings for specific concerns.',
    persona: 'Privacy reviewer', evidence: [], correction: ''
  }];
}
const items = item => [
  ...privacyFollowup(item),
  ...(item.issues || []),
  ...(item.agentQueue?.current || []).filter(entry => entry.findingId !== 'privacy-override'),
  ...cutNotes(item).filter(note => note.action === 'flag' && !note.issue && !isThumbnailNote(note)).map(note => ({
    id: 'note:' + note.id, time: note.time, topic: 'Reviewer flag', text: note.text,
    contextTime: note.context ? note.sourceTime : null
  }))
];
// Triage describes a specific edit. A new revision falls back to the full queue.
const reviewPlan = item => item?.triage && item.triage.sha256 === item.sha256 && item.triage.revision === item.revision ? item.triage : null;
const reviewState = item => new Map(cutNotes(item).map(n => [n.issue,n]));
const isOpen = state => !['approve','skip','resolve'].includes(state?.action);
function aiResolution(item, state, ...ids) {
  if (['fix','reopen'].includes(state?.action)) return '';
  for (const id of ids) {
    if (id != null && Object.hasOwn(item.aiResolutions || {}, id) && item.aiResolutions[id]) return item.aiResolutions[id];
  }
  return '';
}
function resolutionPill(reason) {
  const pill = node('span', 'Resolved by AI', 'ai-resolution');
  pill.title = reason;
  return pill;
}
function resolutionDetails(item, reason, ...ids) {
  const details = node('span', null, 'resolution-details');
  const suggestion = ids.map(id => item.aiRecommendations?.[id]).find(Boolean);
  const verification = ids.map(id => item.aiVerification?.[id]).find(Boolean);
  details.append(node('strong', 'What changed'), node('span', reason),
    node('strong', 'Suggestion'), node('span', suggestion || 'Replay the marked section to verify the change. Reopen if the issue remains.'));
  details.append(node('strong', 'Revision'), node('span', item.revision));
  if (verification) details.append(node('strong', 'Verification'), node('span', verification));
  return details;
}
function correctionPlayback(item, timestamp, ...ids) {
  const explicit = ids.map(id => item.aiCorrectionTimes?.[id]).find(Number.isFinite);
  const time = explicit ?? timestamp;
  if (!Number.isFinite(time) || time < 0 || time >= item.duration || !mediaUrl(item.video)) {
    return node('small', 'Correction timing has not been verified for this revision.');
  }
  const button = node('button', 'Play correction · ' + reviewClock(time), 'jump');
  button.type = 'button';
  button.onclick = () => {
    if (cut !== item) return;
    if (context) toggleContext();
    loop = null;
    $('loop').setAttribute('aria-pressed', 'false');
    reviewJump(time);
    showReviewVideo();
    edit.play().catch(() => {});
  };
  return button;
}
function editedComment(item, id) {
  return Object.hasOwn(item.commentEdits || {}, id) ? item.commentEdits[id] : undefined;
}
function priorResolutionFlags(item, entries) {
  const current = new Set(entries.map(entry => String(entry.id)));
  return (historicalNotes || []).flatMap(record => {
    const id = 'note:' + record.id;
    if (record.cut !== item.id || record.action !== 'flag' || record.issue || isThumbnailNote(record) ||
        current.has(id) || record.suggestion?.noteId != null || !aiResolution(item,null,id)) return [];
    return [{id, time:record.currentTime ?? null, topic:'Reviewer flag', text:record.text,
      priorRevision:record.revision || 'Earlier revision', originalTime:record.time}];
  });
}
const hasAgentQueue = item => Boolean(privacyFollowup(item).length || item.agentQueue?.current.length || item.agentQueue?.history.length);
const agentStatuses = ['Verified','Processing','Needs human attention','Blocked','Approved by AI','Human override','Superseded','Deferred'];
const approvalLabel = record => /^AI review of .* only\./.test(record?.text || '') ? 'Approved by AI' : 'Approved';
function agentStatus(entry, state) {
  if (state?.action === 'approve' && approvalLabel(state) === 'Approved by AI') return 'Approved by AI';
  if (state?.action === 'escalate') return 'Blocked';
  if (['fix','reopen'].includes(state?.action)) return 'Needs human attention';
  if (!isOpen(state)) return 'Human override';
  return entry.status;
}
function reviewGroup(item, entry, state) {
  if (aiResolution(item, state, entry.id)) return 'Closed';
  if (entry.findingId) return isOpen(state) && ['Needs human attention','Blocked','Human override','Deferred'].includes(agentStatus(entry,state)) ? 'Attention' : 'Reference';
  if (!isOpen(state)) return 'Closed';
  const plan = reviewPlan(item);
  if (!plan || ['escalate','fix','reopen'].includes(state?.action) ||
      String(entry.id).startsWith('note:') || plan.attention.includes(entry.id)) return 'Attention';
  if (plan.fixed.includes(entry.id)) return 'Fixed';
  if (plan.verified.includes(entry.id)) return 'Verified';
  return 'Reference';
}
function pending(item) {
  const states = reviewState(item);
  const entries = items(item);
  return [...entries,...priorResolutionFlags(item,entries)].filter(e => reviewGroup(item,e,states.get(e.id)) === 'Attention').length;
}
const reviewLabels = {Attention:'Needs your attention', Fixed:'Fixed · optional check', Verified:'Verified checks',
  Reference:'Reference', Closed:'Reviewed', All:'All items', Playback:'Full watch', Existing:'Prior issues'};
function previousReviews(collapsed) {
  for (const panel of document.querySelectorAll('.history-panel')) {
    const heading = panel.querySelector('h3');
    if (!heading.dataset.label) heading.dataset.label = heading.textContent;
    heading.replaceChildren();
    const show = visible => {
      for (const el of panel.children) if (el !== heading) el.hidden = !visible;
    };
    show(!collapsed);
    if (!collapsed) { heading.textContent = heading.dataset.label; continue; }
    const toggle = node('button','▸ ' + heading.dataset.label,'history-toggle');
    toggle.setAttribute('aria-expanded','false');
    toggle.onclick = () => {
      const visible = toggle.getAttribute('aria-expanded') !== 'true';
      show(visible);
      toggle.setAttribute('aria-expanded',String(visible));
      toggle.textContent = (visible ? '▾ ' : '▸ ') + heading.dataset.label;
    };
    heading.append(toggle);
  }
}

const arcKey = item => 'studio.arc.' + JSON.stringify([item.id, item.revision, item.sha256]);
function isArc(item) {
  try { return localStorage.getItem(arcKey(item)) === '1'; }
  catch { return false; }
}

const projectArcKey = project => 'studio.arc.project.' + project;
function projectArchived(project) {
  try { return localStorage.getItem(projectArcKey(project)) === '1'; }
  catch { return false; }
}

function projectArchiveButton(project, archived) {
  const button = node('button', archived ? 'Restore' : 'Archive', 'project-archive');
  button.type = 'button';
  button.setAttribute('aria-label', button.textContent + ' ' + project);
  button.onclick = () => {
    try {
      if (archived) localStorage.removeItem(projectArcKey(project));
      else localStorage.setItem(projectArcKey(project), '1');
    } catch {
      $('header-save-status').textContent = 'Browser storage unavailable. Queue unchanged.';
      return;
    }
    renderQueue();
    if (cut) renderArcStatus();
  };
  return button;
}

// Local confirmations from release-optimized/schedule-confirmations.csv, keyed by exact revision.
const releaseRecords = JSON.parse($('release-records').textContent);
const releaseKey = item => 'studio.release.' + JSON.stringify([item.id, item.revision, item.sha256]);
function releaseLabel(item) {
  let label = releaseRecords[item.id + '@' + item.revision] || '';
  try { label = localStorage.getItem(releaseKey(item)) ?? label; } catch {}
  return ['Scheduled', 'Published'].includes(label) ? label : '';
}
$('release-label').onchange = event => {
  if (!cut) return;
  try { localStorage.setItem(releaseKey(cut), event.target.value); }
  catch { $('header-save-status').textContent = 'Browser storage unavailable. Queue unchanged.'; }
  $('decision-menu').open = false;
  renderQueue();
  renderArcStatus();
};

function renderArcStatus() {
  $('release-label').value = releaseLabel(cut);
  const inArchive = projectArchived(cut.project);
  const released = catalog.filter(item => item.project === cut.project).every(item => releaseLabel(item));
  $('arc-cut').hidden = inArchive || released;
  const archived = !released && isArc(cut);
  $('arc-cut').textContent = archived ? 'Restore to queue' : 'Archive';
  $('arc-cut').title = archived ? 'Return to the original position' : 'Move to the bottom of this browser’s queue';
  $('cut-state').textContent = (inArchive ? 'Archived case · ' : archived ? 'Archived · ' : '') + (cut.withheld ? 'Withheld · ' : '') + decision(cut);
  $('cut-state').setAttribute('aria-label', 'Change cut status · ' + $('cut-state').textContent);
}

$('arc-cut').onclick = () => {
  if (!cut) return;
  try {
    if (isArc(cut)) localStorage.removeItem(arcKey(cut));
    else localStorage.setItem(arcKey(cut), '1');
  } catch {
    $('header-save-status').textContent = 'Browser storage unavailable. Queue unchanged.';
    return;
  }
  $('decision-menu').open = false;
  renderQueue();
  renderArcStatus();
  $('cut-state').focus();
};

const publishingFields = {
  title: 'Title', description: 'Description', pinned: 'Pinned comment', references: 'References',
  hashtags: 'Hashtags', time: 'Draft date and time', timezone: 'Time zone'
};

function publishingPanel(project, cuts, cutLabel) {
  const signature = JSON.stringify(cuts.map(item => [item.id, item.revision, item.sha256]));
  const previous = publishingPanels.get(project);
  if (previous?.signature === signature) {
    for (const item of cuts) previous.thumbnails.get(item.id).update(item);
    return previous.panel;
  }
  const thumbnails = new Map();
  const panel = node('div', null, 'publishing-panel');
  const header = node('header', null, 'cut-heading');
  const heading = node('div');
  const title = node('h2', 'Publishing summary');
  title.tabIndex = -1;
  heading.append(node('p', project, 'case'), title,
    node('p', 'Saving a draft updates Studio locally. Scheduling and publishing happen on the platform.'));
  header.append(heading);
  const body = node('div', null, 'publishing-cuts');
  const performanceReport = api('/human/performance').then(
    value => ({value}), () => ({unavailable: true})
  );
  const learning = node('details', null, 'panel');
  learning.append(node('summary', 'Recurring review findings and performance lessons'));
  learning.addEventListener('toggle', async () => {
    if (!learning.open) return;
    const results = node('div');
    learning.replaceChildren(learning.firstElementChild, results);
    results.textContent = 'Loading review history…';
    const [history, performance] = await Promise.allSettled([
      api('/human/history'), performanceReport,
    ]);
    results.replaceChildren();
    if (history.status === 'fulfilled' && typeof productionLearning !== 'undefined') {
      const findings = productionLearning.recurringDefects(catalog, history.value);
      results.append(...findings.map(item => node('p',
        item.topic + ' · ' + item.cuts.size + ' cuts' + (item.cases.size === 1 ? ' within one case' : ' across ' + item.cases.size + ' cases'))));
      if (!findings.length) results.append(node('p', 'No repeated named findings marked Needs fix across cuts.'));
    } else {
      results.append(node('p', 'Review history unavailable.'));
    }
    const lessons = performance.value?.value?.playbook_recommendations || [];
    const approved = lessons.filter(lesson => lesson.review?.decision === 'approved');
    results.append(...approved.map(lesson => node('p',
      lesson.finding + ' · ' + lesson.action + ' · ' + lesson.limitations)));
    if (!approved.length) results.append(node('p', performance.value?.unavailable ?
      'Performance report unavailable.' : 'No reviewed performance lessons available.'));
  });
  body.append(learning);
  panel.append(header, body);
  for (const item of cuts) {
    const editor = node('section', null, 'publishing-cut panel');
    const cutHeader = node('header', null, 'publishing-cut-header');
    const description = node('div');
    description.append(node('h3', cutLabel(item)),
      node('p', [item.title, item.revision].filter(Boolean).join(' · ')));
    const open = node('button', 'Open video');
    open.type = 'button';
    open.setAttribute('aria-label', 'Open ' + cutLabel(item) + ' video');
    open.onclick = () => {
      selectCut(catalog.find(entry => entry.id === item.id) || item);
      $('cut-title').tabIndex = -1;
      $('cut-title').focus();
    };
    cutHeader.append(description, open);
    const thumbnail = publishingThumbnail(item);
    thumbnails.set(item.id, thumbnail);
    editor.append(cutHeader, thumbnail.panel, publishingEditor(item, performanceReport));
    body.append(editor);
  }
  publishingPanels.set(project, {signature, panel, thumbnails});
  return panel;
}

const cutOrder = item => Number(item.id.match(/-short-(\d+)$/)?.[1] ?? -1);
const cutLabel = item => cutOrder(item) < 0 ? 'Long-form' : 'Short ' + String(cutOrder(item)).padStart(2, '0');

function selectPublishing(project) {
  const cuts = catalog.filter(item => item.project === project).sort((a,b) => cutOrder(a) - cutOrder(b));
  if (!cuts.length) return;
  if (cut) retainDraft();
  publishingProject = project;
  edit.pause();
  compare.pause();
  const frame = $('embed').querySelector('iframe');
  frame?.contentWindow?.postMessage(JSON.stringify({event: 'command', func: 'pauseVideo', args: []}), 'https://www.youtube-nocookie.com');
  $('workspace').hidden = $('load-status').hidden = true;
  const workspace = $('publishing-workspace');
  workspace.replaceChildren(publishingPanel(project, cuts, cutLabel));
  workspace.hidden = false;
  focusRoot.classList.add('publishing-active');
  history.replaceState(null, '', '#' + new URLSearchParams({publishing: project}));
  renderQueue();
  workspace.querySelector('h2').focus();
}

function publishingEditor(item, performanceReport) {
  const panel = node('div', null, 'publishing-editor');
  const status = node('p', 'Loading drafts…', 'publishing-status');
  status.setAttribute('role', 'status');
  const releaseReview = typeof publishingReview === 'undefined'
    ? {panel: node('p', 'Restart Studio to load publishing preflight.'), render() {}}
    : publishingReview.create((name, description) => {
    const draft = readFields();
    draft[name].description = description;
    showDraft(draft);
    status.textContent = 'Unsaved changes';
    reset.hidden = false;
  });
  const form = node('form', null, 'publishing-platform');
  form.setAttribute('aria-label', cutLabel(item) + ' publishing draft');
  form.hidden = true;
  const overview = node('dl', null, 'publishing-overview');
  const controls = node('div', null, 'publishing-fields');
  const save = node('button', 'Save draft');
  save.type = 'submit';
  const recall = node('button', 'Recall approval');
  recall.type = 'button';
  const reset = node('button', 'Discard unsaved changes');
  reset.type = 'button';
  reset.hidden = true;
  const actions = node('div', null, 'publishing-save');
  actions.append(save, recall, reset, status);
  const mode = node('button', 'Edit platforms separately');
  mode.type = 'button';
  mode.style.alignSelf = 'flex-start';
  mode.style.marginBottom = '12px';
  let separate = false;
  mode.onclick = () => {
    separate = !separate;
    showDraft(readFields());
  };
  form.append(overview, mode, controls);
  panel.append(form, releaseReview.panel, actions);
  save.setAttribute('form', 'publishing-' + item.id);
  form.id = 'publishing-' + item.id;
  save.hidden = recall.hidden = true;
  let data;
  let readFields;
  let report = {};
  let performanceUnavailable = false;
  let citations = [];
  const scheduleEvidence = node('div', null, 'publishing-plan-note');
  const importCitations = node('button', 'Add verified public citations to draft references');
  importCitations.type = 'button';
  importCitations.hidden = true;
  importCitations.onclick = () => {
    const draft = readFields();
    for (const fields of Object.values(draft)) {
      fields.references = [...new Set([...fields.references.split('\n').filter(Boolean), ...citations])].join('\n');
    }
    showDraft(draft);
    status.textContent = 'Unsaved changes';
    reset.hidden = false;
  };
  form.append(scheduleEvidence, importCitations);
  performanceReport.then(result => {
    report = result.value || {};
    performanceUnavailable = !!result.unavailable;
    if (readFields) showTiming();
  });
  api('/human/production-record?cut=' + encodeURIComponent(item.id)).then(record => {
    if (typeof productionLearning === 'undefined') return;
    citations = productionLearning.publicCitations(record, item);
    importCitations.hidden = !citations.length || !data || data.approved;
    if (data && readFields) showTiming();
  }).catch(() => {});

  function showTiming() {
    const values = readFields();
    releaseReview.render(data, values, citations);
    const performanceHints = [];
    overview.replaceChildren(...Object.entries(data.platforms).map(([name, entry]) => {
      const timing = node('dd');
      const {time, timezone} = values[name];
      const format = (value, zone) => [value?.replace('T', ' '), zone].filter(Boolean).join(' ');
      const recorded = format(entry.confirmedTime, entry.confirmedTimezone);
      if (recorded || entry.confirmed) {
        timing.append(node('span', 'Recorded' + (recorded ? ' · ' + recorded : ''), 'publishing-recorded'));
      }
      const changed = time !== entry.time || timezone !== entry.timezone;
      if (time && (changed || !entry.confirmed)) {
        const label = changed ? 'Unsaved draft' : entry.proposed ? 'Proposed' : 'Draft';
        timing.append(node('span', label + ' · ' + format(time, timezone)));
      }
      if (!timing.childNodes.length) timing.append(node('span', 'Unscheduled'));
      if (entry.planNote) timing.append(node('span', entry.planNote, 'publishing-plan-note'));
      if (timezone && typeof productionLearning !== 'undefined') {
        try {
          const options = productionLearning.timingOptions(report, name,
            cutOrder(item) < 0 ? 'long-form' : 'short-form', timezone);
          for (const option of options) {
            performanceHints.push(node('p', name + ' draft timing to test · ' + option.slot +
              ' ' + timezone + ' · median ' + option.median + ' views at 7 days from ' +
              option.sample + ' posts · ' + option.cohort));
          }
        } catch (error) {
          if (!(error instanceof RangeError)) throw error;
        }
      }
      const summary = node('div');
      summary.append(node('dt', name), timing);
      return summary;
    }));
    scheduleEvidence.replaceChildren(...(performanceHints.length ? performanceHints : [node('p',
      performanceUnavailable || typeof productionLearning === 'undefined' ? 'Historical performance report unavailable.' :
        'No comparable historical performance for a timing suggestion.')]));
  }

  function showDraft(current) {
    const platforms = Object.entries(current || data.platforms);
    mode.hidden = data.approved;
    importCitations.hidden = !citations.length || data.approved;
    mode.textContent = separate ? 'Combine matching fields' : 'Edit platforms separately';
    const readers = [];
    controls.replaceChildren();
    for (const [key, title] of Object.entries(publishingFields)) {
      const groups = new Map();
      for (const [name, entry] of platforms) {
        const value = entry[key];
        const sections = key === 'description' ? value.split('\n\n') : [value];
        const signature = separate ? name : JSON.stringify([...sections].sort());
        if (!groups.has(signature)) groups.set(signature, []);
        groups.get(signature).push({name, value, sections});
      }
      for (const group of groups.values()) {
        const {value, sections} = group[0];
        const names = group.map(entry => entry.name).join(', ');
        const label = node('label', title + ' · ' + names);
        label.dataset.field = key;
        const makeInput = (content, container) => {
          const input = node(['time', 'timezone'].includes(key) ? 'input' : 'textarea');
          if (key === 'time') input.type = 'datetime-local';
          input.value = content;
          input.disabled = data.approved;
          container.append(input);
          return input;
        };
        const reordered = group.some(entry => entry.value !== value);
        if (reordered) {
          const fieldset = node('fieldset', null, 'publishing-description');
          fieldset.dataset.field = key;
          fieldset.append(node('legend', label.textContent));
          const inputs = sections.map((section, index) => {
            const part = node('label', 'Section ' + (index + 1));
            fieldset.append(part);
            return makeInput(section, part);
          });
          for (const entry of group) {
            const available = sections.map((section, index) => ({section, index}));
            const order = entry.sections.map(section => {
              const index = available.findIndex(part => part.section === section);
              return available.splice(index, 1)[0].index;
            });
            fieldset.append(node('p', entry.name + ' order · ' + order.map(index => index + 1).join(', ')));
            readers.push(values => {
              values[entry.name][key] = order.map(index => inputs[index].value).join('\n\n');
            });
          }
          controls.append(fieldset);
        } else {
          const input = makeInput(value, label);
          controls.append(label);
          readers.push(values => {
            for (const {name} of group) {
              values[name][key] = input.value;
            }
          });
        }
      }
    }
    readFields = () => {
      const values = Object.fromEntries(platforms.map(([name]) => [name, {}]));
      readers.forEach(read => read(values));
      return values;
    };
    showTiming();
    if (current) return;
    form.hidden = !platforms.length;
    save.hidden = !platforms.length || data.approved;
    recall.hidden = !platforms.length || !data.approved;
    reset.hidden = true;
    status.textContent = !platforms.length ? 'No publishing platforms available.' :
      data.approved ? 'Publishing copy approved.' : 'Save draft to approve the publishing copy.';
  }

  async function load() {
    try {
      data = await api('/human/publishing?cut=' + encodeURIComponent(item.id));
      showDraft();
      if (typeof data.approved !== 'boolean') {
        save.disabled = true;
        status.textContent = 'Restart Studio and refresh this page to enable draft approval and recall.';
      }
    } catch (error) {
      status.textContent = error.message + ' ';
      const retry = node('button', 'Retry');
      retry.type = 'button';
      retry.onclick = () => {
        status.textContent = 'Loading drafts…';
        load();
      };
      status.append(retry);
    }
  }

  async function update(action) {
    const payload = {cut: item.id, revision: data.revision, sha256: item.sha256, action};
    if (action === 'approve') payload.platforms = readFields();
    const inputs = [...form.querySelectorAll('input, textarea'), mode, importCitations, save, recall, reset];
    const previousStates = inputs.map(input => input.disabled);
    inputs.forEach(input => { input.disabled = true; });
    status.textContent = action === 'approve' ? 'Saving draft…' : 'Recalling approval…';
    try {
      data = await api('/human/publishing', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(payload)
      });
      separate = false;
      showDraft();
      (data.approved ? recall : save).focus();
    } catch (error) {
      status.textContent = error.message;
    } finally {
      inputs.forEach((input, index) => { input.disabled = previousStates[index]; });
    }
  }

  form.oninput = () => {
    status.textContent = 'Unsaved changes';
    reset.hidden = false;
    showTiming();
  };
  form.onsubmit = event => {
    event.preventDefault();
    update('approve');
  };
  recall.onclick = () => update('recall');
  reset.onclick = () => {
    showDraft();
    save.focus();
  };
  load();
  return panel;
}
function renderQueue() {
  const queue = $('queue');
  const archiveOpen = !!queue.querySelector('.arc-queue > details[open]');
  const expanded = new Set(Array.from(queue.querySelectorAll('details[data-project][open]'), el => el.dataset.project));
  const archivedCases = document.createDocumentFragment();
  const releasedCases = document.createDocumentFragment();
  const projects = new Map();
  for (const entry of catalog) {
    if (!projects.has(entry.project)) projects.set(entry.project, []);
    projects.get(entry.project).push(entry);
  }
  for (const cuts of projects.values()) cuts.sort((a, b) => cutOrder(a) - cutOrder(b));
  queue.replaceChildren();
  $('queue-count').textContent = catalog.length;
  $('totals').textContent = catalog.reduce((n,c) => n + pending(c), 0) + ' items to review · ' + new Set(catalog.map(c => c.project)).size + ' cases';
  const groups = new Map();
  const arc = node('details');
  arc.open = archiveOpen;
  for (const item of Array.from(projects.values()).flat()) {
    const inArchive = projectArchived(item.project);
    const cuts = projects.get(item.project);
    const released = cuts.every(entry => releaseLabel(entry));
    const archived = !inArchive && !released && isArc(item);
    if (!archived && !groups.has(item.project)) {
      const section = node('section');
      const heading = node('h2', item.project, 'project-heading');
      const eligible = cuts.filter(entry => !entry.withheld);
      const approved = eligible.filter(entry => decision(entry) === 'Approved').length;
      const withheld = cuts.length - eligible.length;
      const summary = node('span', (eligible.length ? approved + '/' + eligible.length + ' approved' : '') +
        (withheld ? (eligible.length ? ' · ' : '') + withheld + ' withheld' : ''), 'badge project-approval');
      if (eligible.length && approved === eligible.length) summary.classList.add('is-approved');
      heading.append(summary, projectArchiveButton(item.project, inArchive));
      const counters = [];
      for (const label of ['Scheduled', 'Published']) {
        const count = cuts.filter(entry => releaseLabel(entry) === label).length;
        if (count) counters.push(node('span', count + '/' + cuts.length + ' ' + label, 'badge is-approved'));
      }
      if (inArchive || released) {
        const details = node('details');
        details.dataset.project = item.project;
        details.open = expanded.has(item.project);
        const title = node('summary', item.project + (inArchive ? ' · Archived (' + cuts.length + ')' : '') + ' ');
        title.append(...counters);
        details.append(title);
        const wrapper = node('section');
        wrapper.append(details);
        (inArchive ? archivedCases : releasedCases).append(wrapper);
        details.append(section);
      } else {
        heading.append(...counters);
        queue.append(section);
      }
      section.append(heading);
      if (item.deferred) section.append(node('p', 'Saved for later', 'project-deferred'));
      groups.set(item.project, section);
    }
    const label = cutLabel(item);
    const button = node('button', null, 'queue-item');
    button.append(node('span', label + ' · ' + item.revision + ' · ' + clock(item.duration), 'format'),node('span',item.title));
    if (item.withheld) button.classList.add('withheld');
    button.type = 'button';
    button.setAttribute('aria-current', String(!publishingProject && cut === item));
    const release = releaseLabel(item);
    if (release) button.append(node('span', release, 'badge is-approved'));
    const status = item.withheld ? 'Withheld' : decision(item);
    button.append(node('small', status + ' · ' + pending(item) + (reviewPlan(item) ? ' to review' : ' open'), status === 'Approved' ? 'is-approved' : null));
    button.onclick = () => selectCut(item);
    if (archived) {
      button.prepend(node('strong', item.project + ' '));
      arc.append(button);
    } else groups.get(item.project).append(button);
    if (item === cuts.at(-1)) {
      const publishing = node('button', 'Publishing summary', 'queue-item publishing-tile');
      publishing.type = 'button';
      publishing.setAttribute('aria-controls', 'publishing-workspace');
      publishing.setAttribute('aria-current', String(publishingProject === item.project));
      publishing.onclick = () => selectPublishing(item.project);
      (groups.get(item.project) || arc).append(publishing);
    }
  }
  queue.append(releasedCases);
  arc.append(archivedCases);
  const archivedCount = arc.querySelectorAll('.queue-item:not(.publishing-tile)').length;
  if (archivedCount) {
    const wrapper = node('section', null, 'arc-queue');
    const title = node('summary', 'Archive ');
    title.append(node('span', archivedCount + '/' + catalog.length + ' Archived', 'badge'));
    arc.prepend(title);
    wrapper.append(arc);
    queue.append(wrapper);
  }
}

function draftKey() {
  return JSON.stringify([cut?.id, cut?.revision, cut?.sha256, mode === 'blind' ? null : issue?.id]);
}

function retainDraft() {
  if (cut) drafts.set(draftKey(), $('feedback').value);
}

function seek(time) {
  if (!cut || !Number.isFinite(time)) return;
  if (context) toggleContext();
  const duration = Number.isFinite(edit.duration) ? edit.duration : (cut.duration || Infinity);
  edit.currentTime = Math.max(0, Math.min(time, duration));
  sync();
}

function toggleLoop() {
  if (!issue || !Number.isFinite(issue.time)) return;
  loop = loop ? null : {
    start: Math.max(0, issue.time - 2),
    end: Math.min(Number.isFinite(edit.duration) ? edit.duration : Infinity, Math.max(issue.time + 3, issue.end ?? issue.time))
  };
  $('loop').setAttribute('aria-pressed', String(Boolean(loop)));
  if (loop) seek(loop.start);
}

const leadIn = time => Math.max(0, time - 2);
function reviewClock(t) {
  if (!Number.isFinite(t)) return 'Whole cut';
  const ms = Math.round(t * 1000);
  return clock(ms / 1000) + (ms % 1000 ? '.' + String(ms % 1000).padStart(3,'0').replace(/0+$/,'') : '');
}
function reviewJump(t) {
  if (!Number.isFinite(t)) return;
  loop = null;
  $('loop').setAttribute('aria-pressed','false');
  edit.pause();
  seek(leadIn(t));
}
$('review-kind').onchange = $('review-open').onchange = () => {
  if (['Closed','Resolved','Resolved by AI','All'].includes($('review-kind').value)) $('review-open').checked = false;
  renderIssues();
  $('issues').scrollTop = 0;
};
$('review-next').onclick = () => {
  const buttons = [...$('issues').querySelectorAll('button.issue:enabled')];
  const i = buttons.findIndex(b => b.getAttribute('aria-current') === 'true');
  if (buttons.length) buttons[(i + 1) % buttons.length].click();
};
function commentDraftKey(item, entry) {
  return JSON.stringify([item.id, item.revision, item.sha256, entry.id]);
}

function focusRowControl(id, selector) {
  const row = [...$('issues').querySelectorAll('.review-row')].find(card => card.dataset.issueId === String(id));
  row?.querySelector(selector)?.focus({preventScroll:true});
}

function commentEditor(item, entry, draftKey) {
  const form = node('form', null, 'comment-editor');
  const field = node('textarea');
  field.rows = 4;
  field.setAttribute('aria-label', 'Comment for ' + (entry.topic || 'review issue'));
  field.value = commentDrafts.get(draftKey);
  field.oninput = () => commentDrafts.set(draftKey, field.value);
  const controls = node('div', null, 'row-actions');
  const submit = node('button', 'Save');
  const cancel = node('button', 'Cancel');
  submit.type = 'submit';
  cancel.type = 'button';
  cancel.onclick = () => {
    commentDrafts.delete(draftKey);
    renderIssues();
    focusRowControl(entry.id, '[data-row-action=edit]');
  };
  form.onsubmit = async event => {
    event.preventDefault();
    if (saving) return;
    const status = $('row-save-status');
    const text = field.value;
    saving = true;
    renderTarget();
    status.textContent = 'Saving comment…';
    let saved = false;
    try {
      const result = await api('/human/comment', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({
        cut:item.id, revision:item.revision, sha256:item.sha256, issue:String(entry.id), text
      })});
      item.commentEdits = {...item.commentEdits, [entry.id]:result.text};
      commentDrafts.delete(draftKey);
      saved = true;
      await refreshSuggestionHistory().catch(() => {});
      if (cut === item) {
        status.textContent = 'Comment saved';
        renderIssues();
        renderSuggestions();
      }
    } catch (error) {
      if (cut === item) status.textContent = error.message;
    } finally {
      saving = false;
      renderTarget();
      if (cut === item) focusRowControl(entry.id, saved ? '[data-row-action=edit]' : 'textarea');
    }
  };
  controls.append(submit,cancel);
  form.append(field,controls);
  return form;
}

function renderIssues() {
  const container = $('issues');
  const states = reviewState(cut);
  const all = items(cut);
  all.push(...priorResolutionFlags(cut,all));
  const agentQueue = hasAgentQueue(cut);
  const resolutions = new Map(all.map(e => [e.id,aiResolution(cut,states.get(e.id),e.id)]));
  const hasAIResolutions = [...resolutions.values()].some(Boolean);
  const manual = agentQueue || hasAIResolutions || all.some(e => e.manualKind || e.priorRevision);
  const filter = $('review-kind');
  $('review-tools').hidden = !manual;
  $('review-content').classList.toggle('manual', manual);
  const plan = reviewPlan(cut);
  const groups = new Map(all.map(e => [e.id,reviewGroup(cut,e,states.get(e.id))]));
  const defaultView = plan || agentQueue || !all.some(e => e.manualKind) ? 'Attention' : 'Checkpoints';
  const categories = [...(plan ? ['Attention','Fixed','Verified','Reference','Closed'] : ['Checkpoints']),
    'All','Escalated','Needs fix','Resolved','Privacy','Audio','Context','Artwork','Playback','Existing'];
  if (hasAIResolutions) categories.splice(categories.indexOf('Resolved') + 1, 0, 'Resolved by AI');
  if (!plan && (agentQueue || !all.some(e => e.manualKind))) categories.unshift('Attention');
  if (agentQueue) categories.push(...agentStatuses.map(s => 'agent:' + s));
  const category = manual && categories.includes(filter.value) ? filter.value : manual ? defaultView : 'All';
  const matches = (e,k) => (k === 'All' || (['Attention','Fixed','Verified','Reference','Closed'].includes(k) && groups.get(e.id) === k) ||
    (resolutions.get(e.id) && ['Resolved','Resolved by AI'].includes(k)) ||
    (e.findingId && k === 'agent:' + agentStatus(e,states.get(e.id))) ||
    actionNames[states.get(e.id)?.action] === k || (k === 'Checkpoints' && e.manualKind && e.manualKind !== 'Playback') ||
    (e.manualKind || 'Existing') === k) && (!$('review-open').checked ||
      ['Closed','Resolved','Resolved by AI'].includes(k) || (isOpen(states.get(e.id)) && !resolutions.get(e.id)));
  const attentionCount = all.filter(e => groups.get(e.id) === 'Attention').length;
  const focused = category === 'Attention';
  $('review-heading').textContent = manual ? 'Manual review' : 'Timestamped issues';
  $('review-tools').querySelector('p').textContent = focused ? 'Select an item to start 2 seconds early. Choose All items for the full checklist.' :
    'Start 2 seconds early · Times refer to the current edit.';
  $('review-open').parentElement.hidden = !!focused || ['Closed','Resolved','Resolved by AI'].includes(category);
  filter.replaceChildren(...categories.filter(k => !plan || k === 'Attention' || k === 'All' ||
    all.some(e => matches(e,k)) || k === category).map(k =>
    new Option((reviewLabels[k] || k.replace(/^agent:/,'')) + ' (' + all.filter(e => matches(e,k)).length + ')',k)));
  filter.value = category;
  const revisionOrder = [...new Set([undefined, ...all.map(entry => entry.priorRevision)])];
  const entries = manual ? all.filter(e => matches(e,category)).sort((a,b) =>
    revisionOrder.indexOf(a.priorRevision) - revisionOrder.indexOf(b.priorRevision) || (a.time ?? Infinity) - (b.time ?? Infinity) ||
    Number(!a.manualKind) - Number(!b.manualKind)) : all;
  const scroll = container.scrollTop;
  container.replaceChildren();
  $('issue-count').textContent = attentionCount + (plan ? ' to review' : ' open');
  const at = entries.findIndex(e => e.id === issue?.id);
  $('review-position').textContent = (at >= 0 ? (at+1)+' of ' : '') + entries.length + ' items · N for next';
  $('review-next').disabled = !entries.some(e => !e.priorRevision || (Number.isFinite(e.time) && e.time >= 0 && e.time < cut.duration));
  $('review-position').hidden = !entries.length;
  const focus = $('manual-focus');
  focus.replaceChildren();
  focus.hidden = !manual || !issue || mode === 'blind';
  if (!focus.hidden) {
    focus.append(node('strong',issue.topic));
    if (focused && plan?.reasons[issue.id]) focus.append(node('p',plan.reasons[issue.id]));
    focus.append(node('p',editedComment(cut,issue.id) ?? issue.text, 'issue-text'));
    if (issue.findingId) appendAgentEvidence(focus, issue, agentStatus(issue,states.get(issue.id)));
    if (issue.artId) {
      const picture = issue.artId === 'short-02-01-optional' ? cut.privateAlternate :
        cut.thumbnailOptions?.find(o => o.id === issue.artId)?.url;
      if (picture) {
        const preview = node('button','View full image');
        preview.onclick = () => {
          const dialog = $('thumbnail-dialog');
          $('thumbnail-dialog-title').textContent = issue.topic;
          $('thumbnail-preview').replaceChildren(thumbnailImage({url:picture},issue.topic));
          dialog.querySelector('footer').replaceChildren();
          $('thumbnail-dialog-status').textContent = '';
          dialog.showModal();
        };
        preview.prepend(thumbnailImage({url:picture},issue.topic));
        focus.append(preview);
      }
    }
  }
  if (!entries.length) container.append(node('p', focused ?
    (cut.withheld ? 'No new decisions. This Short remains withheld.' : 'No outstanding decisions here. Privacy clearance is still pending.') :
    'No matching review items.'));
  for (const [index,entry] of entries.entries()) {
    const button = node('button', null, 'issue');
    button.type = 'button';
    button.dataset.issueId = entry.id;
    button.setAttribute('aria-current', String(issue?.id === entry.id));
    const aiReason = resolutions.get(entry.id);
    if (aiReason) button.append(resolutionPill(aiReason));
    const range = reviewClock(entry.time) + (Number.isFinite(entry.end) && entry.end > entry.time ? ' – ' + reviewClock(entry.end) : '');
    if (entry.priorRevision) button.append(node('small', entry.priorRevision + ' · Original ' + clock(entry.originalTime), 'review-tag'));
    else if (manual) button.append(node('small', '#' + (index+1) + ' · ' + (entry.manualKind || 'Existing') +
      (Number.isFinite(entry.time) ? ' · Start ' + reviewClock(leadIn(entry.time)) : ' · Start 00:00'),'review-tag'));
    button.append(node('span', range, 'stamp'), node('strong', entry.topic || 'Review issue'));
    const reason = focused && plan?.reasons[entry.id];
    const stateNote = states.get(entry.id)?.text;
    if (entry.findingId) button.append(node('span', agentStatus(entry,states.get(entry.id)) + ' · ' + entry.persona));
    const comment = editedComment(cut,entry.id) ?? ((focused && stateNote) || reason || entry.text || '');
    button.append(node('div', comment, 'issue-text'));
    if (aiReason) button.append(resolutionDetails(cut, aiReason, entry.id));
    const state = states.get(entry.id);
    if (state) button.append(node('strong', actionNames[state.action], 'row-state ' + state.action));
    button.onclick = () => {
      retainDraft();
      issue = entry;
      updateHash();
      loop = null;
      $('loop').setAttribute('aria-pressed', 'false');
      if (context) toggleContext();
      if (entry.contextTime != null) {
        setMode('original');
        reviewJump(entry.time);
        toggleContext();
        compare.pause();
        compare.currentTime = leadIn(entry.contextTime);
      } else reviewJump(entry.time);
      $('feedback').value = drafts.get(draftKey()) || '';
      $('save-status').textContent = '';
      renderIssues();
      renderTarget();
      const active = container.querySelector('[aria-current=true]');
      active?.focus({preventScroll:true});
      if (active) container.scrollTop += active.getBoundingClientRect().top - container.getBoundingClientRect().top - 5;
      if (!entry.artId) showReviewVideo();
      else $('manual-focus').scrollIntoView({block:'center'});
    };
    const row = node('article', null, 'review-row');
    row.dataset.issueId = entry.id;
    if (entry.priorRevision) {
      const hasJump = Number.isFinite(entry.time) && entry.time >= 0 && entry.time < cut.duration;
      if (hasJump) button.onclick = () => { reviewJump(entry.time); showReviewVideo(); };
      else {
        const content = node('div', null, 'issue');
        content.append(...button.childNodes);
        row.append(content);
      }
    }
    const key = commentDraftKey(cut,entry);
    const actions = node('div', null, 'row-actions');
    actions.setAttribute('role','group');
    if (aiReason) actions.append(correctionPlayback(cut, entry.priorRevision ? null : entry.time, entry.id));
    actions.setAttribute('aria-label', 'Review item ' + (index+1) + ' · ' + entry.topic);
    const choices = entry.priorRevision ? [['fix','Needs fix']] :
      [['resolve','Resolve'],['fix','Needs fix'],['edit','Edit'],['skip','Skip']];
    if (aiReason || (state && state.action !== 'reopen')) choices.push(['reopen','Reopen']);
    for (const [action,label] of choices) {
      const control = node('button',label);
      control.type = 'button';
      control.dataset.rowAction = action;
      control.disabled = state?.action === action || (action === 'edit' && commentDrafts.has(key));
      control.onclick = action === 'edit' ? () => {
        commentDrafts.set(key,comment);
        renderIssues();
        focusRowControl(entry.id,'textarea');
      } : () => save(action,false,false,entry);
      actions.append(control);
    }
    if (!row.firstChild) row.append(button);
    row.append(actions);
    if (commentDrafts.has(key)) row.append(commentEditor(cut,entry,key));
    container.append(row);
  }
  container.scrollTop = scroll;
}

function renderTarget() {
  $('feedback-target').textContent = issue && mode !== 'blind'
    ? (issue.topic || 'Review issue') + ' · ' + reviewClock(issue.time)
    : 'Current playhead · ' + clock(edit.currentTime);
  for (const button of document.querySelectorAll('[data-action], [data-decision]')) {
    button.disabled = saving || (button.dataset.action && button.dataset.action !== 'flag' && !issue)
      || (button.dataset.decision === 'approve' && Boolean(cut.withheld));
  }
  $('issues').toggleAttribute('inert',saving);
  $('suggestions').toggleAttribute('inert',saving);
  $('loop').disabled = !Number.isFinite(issue?.time);
}

function renderHistory() {
  updateThumbnailWorkflow(cut);
  const container = $('history');
  container.replaceChildren();
  const history = cutNotes(cut).filter(record => !isThumbnailNote(record)).reverse();
  if (!history.length) container.append(node('p', 'No feedback recorded for this cut.'));
  for (const record of history) {
    const paragraph = node('p');
    const subject = record.issue === '__cut__' ? 'Cut decision' : clock(record.time);
    if (record.time != null) {
      const jump = node('button', 'Start ' + reviewClock(leadIn(record.time)), 'jump');
      jump.onclick = () => { if (context) toggleContext(); reviewJump(record.time); showReviewVideo(); };
      paragraph.append(jump);
    }
    paragraph.append(node('span', subject, 'stamp'), node('strong', actionNames[record.action] || record.action));
    if (record.context) paragraph.append(document.createTextNode(' · ' + record.camera + ' source ' + clock(record.sourceTime)));
    const playback = playbackInfo(record);
    if (playback) paragraph.append(document.createTextNode(' · Playback confirmed' +
      (playback[1] === 'override' ? ' · Stage 4.5 override' : ' · No override')));
    const message = playback ? record.text.slice(playback[0].length) : record.text;
    if (message) paragraph.append(document.createTextNode(' · ' + message));
    if (record.created) {
      const date = new Date(record.created);
      if (!Number.isNaN(date.valueOf())) paragraph.append(document.createTextNode(' · ' + date.toLocaleString()));
    }
    container.append(paragraph);
  }
  renderCutApprovalState();
  renderArcStatus();
  renderSuggestions();
}

function renderCutApprovalState() {
  $('playback-state').textContent = playbackStatus(cut);
  $('decision-menu').querySelector('small').textContent = playbackStatus(cut);
  $('approve-top').hidden = !!cut.withheld;
  $('approve-top').textContent = decision(cut) === 'Approved' ? 'Review approval' : 'Approve cut';
  $('cut-state').classList.toggle('is-approved', !cut.withheld && decision(cut) === 'Approved');
}

const suggestionCategories = {All:'All items', open:'Open', closed:'Resolved', ai:'Resolved by AI', flag:'Flagged', fix:'Needs fix', escalate:'Escalated',
  approve:'Approved', skip:'Skipped', resolve:'Resolved feedback', reopen:'Reopened'};
const suggestionDraftKey = (item, id) => JSON.stringify([item.id, item.revision, item.sha256, id]);

$('suggestion-kind').onchange = $('suggestion-open').onchange = () => {
  renderSuggestions();
  $('suggestions').scrollTop = 0;
};
$('suggestion-next').onclick = () => {
  const cards = [...$('suggestions').querySelectorAll('.suggestion')];
  const current = cards.findIndex(card => card === document.activeElement || card.contains(document.activeElement));
  const index = current >= 0 ? current : cards.findIndex(card => card.dataset.active === 'true');
  for (const card of cards) delete card.dataset.active;
  const next = cards[(index + 1) % cards.length];
  if (next) {
    next.dataset.active = 'true';
    next.focus();
  }
};

let historyRequest = 0;
async function refreshSuggestionHistory() {
  const request = ++historyRequest;
  const records = await api('/human/history');
  if (request === historyRequest) historicalNotes = records.map(unpackReviewNote);
}

async function saveSuggestion(item, record, action, text) {
  if (saving) return;
  const status = $('suggestion-save-status');
  saving = true;
  renderTarget();
  status.textContent = 'Saving…';
  try {
    await api('/human/suggestion', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({
      cut:item.id, revision:item.revision, sha256:item.sha256, id:record.id, action, text
    })});
    suggestionDrafts.delete(suggestionDraftKey(item, record.id));
    const [cuts, records] = await Promise.all([api('/human/catalog'), api('/human/notes'), refreshSuggestionHistory()]);
    notes = records.map(unpackReviewNote);
    for (const refreshed of cuts) {
      const existing = catalog.find(entry => entry.id === refreshed.id && entry.revision === refreshed.revision && entry.sha256 === refreshed.sha256);
      if (existing) {
        existing.commentEdits = refreshed.commentEdits;
        existing.aiResolutions = refreshed.aiResolutions;
      }
    }
    if (cut === item) status.textContent = action === 'edit' ? 'Suggestion saved' : action === 'resolve' ? 'Suggestion resolved' : 'Suggestion reopened';
    renderQueue();
    renderIssues();
    renderHistory();
  } catch (error) {
    if (cut === item) status.textContent = error.message;
  } finally {
    saving = false;
    renderTarget();
    if (cut === item) $('suggestion-' + record.id)?.focus({preventScroll:true});
  }
}

function appendSuggestionControls(card, item, record) {
  if (!record.suggestion?.canAct) return;
  const key = suggestionDraftKey(item, record.id);
  const actions = node('div', null, 'row-actions');
  const editButton = node('button','Edit');
  editButton.type = 'button';
  editButton.disabled = suggestionDrafts.has(key);
  editButton.onclick = () => {
    suggestionDrafts.set(key, record.displayText || '');
    renderSuggestions();
    $(card.id)?.querySelector('textarea')?.focus({preventScroll:true});
  };
  const reopen = record.suggestion.status === 'resolved' || !!record.aiReason || record.approved;
  const stateButton = node('button', reopen ? 'Reopen' : 'Resolve');
  stateButton.type = 'button';
  stateButton.onclick = () => saveSuggestion(item, record, reopen ? 'reopen' : 'resolve');
  actions.append(editButton, stateButton);
  card.append(actions);
  if (!suggestionDrafts.has(key)) return;
  const form = node('form', null, 'comment-editor');
  const field = node('textarea');
  field.rows = 3;
  field.required = true;
  field.maxLength = 10000;
  field.setAttribute('aria-label', 'Edit suggestion #' + record.id);
  field.value = suggestionDrafts.get(key);
  field.oninput = () => suggestionDrafts.set(key, field.value);
  const buttons = node('div', null, 'row-actions');
  const submit = node('button','Save');
  submit.type = 'submit';
  const cancel = node('button','Cancel');
  cancel.type = 'button';
  cancel.onclick = () => {
    suggestionDrafts.delete(key);
    renderSuggestions();
    $(card.id)?.querySelector('.row-actions button')?.focus({preventScroll:true});
  };
  form.onsubmit = event => {
    event.preventDefault();
    saveSuggestion(item, record, 'edit', field.value);
  };
  buttons.append(submit, cancel);
  form.append(field, buttons);
  card.append(form);
}

function renderSuggestions() {
  const container = $('suggestions');
  const scroll = container.scrollTop;
  const active = container.querySelector('[data-active]')?.id;
  container.replaceChildren();
  const suggestions = new Map((historicalNotes || []).map(record => [record.id, record]));
  for (const record of cutNotes(cut)) {
    if (!suggestions.has(record.id)) suggestions.set(record.id, record);
  }
  const groups = new Map();
  const states = reviewState(cut);
  const currentNotes = new Set(cutNotes(cut).map(record => record.id));
  for (const record of [...suggestions.values()].sort((a, b) => (b.id || 0) - (a.id || 0))) {
    const noteId = 'note:' + record.id;
    const flagId = record.action === 'flag' && !record.issue ? noteId : null;
    const current = currentNotes.has(record.id);
    const text = (flagId && current ? editedComment(cut,flagId) : undefined) ?? record.suggestion?.text ?? record.text;
    const issueId = current ? record.issue : null;
    const linkedId = record.suggestion?.noteId;
    const linkedState = linkedId != null ? states.get('note:' + linkedId) : null;
    const state = linkedState ?? states.get(issueId ?? noteId);
    const reopened = linkedId != null && linkedId !== record.id && record.suggestion.status === 'open';
    const aiReason = reopened ? '' : aiResolution(cut, state, issueId, noteId);
    if (record.cut !== cut.id || record.issue === '__cut__' || !Number.isFinite(record.time) ||
        isThumbnailNote(record) || (!text?.trim() && !aiReason)) continue;
    const label = record.revision || 'Earlier revision';
    const currentRevision = current && (!record.sha256 || record.sha256 === cut.sha256);
    const key = currentRevision ? 'current' : JSON.stringify([label, record.sha256]);
    if (!groups.has(key)) groups.set(key, {label, currentRevision, records:[]});
    const approved = record.action === 'approve' && !reopened && linkedId == null &&
      (!current || state?.action === 'approve');
    groups.get(key).records.push({...record, displayText:text, aiReason, approved});

  }
  const closed = record => record.approved || record.suggestion?.status === 'resolved' || !!record.aiReason;
  const rows = [...groups.values()].flatMap(group => group.records);
  const filter = $('suggestion-kind');
  const category = filter.value || 'All';
  const openOnly = $('suggestion-open').checked;
  const inCategory = (record, key) => key === 'All' || (key === 'approve' ? record.approved : record.action === key) ||
    (key === 'open' && !closed(record)) || (key === 'closed' && record.suggestion?.status === 'resolved' && !record.aiReason) ||
    (key === 'ai' && !!record.aiReason);
  const matches = (record, key) => inCategory(record, key) && (!openOnly || ['closed','ai','approve'].includes(key) || !closed(record));
  $('suggestion-open').parentElement.hidden = ['closed','ai','approve'].includes(category);
  filter.replaceChildren(...Object.entries(suggestionCategories).filter(([key]) =>
    ['All','open','closed','ai'].includes(key) || key === category || rows.some(record => inCategory(record, key))).map(([key, name]) =>
    new Option(name + ' (' + rows.filter(record => matches(record, key)).length + ')', key)));
  filter.value = category;
  const revisions = [...groups.values()].sort((a,b) => Number(b.currentRevision) - Number(a.currentRevision));
  for (const [index, {label, currentRevision, records}] of revisions.entries()) {
    const shown = records.filter(record => matches(record, category)).sort((a,b) => a.time - b.time || a.id - b.id);
    if (!shown.length) continue;
    const section = node('section', null, 'suggestion-group');
    const tag = node('h4', label, 'badge revision-tag revision-tone-' + (index % 5));
    if (currentRevision) tag.append(document.createTextNode(' · Current cut'));
    section.append(tag);
    for (const record of shown) {
      const card = node('article', null, 'suggestion');
      card.id = 'suggestion-' + record.id;
      card.tabIndex = -1;
      if (card.id === active) card.dataset.active = 'true';
      const heading = node('div', null, 'suggestion-meta');
      if (record.id != null) {
        const number = node('strong', '#' + record.id, 'suggestion-id');
        number.setAttribute('aria-label', 'Suggestion number ' + record.id);
        heading.append(number);
      }
      const current = record.revision === cut.revision && record.sha256 === cut.sha256 && !record.context;
      const linkedTime = cutNotes(cut).find(note => note.id === record.suggestion?.noteId)?.time;
      const timestamp = Number.isFinite(linkedTime) ? linkedTime :
        Number.isFinite(record.currentTime) ? record.currentTime : current ? record.time : null;
      heading.append(node('span', (current ? 'At ' : 'Original ') + clock(record.time), 'stamp'));
      if (Number.isFinite(timestamp) && timestamp >= 0 && timestamp < cut.duration) {
        const jump = node('button', 'Start ' + reviewClock(leadIn(timestamp)) + ' · Mark ' + reviewClock(timestamp), 'jump');
        jump.type = 'button';
        if (record.mapping) jump.title = String(record.mapping);
        jump.onclick = () => {
          loop = null;
          $('loop').setAttribute('aria-pressed', 'false');
          reviewJump(timestamp);
          showReviewVideo();
        };
        heading.append(jump);
      } else {
        heading.append(node('small', 'No verified jump'));
      }
      if (record.aiReason) heading.append(resolutionPill(record.aiReason));
      if (record.suggestionFrom) heading.append(node('small', 'Carried forward from #' + (record.suggestionSource || record.suggestionFrom)));
      if (record.approved && !record.aiReason) heading.append(node('strong',approvalLabel(record),'row-state resolve'));
      else if (record.suggestion?.status === 'resolved' && !record.aiReason) heading.append(node('strong','Resolved','row-state resolve'));
      else if (!record.aiReason && record.suggestion) heading.append(node('small','Open'));
      const linked = record.suggestion?.noteId != null && record.suggestion.noteId !== record.id;
      const original = currentRevision && !linked ? record.displayText : record.originalText ?? record.text;
      card.append(heading, node('p', original, 'issue-text'));
      if (record.aiReason) card.append(resolutionDetails(cut, record.aiReason, record.issue, 'note:' + record.id),
        correctionPlayback(cut, timestamp, record.issue, 'note:' + record.id));
      if (linked || (!currentRevision && record.displayText !== original)) {
        const label = linked ? 'Carried forward · Current copy #' + record.suggestion.noteId : 'Edited suggestion';
        card.append(node('p', label + ' · ' + record.displayText, 'suggestion-response'));
      }
      appendSuggestionControls(card, cut, record);
      if (record.response) card.append(node('p', record.response, 'suggestion-response'));
      section.append(card);
    }
    container.append(section);
  }
  const hasMatches = rows.some(record => matches(record, category));
  $('suggestion-next').disabled = !hasMatches;
  if (!hasMatches) container.append(node('p', groups.size ? 'No matching suggestions.' : 'No timestamped suggestions for this cut.'));
  if (historicalNotes === null) container.append(node('small', 'Earlier revisions are unavailable.'));
  container.scrollTop = scroll;
}

// Older running Studio instances accept only the original actions.
function unpackReviewNote(record) {
  const match = record.action === 'fix' && record.issue && record.issue !== '__cut__' &&
    /^\[studio-issue-v1:(escalate|reopen)\] ?/.exec(record.text);
  return match ? {...record,action:match[1],text:record.text.slice(match[0].length)} : record;
}
async function postReviewNote(body) {
  const post = payload => api('/human/notes', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
  try { return await post(body); }
  catch (error) {
    if (error.message !== 'Invalid action or note length' || !['escalate','reopen'].includes(body.action)
      || !body.issue || body.issue === '__cut__') throw error;
    return unpackReviewNote(await post({...body,action:'fix',text:'[studio-issue-v1:' + body.action + '] ' + body.text}));
  }
}

function appendAgentEvidence(container, finding, status) {
  container.append(node('p', status + ' · ' + finding.persona));
  if (finding.source || Number.isFinite(finding.source_time)) {
    const range = Number.isFinite(finding.source_time) ? clock(finding.source_time) +
      (Number.isFinite(finding.source_end) ? ' – ' + clock(finding.source_end) : '') : '';
    container.append(node('p', ['Source',finding.source,range].filter(Boolean).join(' · ')));
  }
  const details = node('dl');
  details.append(node('dt','Evidence'),node('dd',finding.evidence),node('dt','Proposed correction'),node('dd',finding.correction));
  container.append(details);
}

function renderAgentHistory(item) {
  const archive = $('agent-archive');
  const batches = item.agentQueue?.history || [];
  archive.hidden = !batches.length;
  archive.open = false;
  $('agent-history').replaceChildren(...batches.map(batch => {
    const section = node('section');
    section.append(node('h4',batch.revision + ' · ' + batch.imported_at),node('code',batch.sha256));
    for (const finding of batch.issues) {
      section.append(node('h5',finding.topic),node('p',finding.text));
      appendAgentEvidence(section,finding,'Superseded · previously ' + finding.previous_status);
    }
    return section;
  }));
}
async function save(action, cutDecision, fromHeader = false, row = null, playback = '') {
  if (cutDecision && action === 'approve' && !playback) return;
  if (!cut || saving) return;
  const item = cut, key = draftKey();
  const useDraft = !fromHeader && (!row || row.id === issue?.id);
  const draft = !useDraft ? '' : $('feedback').value.trim();
  const ref = mode === 'competitor' && draft ? ' [' + $('watch-link').href + ($('yt-time').value.trim() ? ' at ' + $('yt-time').value.trim() : '') + ']' : '';
  const text = playback + draft + ref;
  const target = cutDecision ? '__cut__' : action === 'flag' ? null : (row || issue)?.id;
  if (target === undefined || (item.withheld && cutDecision && action === 'approve')) return;
  saving = true;
  renderTarget();
  const time = action === 'flag' || cutDecision ? edit.currentTime : ((row || issue)?.time ?? null);
  const status = $(row ? 'row-save-status' : fromHeader ? 'header-save-status' : 'save-status');
  status.textContent = 'Saving…';
  try {
    const data = await postReviewNote({cut:item.id,issue:target,time,action,text,
      contextTime:context && action === 'flag' ? compare.currentTime : null,
      sha256:item.sha256,revision:item.revision});
    notes.push(data);
    await refreshSuggestionHistory().catch(() => {});
    if (cut === item && issue?.id === target && $('review-kind').value === 'Attention' && !isOpen(data)) {
      issue = null;
      loop = null;
      $('loop').setAttribute('aria-pressed','false');
      updateHash();
      $('feedback').value = drafts.get(draftKey()) || '';
    }
    if (useDraft && drafts.get(key)?.trim() === draft) drafts.delete(key);
    if (cut === item) {
      if (useDraft && draftKey() === key && $('feedback').value.trim() === draft) $('feedback').value = '';
      status.textContent = row ? actionNames[action] + ' · ' + reviewClock(row.time) + ' · ' + row.topic : 'Saved';
      if (fromHeader) $('decision-menu').open = false;
    }
    renderQueue();
    renderIssues();
    renderHistory();
  } catch (error) {
    if (cut === item) status.textContent = error.message;
  } finally {
    saving = false;
    renderTarget();
  }
}

function parseSrt(text) {
  const pattern = /(\d{1,3}):(\d\d):(\d\d)[,.](\d{3})\s+-->\s+(\d{1,3}):(\d\d):(\d\d)[,.](\d{3})[^\n]*\n([\s\S]+?)(?=\n\s*\n|$)/g;
  const seconds = parts => Number(parts[0]) * 3600 + Number(parts[1]) * 60 + Number(parts[2]) + Number(parts[3]) / 1000;
  return [...text.replace(/\r/g, '').matchAll(pattern)].map(match => ({
    start: seconds(match.slice(1, 5)), end: seconds(match.slice(5, 9)), text: match[9].trim()
  }));
}

async function loadCaptions(item, generation) {
  const target = $('transcript');
  const url = mediaUrl(item.captions);
  cues = [];
  $('caption-toggle').hidden = true;
  $('captions-on').checked = false;
  for (const track of edit.textTracks) track.mode = 'disabled';
  target.replaceChildren();
  if (!url) {
    target.append(node('p', 'No captions available.'));
    return;
  }
  target.append(node('p', 'Loading captions…'));
  try {
    const response = await fetch(url);
    if (!response.ok) throw new Error('Could not load captions.');
    const parsed = parseSrt(await response.text());
    if (generation !== revision) return;
    target.replaceChildren();
    if (!parsed.length) {
      target.append(node('p', 'No readable caption cues.'));
      return;
    }
    cues = parsed;
    const track = item.captionsBurnedIn ? null :
      (edit.textTracks[0] || edit.addTextTrack('captions', 'Review captions', 'en'));
    if (track) {
      track.mode = 'hidden';
      for (const cue of Array.from(track.cues || [])) track.removeCue(cue);
    }
    for (const cue of cues) {
      if (track && cue.end > cue.start) track.addCue(new VTTCue(cue.start, cue.end, cue.text));
      const button = node('button', null, 'cue');
      button.type = 'button';
      button.append(node('span', clock(cue.start), 'stamp'), document.createTextNode(cue.text));
      button.onclick = () => reviewJump(cue.start);
      target.append(button);
    }
    $('caption-toggle').hidden = Boolean(item.captionsBurnedIn);
  } catch (error) {
    if (generation === revision) target.replaceChildren(node('p', error.message));
  }
}

function renderPackaging(item, artwork) {
  const target = $('packaging');
  target.replaceChildren();
  const cover = (thumbnailOptions(item).find(option => option.id === thumbnailSelection(item)[0]) || artwork[0])?.url || mediaUrl(item.cover);
  if (cover) {
    const image = node('img');
    image.src = cover;
    image.alt = 'Thumbnail artwork for ' + item.title;
    target.append(image);
  }
  for (const [value, label, external] of [[item.description, 'Open description', false], [item.competitor, 'Open competitor reference', true]]) {
    const url = mediaUrl(value, external);
    if (!url) continue;
    const link = node('a', label);
    link.href = url;
    if (external) link.id = 'competitor-link';
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    target.append(link);
  }
  if (!target.childNodes.length) target.append(node('p', 'No packaging assets available.'));
}

const thumbnailSaves = new Set();

function thumbnailPrefix(item) {
  return thumbnailNote + ' ' + item.id + ' ' + item.revision + ' ';
}

function supportsThumbnailTests(item) {
  return item.id.endsWith('-long-form');
}

function thumbnailSelection(item) {
  const prefix = thumbnailPrefix(item);
  const saved = cutNotes(item).findLast(note => isThumbnailNote(note) && note.sha256 === item.sha256 &&
    note.revision === item.revision && note.text.startsWith(prefix))?.text.slice(prefix.length);
  if (!saved || saved === '-') return [];
  const available = new Set(thumbnailOptions(item).filter(option => !option.priorRevision).map(option => option.id));
  const ids = saved.split('|');
  if (!available.has(ids[0])) return [];
  return [...new Set(ids.filter(id => available.has(id)))].slice(0, supportsThumbnailTests(item) ? 3 : 1);
}

function setThumbnailStatus(message) {
  $('thumbnail-status').textContent = $('thumbnail-dialog-status').textContent = message;
}

function updateThumbnailControls(item, panel) {
  const selection = thumbnailSelection(item);
  const saving = thumbnailSaves.has(item.id);
  const testable = supportsThumbnailTests(item);
  for (const button of panel.querySelectorAll('[data-thumbnail-choice]')) {
    const isSelected = button.dataset.thumbnailChoice === selection[0];
    button.disabled = isSelected || saving;
    button.textContent = testable ? (isSelected ? 'Primary' : 'Make primary') : (isSelected ? 'Selected' : 'Select');
    button.setAttribute('aria-pressed', String(isSelected));
    button.setAttribute('aria-label', button.textContent + ' · ' + button.dataset.thumbnailTitle);
  }
  for (const button of panel.querySelectorAll('[data-thumbnail-test]')) {
    const index = selection.indexOf(button.dataset.thumbnailTest);
    button.hidden = index === 0;
    button.disabled = saving || !selection.length || (index === -1 && selection.length === 3);
    button.textContent = index > 0 ? 'Remove Test ' + (index === 1 ? 'B' : 'C') : 'Add to A/B test';
    button.setAttribute('aria-label', button.textContent + ' · ' + button.dataset.thumbnailTitle);
    button.setAttribute('aria-pressed', String(index > 0));
  }
  for (const button of panel.querySelectorAll('[data-thumbnail-clear]')) {
    button.disabled = saving;
    button.hidden = !selection.length;
  }
}

function updateThumbnailButtons(item) {
  const selection = thumbnailSelection(item);
  const panel = $('thumbnail-panel');
  const testable = supportsThumbnailTests(item);
  updateThumbnailControls(item, panel);
  const selectedButton = panel.querySelector('.thumbnail-option [data-thumbnail-choice][aria-pressed=true]');
  const titles = new Map([...panel.querySelectorAll('.thumbnail-option [data-thumbnail-choice]')]
    .map(button => [button.dataset.thumbnailChoice, button.dataset.thumbnailTitle]));
  const roles = testable ? ['Primary', 'Test B', 'Test C'] : ['Selected'];
  $('thumbnail-preference').textContent = selection.length
    ? selection.map((id, index) => roles[index] + ' · ' + titles.get(id)).join(' / ')
    : testable ? 'Choose a primary thumbnail, then add up to two A/B test alternatives.' : 'No thumbnail selected';
  const primary = $('thumbnail-grid');
  const count = primary.childElementCount;
  $('thumbnail-quick').textContent = 'Thumbnails (' + count + ')' +
    (selectedButton && primary.contains(selectedButton) ? ' · ' + selectedButton.dataset.thumbnailTitle : '');
  renderPackaging(item, thumbnailOptions(item).filter(option => option.origin === 'gemini'));
}

async function chooseThumbnail(item, selection) {
  const current = catalog.find(entry => entry.id === item.id);
  if (current !== item || thumbnailSaves.has(item.id)) return;
  const publishing = publishingPanels.get(item.project)?.thumbnails.get(item.id);
  function update(message) {
    if (cut === item) {
      updateThumbnailButtons(item);
      setThumbnailStatus(message);
    }
    if (publishingProject === item.project) {
      publishing?.update(item);
      publishing?.report(message);
    }
  }
  const id = selection.join('|') || '-';
  if (selection.join('|') === thumbnailSelection(item).join('|')) return;
  thumbnailSaves.add(item.id);
  update('Saving thumbnail preference…');
  let message;
  try {
    const data = await api('/human/notes', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({cut: item.id, issue: null, time: null, action: 'flag',
        text: thumbnailPrefix(item) + id, sha256: item.sha256, revision: item.revision})
    });
    notes.push(data);
    message = id === '-' ? 'Thumbnail preference cleared.' : 'Thumbnail preference saved.';
  } catch (error) {
    message = error.message;
  } finally {
    thumbnailSaves.delete(item.id);
    update(message);
  }
}

function publishingThumbnail(item) {
  const panel = node('section', null, 'publishing-thumbnail');
  const preview = node('div', null, 'publishing-thumbnail-preview');
  const picker = node('details');
  const heading = node('summary', 'Change thumbnail');
  const gallery = node('div', null, 'thumbnail-grid');
  const status = node('p', '', 'publishing-status');
  status.setAttribute('role', 'status');
  const sourcePicker = node('details');
  const sourceGallery = node('div', null, 'thumbnail-grid');
  sourcePicker.append(node('summary', 'Source frames'), sourceGallery);
  picker.append(heading, gallery, sourcePicker);
  panel.append(node('h4', 'Thumbnail'), preview, picker, status);
  let renderedItem;
  let renderedOptions;
  let options = new Map();
  let renderedSelection;

  function update(item) {
    if (item !== renderedItem || item.thumbnailOptions !== renderedOptions) {
      renderedItem = item;
      renderedOptions = item.thumbnailOptions;
      options = new Map(labeledThumbnailOptions(item).map(({option, title}) => [option.id, {option, title}]));
      gallery.classList.toggle('portrait', item.id.includes('-short-'));
      sourceGallery.classList.toggle('portrait', item.id.includes('-short-'));
      const generated = [...options.values()].filter(row => row.option.origin === 'gemini');
      const frames = [...options.values()].filter(row => row.option.origin !== 'gemini');
      function makeCard({option, title}) {
        const card = node('article', null, 'thumbnail-option');
        const actions = node('div', null, 'actions');
        actions.append(...thumbnailSelectionActions(item, option, title));
        card.append(thumbnailImage(option, title, true), node('h4', title), actions);
        return card;
      }
      gallery.replaceChildren(...(generated.length ? generated : frames).map(makeCard));
      sourcePicker.hidden = !generated.length || !frames.length;
      sourceGallery.replaceChildren(...(generated.length ? frames : []).map(makeCard));
      renderedSelection = undefined;
    }
    const selection = thumbnailSelection(item);
    const signature = selection.join('|');
    if (signature !== renderedSelection) {
      renderedSelection = signature;
      const roles = supportsThumbnailTests(item) ? ['Primary', 'Test B', 'Test C'] : ['Selected'];
      const cards = selection.map((id, index) => {
        const {option, title} = options.get(id);
        const figure = node('figure');
        figure.append(thumbnailImage(option, title, true), node('figcaption', roles[index] + ' · ' + title));
        return figure;
      });
      preview.replaceChildren(...(cards.length ? [...cards, clearThumbnailButton(item)] :
        [node('p', options.size ? 'No thumbnail selected' : 'No thumbnail options available')]));
    }
    heading.textContent = selection.length ? 'Change thumbnail' : 'Choose thumbnail';
    picker.hidden = !options.size;
    updateThumbnailControls(item, panel);
  }
  update(item);
  return {panel, update, report: message => { status.textContent = message; }};
}

function clearThumbnailButton(item) {
  const button = node('button', 'Clear selection');
  button.type = 'button';
  button.dataset.thumbnailClear = '';
  button.onclick = () => chooseThumbnail(item, []);
  return button;
}

function thumbnailActions(item, option, title, includeClear = false) {
  const extension = /^\.(jpg|jpeg|png|webp)$/.test(option.extension) ? option.extension : '.jpg';
  const saveLabel = 'Save ' + extension.slice(1).toUpperCase();
  const download = node('button', saveLabel);
  download.type = 'button';
  download.setAttribute('aria-label', saveLabel + ' for ' + title);
  download.onclick = async () => {
    download.disabled = true;
    try {
      const response = await fetch(option.url);
      if (!response.ok) throw new Error('Could not fetch the thumbnail.');
      const url = URL.createObjectURL(await response.blob());
      const link = node('a');
      link.href = url;
      link.download = [item.id, item.revision, option.id].join('-') + extension;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) {
      if (cut === item) setThumbnailStatus(error.message);
    } finally {
      download.disabled = false;
    }
  };
  const actions = [download, ...thumbnailSelectionActions(item, option, title)];
  if (includeClear) actions.push(clearThumbnailButton(item));
  return actions;
}

function thumbnailSelectionActions(item, option, title) {
  if (option.priorRevision) return [];
  const select = node('button');
  select.type = 'button';
  select.dataset.thumbnailChoice = option.id;
  select.dataset.thumbnailTitle = title;
  select.onclick = () => {
    const current = thumbnailSelection(item);
    const index = current.indexOf(option.id);
    if (index > 0) {
      [current[0], current[index]] = [current[index], current[0]];
      chooseThumbnail(item, current);
    } else {
      chooseThumbnail(item, [option.id, ...current.slice(1)]);
    }
  };
  const actions = [select];
  if (supportsThumbnailTests(item)) {
    const test = node('button', 'Add to A/B test');
    test.type = 'button';
    test.dataset.thumbnailTest = option.id;
    test.dataset.thumbnailTitle = title;
    test.onclick = () => {
      const current = thumbnailSelection(item);
      if (current[0] === option.id || !current.length) return;
      if (current.includes(option.id)) chooseThumbnail(item, current.filter(id => id !== option.id));
      else if (current.length < 3) chooseThumbnail(item, [...current, option.id]);
    };
    actions.push(test);
  }
  return actions;
}

function thumbnailImage(option, title, lazy = false) {
  const image = node('img');
  image.src = option.url;
  image.alt = option.headline ? title + ' · ' + option.headline : title;
  if (lazy) image.loading = 'lazy';
  return image;
}

function thumbnailOptions(item) {
  const seen = new Set();
  const options = [];
  for (const option of item.thumbnailOptions || []) {
    const embedded = option?.boundHash === item.sha256 && option?.boundRevision === item.revision &&
      typeof option.url === 'string' && option.url.startsWith('data:image/jpeg;base64,/9j/');
    const url = embedded ? option.url : mediaUrl(option?.url);
    if (!url || typeof option.id !== 'string' || !/^[a-z0-9][a-z0-9_-]*$/i.test(option.id) || seen.has(option.id)) continue;
    seen.add(option.id);
    options.push({...option, url});
  }
  return options;
}

function labeledThumbnailOptions(item) {
  const options = thumbnailOptions(item);
  const artwork = options.filter(option => option.origin === 'gemini');
  const frames = options.filter(option => option.origin !== 'gemini');
  return [...artwork, ...frames].map(option => {
    const isArtwork = option.origin === 'gemini';
    const index = (isArtwork ? artwork : frames).indexOf(option);
    const letter = index < 26 ? String.fromCharCode(65 + index) : String(index + 1);
    const title = isArtwork ? 'Option ' + letter : 'Source frame ' + (option.id.match(/\d+$/)?.[0] || (index + 1));
    return {option, title};
  });
}

function updateThumbnailWorkflow(item) {
  const ready = $('thumbnail-grid').childElementCount > 0;
  const approved = decision(item) === 'Approved';
  const generation = item.thumbnailGeneration;
  const messages = {
    awaiting_approval: ready ? '' : 'Approve the cut first to start thumbnail artwork.',
    approved: ready ? '' : 'Cut approved. Check for artwork when it is ready.',
    pending: /quota/i.test(generation?.detail || '') ? 'Gemini quota paused. Studio will retry.' :
      /review|brief|reference/i.test(generation?.detail || '') ? 'Waiting for the Thumbnail Designer to finish the brief and reference review.' : 'Thumbnail artwork is queued.',
    running: 'Thumbnail artwork is being generated.',
    complete: ready ? '' : 'Artwork generation finished. Check for available options.',
    failed: 'Thumbnail generation failed.',
    blocked: 'Thumbnail generation is blocked.'
  };
  let state = generation?.status;
  if (item.withheld || item.deferred) state = 'blocked';
  else if (!approved) state = state === 'blocked' ? 'blocked' : 'awaiting_approval';
  else if (!state || state === 'awaiting_approval') state = 'approved';
  const detail = state === 'failed' || state === 'blocked' ? generation?.detail : '';
  $('thumbnail-workflow-status').textContent = [messages[state], detail].filter(Boolean).join(' ');
  $('thumbnail-refresh').hidden = item.withheld || (!ready && !approved);
}

function renderThumbnails(item, {preserveSources = false} = {}) {
  const grid = $('thumbnail-grid');
  const sourceGrid = $('thumbnail-source-grid');
  const sources = $('thumbnail-source-options');
  const dialog = $('thumbnail-dialog');
  const options = thumbnailOptions(item);
  const artwork = options.filter(option => option.origin === 'gemini');
  const frames = options.filter(option => option.origin !== 'gemini');
  if (dialog.open) dialog.close();
  $('thumbnail-panel').hidden = false;
  $('thumbnail-quick').hidden = mode === 'blind';
  grid.replaceChildren();
  sourceGrid.replaceChildren();
  sources.hidden = !frames.length;
  if (!preserveSources) sources.open = false;
  $('thumbnail-source-summary').textContent = 'Source frames (' + frames.length + ')';
  $('thumbnail-preference-actions').replaceChildren();
  setThumbnailStatus('');
  const portrait = item.id.includes('-short-');
  grid.classList.toggle('portrait', portrait);
  sourceGrid.classList.toggle('portrait', portrait);
  $('thumbnail-withheld').hidden = !item.withheld;
  $('thumbnail-context').textContent = item.revision + (item.withheld
    ? ' · Withheld from release. This protected image is available for private selection.'
    : ' · Saved preferences apply to this revision.');
  $('thumbnail-preference-actions').append(clearThumbnailButton(item));

  for (const {option, title} of labeledThumbnailOptions(item)) {
    const isArtwork = option.origin === 'gemini';
    const label = [title, option.headline === 'Gemini artwork' ? 'Generated illustration' : option.headline].filter(Boolean).join(' · ');
    const details = [option.priorRevision && 'Prior revision ' + option.priorRevision,
      option.camera && [option.camera, option.sourceTime].filter(Boolean).join(' '),
      option.editTime && 'Edit ' + option.editTime].filter(Boolean).join(' · ');
    const card = node('article', null, 'thumbnail-option');
    const open = node('button', null, 'thumbnail-open');
    open.type = 'button';
    open.setAttribute('aria-label', 'Enlarge ' + title);
    open.append(thumbnailImage(option, title, true));
    const heading = node('h4', label);
    const candidate = /^[ABC]$/.test(option.candidate) ? 'Suggested ' + option.candidate : '';
    if (candidate) heading.append(node('span', candidate, 'badge thumbnail-candidate'));
    open.onclick = () => {
      $('thumbnail-dialog-title').textContent = label;
      $('thumbnail-preview').replaceChildren(thumbnailImage(option, title));
      dialog.querySelector('footer').replaceChildren(...thumbnailActions(item, option, title, true));
      $('thumbnail-dialog-status').textContent = '';
      updateThumbnailButtons(item);
      dialog.showModal();
    };
    const actions = node('div', null, 'actions');
    actions.append(...thumbnailActions(item, option, title));
    card.append(open, heading);
    if (details) card.append(node('p', details, 'thumbnail-time'));
    card.append(actions);
    (isArtwork ? grid : sourceGrid).append(card);
  }
  updateThumbnailButtons(item);
  updateThumbnailWorkflow(item);
}

$('thumbnail-refresh').onclick = async () => {
  const item = cut;
  const button = $('thumbnail-refresh');
  button.disabled = true;
  setThumbnailStatus('Checking for artwork…');
  try {
    const cuts = await api('/human/catalog');
    if (cut !== item) return;
    const updated = cuts.find(entry => entry.id === item.id && entry.revision === item.revision && entry.sha256 === item.sha256);
    if (!updated) {
      setThumbnailStatus('This cut has changed. Save your draft before opening the latest cut.');
      return;
    }
    const before = $('thumbnail-grid').childElementCount;
    item.thumbnailOptions = updated.thumbnailOptions;
    item.playbackBinding = updated.playbackBinding;
    item.thumbnailGeneration = updated.thumbnailGeneration;
    renderThumbnails(item, {preserveSources: true});
    renderCutApprovalState();
    const count = $('thumbnail-grid').childElementCount;
    setThumbnailStatus(count > before ? 'New thumbnail artwork is available.' :
      count ? 'Thumbnail options are up to date.' : 'Artwork status refreshed.');
  } catch (error) {
    if (cut === item) setThumbnailStatus(error.message);
  } finally {
    button.disabled = false;
  }
};

$('thumbnail-quick').onclick = () => {
  $('thumbnail-heading').scrollIntoView({block: 'start'});
  $('thumbnail-heading').focus({preventScroll: true});
};

$('thumbnail-dialog').addEventListener('close', () => {
  $('thumbnail-preview').replaceChildren();
  $('thumbnail-dialog').querySelector('footer').replaceChildren();
});


function mediaMessage(value) {
  $('source-message').hidden = !value;
  $('source-message').textContent = value || '';
}

function mappedSpan() {
  return cut?.spans?.find(span => span.start <= edit.currentTime && span.end > edit.currentTime && mediaUrl(span.source));
}

const displaySpeed = speed => Number(speed.toFixed(2));

function speedTimestamp(time, precision) {
  const rounded = Math.round(time * 1000);
  const whole = clock(rounded / 1000);
  if (!precision) return whole;
  return whole + '.' + String(rounded % 1000).padStart(3, '0');
}

function renderSpeedChanges(item) {
  speedRanges = [];
  activeSpeedRange = null;
  $('edit-speed').replaceChildren();
  const spans = [...(item.spans || [])].sort((a, b) => a.start - b.start);
  for (const {start, end, speed = 1} of spans) {
    if (!Number.isFinite(speed) || speed <= 1 || !Number.isFinite(start) || !Number.isFinite(end) || end <= start) continue;
    const previous = speedRanges.at(-1);
    if (previous?.speed === speed && Math.abs(start - previous.end) < 0.001) previous.end = end;
    else speedRanges.push({start, end, speed});
  }
  $('speed-changes').open = false;
  $('speed-changes').hidden = !speedRanges.length;
  $('speed-jumps').replaceChildren(...speedRanges.map(range => {
    const precision = range.end - range.start < 2;
    const label = speedTimestamp(range.start, precision) + ' – ' + speedTimestamp(range.end, precision);
    const button = node('button', null, 'speed-jump');
    button.type = 'button';
    button.append(node('strong', displaySpeed(range.speed) + '×'), node('span', label));
    button.setAttribute('aria-label', 'Jump to ' + displaySpeed(range.speed) + ' times speed, ' + label);
    button.onclick = () => {
      loop = null;
      $('loop').setAttribute('aria-pressed', 'false');
      reviewJump(range.start);
    };
    range.button = button;
    return button;
  }));
}

function showSpeedAt(time) {
  const range = speedRanges.find(entry => entry.start <= time && time < entry.end) || null;
  if (range === activeSpeedRange) return;
  activeSpeedRange?.button.removeAttribute('aria-current');
  const speed = $('edit-speed');
  speed.replaceChildren();
  if (range) {
    range.button.setAttribute('aria-current', 'true');
    speed.append(node('strong', displaySpeed(range.speed) + '× speed', 'badge speed-badge'));
  } else {
    speed.append(node('span', 'Normal speed', 'speed-spoken'));
  }
  activeSpeedRange = range;
}

function setComparison(url) {
  if (compareUrl === url) return;
  compare.pause();
  compareUrl = url;
  if (url) compare.src = url;
  else {
    compare.removeAttribute('src');
    compare.load();
  }
}

function updateAudio() {
  const route = sourceAudio && mode === 'original' && !!compareUrl;
  if (route !== routedAudio) {
    if (route) originalMute = edit.muted;
    edit.muted = route || originalMute;
    routedAudio = route;
  }
  compare.muted = !route;
  $('source-audio').setAttribute('aria-pressed', String(sourceAudio));
}

let playRequest = false;
function playComparison() {
  if (!compare.paused || playRequest) return;
  playRequest = true;
  compare.play().catch(() => {}).finally(() => { playRequest = false; });
}

function sync() {
  if (!cut) return;
  const raw = mappedSpan()?.originalPath;
  $('current-camera').textContent = raw ? raw.split(/[\\/]/).pop() : 'No camera at this time';
  $('current-camera').title = raw || '';
  $('copy-original').disabled = !raw;
  $('edit-clock').textContent = clock(edit.currentTime) + ' / ' + clock(cut.duration || edit.duration);
  showSpeedAt(edit.currentTime);
  if (!issue || mode === 'blind') $('feedback-target').textContent = 'Current playhead · ' + clock(edit.currentTime);
  if (context) {
    $('source-clock').textContent = clock(compare.currentTime);
    $('feedback-target').textContent = 'Flag source ' + clock(compare.currentTime) + ' · Edit paused at ' + clock(edit.currentTime);
    return;
  }
  const span = mode === 'original' ? mappedSpan() : null;
  const url = mode === 'original' ? mediaUrl(span?.source) : mode === 'previous' ? mediaUrl(cut.previous) : null;
  const time = span ? sourceClock(span, edit.currentTime) : edit.currentTime;
  setComparison(url);
  updateAudio();
  $('context').disabled = !span;
  $('source-audio').disabled = !span;
  $('compare-title').textContent = mode === 'previous' ? 'Previous cut · same edit time' : span?.camera || 'Mapped original';
  $('source-clock').textContent = url ? clock(time) : '';
  const outside = url && Number.isFinite(compare.duration) && time >= compare.duration;
  if (!url || outside || compare.error) {
    compare.pause();
    mediaMessage(compare.error && url ? 'Comparison media unavailable.' : mode === 'previous'
      ? (outside ? 'Previous cut ends here.' : 'No previous cut available.')
      : 'No source mapped at this edit time.');
    return;
  }
  mediaMessage('');
  if (!compare.readyState) return;
  compare.playbackRate = Math.min(16, edit.playbackRate * (span?.speed || 1));
  if (Math.abs(compare.currentTime - time) > (edit.paused || edit.seeking ? 0.04 : 0.25)) compare.currentTime = Math.max(0, time);
  if (edit.paused || edit.seeking || edit.ended || edit.readyState < 3) compare.pause();
  else playComparison();
}

function sourceClock(span, time) {
  return span.offset + (time - span.start) * (span.speed || 1);
}

function toggleContext() {
  if (context) {
    context = false;
    compare.controls = false;
    $('context').textContent = 'Source context';
    $('context').setAttribute('aria-pressed', 'false');
    renderTarget();
    sync();
    return;
  }
  const span = mappedSpan();
  if (!span || mode !== 'original') return;
  edit.pause();
  sync();
  context = true;
  compare.controls = true;
  compare.playbackRate = 1;
  compare.currentTime = Math.max(0, sourceClock(span, edit.currentTime) - 5);
  $('context').textContent = 'Return to sync';
  $('context').setAttribute('aria-pressed', 'true');
  playComparison();
}

const references = {
  'Lady Lake': [['Law&Crime','kOh_iXNbOPc'],['Alternate edit 1','lgTgNilSsnA'],['Alternate edit 2','PaOiJ-qtcrc']],
  'Clermont': [['Law&Crime','CT3lavGTbKo'],['Midwest Crime Watch','5SEX9Ag0KQM'],['UWUbodycam','QO-kEimR1LU']],
  'Miami Beach': [['Law&Crime','KSXq4hDXkqY'],['WSVN','f3iN3h2-G_g'],['Alternate edit','IMCxqk-lXV4']]
};
function referenceList(item) {
  const pairs = item.references ?? references[item.project] ?? [];
  return Array.isArray(pairs) ? pairs.filter(pair => Array.isArray(pair) &&
    typeof pair[0] === 'string' && /^[A-Za-z0-9_-]{11}$/.test(pair[1])) : [];
}
function loadReference() {
  const id = $('publisher').value;
  $('watch-link').hidden = !id;
  if (!id) {
    $('embed').replaceChildren(node('p', 'No YouTube reference for this cut.'));
    $('watch-link').removeAttribute('href');
    return;
  }
  $('yt-time').value = '';
  $('watch-link').href = 'https://www.youtube.com/watch?v=' + id;
  const frame = node('iframe');
  frame.title = 'Public YouTube reference';
  frame.referrerPolicy = 'strict-origin';
  frame.allowFullscreen = true;
  frame.src = 'https://www.youtube-nocookie.com/embed/' + id + '?' +
    new URLSearchParams({enablejsapi: '1', origin: location.origin});
  $('embed').replaceChildren(frame);
}
$('publisher').onchange = loadReference;
function displayReference() {
  const visible = mode === 'competitor';
  $('external').hidden = $('yt-time-label').hidden = !visible;
  $('embed').replaceChildren();
  if (!visible) return;
  $('publisher').replaceChildren(...referenceList(cut).map(([label,id])=>new Option(label,id)));
  loadReference();
}
const revisionChanges = node('details', null, 'revision-changes');
revisionChanges.hidden = true;
$('speed-changes').after(revisionChanges);

function revisionDifference(item, previousDuration) {
  const baseline = item.revisionBaseline;
  const duration = baseline?.duration ?? previousDuration;
  const rows = [];
  const changedTimes = [];
  if (Number.isFinite(duration) && duration > 0) {
    const delta = item.duration - duration;
    rows.push('Runtime · ' + reviewClock(duration) + ' → ' + reviewClock(item.duration) +
      (Math.abs(delta) < 0.001 ? ' · unchanged' : ' · ' + (delta > 0 ? '+' : '−') + Math.abs(delta).toFixed(3) + ' s'));
  } else rows.push('Previous runtime unavailable');
  if (Array.isArray(baseline?.spans)) {
    const mapping = span => [span.source, span.offset, span.speed, span.start, span.end];
    const current = (item.spans || []).map(span => JSON.stringify(mapping(span)));
    const before = baseline.spans.map(span => JSON.stringify(mapping(span)));
    const counts = new Map();
    for (const key of before) counts.set(key, (counts.get(key) || 0) + 1);
    let changed = 0;
    for (const [index, key] of current.entries()) {
      if (counts.get(key) > 0) counts.set(key, counts.get(key) - 1);
      else {
        changed++;
        changedTimes.push(item.spans[index].start);
      }
    }
    const replaced = [...counts.values()].reduce((total, n) => total + n, 0);
    rows.push(changed || replaced ? 'Footage map · ' + changed + ' new or retimed spans, ' + replaced + ' prior spans absent at their former timings' :
      'Footage map · same source spans and timings');
  } else rows.push('Footage map comparison unavailable');
  for (const [label, key] of [['Captions', 'captionsFingerprint'], ['Narration', 'narrationFingerprint']]) {
    const before = baseline?.[key], now = item[key];
    rows.push(label + ' · ' + (!before || !now ? 'comparison unavailable' :
      before === now ? 'registered text unchanged' : 'registered text changed'));
  }
  const corrections = Object.keys(item.aiResolutions || {}).length;
  if (corrections) rows.push('AI fix records on this export · ' + corrections + ' · review in Manual review or Previous suggestions');
  return {rows, changedTimes};
}

function renderRevisionChanges() {
  revisionChanges.hidden = mode !== 'previous' || !cut || !mediaUrl(cut.previous);
  if (revisionChanges.hidden) return;
  const previousDuration = compare.currentSrc === new URL(mediaUrl(cut.previous), location.href).href ? compare.duration : null;
  const {rows, changedTimes} = revisionDifference(cut, previousDuration);
  const signature = JSON.stringify([cut.id, cut.revision, cut.sha256, rows, changedTimes]);
  if (signature === revisionChanges.dataset.signature) return;
  revisionChanges.dataset.signature = signature;
  const list = node('ul');
  for (const row of rows) list.append(node('li', row));
  const jumps = node('div', null, 'revision-jumps');
  for (const time of changedTimes) {
    const jump = node('button', 'Changed span · ' + reviewClock(time));
    jump.type = 'button';
    jump.onclick = () => { reviewJump(time); showReviewVideo(); };
    jumps.append(jump);
  }
  revisionChanges.replaceChildren(node('summary', 'Revision changes and regression checks'), list, jumps,
    node('p', 'Compare the flagged timing or text changes against playback. Repeat audio, caption, privacy and story checks after each revision.'));
}

function setMode(next) {
  if (context) toggleContext();
  retainDraft();
  mode = next;
  $('feedback').value = drafts.get(draftKey()) || '';
  renderTarget();
  for (const button of document.querySelectorAll('[data-mode]')) button.setAttribute('aria-pressed', String(button.dataset.mode === mode));
  const blind = mode === 'blind';
  document.querySelector('.sources').hidden = blind;
  $('compare-monitor').hidden = blind || mode === 'competitor';
  displayReference();
  $('players').classList.toggle('single', blind);
  $('review-content').classList.toggle('blind', blind);
  $('manual-focus').hidden = blind || !issue || !$('review-content').classList.contains('manual');
  $('thumbnail-quick').hidden = blind || $('thumbnail-panel').hidden;
  $('loop').hidden = blind;
  $('source-audio').hidden = mode !== 'original';
  $('context').hidden = mode !== 'original';
  if (blind && loop) toggleLoop();
  sync();
  renderRevisionChanges();
}

function updateHash() {
  const route = new URLSearchParams({cut: cut.id});
  if (issue) route.set('issue', issue.id);
  const hash = '#' + route;
  if (location.hash !== hash) history.replaceState(null, '', hash);
}

function followHash() {
  const route = new URLSearchParams(location.hash.slice(1));
  const project = route.get('publishing');
  if (project && catalog.some(entry => entry.project === project)) {
    selectPublishing(project);
    return;
  }
  const item = catalog.find(entry => entry.id === route.get('cut')) || catalog[0];
  if (!item) return;
  const issueId = route.get('issue');
  if ($('approve-dialog').open) $('approve-dialog').close();
  selectCut(item);
  if (route.get('workflow') === '1') {
    window.setTimeout(()=>document.dispatchEvent(new Event('studio-workflow')),0);
    return;
  }
  if (route.get('approval') === '1' && route.get('cut') === item.id && !item.withheld) {
    updateHash();
    $('approve-top').click();
    return;
  }
  if (issueId && issue?.id !== issueId) {
    const requested = items(item).find(e => String(e.id) === issueId);
    if (!requested) return;
    $('review-open').checked = false;
    const group = reviewPlan(item) ? reviewGroup(item,requested,latest(item,requested.id)) : 'All';
    $('review-kind').value = group;
    if (!$('review-kind').value) $('review-kind').value = 'All';
    renderIssues();
    [...$('issues').querySelectorAll('button.issue')].find(b => b.dataset.issueId === issueId)?.click();
  }
}

function selectCut(item) {
  if (publishingProject) {
    publishingProject = null;
    $('publishing-workspace').hidden = true;
    focusRoot.classList.remove('publishing-active');
    if (cut === item) {
      $('workspace').hidden = false;
      $('load-status').hidden = !!mediaUrl(item.video);
      updateHash();
      renderQueue();
      if (focusRoot.classList.contains('focus-mode')) measurePinnedVideo();
      return;
    }
  }
  if (cut === item) return;
  retainDraft();
  if (context) toggleContext();
  edit.pause();
  setComparison(null);
  cut = item;
  window.studioProductionRecord?.render(item);
  previousReviews(Boolean(reviewPlan(item)));
  $('review-kind').value = reviewPlan(item) || hasAgentQueue(item) ? 'Attention' : 'Checkpoints';
  $('review-open').checked = false;
  $('issues').scrollTop = 0;
  $('row-save-status').textContent = '';
  $('folder-path').textContent = cut.rawFolder || '';
  $('reference-links').replaceChildren(...referenceList(cut).map(([label,id]) => {
    const a = node('a', label + ' ↗');
    a.href = 'https://www.youtube.com/watch?v=' + id;
    a.target = '_blank';
    a.rel = 'noopener noreferrer';
    return a;
  }));
  issue = null;
  updateHash();
  loop = null;
  $('loop').setAttribute('aria-pressed', 'false');
  $('players').classList.toggle('portrait', item.id.includes('-short-'));
  $('case-name').textContent = item.project;
  $('cut-title').textContent = item.title;
  $('cut-meta').textContent = [item.revision, item.duration ? clock(item.duration) : null].filter(Boolean).join(' · ');
  $('feedback').value = drafts.get(draftKey()) || '';
  $('save-status').textContent = '';
  $('header-save-status').textContent = '';
  $('decision-menu').open = false;
  $('suggestion-kind').value = 'All';
  $('suggestion-open').checked = false;
  $('suggestion-save-status').textContent = '';
  $('suggestions').scrollTop = 0;
  const video = mediaUrl(item.video);
  if (video) edit.src = video;
  else {
    edit.removeAttribute('src');
    edit.load();
  }
  $('workspace').hidden = false;
  $('load-status').hidden = !!video;
  if (!video) $('load-status').textContent = 'Current cut media unavailable.';
  document.querySelector('[data-mode=previous]').disabled = !mediaUrl(item.previous);
  if (mode === 'previous' && !mediaUrl(item.previous)) setMode('original');
  renderQueue();
  renderIssues();
  renderAgentHistory(item);
  renderTarget();
  renderHistory();
  renderSpeedChanges(item);
  renderThumbnails(item);
  displayReference();
  loadCaptions(item, ++revision);
  sync();
  renderRevisionChanges();
}

function togglePlayback() {
  const player = context ? compare : edit;
  if (player.paused) player.play().catch(() => {});
  else player.pause();
}

for (const event of ['pause', 'playing', 'waiting', 'seeking', 'seeked', 'ratechange', 'loadedmetadata', 'ended']) edit.addEventListener(event, sync);
edit.addEventListener('timeupdate', () => {
  if (loop && (!edit.paused || edit.ended) && edit.currentTime >= loop.end) {
    const ended = edit.ended;
    seek(loop.start);
    if (ended) edit.play().catch(() => {});
  }
  sync();
});
edit.addEventListener('seeking', () => { if (context) toggleContext(); });
edit.addEventListener('play', () => { if (context) toggleContext(); sync(); });
edit.addEventListener('error', () => {
  $('load-status').hidden = false;
  $('load-status').textContent = 'Current cut media unavailable.';
});
for (const event of ['loadedmetadata', 'canplay', 'error', 'timeupdate']) compare.addEventListener(event, sync);
compare.addEventListener('loadedmetadata', renderRevisionChanges);
for (const button of document.querySelectorAll('[data-mode]')) button.onclick = () => setMode(button.dataset.mode);
for (const button of document.querySelectorAll('[data-action]')) button.onclick = () => save(button.dataset.action, false);
for (const button of document.querySelectorAll('[data-decision]')) {
  button.onclick = () => {
    const header = Boolean(button.closest('.header-decision'));
    if (button.dataset.decision !== 'approve') return save(button.dataset.decision,true,header);
    if (cut.withheld || saving) return;
    const item = cut, binding = bindingFor(item);
    const dialog = $('approve-dialog'), box = $('override-privacy');
    box.checked = false;
    box.disabled = !binding;
    $('override-choice').hidden = !binding;
    $('approve-version').textContent = item.title + ' · ' + item.revision + ' · ' + clock(item.duration);
    $('override-scope').textContent = binding ?
      'Overrides both independent privacy passes for this video, its companion cover and ' + binding.gallery +
      ' gallery options. Choose only if you accept responsibility for their privacy review. Approving without this option replaces any prior override.' :
      'This cut has no matching review package. Approval confirms playback only.';
    box.onchange = () => { $('approve-confirm').textContent = box.checked ? 'Approve and override 4.5' : 'Approve cut'; };
    box.onchange();
    $('approve-cancel').onclick = () => dialog.close();
    $('approve-form').onsubmit = event => {
      event.preventDefault();
      dialog.close();
      if (cut !== item || item.withheld || (box.checked && !binding)) return;
      const marker = '[studio-playback-v1 ' + (box.checked ? 'override' : 'confirm') + ' ' + (binding?.token || 'none') + '] ';
      save('approve',true,header,null,marker);
    };
    dialog.showModal();
    $('approve-cancel').focus();
  };
}
$('loop').onclick = toggleLoop;
$('context').onclick = toggleContext;
$('source-audio').onclick = () => {

  sourceAudio = !sourceAudio;
  updateAudio();
};
$('captions-on').onchange = () => {
  if (edit.textTracks[0]) edit.textTracks[0].mode = $('captions-on').checked ? 'showing' : 'hidden';
};
function step(delta) {
  if (context) compare.currentTime = Math.max(0, compare.currentTime + delta);
  else seek(edit.currentTime + delta);
}
$('rewind').onclick = () => step(-5);
$('forward').onclick = () => step(5);
document.addEventListener('keydown', event => {
  if (publishingProject || $('approve-dialog').open || $('workflow-dialog')?.open) return;
  if (!cut || event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey ||
      event.target.closest('input, textarea, select, video, #thumbnail-panel, #suggestions, #decision-menu, [contenteditable=true]')) return;
  if (event.key === ' ' && event.target.closest('button, a, summary')) return;
  const commands = {' ': togglePlayback, ArrowLeft: () => step(-5), ArrowRight: () => step(5)};
  commands.o = () => setMode('original');
  commands.f = () => {
    edit.pause();
    if (context) compare.pause();
    $('feedback').focus();
  };
  if (mode !== 'blind') {
    commands.l = toggleLoop;
    commands.a = () => save('approve', false);
    commands.r = () => save('fix', false);
    commands.c = () => setMode('competitor');
    commands.n = () => {
      const buttons = Array.from($('issues').querySelectorAll('button.issue:enabled'));
      const index = buttons.findIndex(button => button.getAttribute('aria-current') === 'true');
      if (buttons.length) buttons[(index + 1) % buttons.length].click();
    };
  }
  const command = commands[event.key] || commands[event.key.toLowerCase()];
  if (command) {
    event.preventDefault();
    command();
  }
});

async function start() {
  try {
    const earlier = refreshSuggestionHistory().then(() => {
      if (cut) {
        renderQueue();
        renderIssues();
        renderSuggestions();
      }
    }).catch(() => {});
    const [cuts, records] = await Promise.all([api('/human/catalog'), api('/human/notes')]);
    catalog = cuts;
    notes = records.map(unpackReviewNote);
    if (catalog.length) followHash();
    else {
      renderQueue();
      $('load-status').textContent = 'No eligible cuts are available for review.';
    }
    await earlier;
  } catch (error) {
    $('load-status').textContent = 'Could not load the review queue. ' + error.message;
  }
}

$('feedback').addEventListener('focus', () => { edit.pause(); compare.pause(); });
for (const id of ['copy-original','copy-folder']) {
  const button = $(id), label = button.textContent;
  button.onclick = async () => {
    const path = id === 'copy-folder' ? cut.rawFolder : mappedSpan()?.originalPath;
    if (!path) return;
    try {
      await navigator.clipboard.writeText(path);
      button.textContent = 'Copied';
      setTimeout(() => button.textContent = label, 1500);
    } catch { window.prompt('Copy this local path', path); }
  };
}
window.addEventListener('hashchange', followHash);
start();
