async job => {
  const q = s => document.querySelector(s)
  const dialog = q('[role=dialog]')
  const wait = () => new Promise(r => setTimeout(r, 350))
  const checked = value => q('[value="' + value + '"]')?.getAttribute('aria-checked') === 'true'
  const valid = () => location.origin === 'https://studio.rumble.com' &&
    location.pathname.replace(/\/$/, '') === '/content' &&
    document.querySelectorAll('[role=dialog]').length === 1 &&
    q('[aria-label="Open account menu, signed in as @DonutDispatch"]') &&
    Intl.DateTimeFormat().resolvedOptions().timeZone === 'America/Chicago' &&
    dialog.innerText.split('\n').some(line => line.trim() === job.name) &&
    dialog.innerText.includes('Checks complete. No issues found.')
  const ready = () => valid() && checked('scheduled') && checked('rumble_only') &&
    q('input[placeholder="Pick a time"]')?.value === job.expected
  if (!valid()) return false
  if (job.action === 'prepare') {
    for (const [value, label] of [['rumble_only','Monetization'],['scheduled','Visibility']]) {
      if (!q('[value='+value+']')) {
        const b = [...dialog.querySelectorAll('button')].find(e => e.innerText.startsWith(label))
        if (!b) return false
        b.click()
        await wait()
      }
      if (!checked(value)) {
        q('[value='+value+']').click()
        await wait()
      }
    }
    const f = q('input[placeholder="Pick a time"]')
    f.click()
    await wait()
    for (let i=0; i<24 && q('.react-datepicker__current-month')?.innerText.trim() !== job.month; i++) {
      const next = q('.react-datepicker__navigation--next')
      if (!next || next.disabled) return false
      next.click()
      await wait()
    }
    if (q('.react-datepicker__current-month')?.innerText.trim() !== job.month) return false
    const day = q('.react-datepicker__day--'+job.day+':not(.react-datepicker__day--outside-month)')
    if (!day || day.getAttribute('aria-disabled') === 'true') return false
    day.click()
    await wait()
    if (!q('.react-datepicker')) { f.click(); await wait() }
    const slots = [...document.querySelectorAll('.react-datepicker__time-list-item')].filter(e => e.innerText.trim() === job.slot)
    if (slots.length !== 1 || slots[0].className.includes('disabled')) return false
    slots[0].click()
    await wait()
    return ready()
  }
  if (job.action !== 'finish' || !ready()) return false
  for (const label of ['Confirm you have not signed an exclusive agreement with any other parties','Accept Rumble terms of service']) {
    const box = dialog.querySelector('[aria-label="'+label+'"]')
    if (!box) return false
    if (box.getAttribute('aria-checked') === 'false') box.click()
    await wait()
    if (box.getAttribute('aria-checked') !== 'true') return false
  }
  const button = dialog.querySelector('[aria-label="Finish and close"]')
  if (!ready() || !button || button.disabled || button.getAttribute('aria-disabled') === 'true') return false
  button.click()
  return true
}
