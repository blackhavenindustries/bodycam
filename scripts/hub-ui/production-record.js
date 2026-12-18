(() => {
  const endpoint = '/human/production-record';
  const statuses = ['', 'pending', 'verified', 'blocked', 'not applicable'];
  const sections = {
    readiness: ['Production readiness', {
      intake: 'Inventory and rights assessment', sources: 'Footage and audio review',
      story: 'Story and source chronology', edit: 'Edit and export',
      technical: 'Technical and regression checks', coordinator: 'Full coordinator review',
      facts: 'Factual accuracy', retention: 'Audience retention', privacy: 'Frame privacy',
      legal: 'Legal-risk review', editorial: 'Editorial review', artwork: 'Artwork review',
      publishing: 'Platform drafts', release: 'Release preparation'
    }],
    quality: ['Production quality', {
      story: 'Storytelling', retention: 'Retention', audio: 'Audio',
      accuracy: 'Accuracy', privacy: 'Privacy'
    }],
    evidence: ['Narration evidence', {
      time: 'Edit time', claim: 'Narration claim', type: 'Evidence type',
      source: 'Source and timestamp or page', reviewer: 'Reviewer',
      status: 'Claim status', publicUrl: 'Verified public citation URL'
    }],
    rights: ['Rights and agency correspondence', {
      status: 'Assessment status', basis: 'Documented usage basis', terms: 'Agency terms',
      restrictions: 'Restrictions and holds', correspondence: 'Send, retry and response history',
      questions: 'Open questions'
    }]
  };
  const rightsStatuses = ['', 'under investigation', 'permission requested',
    'permission granted', 'permission declined', 'another documented basis'];
  let panel;

  function element(tag, content = '') {
    const result = document.createElement(tag);
    result.textContent = content;
    return result;
  }

  function field(label, value = '', choices) {
    const wrapper = element('label', label);
    const input = element(choices ? 'select' : 'input');
    if (choices) {
      for (const choice of choices) {
        const option = element('option', choice || 'Unknown');
        option.value = choice;
        input.append(option);
      }
    } else {
      input.maxLength = 4000;
    }
    input.value = value;
    wrapper.append(input);
    return [wrapper, input];
  }

  async function request(url, options) {
    const response = await fetch(url, options);
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Production records are unavailable.');
    return data;
  }

  function section(kind, snapshot, item) {
    const [title, fields] = sections[kind];
    const details = element('details');
    const record = snapshot.records[kind];
    const saved = record?.data;
    const summary = element('summary');
    const form = element('form');
    const entries = element('div');
    entries.className = 'production-record-entries';
    const controls = new Map();
    function addFields(container, source, group, choices) {
      const result = {};
      for (const [key, label] of Object.entries(group)) {
        const [wrapper, input] = field(label, source?.[key], choices[key]);
        result[key] = input;
        container.append(wrapper);
      }
      return result;
    }

    function addEvidence(row) {
      const card = element('fieldset');
      const heading = element('legend', 'Claim');
      card.append(heading);
      const inputs = addFields(card, row, fields, {status: statuses});
      controls.set(card, inputs);
      const jump = element('button', 'Go to edit time');
      const jumpStatus = element('span');
      jumpStatus.setAttribute('role', 'status');
      jump.type = 'button';
      jump.onclick = () => {
        const parts = inputs.time.value.trim().split(':');
        const player = document.getElementById('edit');
        const valid = /^\d+(?::[0-5]\d){0,2}(?:\.\d+)?$/.test(inputs.time.value.trim());
        const target = parts.reduce((seconds, part) => seconds * 60 + Number(part), 0);
        if (!valid || !Number.isFinite(player.duration) || target > player.duration) {
          jumpStatus.textContent = 'An available video and valid edit time are required.';
          return;
        }
        jumpStatus.textContent = '';
        player.currentTime = target;
      };
      const remove = element('button', 'Remove claim');
      remove.type = 'button';
      remove.onclick = () => {
        controls.delete(card);
        card.remove();
      };
      card.append(jump, remove, jumpStatus);
      entries.append(card);
    }

    let read;
    if (kind === 'evidence') {
      for (const row of saved || []) addEvidence(row);
      const add = element('button', 'Add claim');
      add.type = 'button';
      add.onclick = () => addEvidence();
      form.append(add);
      read = () => Array.from(controls.values(), values);
    } else if (kind === 'rights') {
      const inputs = addFields(entries, saved, fields, {status: rightsStatuses});
      read = () => values(inputs);
    } else {
      for (const [key, label] of Object.entries(fields)) {
        const row = element('fieldset');
        row.append(element('legend', label));
        controls.set(key, addFields(row, saved?.[key], {status: 'Status', note: 'Finding or evidence reference'},
          {status: statuses}));
        entries.append(row);
      }
      read = () => Object.fromEntries(Array.from(controls, ([key, inputs]) => [key, values(inputs)]));
    }

    function updateSummary(data) {
      let state = data ? 'Recorded' : 'Unknown';
      if (kind === 'rights') state = data?.status || 'Unknown';
      if (kind === 'evidence') {
        state = data?.length ? data.length + (data.length === 1 ? ' claim' : ' claims') : 'No claims recorded';
      }
      if (kind === 'readiness' || kind === 'quality') {
        const rows = Object.values(data || {});
        const verified = rows.filter(row => row.status === 'verified').length;
        const blocked = rows.filter(row => row.status === 'blocked').length;
        const unknown = Object.keys(fields).length - rows.filter(row => row.status).length;
        state = verified + ' verified · ' + blocked + ' blocked · ' + unknown + ' unknown';
      }
      summary.textContent = title + ' · ' + state;
    }

    updateSummary(saved);
    const save = element('button', 'Save ' + title.toLowerCase());
    save.type = 'submit';
    const status = element('span', '');
    status.setAttribute('role', 'status');
    form.append(entries, save, status);
    form.onsubmit = async event => {
      event.preventDefault();
      save.disabled = true;
      status.textContent = 'Saving…';
      try {
        const data = await request(endpoint, {
          method: 'POST', headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({
            cut: item.id, revision: snapshot.revision, sha256: snapshot.sha256,
            kind, updated: snapshot.records[kind]?.updated || null, data: read()
          })
        });
        snapshot.records[kind] = data.records[kind];
        updateSummary(data.records[kind].data);
        status.textContent = 'Saved locally.';
      } catch (error) {
        status.textContent = error.message;
      } finally {
        save.disabled = false;
      }
    };
    details.append(summary, form);
    return details;
  }

  function values(inputs) {
    return Object.fromEntries(Object.entries(inputs).map(([key, input]) => [key, input.value.trim()]));
  }

  window.studioProductionRecord = {
    async render(item) {
      panel?.remove();
      const current = element('section');
      current.className = 'panel production-record';
      current.append(element('h2', 'Production records'), element('p', 'Loading…'));
      document.getElementById('review-content').before(current);
      panel = current;
      try {
        const data = await request(endpoint + '?cut=' + encodeURIComponent(item.id));
        if (panel !== current) return;
        if (item.revision !== data.revision || item.sha256 !== data.sha256) {
          throw new Error('The cut changed. Reload Studio.');
        }
        current.replaceChildren(element('h2', 'Production records'),
          element('p', 'Readiness, narration and quality apply to this revision. Rights are shared across the case. These records do not change Studio approvals.'),
          ...Object.keys(sections).map(kind => section(kind, data, item)));
      } catch (error) {
        current.lastChild.textContent = error.message;
      }
    }
  };
})();
