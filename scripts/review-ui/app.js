const $ = (id) => document.getElementById(id);
const sides = ["left", "right"];
let state = { versions: [], notes: [], jobs: [] },
  active = "left",
  drafts = [],
  circle = null,
  circleFrame = null,
  drawing = null,
  toastTimer;
const pendingSeek = {};
const video = (side) => $(side + "Video");
const select = (side) => $(side + "Select");
const escapeHTML = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const format = (value) => {
  let s = Math.max(0, Math.floor(Number(value) || 0));
  return `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
};
const version = (id) => state.versions.find((v) => String(v.id) === String(id));
const selected = (side) => version(select(side).value);
function toast(message) {
  $("toast").textContent = message;
  $("toast").classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => $("toast").classList.remove("show"), 4000);
}
async function request(path, data) {
  const response = await fetch(
    path.slice(1),
    data
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(data),
        }
      : { cache: "no-store" },
  );
  if (!response.ok)
    throw Error(
      (await response.text()) || `Request failed (${response.status})`,
    );
  return response.json();
}
async function refresh(forceNotes = false) {
  try {
    state = await request("/state");
    state.versions ||= [];
    state.notes ||= [];
    state.jobs ||= [];
    $("connection").textContent = "Local session";
    document.querySelector(".connection").classList.remove("offline");
    render(forceNotes);
  } catch (e) {
    $("connection").textContent = "Connection lost";
    document.querySelector(".connection").classList.add("offline");
  }
}
function setVideo(side, id) {
  const v = video(side),
    url = id ? `video/${encodeURIComponent(id)}` : "";
  if (v.getAttribute("src") !== url) {
    delete pendingSeek[side];
    v.pause();
    if (url) v.setAttribute("src", url);
    else v.removeAttribute("src");
    v.querySelectorAll("track").forEach((track) => track.remove());
    const item = version(id);
    if (item && ["vtt", "srt", "ass"].some((ext) =>
      item.assets[item.movie.replace(/\.mp4$/i, "." + ext)])) {
      const track = document.createElement("track");
      Object.assign(track, { kind: "captions", label: "Draft captions", srclang: "en",
        src: "captions/" + id, default: true });
      v.append(track);
    }
    v.load();
  }
}
function setActive(side) {
  active = side;
  sides.forEach((s) => (video(s).muted = s !== active));
}
function seekSide(side, time) {
  const v = video(side);
  if (!v.getAttribute("src")) return;
  if (v.readyState < 1) {
    pendingSeek[side] = time;
    return;
  }
  delete pendingSeek[side];
  v.currentTime = Math.max(0, Math.min(v.duration || Infinity, time));
}
function render(forceNotes = false) {
  $("case").textContent =
    [state.case, state.cut].filter(Boolean).join(" / ") || "Review room";
  const options = state.versions
    .map(
      (v) =>
        `<option value="${escapeHTML(v.id)}">V${escapeHTML(v.id)} · ${escapeHTML(v.label || "Untitled")}</option>`,
    )
    .join("");
  sides.forEach((side, i) => {
    let old = select(side).value;
    select(side).innerHTML = options;
    select(side).value = version(old)
      ? old
      : (state.versions[Math.max(0, state.versions.length - 2 + i)]
          ?.id ?? "");
    setVideo(side, select(side).value);
  });
  renderChanges();
  if (
    forceNotes ||
    (!document.activeElement?.closest(".notes") &&
      ![...document.querySelectorAll(".resolve-time")].some(
        (input) => input.value !== input.defaultValue,
      ))
  )
    renderNotes();
  renderJobs();
  if (
    forceNotes ||
    (!document.activeElement?.closest("#assignments") &&
      ![
        ...document.querySelectorAll(
          "#assignments input, #assignments textarea",
        ),
      ].some((input) => input.value !== input.defaultValue))
  )
    renderAssignments();
  renderDrafts();
  updateContext();
  updateTime();
  setActive(active);
}
function renderChanges() {
  let changes = selected(active)?.changes || [];
  $("changeCount").textContent = changes.length;
  $("changes").innerHTML = changes.length
    ? changes
        .map(
          (c) =>
            `<div class="change"><button data-jump="${Number(c.time) || 0}">${format(c.time)}</button><span>${escapeHTML(c.text)}</span></div>`,
        )
        .join("")
    : '<p class="empty">No changes listed for this version.</p>';
  document
    .querySelectorAll("[data-jump]")
    .forEach((b) => (b.onclick = () => seek(Number(b.dataset.jump))));
  const revision = selected(active);
  const proof = revision?.proof || [];
  $("proof").innerHTML = proof.length
    ? proof
        .map(
          (item, index) =>
            `<article class="proof-item"><button class="proof-open" data-proof="${index}">${/^[a-zA-Z0-9._-]+$/.test(item.image) ? `<img src="proof/${encodeURIComponent(revision.id)}/${encodeURIComponent(item.image)}" alt="Before and after sampled frames" loading="lazy">` : ""}<span>${format(item.time)}–${format(item.end)} · ${escapeHTML(item.text)}</span></button></article>`,
        )
        .join("")
    : '<p class="empty">No sampled comparison evidence available.</p>';
  document.querySelectorAll("[data-proof]").forEach(
    (button) =>
      (button.onclick = () => {
        const item = proof[Number(button.dataset.proof)];
        const previous = version(Number(revision.id) - 1);
        pause();
        $("sync").checked = false;
        if (previous && item.before != null) {
          select("left").value = previous.id;
          setVideo("left", previous.id);
          seekSide("left", Number(item.before));
        }
        select("right").value = revision.id;
        setVideo("right", revision.id);
        seekSide("right", Number(item.time));
        setActive("right");
        circle = null;
        renderChanges();
        updateContext();
        toast(
          item.before == null
            ? "No corresponding earlier frame was identified."
            : "Sampled frames loaded. Review the surrounding footage.",
        );
      }),
  );
}
function suggestedTime(note, revision) {
  if (!revision || Number(revision.id) !== Number(note.version) + 1)
    return null;
  const matches = (revision.proof || []).filter(
    (item) =>
      item.before != null &&
      note.time >= item.before &&
      note.time < item.before + item.end - item.time &&
      /alignment: (timeline|content)/.test(item.text),
  );
  return matches.length === 1
    ? Math.round((matches[0].time + note.time - matches[0].before) * 10) / 10
    : null;
}
function noteProof(note, revision) {
  if (!revision || Number(revision.id) !== Number(note.version) + 1)
    return null;
  const matches = (revision.proof || []).filter(
    (item) =>
      item.before != null &&
      note.time >= item.before &&
      note.time < item.before + item.end - item.time &&
      /alignment: (timeline|content)/.test(item.text),
  );
  return matches.length === 1 ? matches[0] : null;
}
function renderJobs() {
  $("jobs").innerHTML = state.jobs.length
    ? state.jobs
        .map(
          (j) =>
            `<div class="job"><span>${escapeHTML(j.name)}</span><span class="job-status">${escapeHTML(j.status)}</span></div>`,
        )
        .join("")
    : '<p class="empty">No production jobs running.</p>';
}
function renderAssignments() {
  const latest = state.versions.at(-1);
  const assignments = latest?.assignments || [];
  $("assignments").innerHTML = assignments.length
    ? assignments
        .map(
          (item, index) =>
            `<article class="assignment"><div class="note-top"><button class="note-time" data-scene-jump="${index}">Scene ${escapeHTML(item.scene)} · ${format(item.time)}</button><span class="note-meta">${escapeHTML(item.status)}</span></div><label>Reviewer<input class="scene-reviewer" value="${escapeHTML(item.reviewer || "")}" aria-label="Reviewer for scene ${escapeHTML(item.scene)}"></label><label>Finding<textarea class="scene-finding" aria-label="Finding for scene ${escapeHTML(item.scene)}">${escapeHTML(item.finding || "")}</textarea></label><div class="note-actions"><button class="secondary scene-decision" data-index="${index}" data-decision="pass">Pass</button><button class="secondary scene-decision" data-index="${index}" data-decision="hold">Hold</button></div></article>`,
        )
        .join("")
    : '<p class="empty">No scene reviews assigned.</p>';
  document.querySelectorAll("[data-scene-jump]").forEach(
    (button) =>
      (button.onclick = () => {
        const assignment = assignments[Number(button.dataset.sceneJump)];
        select(active).value = latest.id;
        setVideo(active, latest.id);
        pause();
        seek(Number(assignment.time) || 0);
        renderChanges();
      }),
  );
  document.querySelectorAll(".scene-decision").forEach(
    (button) =>
      (button.onclick = async () => {
        const box = button.closest(".assignment");
        const reviewer = box.querySelector(".scene-reviewer").value.trim();
        const finding = box.querySelector(".scene-finding").value.trim();
        if (!reviewer) {
          toast("Enter the reviewer name.");
          return;
        }
        try {
          await request("/scene", {
            version: latest.id,
            scene: assignments[Number(button.dataset.index)].scene,
            reviewer,
            decision: button.dataset.decision,
            finding,
          });
          await refresh(true);
          toast("Scene review saved.");
        } catch (e) {
          toast(`Could not save scene review: ${e.message}`);
        }
      }),
  );
}
function renderNotes() {
  $("noteCount").textContent = state.notes.length;
  $("notes").innerHTML = state.notes.length
    ? state.notes
        .map((n) => {
          let v = version(n.version),
            resolved = n.resolved !== null && n.resolved !== undefined;
          return `<article class="note"><div class="note-top"><button class="note-time" data-note="${escapeHTML(n.id)}">${format(n.time)} · ${escapeHTML(v?.label || `Version ${n.version}`)}</button>${resolved ? '<span class="resolved">RESOLVED</span>' : '<span class="note-meta">OPEN</span>'}</div><p>${escapeHTML(n.text)}</p>${n.circle ? '<span class="note-meta">FRAME MARKUP</span>' : ""}${
            resolved
              ? `<div class="note-actions"><button class="text-button compare" data-id="${escapeHTML(n.id)}">Compare before / after</button><span class="note-meta">${escapeHTML(version(n.resolved)?.label || `Version ${n.resolved}`)} · ${format(n.after)}</span></div>`
              : `<div class="note-actions"><select aria-label="Resolution version" class="resolve-version">${state.versions
                  .filter((v) => Number(v.id) > Number(n.version))
                  .map(
                    (v) =>
                      `<option value="${escapeHTML(v.id)}" ${String(v.id) === String(state.versions.at(-1)?.id) ? "selected" : ""}>V${escapeHTML(v.id)} · ${escapeHTML(v.label || "Untitled")}</option>`,
                  )
                  .join(
                    "",
                  )}</select><input class="resolve-time" type="number" min="0" step="0.1" placeholder="Seconds" aria-label="After time in seconds"><button class="text-button resolve" data-id="${escapeHTML(n.id)}">Resolve</button></div>`
          }</article>`;
        })
        .join("")
    : '<p class="empty">No notes yet. Pause on a moment to start a review.</p>';
  document.querySelectorAll("[data-note]").forEach(
    (b) =>
      (b.onclick = () => {
        let n = state.notes.find((x) => String(x.id) === b.dataset.note);
        select("left").value = n.version;
        setVideo("left", n.version);
        setActive("left");
        pause();
        seek(n.time);
        circle = n.circle || null;
        circleFrame = {
          side: "left",
          version: String(n.version),
          time: Number(n.time),
        };
        drawCircles();
        updateContext();
        renderChanges();
      }),
  );
  document.querySelectorAll(".resolve").forEach(
    (b) =>
      (b.onclick = async () => {
        let box = b.parentElement,
          time = box.querySelector("input").value;
        if (!box.querySelector("select").value) {
          toast("A later version is required to resolve this note.");
          return;
        }
        if (time === "" || Number(time) < 0) {
          toast("Enter the after time in edited seconds.");
          return;
        }
        try {
          await request("/resolve", {
            id: state.notes.find((n) => String(n.id) === b.dataset.id).id,
            version: Number(box.querySelector("select").value),
            after: Number(time),
          });
          await refresh(true);
          toast("Note resolved.");
        } catch (e) {
          toast(`Could not resolve note: ${e.message}`);
        }
      }),
  );
  document.querySelectorAll(".note").forEach((box) => {
    const button = box.querySelector(".resolve");
    if (!button) return;
    const note = state.notes.find((n) => String(n.id) === button.dataset.id);
    const dropdown = box.querySelector(".resolve-version");
    const input = box.querySelector(".resolve-time");
    const suggest = () => {
      const revision = version(dropdown.value);
      const item = noteProof(note, revision);
      const value = suggestedTime(note, revision);
      input.value = value == null ? "" : value;
      input.defaultValue = input.value;
      input.title =
        value == null
          ? "Enter the after time after reviewing the video"
          : "Suggested from sampled comparison; verify before resolving";
      input.setAttribute(
        "aria-label",
        value == null
          ? "After time in seconds"
          : "Suggested after time in seconds; verify before resolving",
      );
      let preview = box.querySelector(".note-proof");
      if (!preview) {
        preview = document.createElement("div");
        preview.className = "note-proof";
        box.append(preview);
      }
      preview.innerHTML =
        item && /^[a-zA-Z0-9._-]+$/.test(item.image)
          ? `<img src="proof/${encodeURIComponent(revision.id)}/${encodeURIComponent(item.image)}" alt="Sampled before and after frames for this note"><span>Suggested ${format(value)} · inspect both frames and surrounding footage.</span>`
          : "";
    };
    dropdown.addEventListener("change", suggest);
    suggest();
  });
  document.querySelectorAll(".note").forEach((box) => {
    const compare = box.querySelector(".compare");
    if (!compare) return;
    const note = state.notes.find((n) => String(n.id) === compare.dataset.id);
    const revision = version(note.resolved);
    if (note.evidence) {
      const preview = document.createElement("div");
      preview.className = "note-proof";
      preview.innerHTML = `<img src="correction/${Number(note.id)}" alt="Frames at both reviewed timestamps"><span>Reviewed positions · V${Number(note.version)} and V${Number(note.resolved)}</span>`;
      box.append(preview);
      return;
    }
    const item = noteProof(note, revision);
    if (item && /^[a-zA-Z0-9._-]+$/.test(item.image)) {
      const preview = document.createElement("div");
      preview.className = "note-proof";
      preview.innerHTML = `<img src="proof/${encodeURIComponent(revision.id)}/${encodeURIComponent(item.image)}" alt="Sampled before and after frames for this note"><span>Sampled comparison · review surrounding footage.</span>`;
      box.append(preview);
    }
  });
  document.querySelectorAll(".compare").forEach(
    (b) =>
      (b.onclick = () => {
        let n = state.notes.find((x) => String(x.id) === b.dataset.id);
        $("sync").checked = false;
        select("left").value = n.version;
        select("right").value = n.resolved;
        setVideo("left", n.version);
        setVideo("right", n.resolved);
        pause();
        seekSide("left", Number(n.time) || 0);
        seekSide("right", Number(n.after) || 0);
        setActive("left");
        circle = n.circle || null;
        circleFrame = {
          side: "left",
          version: String(n.version),
          time: Number(n.time),
        };
        drawCircles();
        updateContext();
        renderChanges();
        toast(
          "Before and after loaded. Sync is off so each frame keeps its own time.",
        );
      }),
  );
}
function renderDrafts() {
  $("draftCount").textContent =
    `${drafts.length} DRAFT${drafts.length === 1 ? "" : "S"}`;
  $("submitCount").textContent = drafts.length ? `(${drafts.length})` : "";
  $("submitNotes").disabled = !drafts.length;
  $("drafts").innerHTML = drafts
    .map(
      (d, i) =>
        `<div class="draft"><span>${format(d.time)} · ${escapeHTML(d.text)}</span><button data-remove="${i}" aria-label="Remove draft">Remove</button></div>`,
    )
    .join("");
  document.querySelectorAll("[data-remove]").forEach(
    (b) =>
      (b.onclick = () => {
        drafts.splice(Number(b.dataset.remove), 1);
        renderDrafts();
      }),
  );
}
function sourceClock(v, time) {
  let offset = 0;
  for (const shot of v.shots || []) {
    const duration = Number(shot.duration) || 0;
    if (time >= offset && time < offset + duration) {
      return shot.start == null
        ? "source unavailable"
        : `${shot.source?.match(/cam\d+/i)?.[0] || ""} source ${format(Number(shot.start) + time - offset)}`.trim();
    }
    offset += duration;
  }
  return "source unavailable";
}
function circleAtFrame() {
  return (
    circle &&
    circleFrame &&
    circleFrame.side === active &&
    circleFrame.version === String(selected(active)?.id) &&
    Math.abs(video(active).currentTime - circleFrame.time) < 0.05
  );
}
function updateContext() {
  let v = selected(active);
  $("noteContext").textContent = v
    ? `V${v.id} · ${v.label || "Untitled"} · edit ${format(video(active).currentTime)} · ${sourceClock(v, video(active).currentTime)} · ${active} view`
    : "Choose a version to begin.";
  $("drawingStatus").textContent = circleAtFrame()
    ? "Circle attached to this frame"
    : "No frame markup";
}
function updateTime() {
  sides.forEach((s) => {
    $(s + "Time").textContent =
      `${format(video(s).currentTime)} / ${format(video(s).duration)}`;
  });
  let v = video(active);
  $("masterTime").textContent = format(v.currentTime);
  $("scrub").value =
    Number.isFinite(v.duration) && v.duration
      ? Math.round((v.currentTime / v.duration) * 1000)
      : 0;
  updateContext();
}
function pause() {
  sides.forEach((s) => video(s).pause());
  $("play").textContent = "▶";
  $("play").setAttribute("aria-label", "Play both videos");
}
function seek(t) {
  let targets = $("sync").checked ? sides : [active];
  targets.forEach((s) => {
    let v = video(s);
    if (v.getAttribute("src")) seekSide(s, t);
  });
  drawCircles();
  updateTime();
}
function bounds(side) {
  let v = video(side),
    c = $(side + "Canvas"),
    w = c.clientWidth,
    h = c.clientHeight,
    ratio = v.videoWidth / v.videoHeight || w / h;
  let rw = Math.min(w, h * ratio),
    rh = rw / ratio;
  return { x: (w - rw) / 2, y: (h - rh) / 2, w: rw, h: rh };
}
function drawCircles() {
  sides.forEach((side) => {
    let c = $(side + "Canvas"),
      ctx = c.getContext("2d"),
      w = c.clientWidth,
      h = c.clientHeight;
    c.width = w * devicePixelRatio;
    c.height = h * devicePixelRatio;
    ctx.scale(devicePixelRatio, devicePixelRatio);
    if (circleAtFrame() && side === active) {
      let b = bounds(side);
      ctx.strokeStyle = "#c7f36b";
      ctx.lineWidth = 3;
      ctx.save();
      ctx.beginPath();
      ctx.rect(b.x, b.y, b.w, b.h);
      ctx.clip();
      ctx.beginPath();
      ctx.arc(
        b.x + circle[0] * b.w,
        b.y + circle[1] * b.h,
        circle[2] * b.w,
        0,
        Math.PI * 2,
      );
      ctx.stroke();
      ctx.restore();
    }
  });
}
function point(event, side) {
  let rect = event.currentTarget.getBoundingClientRect(),
    b = bounds(side);
  return {
    x: Math.max(0, Math.min(b.w, event.clientX - rect.left - b.x)),
    y: Math.max(0, Math.min(b.h, event.clientY - rect.top - b.y)),
    b,
  };
}
sides.forEach((side) => {
  let v = video(side),
    c = $(side + "Canvas");
  select(side).onchange = () => {
    pause();
    setActive(side);
    circle = null;
    circleFrame = null;
    setVideo(side, select(side).value);
    renderChanges();
    updateContext();
    drawCircles();
  };
  v.addEventListener("click", () => {
    setActive(side);
    renderChanges();
    updateContext();
    drawCircles();
  });
  v.addEventListener("timeupdate", () => {
    if (side === active) {
      const other = video(side === "left" ? "right" : "left");
      if (
        $("sync").checked &&
        !v.paused &&
        !other.paused &&
        !other.seeking &&
        Math.abs(other.currentTime - v.currentTime) > 0.15
      ) {
        other.currentTime = Math.min(other.duration, v.currentTime);
      }
      updateTime();
      drawCircles();
    }
  });
  v.addEventListener("loadedmetadata", () => {
    if (pendingSeek[side] != null) seekSide(side, pendingSeek[side]);
    updateTime();
    drawCircles();
  });
  v.addEventListener("ended", pause);
  c.addEventListener("pointerdown", (e) => {
    let p = point(e, side);
    drawing = p;
    c.setPointerCapture(e.pointerId);
    circle = [p.x / p.b.w, p.y / p.b.h, 0];
    circleFrame = {
      side,
      version: String(selected(side)?.id),
      time: v.currentTime,
    };
    drawCircles();
  });
  c.addEventListener("pointermove", (e) => {
    if (!drawing) return;
    let p = point(e, side);
    circle = [
      drawing.x / drawing.b.w,
      drawing.y / drawing.b.h,
      Math.min(1, Math.hypot(p.x - drawing.x, p.y - drawing.y) / drawing.b.w),
    ];
    drawCircles();
  });
  c.addEventListener("pointerup", () => {
    drawing = null;
    c.classList.remove("drawing");
    if (circle && circle[2] < 0.005) circle = null;
    updateContext();
  });
});
document.querySelectorAll(".mark").forEach(
  (b) =>
    (b.onclick = () => {
      setActive(b.dataset.side);
      pause();
      circle = null;
      document
        .querySelectorAll("canvas")
        .forEach((c) => c.classList.remove("drawing"));
      $(active + "Canvas").classList.add("drawing");
      renderChanges();
      updateContext();
      toast("Drag on the frame to draw a circle.");
    }),
);
$("sync").onchange = () => {
  pause();
  if ($("sync").checked) seek(video(active).currentTime);
};
$("play").onclick = async () => {
  if (!video(active).paused) {
    pause();
    return;
  }
  let targets = $("sync").checked ? sides : [active];
  if ($("sync").checked) {
    let t = video(active).currentTime;
    targets.forEach((s) => {
      if (video(s).src)
        video(s).currentTime = Math.min(
          t,
          Number.isFinite(video(s).duration) ? video(s).duration : t,
        );
    });
  }
  try {
    await Promise.all(
      targets
        .filter((s) => video(s).getAttribute("src"))
        .map((s) => video(s).play()),
    );
    $("play").textContent = "Ⅱ";
    $("play").setAttribute("aria-label", "Pause both videos");
  } catch (e) {
    pause();
    toast("Playback could not start. Check the video files.");
  }
};
$("back").onclick = () => seek(video(active).currentTime - 5);
$("forward").onclick = () => seek(video(active).currentTime + 5);
$("scrub").oninput = (e) =>
  seek((Number(e.target.value) / 1000) * (video(active).duration || 0));
$("addNote").onclick = () => {
  let text = $("noteText").value.trim(),
    v = selected(active);
  if (!v || !text) {
    toast("Choose a version and write a note.");
    return;
  }
  pause();
  drafts.push({
    version: v.id,
    time: video(active).currentTime,
    text,
    circle: circleAtFrame() ? [...circle] : null,
  });
  $("noteText").value = "";
  circle = null;
  drawCircles();
  updateContext();
  renderDrafts();
};
$("submitNotes").onclick = async () => {
  if (!drafts.length) return;
  $("submitNotes").disabled = true;
  try {
    await request("/notes", { notes: drafts });
    drafts = [];
    await refresh();
    toast("Notes submitted.");
  } catch (e) {
    toast(`Could not submit notes: ${e.message}`);
    renderDrafts();
  }
};
$("restore").onclick = async () => {
  let v = selected(active);
  if (!v) return;
  if (!confirm(`Restore ${v.label || `version ${v.id}`}?`)) return;
  try {
    const updated = await request("/restore", { version: v.id });
    state = updated;
    render(true);
    const restored = state.versions.at(-1);
    if (restored) {
      select(active).value = restored.id;
      setVideo(active, restored.id);
      renderChanges();
      updateTime();
    }
    toast("Version restored and selected.");
  } catch (e) {
    toast(`Could not restore: ${e.message}`);
  }
};
$("refresh").onclick = refresh;
window.addEventListener("resize", drawCircles);
refresh().then(() => {
  const params = new URLSearchParams(location.search);
  if (params.has("latest") && selected("right")) {
    if (params.has("revision") && version(params.get("revision"))) {
      const id = Number(params.get("revision"));
      select("right").value = id;
      setVideo("right", id);
      select("left").value = Math.max(1, id - 1);
      setVideo("left", select("left").value);
    }
    setActive("right");
    renderChanges();
    const at = Number(params.get("at"));
    if (Number.isFinite(at) && at > 0) seek(at);
    updateTime();
  }
});
setInterval(refresh, 5000);
