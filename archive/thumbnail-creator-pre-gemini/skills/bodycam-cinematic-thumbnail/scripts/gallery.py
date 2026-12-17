"""Write a self-contained local review page for a thumbnail package."""

from html import escape
from pathlib import Path, PurePosixPath
from urllib.parse import quote


def _file_url(value: str) -> str:
    path = PurePosixPath(value)
    if (
        not value
        or path.is_absolute()
        or ".." in path.parts
        or "\\" in value
        or ":" in value
        or not path.parts
    ):
        raise ValueError(f"Expected a package-relative path: {value!r}")
    return quote(path.as_posix(), safe="/")


def _card(item: dict, pick: str, duration: str) -> str:
    option = escape(str(item["id"]))
    headline = " ".join(item["headline"])
    label = escape(f'Option {item["id"]}: {headline}')
    image = _file_url(item["image"])
    preview = _file_url(item["preview"])
    reference = _file_url(item["reference"])
    pick_label = '<span class="pick">Suggested pick</span>' if item["id"] == pick else ""
    return f"""
    <article class="card">
      <h2>Option {option} {pick_label}</h2>
      <a class="frame enlarge" href="{image}" data-description="{label}"
         aria-label="Enlarge {label}">
        <img src="{preview}" alt="{label}" width="320" height="180">
        <span class="duration" aria-hidden="true">{escape(duration)}</span>
      </a>
      <figure class="reference">
        <a class="frame enlarge" href="{reference}" data-description="Source reference for option {option}"
           aria-label="Enlarge source reference for option {option}">
          <img src="{reference}" alt="Source reference for option {option}" loading="lazy">
        </a>
        <figcaption>Matching source reference</figcaption>
      </figure>
      <p class="headline">{escape(headline)}</p>
      <p>{escape(item["evidence"])}</p>
      <p>{escape(item["review"])}</p>
      <div class="links">
        <a href="{image}">Full image</a>
        <a href="{preview}">Preview file</a>
        <a class="reference-link" href="{reference}">Reference file</a>
      </div>
    </article>
    """


def write_gallery(out: Path, manifest: dict) -> None:
    """Write index.html beside the files named by the package manifest."""
    title = escape(manifest["title"])
    case_id = escape(manifest["case_id"])
    duration = manifest["duration"]
    cards = "".join(_card(item, manifest.get("pick"), duration) for item in manifest["items"])
    if not cards:
        cards = "<p>No thumbnail options are available.</p>"
    page = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="dark">
  <title>{title} | Private thumbnail review</title>
  <style>{_STYLE}</style>
</head>
<body>
  <main>
    <header>
      <p class="status">Private review <span aria-hidden="true">·</span> AI dramatization</p>
      <h1>{title}</h1>
      <p class="case">Case {case_id}</p>
    </header>
    <section class="controls" aria-label="Gallery controls">
      <label>Preview size
        <select id="preview-size">
          <option value="320">320 px</option>
          <option value="160">160 px</option>
        </select>
      </label>
      <label><input type="checkbox" id="show-references" checked> Show source references</label>
      <label><input type="checkbox" id="show-duration" checked> Show duration badge</label>
    </section>
    <section id="gallery" aria-label="Thumbnail options">
      {cards}
    </section>
    <footer><a href="prompts.md">Generation prompts</a><a href="manifest.json">Package manifest</a></footer>
  </main>
  <dialog id="lightbox" aria-labelledby="lightbox-label">
    <div class="dialog-bar">
      <h2 id="lightbox-label"></h2>
      <form method="dialog"><button type="submit" autofocus>Close</button></form>
    </div>
    <img id="lightbox-image" alt="">
  </dialog>
  <script>{_SCRIPT}</script>
