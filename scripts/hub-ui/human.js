'use strict';

const $ = id => document.getElementById(id);
const edit = $('edit');
const compare = $('compare');
const drafts = new Map();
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
    b.gallery === item.thumbnailOptions?.length ? b : null;
}
function playbackStatus(item) {
  const match = playbackInfo(latest(item,'__cut__'));
  if (item.withheld) return 'Withheld from approval';
  if (!match) return 'Playback unconfirmed';
  if (match[2] !== (bindingFor(item)?.token || 'none')) return 'Review package changed · confirm again';
  return 'Playback confirmed · ' + (match[1] === 'override' ? '4.5 override recorded' : 'No override');
}
const decision = item => actionNames[latest(item, '__cut__')?.action] || 'Pending';
const items = item => [
  ...(item.issues || []),
  ...(item.agentQueue?.current || []),
  ...cutNotes(item).filter(note => note.action === 'flag' && !note.issue && !isThumbnailNote(note)).map(note => ({
    id: 'note:' + note.id, time: note.time, topic: 'Reviewer flag', text: note.text,
    contextTime: note.context ? note.sourceTime : null
  }))
];
// Triage describes a specific edit. A new revision falls back to the full queue.
const reviewPlan = item => item?.triage && item.triage.sha256 === item.sha256 && item.triage.revision === item.revision ? item.triage : null;
const reviewState = item => new Map(cutNotes(item).map(n => [n.issue,n]));
const isOpen = state => !['approve','skip','resolve'].includes(state?.action);
const hasAgentQueue = item => Boolean(item.agentQueue?.current.length || item.agentQueue?.history.length);
const agentStatuses = ['Verified','Processing','Needs human attention','Blocked','Human override','Superseded'];
function agentStatus(entry, state) {
  if (state?.action === 'escalate') return 'Blocked';
  if (['fix','reopen'].includes(state?.action)) return 'Needs human attention';
  if (!isOpen(state)) return 'Human override';
  return entry.status;
}
function reviewGroup(item, entry, state) {
  if (entry.findingId) return ['Needs human attention','Blocked'].includes(agentStatus(entry,state)) ? 'Attention' : 'Reference';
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
  return items(item).filter(e => reviewGroup(item,e,states.get(e.id)) === 'Attention').length;
}
const reviewLabels = {Attention:'Needs your attention', Fixed:'Fixed · optional check', Verified:'Verified checks',
  Reference:'Reference', Closed:'Reviewed', All:'All items', Playback:'Full watch', Existing:'Prior issues'};
