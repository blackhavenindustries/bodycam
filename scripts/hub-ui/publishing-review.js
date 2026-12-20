/* Local preflight. The preview never publishes or confirms a schedule. */
const publishingReview = (() => {
  function element(tag, text) {
    const result = document.createElement(tag);
    if (text) result.textContent = text;
    return result;
  }

  function assemble(description, draftHashtags) {
    const body = description.trim();
    const tags = [...new Set(draftHashtags.match(/(?<!\S)#[\p{L}\p{N}_]+/gu) || [])];
    const present = body.match(/(?<!\S)#[\p{L}\p{N}_]+/gu) || [];
    const missing = tags.filter(tag => !present.includes(tag));
    const duplicates = [...new Set(present.filter((tag, index) => present.indexOf(tag) !== index))];
    const extra = [...new Set(present.filter(tag => !tags.includes(tag)))];
    return {text: [body, missing.join(' ')].filter(Boolean).join('\n\n'), tags, duplicates, extra};
  }

  function slot(time, timezone) {
    return [time?.replace('T', ' '), timezone].filter(Boolean).join(' ');
  }

  function create(applyDescription) {
    const panel = element('details');
    panel.className = 'publishing-release-review';
    const label = element('summary');
    const content = element('div');
    panel.append(label, content);
    return {
      panel,
      render(data, values, citations = []) {
        const evidence = data.releaseEvidence || {};
        const confirmed = Object.values(data.platforms).filter(item => item.confirmed && item.confirmedTime).length;
        label.textContent = 'Publishing preflight · ' + confirmed + '/' + Object.keys(data.platforms).length + ' confirmed';
        content.replaceChildren();
        for (const [name, draft] of Object.entries(values)) {
          const current = data.platforms[name];
          const observed = evidence[name] || {};
          const preview = assemble(draft.description, draft.hashtags);
          const destination = element('section');
          destination.append(element('h4', name),
            element('p', 'Requested · ' + (draft.time ? slot(draft.time, draft.timezone) : 'No date entered')),
            element('p', 'Recorded · ' + (observed.actualTime ? slot(observed.actualTime, observed.actualTimezone)
              : current.confirmed ? slot(current.confirmedTime, current.confirmedTimezone) : 'No confirmed schedule')),
            element('p', 'Eligibility · ' + (observed.eligibility || 'Unverified for this account')));
          for (const [key, title] of Object.entries({
            account: 'Account', capability: 'Platform checks', checkedAt: 'Checked', postId: 'Post ID',
            state: 'Platform status', evidence: 'Readback evidence', exception: 'Exception'
          })) {
            if (observed[key]) destination.append(element('p', title + ' · ' + observed[key]));
          }
          if (observed.actualTime && draft.time &&
              (draft.time.slice(0, 16) !== observed.actualTime.slice(0, 16) ||
               draft.timezone !== observed.actualTimezone)) {
            destination.append(element('p', 'Requested schedule differs from the platform readback.'));
          }
          if (preview.duplicates.length || preview.extra.length) {
            destination.append(element('p', 'Review hashtags before posting. ' +
              [preview.duplicates.length && 'Repeated ' + preview.duplicates.join(', '),
                preview.extra.length && 'Outside the draft hashtag list ' + preview.extra.join(', ')].filter(Boolean).join('. ')));
          }
          const copy = element('details');
          copy.append(element('summary', 'Preview public description and hashtags'), element('pre', preview.text || 'Empty'));
          if (draft.references) {
            copy.append(element('p', 'References stay separate. Only citations included in the description appear in this preview.'));
          }
          if (applyDescription && !data.approved) {
            const choices = citations.filter(url => /^https:\/\//i.test(url) && !draft.description.includes(url));
            if (choices.length) {
              const fieldset = element('fieldset');
              fieldset.append(element('legend', 'Verified public citations'));
              const selected = new Map();
              for (const url of choices) {
                const label = element('label');
                const checkbox = element('input');
                checkbox.type = 'checkbox';
                selected.set(url, checkbox);
                label.append(checkbox, document.createTextNode(' ' + url));
                fieldset.append(label);
              }
              const add = element('button', 'Add selected citations to draft');
              add.type = 'button';
              add.onclick = () => {
                const links = [...selected].filter(([, checkbox]) => checkbox.checked).map(([url]) => url);
                if (links.length) applyDescription(name, [draft.description.trim(), links.join('\n')].filter(Boolean).join('\n\n'));
              };
              fieldset.append(add);
              copy.append(fieldset);
            }
          }
          destination.append(copy);
          content.append(destination);
        }
      }
    };
  }
  return {assemble, create};
})();