</body>
</html>
"""
    (out / "index.html").write_text(page, encoding="utf-8")


_STYLE = """
    :root {
      color-scheme: dark;
      font-family: system-ui, sans-serif;
      background: #18191b;
      color: #f5f3ec;
      --accent: #ffd64d;
      --border: #45464a;
    }
    * { box-sizing: border-box; }
    body { margin: 0; }
    main { width: min(100% - 2rem, 48rem); margin: 0 auto; padding: 3rem 0 2rem; }
    header { border-top: .25rem solid var(--accent); padding: 1rem 0; }
    h1 { font-size: clamp(1.75rem, 5vw, 3rem); line-height: 1.1; margin: .5rem 0; }
    p { margin: .45rem 0; }
    .case, figcaption { color: #cdccd0; }
    .status { color: var(--accent); font-weight: 700; letter-spacing: .04em; }
    .controls, footer {
      display: flex;
      align-items: center;
      flex-wrap: wrap;
      gap: .75rem 1.25rem;
      padding: .9rem 0;
      border-block: 1px solid var(--border);
    }
    label { display: inline-flex; align-items: center; gap: .4rem; }
    input { accent-color: var(--accent); }
    select, button {
      font: inherit;
      color: #f5f3ec;
      background: #2a2b2e;
      border: 1px solid #737479;
      border-radius: .3rem;
      padding: .35rem .55rem;
    }
    a { color: var(--accent); text-underline-offset: .18em; }
    :focus-visible { outline: .18rem solid var(--accent); outline-offset: .18rem; }
    #gallery {
      --preview-width: 320px;
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 1rem;
      margin-block: 1.25rem;
    }
    #gallery.compact { --preview-width: 160px; }
    .card {
      min-width: 0;
      background: #242527;
      border: 1px solid var(--border);
      border-radius: .55rem;
      padding: .85rem;
      overflow-wrap: anywhere;
    }
    .card h2 { font-size: 1rem; margin: 0 0 .7rem; }
    .pick { color: #18191b; background: var(--accent); padding: .15rem .4rem; border-radius: .25rem; }
    .frame {
      position: relative;
      display: block;
      width: min(100%, var(--preview-width));
      cursor: zoom-in;
    }
    .frame img {
      display: block;
      width: 100%;
      height: auto;
      aspect-ratio: 16 / 9;
      object-fit: contain;
      border-radius: .3rem;
      background: #151517;
    }
    .duration {
      position: absolute;
      bottom: .25rem;
      right: .25rem;
      padding: .08rem .25rem;
      border-radius: .18rem;
      background: #151517;
      color: #fff;
      font: 700 .75rem system-ui, sans-serif;
    }
    .reference { margin: .7rem 0; }
    figcaption { font-size: .85rem; margin-top: .25rem; }
    .headline { font-weight: 700; }
    .links { display: flex; flex-wrap: wrap; gap: .35rem .75rem; margin-top: .7rem; font-size: .9rem; }
    .hide-references :is(.reference, .reference-link), .hide-duration .duration { display: none; }
    dialog {
      width: fit-content;
      max-width: min(94vw, 82rem);
      max-height: 94vh;
      padding: .85rem;
      color: #f5f3ec;
      background: #242527;
      border: 1px solid #737479;
      border-radius: .55rem;
    }
    dialog::backdrop { background: #080809e8; }
    .dialog-bar { display: flex; align-items: center; justify-content: space-between; gap: 1rem; }
    .dialog-bar h2 { font-size: 1rem; margin: 0; }
    #lightbox-image { display: block; max-width: 100%; max-height: 78vh; margin: .75rem auto 0; }
    @media (max-width: 38rem) {
      main { padding-top: 1rem; }
      #gallery { grid-template-columns: minmax(0, 1fr); }
    }
"""


_SCRIPT = """
    const gallery = document.getElementById('gallery');
    const size = document.getElementById('preview-size');
    const references = document.getElementById('show-references');
    const duration = document.getElementById('show-duration');
    function updateControls() {
      gallery.classList.toggle('compact', size.value === '160');
      gallery.classList.toggle('hide-references', !references.checked);
      gallery.classList.toggle('hide-duration', !duration.checked);
    }
    document.querySelector('.controls').addEventListener('change', updateControls);
    updateControls();

    const lightbox = document.getElementById('lightbox');
    const lightboxImage = document.getElementById('lightbox-image');
    const lightboxLabel = document.getElementById('lightbox-label');
    let opener;
    gallery.addEventListener('click', (event) => {
      const link = event.target.closest('.enlarge');
      if (!link || event.button !== 0 || event.ctrlKey || event.metaKey ||
          event.shiftKey || event.altKey || typeof lightbox.showModal !== 'function') return;
      event.preventDefault();
      opener = link;
      lightboxLabel.textContent = link.dataset.description;
      lightboxImage.alt = link.dataset.description;
      lightboxImage.src = link.href;
      lightbox.showModal();
    });
    lightbox.addEventListener('close', () => {
      lightboxImage.removeAttribute('src');
      if (opener) opener.focus();
    });
"""
