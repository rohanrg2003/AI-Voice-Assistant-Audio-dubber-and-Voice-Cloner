const $ = (id) => document.getElementById(id);
const fmt = (s) => `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, "0")}`;
let status = null;

function say(el, text, isError = false) {
  el.textContent = text;
  el.classList.toggle("err", isError);
}

async function api(path, options = {}) {
  const res = await fetch(path, options);
  if (!res.ok) {
    let msg = res.statusText;
    try { msg = (await res.json()).detail || msg; } catch {}
    throw new Error(msg);
  }
  return res;
}
const postJson = (path, body) =>
  api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

// ------------------------------------------------------------------ load

async function load() {
  status = await (await api("/api/status")).json();
  const split = status.split;
  $("sourceInfo").textContent = split
    ? `Using: ${split.source} (${fmt(split.duration)} long)`
    : "Using the voice note in data/raw (voice_note.*), or choose one.";
  if (split) renderSpeakers(split);
  renderVoice();
  const form = $("profileForm");
  for (const [k, v] of Object.entries(status.profile || {})) if (form.elements[k]) form.elements[k].value = v;
}

// ------------------------------------------------------------------ 1. split

$("fileInput").addEventListener("change", () => {
  const f = $("fileInput").files[0];
  if (f) $("sourceInfo").textContent = `Selected: ${f.name}`;
});

$("splitBtn").addEventListener("click", async () => {
  const btn = $("splitBtn"), out = $("splitStatus");
  const form = new FormData();
  const f = $("fileInput").files[0];
  if (f) form.append("file", f); else form.append("use_existing", "true");
  form.append("n_speakers", $("nSpeakers").value);
  btn.disabled = true;
  say(out, "Splitting voices… (about 30 seconds)");
  try {
    const split = await (await api("/api/split", { method: "POST", body: form })).json();
    say(out, `Done: found ${split.speakers.length} voices. Listen below.`);
    $("sourceInfo").textContent = `Using: ${split.source} (${fmt(split.duration)} long)`;
    renderSpeakers(split);
    $("step2").scrollIntoView({ behavior: "smooth" });
  } catch (e) {
    say(out, `Couldn't split: ${e.message}`, true);
  } finally {
    btn.disabled = false;
  }
});

// ------------------------------------------------------------------ 2. choose

function renderSpeakers(split) {
  $("step2").hidden = false;
  const chosen = status?.voice?.speaker;
  const box = $("speakers");
  box.innerHTML = "";
  for (const spk of split.speakers) {
    const card = document.createElement("article");
    card.className = "speaker" + (spk.id === chosen ? " chosen" : "");
    card.innerHTML = `
      <h3>Speaker ${spk.id}${spk.id === chosen ? " · ಅಮ್ಮ ✓" : ""}</h3>
      <p class="meta">talks for ${fmt(spk.seconds)} in ${spk.turns} turns</p>
      <p class="label">Everything this person says</p>
      <audio controls preload="none" src="${spk.url}"></audio>
      <p class="label">Short clean clips</p>`;
    spk.clips.forEach((c, i) => {
      const row = document.createElement("div");
      row.className = "clip";
      row.innerHTML = `<audio controls preload="none" src="${c.url}"></audio>`;
      const btn = document.createElement("button");
      btn.textContent = "This is Amma";
      btn.addEventListener("click", () => choose(spk.id, i, btn));
      row.append(btn);
      card.append(row);
    });
    if (!spk.clips.length) card.insertAdjacentHTML("beforeend", '<p class="meta">No clean clip long enough.</p>');
    box.append(card);
  }
  // only one audio plays at a time
  box.querySelectorAll("audio").forEach((a) =>
    a.addEventListener("play", () => box.querySelectorAll("audio").forEach((o) => o !== a && o.pause())));
}

async function choose(speaker, clip, btn) {
  const out = $("chooseStatus");
  document.querySelectorAll(".clip button").forEach((b) => (b.disabled = true));
  const enhance = $("enhanceBox").checked;
  say(out, enhance ? "Saving Amma's voice and making the clearer version… (about a minute)" : "Saving Amma's voice…");
  try {
    await postJson("/api/voice/choose", { speaker, clip, enhance });
    status = await (await api("/api/status")).json();
    say(out, "Saved. Listen to her in step 3.");
    renderSpeakers(status.split);
    renderVoice();
    $("step3").scrollIntoView({ behavior: "smooth" });
  } catch (e) {
    say(out, `Couldn't save: ${e.message}`, true);
  } finally {
    document.querySelectorAll(".clip button").forEach((b) => (b.disabled = false));
  }
}

// ------------------------------------------------------------------ 3. voice

function renderVoice() {
  const v = status?.voice;
  $("step3").hidden = !v;
  if (!v) return;
  $("voiceInfo").textContent =
    `Amma's voice comes from Speaker ${v.speaker}, ${v.clip.start.toFixed(1)}s to ${v.clip.end.toFixed(1)}s of the recording.`;
  document.querySelectorAll(".variant").forEach((b) => {
    b.classList.toggle("active", b.dataset.variant === v.variant);
    b.disabled = b.dataset.variant === "enhanced" && !v.has_enhanced;
  });
  $("refText").value = v.ref_text || "";
  $("refAudio").src = `/voices/amma/ref_plain.wav?t=${v.created}`;
}

document.querySelectorAll(".variant").forEach((b) =>
  b.addEventListener("click", async () => {
    try {
      await postJson("/api/voice/update", { variant: b.dataset.variant });
      status = await (await api("/api/status")).json();
      renderVoice();
      $("previewBtn").click();
    } catch (e) {
      say($("previewStatus"), e.message, true);
    }
  }));

let previewAudio;
$("previewBtn").addEventListener("click", async () => {
  const btn = $("previewBtn"), out = $("previewStatus");
  btn.disabled = true;
  say(out, "Amma is speaking…");
  try {
    const res = await postJson("/api/voice/preview", { text: $("previewText").value });
    const url = URL.createObjectURL(await res.blob());
    previewAudio?.pause();
    previewAudio = new Audio(url);
    await previewAudio.play();
    say(out, "");
  } catch (e) {
    say(out, e.message, true);
  } finally {
    btn.disabled = false;
  }
});

$("refSave").addEventListener("click", async () => {
  try {
    await postJson("/api/voice/update", { ref_text: $("refText").value });
    say($("previewStatus"), "Saved the words. Listen again to compare.");
  } catch (e) {
    say($("previewStatus"), e.message, true);
  }
});

// ------------------------------------------------------------------ 4. profile

$("profileForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const data = Object.fromEntries(new FormData(e.target));
  try {
    await postJson("/api/profile", data);
    say($("profileStatus"), "Saved ✓");
  } catch (err) {
    say($("profileStatus"), err.message, true);
  }
});

load().catch((e) => say($("splitStatus"), e.message, true));
