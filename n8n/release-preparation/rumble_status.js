() => {
  if (location.origin !== 'https://rumble.com' || location.pathname !== '/account/content')
    throw Error('Expected Rumble All Videos')
  return {
    observed_at: new Date().toISOString(),
    zone: Intl.DateTimeFormat().resolvedOptions().timeZone,
    videos: [...document.querySelectorAll('article')].map(article => {
      const a = article.querySelector('header a')
      if (!a) throw Error('Missing video link')
      const label = article.innerText.split(a.innerText)[0].trim().split('\n').at(-1)
      return {link: a.origin + a.pathname, title: a.innerText.trim(), label,
              scheduled: article.innerText.split('scheduled for:')[1]?.trim() ?? null}
    })
  }
}