function previousReviews(collapsed) {
  for (const panel of document.querySelectorAll('.suggestions-panel,.history-panel')) {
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

function renderQueue() {
  const queue = $('queue');
  queue.replaceChildren();
  $('queue-count').textContent = catalog.length;
  $('totals').textContent = catalog.reduce((n,c) => n + pending(c), 0) + ' items to review · ' + new Set(catalog.map(c => c.project)).size + ' cases';
  const groups = new Map();
  for (const item of catalog) {
    if (!groups.has(item.project)) {
      const section = node('section');
      const heading = node('h2', item.project, 'project-heading');
      const cuts = catalog.filter(entry => entry.project === item.project);
      const eligible = cuts.filter(entry => !entry.withheld);
      const approved = eligible.filter(entry => decision(entry) === 'Approved').length;
      const withheld = cuts.length - eligible.length;
      const summary = node('span', (eligible.length ? approved + '/' + eligible.length + ' approved' : '') +
        (withheld ? (eligible.length ? ' · ' : '') + withheld + ' withheld' : ''), 'badge project-approval');
      if (eligible.length && approved === eligible.length) summary.classList.add('is-approved');
      heading.append(summary);
      section.append(heading);
      if (item.deferred) section.append(node('p', 'Saved for later', 'project-deferred'));
      groups.set(item.project, section);
      queue.append(section);
    }
    const label = item.id.includes('-short-') ? 'Short ' + item.id.slice(-2) : 'Long-form';
    const button = node('button', null, 'queue-item');
    button.append(node('span', label + ' · ' + item.revision + ' · ' + clock(item.duration), 'format'),node('span',item.title));
    if (item.withheld) button.classList.add('withheld');
    button.type = 'button';
    button.setAttribute('aria-current', String(cut === item));
    const status = item.withheld ? 'Withheld' : decision(item);
    button.append(node('small', status + ' · ' + pending(item) + (reviewPlan(item) ? ' to review' : ' open'), status === 'Approved' ? 'is-approved' : null));
    button.onclick = () => selectCut(item);
    groups.get(item.project).append(button);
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
  if (['Closed','Resolved','All'].includes($('review-kind').value)) $('review-open').checked = false;
  renderIssues();
  $('issues').scrollTop = 0;
};
$('review-next').onclick = () => {
  const buttons = [...$('issues').querySelectorAll('button.issue')];
  const i = buttons.findIndex(b => b.getAttribute('aria-current') === 'true');
  if (buttons.length) buttons[(i + 1) % buttons.length].click();
};
function renderIssues() {
  const container = $('issues');
  const all = items(cut);
  const agentQueue = hasAgentQueue(cut);
  const manual = agentQueue || all.some(e => e.manualKind);
  const filter = $('review-kind');
  $('review-tools').hidden = !manual;
  $('review-content').classList.toggle('manual', manual);
  const states = reviewState(cut);
  const plan = reviewPlan(cut);
  const groups = new Map(all.map(e => [e.id,reviewGroup(cut,e,states.get(e.id))]));
  const defaultView = plan || agentQueue ? 'Attention' : 'Checkpoints';
  const categories = [...(plan ? ['Attention','Fixed','Verified','Reference','Closed'] : ['Checkpoints']),
    'All','Escalated','Needs fix','Resolved','Privacy','Audio','Context','Artwork','Playback','Existing'];
  if (agentQueue) {
    if (!plan) categories.unshift('Attention');
    categories.push(...agentStatuses.map(s => 'agent:' + s));
  }
  const category = manual && categories.includes(filter.value) ? filter.value : manual ? defaultView : 'All';
  const matches = (e,k) => (k === 'All' || ((plan || agentQueue) && groups.get(e.id) === k) ||
    (e.findingId && k === 'agent:' + agentStatus(e,states.get(e.id))) ||
    actionNames[states.get(e.id)?.action] === k || (k === 'Checkpoints' && e.manualKind && e.manualKind !== 'Playback') ||
    (e.manualKind || 'Existing') === k) && (!$('review-open').checked || isOpen(states.get(e.id)));
  const attentionCount = all.filter(e => groups.get(e.id) === 'Attention').length;
  const focused = category === 'Attention';
  $('review-heading').textContent = manual ? 'Manual review' : 'Timestamped issues';
  $('review-tools').querySelector('p').textContent = focused ? 'Select an item to start 2 seconds early. Choose All items for the full checklist.' :
    'Start 2 seconds early · Times refer to the current edit.';
  $('review-open').parentElement.hidden = !!focused || ['Closed','Resolved'].includes(category);
  filter.replaceChildren(...categories.filter(k => !plan || k === 'Attention' || k === 'All' ||
    all.some(e => matches(e,k)) || k === category).map(k =>
    new Option((reviewLabels[k] || k.replace(/^agent:/,'')) + ' (' + all.filter(e => matches(e,k)).length + ')',k)));
  filter.value = category;
  const entries = manual ? all.filter(e => matches(e,category)).sort((a,b) => (a.time ?? Infinity) - (b.time ?? Infinity) ||
    Number(!a.manualKind) - Number(!b.manualKind)) : all;
  const scroll = container.scrollTop;
  container.replaceChildren();
  $('issue-count').textContent = attentionCount + (plan ? ' to review' : ' open');
  const at = entries.findIndex(e => e.id === issue?.id);
  $('review-position').textContent = (at >= 0 ? (at+1)+' of ' : '') + entries.length + ' items · N for next';
  $('review-next').disabled = !entries.length;
  $('review-position').hidden = !entries.length;
  const focus = $('manual-focus');
  focus.replaceChildren();
  focus.hidden = !manual || !issue || mode === 'blind';
  if (!focus.hidden) {
    focus.append(node('strong',issue.topic));
    if (focused && plan?.reasons[issue.id]) focus.append(node('p',plan.reasons[issue.id]));
    focus.append(node('p',issue.text));
    if (issue.findingId) appendAgentEvidence(focus, issue, agentStatus(issue,states.get(issue.id)));
    if (issue.artId) {
      const picture = cut.thumbnailOptions?.find(o => o.id === issue.artId)?.url;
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
    const range = reviewClock(entry.time) + (Number.isFinite(entry.end) && entry.end > entry.time ? ' – ' + reviewClock(entry.end) : '');
    if (manual) button.append(node('small', '#' + (index+1) + ' · ' + (entry.manualKind || 'Existing') +
      (Number.isFinite(entry.time) ? ' · Start ' + reviewClock(leadIn(entry.time)) : ' · Start 00:00'),'review-tag'));
    button.append(node('span', range, 'stamp'), node('strong', entry.topic || 'Review issue'));
    const reason = focused && plan?.reasons[entry.id];
    const stateNote = states.get(entry.id)?.text;
    if (entry.findingId) button.append(node('span', agentStatus(entry,states.get(entry.id)) + ' · ' + entry.persona));
    button.append(node('div', (focused && stateNote) || reason || entry.text || '', 'issue-text'));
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
      if (!entry.artId) edit.scrollIntoView({block:'center'});
      else $('manual-focus').scrollIntoView({block:'center'});
    };
    const row = node('article', null, 'review-row');
    const actions = node('div', null, 'row-actions');
    actions.setAttribute('role','group');
    actions.setAttribute('aria-label', 'Review item ' + (index+1) + ' · ' + entry.topic);
    const choices = [['resolve','Resolve'],['fix','Needs fix'],['escalate','Escalate'],['skip','Skip']];
    if (state && state.action !== 'reopen') choices.push(['reopen','Reopen']);
    for (const [action,label] of choices) {
      const control = node('button',label);
      control.type = 'button';
      control.dataset.rowAction = action;
      control.disabled = state?.action === action;
      if (action === 'escalate') control.title = 'Keep open for further private review. No notification is sent.';
      control.onclick = () => save(action,false,false,entry);
      actions.append(control);
    }
    row.append(button,actions);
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
  $('loop').disabled = !Number.isFinite(issue?.time);
}

function renderHistory() {
  const container = $('history');
  container.replaceChildren();
  const history = cutNotes(cut).filter(record => !isThumbnailNote(record)).reverse();
  if (!history.length) container.append(node('p', 'No feedback recorded for this cut.'));
  for (const record of history) {
    const paragraph = node('p');
    const subject = record.issue === '__cut__' ? 'Cut decision' : clock(record.time);
    if (record.time != null) {
      const jump = node('button', 'Start ' + reviewClock(leadIn(record.time)), 'jump');
      jump.onclick = () => { if (context) toggleContext(); reviewJump(record.time); edit.scrollIntoView({block:'center'}); };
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
  $('playback-state').textContent = playbackStatus(cut);
  $('decision-menu').querySelector('small').textContent = playbackStatus(cut);
  $('approve-top').hidden = !!cut.withheld;
  $('approve-top').textContent = decision(cut) === 'Approved' ? 'Review approval' : 'Approve cut';
  $('cut-state').textContent = cut.withheld ? 'Withheld · ' + decision(cut) : decision(cut);
  $('cut-state').classList.toggle('is-approved', !cut.withheld && decision(cut) === 'Approved');
  $('cut-state').setAttribute('aria-label', 'Change cut status · ' + $('cut-state').textContent);
  renderSuggestions();
}

function renderSuggestions() {
  const container = $('suggestions');
  const scroll = container.scrollTop;
  container.replaceChildren();
  const suggestions = new Map((historicalNotes || []).map(record => [record.id, record]));
  for (const record of cutNotes(cut)) {
    if (!suggestions.has(record.id)) suggestions.set(record.id, record);
  }
  const groups = new Map();
  for (const record of [...suggestions.values()].sort((a, b) => (b.id || 0) - (a.id || 0))) {
    if (record.cut !== cut.id || record.issue === '__cut__' || !Number.isFinite(record.time) ||
        isThumbnailNote(record) || !record.text?.trim()) continue;
    const label = record.revision || 'Earlier revision';
    if (!groups.has(label)) groups.set(label, []);
    groups.get(label).push(record);
  }
  const revisions = [...groups.entries()];
  const currentIndex = revisions.findIndex(([label]) => label === cut.revision);
  if (currentIndex > 0) revisions.unshift(...revisions.splice(currentIndex, 1));
  for (const [index, [label, records]] of revisions.entries()) {
    const section = node('section', null, 'suggestion-group');
    const tag = node('h4', label, 'badge revision-tag revision-tone-' + (index % 5));
    if (label === cut.revision) tag.append(document.createTextNode(' · Current cut'));
    section.append(tag);
    for (const record of records) {
      const card = node('article', null, 'suggestion');
      const heading = node('div', null, 'suggestion-meta');
      if (record.id != null) {
        const number = node('strong', '#' + record.id, 'suggestion-id');
        number.setAttribute('aria-label', 'Suggestion number ' + record.id);
        heading.append(number);
      }
      const current = record.revision === cut.revision && record.sha256 === cut.sha256 && !record.context;
      const timestamp = Number.isFinite(record.currentTime) ? record.currentTime : current ? record.time : null;
      heading.append(node('span', (current ? 'At ' : 'Original ') + clock(record.time), 'stamp'));
      if (Number.isFinite(timestamp) && timestamp >= 0 && timestamp < cut.duration) {
        const jump = node('button', 'Start ' + reviewClock(leadIn(timestamp)) + ' · Mark ' + reviewClock(timestamp), 'jump');
        jump.type = 'button';
        if (record.mapping) jump.title = String(record.mapping);
        jump.onclick = () => {
          loop = null;
          $('loop').setAttribute('aria-pressed', 'false');
          reviewJump(timestamp);
          edit.scrollIntoView({block:'center'});
        };
        heading.append(jump);
      } else {
        heading.append(node('small', 'No verified jump'));
      }
      card.append(heading, node('p', record.text, 'issue-text'));
      if (record.response) card.append(node('p', record.response, 'suggestion-response'));
      section.append(card);
    }
    container.append(section);
  }
  if (!groups.size) container.append(node('p', 'No timestamped suggestions for this cut.'));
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

function renderPackaging(item) {
  const target = $('packaging');
  target.replaceChildren();
  const cover = mediaUrl(item.cover);
  if (cover) {
    const image = node('img');
    image.src = cover;
    image.alt = 'Proposed cover for ' + item.title;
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

function selectedThumbnail(item) {
  const prefix = thumbnailPrefix(item);
  return cutNotes(item).findLast(note => isThumbnailNote(note) && note.sha256 === item.sha256 &&
    note.revision === item.revision && note.text.startsWith(prefix))?.text.slice(prefix.length);
}

function setThumbnailStatus(message) {
  $('thumbnail-status').textContent = $('thumbnail-dialog-status').textContent = message;
}

function updateThumbnailButtons(item) {
  const selected = selectedThumbnail(item);
  const panel = $('thumbnail-panel');
  const saving = thumbnailSaves.has(item.id);
  for (const button of panel.querySelectorAll('[data-thumbnail-choice]')) {
    const isSelected = button.dataset.thumbnailChoice === selected;
    button.disabled = isSelected || saving;
    button.textContent = isSelected ? 'Selected' : 'Select';
    button.setAttribute('aria-pressed', String(isSelected));
    const optionTitle = button.dataset.thumbnailTitle;
    button.setAttribute('aria-label', (isSelected ? 'Selected ' : 'Select ') + optionTitle);
  }
  const selectedButton = panel.querySelector('.thumbnail-option [data-thumbnail-choice][aria-pressed=true]');
  $('thumbnail-preference').textContent = selectedButton ? 'Selected · ' + selectedButton.dataset.thumbnailTitle : 'No thumbnail selected';
  $('thumbnail-quick').textContent = selectedButton
    ? 'Thumbnails · ' + selectedButton.dataset.thumbnailTitle
    : 'Thumbnails (' + panel.querySelectorAll('.thumbnail-option').length + ')';
  for (const button of panel.querySelectorAll('[data-thumbnail-clear]')) {
    button.disabled = saving;
    button.hidden = !selectedButton;
  }
}

async function chooseThumbnail(item, id) {
  if (cut !== item || thumbnailSaves.has(item.id) || selectedThumbnail(item) === id) return;
  thumbnailSaves.add(item.id);
  updateThumbnailButtons(item);
  setThumbnailStatus('Saving thumbnail preference…');
  try {
    const data = await api('/human/notes', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({cut: item.id, issue: null, time: null, action: 'flag',
        text: thumbnailPrefix(item) + id, sha256: item.sha256, revision: item.revision})
    });
    notes.push(data);
    if (cut === item) setThumbnailStatus(id === '-' ? 'Thumbnail preference cleared.' : 'Thumbnail preference saved.');
  } catch (error) {
    if (cut === item) setThumbnailStatus(error.message);
  } finally {
    thumbnailSaves.delete(item.id);
    if (cut?.id === item.id) updateThumbnailButtons(cut);
  }
}

function clearThumbnailButton(item) {
  const button = node('button', 'Clear selection');
  button.type = 'button';
  button.dataset.thumbnailClear = '';
  button.onclick = () => chooseThumbnail(item, '-');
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
  const select = node('button');
  select.type = 'button';
  select.dataset.thumbnailChoice = option.id;
  select.dataset.thumbnailTitle = title;
  select.onclick = () => chooseThumbnail(item, option.id);
  return includeClear ? [download, select, clearThumbnailButton(item)] : [download, select];
}

function thumbnailImage(option, title, lazy = false) {
  const image = node('img');
  image.src = option.url;
  image.alt = option.headline ? title + ' · ' + option.headline : title;
  if (lazy) image.loading = 'lazy';
  return image;
}

function renderThumbnails(item) {
  const panel = $('thumbnail-panel');
  const grid = $('thumbnail-grid');
  const dialog = $('thumbnail-dialog');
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
  if (dialog.open) dialog.close();
  panel.hidden = !options.length;
  $('thumbnail-quick').hidden = panel.hidden || mode === 'blind';
  grid.replaceChildren();
  $('thumbnail-preference-actions').replaceChildren();
  setThumbnailStatus('');
  if (panel.hidden) return;

  const portrait = item.id.includes('-short-');
  grid.classList.toggle('portrait', portrait);
  $('thumbnail-withheld').hidden = !item.withheld;
  $('thumbnail-context').textContent = item.revision + (item.withheld
    ? ' · Withheld from release. This protected image is available for private selection.'
    : ' · Saved preferences apply to this revision.');
  $('thumbnail-preference-actions').append(clearThumbnailButton(item));

  for (const [index, option] of options.entries()) {
    const number = (option.origin !== 'gemini' && option.id.match(/\d+$/)?.[0]) || String(index + 1);
    const title = 'Option ' + number;
    const label = [title, option.headline].filter(Boolean).join(' · ');
    const details = [option.camera && [option.camera, option.sourceTime].filter(Boolean).join(' '),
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
    grid.append(card);
  }
  updateThumbnailButtons(item);
}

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
  $('speed-changes').hidden = !speedRanges.length;
  $('speed-jumps').replaceChildren(...speedRanges.map(range => {
    const precision = range.end - range.start < 2;
    const label = speedTimestamp(range.start, precision) + ' – ' + speedTimestamp(range.end, precision);
    const button = node('button', null, 'speed-jump');
    button.type = 'button';
    button.append(node('strong', range.speed + '×'), node('span', label));
    button.setAttribute('aria-label', 'Jump to ' + range.speed + ' times speed, ' + label);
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
    speed.append(node('strong', range.speed + '× speed', 'badge speed-badge'));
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

function referenceList(item) {
  const pairs = item.references ?? [];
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
  frame.src = 'https://www.youtube-nocookie.com/embed/' + id;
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
}

function updateHash() {
  const route = new URLSearchParams({cut: cut.id});
  if (issue) route.set('issue', issue.id);
  const hash = '#' + route;
  if (location.hash !== hash) history.replaceState(null, '', hash);
}

function followHash() {
  const route = new URLSearchParams(location.hash.slice(1));
  const item = catalog.find(entry => entry.id === route.get('cut')) || catalog[0];
  if (!item) return;
  const issueId = route.get('issue');
  if ($('approve-dialog').open) $('approve-dialog').close();
  selectCut(item);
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
  if (cut === item) return;
  retainDraft();
  if (context) toggleContext();
  edit.pause();
  setComparison(null);
  cut = item;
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
  renderPackaging(item);
  renderThumbnails(item);
  displayReference();
  loadCaptions(item, ++revision);
  sync();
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
  if ($('approve-dialog').open) return;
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
      const buttons = Array.from($('issues').querySelectorAll('button.issue'));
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
    const earlier = api('/human/history').then(records => {
      if (Array.isArray(records)) historicalNotes = records.map(unpackReviewNote);
      if (cut) renderSuggestions();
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
