const productionLearning = (() => {
  function timingOptions(report, platform, format, zone) {
    const publications = new Map((report.publications || []).map(item => [item.id, item]));
    const clock = new Intl.DateTimeFormat('en-GB', {
      timeZone: zone, weekday: 'long', hour: '2-digit', hourCycle: 'h23'
    });
    return (report.comparisons || []).filter(row => row.platform === platform &&
      row.format === format && row.checkpoint === '7d' && row.metric === 'views' && row.unit === 'count')
      .flatMap(row => {
        const groups = new Map();
        for (const record of row.values) {
          const publication = publications.get(record.publication_id);
          if (!publication) continue;
          const parts = Object.fromEntries(clock.formatToParts(new Date(publication.published_at))
            .map(part => [part.type, part.value]));
          const slot = parts.weekday + ' at ' + parts.hour + ':00';
          if (!groups.has(slot)) groups.set(slot, []);
          groups.get(slot).push(record.value);
        }
        const comparable = [...groups.entries()].filter(([, views]) => views.length >= 2);
        if (comparable.length < 2) return [];
        const ranked = comparable.map(([slot, views]) => {
          const sorted = [...views].sort((a,b) => a-b);
          const mid = Math.floor(sorted.length / 2);
          const median = sorted.length % 2 ? sorted[mid] : (sorted[mid-1] + sorted[mid]) / 2;
          return {slot, median, sample: views.length, cohort: row.cohort};
        }).sort((a,b) => b.median - a.median);
        return ranked[0].median > ranked[1].median ? [ranked[0]] : [];
      });
  }

  function recurringDefects(cuts, feedback) {
    const cases = new Map(cuts.map(cut => [cut.id, cut.project]));
    const groups = new Map();
    for (const finding of feedback) {
      const topic = finding.topic?.trim();
      const project = cases.get(finding.cut);
      if (!project || !topic || !finding.issue || finding.issue === '__cut__' ||
          finding.action !== 'fix' || /^review(er)? (flag|issue)$/i.test(topic)) continue;
      const key = topic.toLowerCase();
      if (!groups.has(key)) groups.set(key, {topic, cuts: new Set(), cases: new Set()});
      const group = groups.get(key);
      group.cuts.add(finding.cut);
      group.cases.add(project);
    }
    return [...groups.values()].filter(group => group.cuts.size > 1)
      .sort((a,b) => b.cases.size - a.cases.size || b.cuts.size - a.cuts.size ||
        a.topic.localeCompare(b.topic));
  }

  function publicCitations(record, cut) {
    if (record.revision !== cut.revision || record.sha256 !== cut.sha256) return [];
    return [...new Set((record.records?.evidence?.data || []).flatMap(entry => {
      if (entry.status !== 'verified' || !entry.reviewer?.trim()) return [];
      try {
        const url = new URL(entry.publicUrl);
        return /^https?:$/.test(url.protocol) && !url.username && !url.password ? [url.href] : [];
      } catch {
        return [];
      }
    }))];
  }

  return {timingOptions, recurringDefects, publicCitations};
})();

if (typeof module !== 'undefined') module.exports = productionLearning;
