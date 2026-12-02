// Ink Mountain Studio dashboard – vanilla JS, no build step.
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const fmt = n => Number(n || 0).toLocaleString("vi-VN");
async function api(path, opts = {}) {
  const o = { ...opts };
  if (o.body && typeof o.body !== "string") { o.body = JSON.stringify(o.body); o.headers = { "Content-Type": "application/json" }; }
  const r = await fetch(path, o);
  if (!r.ok) { let m = r.statusText; try { m = (await r.json()).detail || m; } catch {} throw new Error(m); }
  return r.headers.get("content-type")?.includes("json") ? r.json() : r;
}
const toast = m => alert(m);
let STATE = { overview: null, slug: null, ep: null, epData: null, epTab: "scenes", lang: "vi" };
const STEPS = ["script", "images", "voice", "render", "marketing", "thumbnail", "published"];
const STEP_VI = { script: "Kịch bản", images: "Ảnh", voice: "Giọng", render: "Video", marketing: "SEO", thumbnail: "Thumb", published: "Đã đăng" };

// ------------------------------------------------------------------ routing
function show(view) {
  $$("#nav a").forEach(a => a.classList.toggle("on", a.dataset.view === view));
  const tpl = $(`#tpl-${view}`);
  $("#main").innerHTML = "";
  if (tpl) $("#main").append(tpl.content.cloneNode(true));
  ({ overview: renderOverview, series: renderSeries, episode: renderEpisode, marketing: renderMarketing,
     calendar: renderCalendar, channels: renderChannels, settings: renderSettings, guide: renderGuide })[view]?.();
  location.hash = view;
}
$$("[data-view]").forEach(a => a.onclick = () => show(a.dataset.view));

// --------------------------------------------------------------------- jobs
let watching = null;
function toggleJobs() { $("#jobs").classList.toggle("collapsed"); }
async function pollJobs() {
  try {
    const jobs = await api("/api/jobs");
    const running = jobs.filter(j => j.status === "running" || j.status === "queued").length;
    $("#jobcount").innerHTML = running ? `<span class="badge hot">${running} đang chạy</span>` : "";
    $("#joblist").innerHTML = jobs.slice(0, 12).map(j =>
      `<li onclick="watchJob('${j.id}')"><span class="st ${j.status === "queued" ? "" : j.status}"></span>${esc(j.name)} <span class="muted small">${j.created}</span></li>`).join("");
    if (!watching && jobs[0]) watching = jobs[0].id;
    if (watching) {
      const j = await api(`/api/jobs/${watching}`);
      const el = $("#joblog"); const atBottom = el.scrollTop + el.clientHeight >= el.scrollHeight - 20;
      el.textContent = j.log.join("\n") || "(đang chờ…)";
      if (atBottom) el.scrollTop = el.scrollHeight;
      if (j.status !== STATE._lastStatus && STATE._lastStatus === "running" && STATE.ep) refreshEpisodeSoft();
      STATE._lastStatus = j.status;
    }
  } catch {}
}
function watchJob(id) { watching = id; pollJobs(); }
async function runJob(url, body) {
  try {
    const { job } = await api(url, { method: "POST", body });
    watching = job; $("#jobs").classList.remove("collapsed"); pollJobs();
  } catch (e) { toast(e.message); }
}
setInterval(pollJobs, 2000);

// ----------------------------------------------------------------- overview
async function loadOverview() { STATE.overview = await api("/api/overview"); renderEnv(); return STATE.overview; }
function renderEnv() {
  const e = STATE.overview.env;
  const missing = ["GEMINI_API_KEY", "ANTHROPIC_API_KEY"].filter(k => !e.keys[k]).length;
  $("#keybadge").innerHTML = missing ? `<span class="badge hot">${missing}</span>` : "";
  $("#envbox").innerHTML = Object.entries(e.keys).map(([k, v]) =>
    `<div class="k"><span>${k.replace("_API_KEY", "")}</span><span>${v ? "✅" : "—"}</span></div>`).join("") +
    `<div class="k"><span>Ảnh</span><span>${e.image_provider}</span></div><div class="k"><span>Model</span><span>${e.claude_model}</span></div>`;
}
async function renderOverview() {
  const o = await loadOverview();
  const eps = o.episodes;
  const cnt = (step, lang) => eps.filter(e => e.status[`${step}:${lang}`] === "done").length;
  $("#kpis").innerHTML = [
    ["Series", o.series.length], ["Tập có kịch bản", eps.length],
    ["Video VN xong", cnt("render", "vi")], ["Video EN xong", cnt("render", "en")],
    ["Đã đăng VN", cnt("published", "vi")], ["Đã đăng EN", cnt("published", "en")],
  ].map(([l, v]) => `<div class="kpi"><span>${l}</span><b>${v}</b></div>`).join("");
  const w = [];
  if (!o.env.keys.ANTHROPIC_API_KEY) w.push("Chưa có <b>ANTHROPIC_API_KEY</b>: tạo series/kịch bản/SEO tự động từ dashboard sẽ không chạy. Bạn vẫn có thể nhờ Claude Code viết kịch bản trực tiếp (xem Cẩm nang).");
  if (o.env.image_provider === "placeholder") w.push("Đang dùng <b>ảnh mẫu (placeholder)</b>. Đặt IMAGE_PROVIDER=gemini hoặc openai + API key trong .env để tạo ảnh thật.");
  if (!o.env.keys.YOUTUBE_API_KEY) w.push("Chưa có <b>YOUTUBE_API_KEY</b>: các công cụ theo dõi kênh/đối thủ bị tắt (gợi ý từ khoá vẫn dùng được).");
  $("#warnings").innerHTML = w.map(x => `<div class="warn">${x}</div>`).join("");

  let stats = [];
  if (o.env.keys.YOUTUBE_API_KEY) try { stats = await api("/api/tools/channels"); } catch {}
  $("#channelcards").innerHTML = Object.values(o.channels).map(c => {
    const s = stats.find(x => x.id === c.youtube_channel_id) || {};
    const subs = s.subs ?? c.manual_subs ?? 0, hours = c.watch_hours ?? 0;
    return `<div class="card"><div class="row between"><h3 style="margin:0">${esc(c.name)}</h3><span class="badge">${esc(c.market)}</span></div>
      <p class="muted small">${c.youtube_channel_id ? "ID " + esc(c.youtube_channel_id) : "Chưa gắn Channel ID (tab Kênh)"} · giọng ${esc(c.voice.edge_voice)}</p>
      <div class="small">Người đăng ký: <b>${fmt(subs)}</b> / 1.000</div><div class="progress"><i style="width:${Math.min(100, subs / 10)}%"></i></div>
      <div class="small">Giờ xem công khai 12 tháng: <b>${fmt(hours)}</b> / 4.000 <span class="muted">(nhập tay ở tab Kênh)</span></div><div class="progress"><i style="width:${Math.min(100, hours / 40)}%"></i></div>
      ${s.views != null ? `<div class="small muted">Tổng view ${fmt(s.views)} · ${fmt(s.videos)} video</div>` : ""}</div>`;
  }).join("");

  const head = `<tr><th>Series</th><th>Tập</th>${STEPS.map(s => `<th>${STEP_VI[s]}</th>`).join("")}<th></th></tr>`;
  $("#board").innerHTML = head + (eps.map(e => `<tr><td>${esc(e.series)}</td><td><b>${e.ep}</b> · ${esc(e.title_vi)}</td>
    ${STEPS.map(s => `<td>${s === "script" || s === "images" ? dot(e.status[`${s}:all`]) : `${dot(e.status[`${s}:vi`], "VN")} ${dot(e.status[`${s}:en`], "EN")}`}</td>`).join("")}
    <td><a onclick="openEpisode('${e.slug}',${e.ep})">Mở →</a></td></tr>`).join("") || `<tr><td colspan="9" class="muted">Chưa có tập nào.</td></tr>`);
}
const dot = (v, t = "") => `<span class="st ${v}" title="${t} ${v}"></span>`;

// ------------------------------------------------------------------- series
async function renderSeries() {
  const o = await loadOverview();
  const lib = await api("/api/tropes");
  $("#ns-genre").innerHTML = lib.genres.map(g => `<option>${esc(g)}</option>`).join("");
  $("#ns-tropes").innerHTML = lib.tropes.map(t => `<span class="chip" data-id="${t.id}" title="${esc(t.note)}">${esc(t.vi)}</span>`).join("");
  $$("#ns-tropes .chip").forEach(c => c.onclick = () => c.classList.toggle("on"));
  $("#serieslist").innerHTML = o.series.map(s => `<div class="card series-card" onclick="openSeries('${s.slug}')">
    <b>${esc(s.title_vi)}</b><div class="muted small">${esc(s.title_en)}</div><div class="small" style="margin-top:8px">${esc(s.genre)} · ${s.episodes} tập</div></div>`).join("")
    || `<p class="muted">Chưa có series.</p>`;
  if (STATE.slug) openSeries(STATE.slug);
}
function showNewSeries() { $("#newseries").hidden = !$("#newseries").hidden; }
function createSeries() {
  runJob("/api/series", { genre: $("#ns-genre").value, arcs: +$("#ns-arcs").value, brief: $("#ns-brief").value,
    inspirations: $("#ns-insp").value, tropes: $$("#ns-tropes .chip.on").map(c => c.dataset.id) });
  $("#newseries").hidden = true;
}
async function openSeries(slug) {
  STATE.slug = slug;
  const b = await api(`/api/series/${slug}`);
  const next = (b.episodes.at(-1)?.ep || 0) + 1;
  $("#seriesdetail").innerHTML = `<div class="card">
    <h2 style="margin-top:0">${esc(b.title_vi)} <span class="muted small">/ ${esc(b.title_en)}</span></h2>
    <p>${esc(b.logline_vi)}</p><p class="muted small">${esc(b.originality_notes)}</p>
    <div class="chips">${b.tropes.map(t => `<span class="chip">${esc(t)}</span>`).join("")}</div>
    <h3>Tập</h3>
    <table><tr><th>#</th><th>Tiêu đề</th><th>Cảnh</th><th>Tiến độ</th><th></th></tr>
    ${b.episodes.map(e => `<tr><td>${e.ep}</td><td>${esc(e.title_vi)}<div class="muted small">${esc(e.title_en)}</div></td><td>${e.scenes}</td>
      <td>${STEPS.map(s => dot(e.status[`${s}:all`] !== "todo" ? e.status[`${s}:all`] : (e.status[`${s}:vi`] === "done" && e.status[`${s}:en`] === "done" ? "done" : e.status[`${s}:vi`]))).join(" ")}</td>
      <td><a onclick="openEpisode('${slug}',${e.ep})">Phòng dựng →</a></td></tr>`).join("")}</table>
    <div class="row" style="margin-top:12px">
      <b>Tập mới #${next}</b><input id="ne-min" type="number" value="15" style="width:70px"> phút
      <input id="ne-dir" placeholder="Định hướng thêm cho tập này (tuỳ chọn)" style="flex:1">
      <button class="primary" onclick="newEpisode('${slug}',${next},false)">Viết kịch bản</button>
      <button onclick="newEpisode('${slug}',${next},true)" title="Kịch bản → ảnh → giọng → video → SEO → thumbnail, cả 2 kênh">Sản xuất trọn gói</button>
    </div></div>
    <h3>Nhân vật <button class="sm" onclick="runJob('/api/series/${slug}/ep/1/run',{step:'charrefs',force:false})">Tạo ảnh tham chiếu nhân vật</button></h3>
    <p class="muted small">Ảnh tham chiếu được gửi kèm mỗi lần tạo ảnh cảnh để giữ khuôn mặt/trang phục nhất quán. Hãy duyệt kỹ – nếu chưa ưng, sửa visual_dna rồi tạo lại.</p>
    <div class="grid2">${b.characters.map(c => `<div class="card char">${b.character_refs[c.id] ? `<img src="${b.character_refs[c.id]}">` : `<div class="noimg muted small">chưa có ảnh</div>`}
      <div><b>${esc(c.name_vi)}</b> <span class="muted">/ ${esc(c.name_en)} · ${esc(c.role)}</span><div class="small">${esc(c.personality)}</div>
      <div class="small muted" style="margin-top:6px">${esc(c.visual_dna)}</div></div></div>`).join("")}</div>
    <h3>Hệ thống cảnh giới</h3><div class="chips">${b.power_system.map(p => `<span class="chip" title="${esc(p.description)}">${esc(p.name_vi)}</span>`).join("")}</div>
    <h3>Arc</h3>${b.arcs.map(a => `<div class="card"><b>Arc ${a.arc_no}: ${esc(a.title_vi)}</b> <span class="muted">(${a.episodes} tập)</span><div class="small">${esc(a.summary)}</div></div>`).join("")}`;
}
function newEpisode(slug, ep, full) {
  runJob(`/api/series/${slug}/ep/${ep}/run`, { step: full ? "produce" : "script", minutes: +$("#ne-min").value, direction: $("#ne-dir").value });
}

// ------------------------------------------------------------------ episode
function openEpisode(slug, ep) {
  STATE.slug = slug; STATE.ep = ep;
  localStorage.setItem("lastEpisode", JSON.stringify({ slug, ep }));
  show("episode");
}
async function pickEpisode() {
  // no episode chosen yet → last one opened, else the newest episode in the studio
  try { const last = JSON.parse(localStorage.getItem("lastEpisode") || "null"); if (last) return last; } catch {}
  const o = STATE.overview || await loadOverview();
  const e = o.episodes.at(-1);
  return e ? { slug: e.slug, ep: e.ep } : null;
}
async function refreshEpisodeSoft() { if (location.hash === "#episode") renderEpisode(true); }
async function renderEpisode(soft) {
  if (!STATE.slug || !STATE.ep) {
    const p = await pickEpisode();
    if (!p) { toast("Chưa có tập nào. Hãy tạo series và viết tập đầu tiên."); return show("series"); }
    STATE.slug = p.slug; STATE.ep = p.ep;
  }
  const { slug, ep } = STATE;
  const scroll = window.scrollY;
  const d = STATE.epData = await api(`/api/series/${slug}/ep/${ep}`);
  const st = d.status, L = STATE.lang;
  const run = (step, extra = {}) => `runJob('/api/series/${slug}/ep/${ep}/run',${esc(JSON.stringify({ step, lang: L, ...extra }))})`;
  $("#main").innerHTML = `
    <div class="row between"><div><a onclick="show('series')">← ${esc(slug)}</a><h1>Tập ${ep}: ${esc(d.title_vi)}</h1>
      <div class="muted">${esc(d.title_en)} · ${d.scenes.length} cảnh</div></div>
      <div class="tabs" style="border:0">${["vi", "en"].map(l => `<a class="${l === L ? "on" : ""}" onclick="STATE.lang='${l}';renderEpisode()">${l === "vi" ? "Kênh VN" : "Kênh EN"}</a>`).join("")}</div></div>
    <div class="card"><div class="row">
      ${btn("images", "1. Tạo ảnh", run("images"), st["images:all"])}
      ${btn("voice", "2. Giọng đọc " + L.toUpperCase(), run("voice"), st[`voice:${L}`])}
      ${btn("render", "3. Dựng video " + L.toUpperCase(), run("render"), st[`render:${L}`])}
      ${btn("marketing", "4. SEO pack " + L.toUpperCase(), run("marketing"), st[`marketing:${L}`])}
      ${btn("thumbnail", "5. Thumbnail", run("thumbnail"), st[`thumbnail:${L}`])}
      <button onclick="${run("thumb_art")}" title="Tạo riêng một ảnh kịch tính cho thumbnail từ thumbnail_prompt">Ảnh thumb riêng</button>
      <button onclick="${run("shorts")}">Dựng 3 Shorts</button>
      <button onclick="${run("produce")}">Chạy tất cả (2 kênh)</button>
    </div><p class="muted small" style="margin:8px 0 0">Ảnh dùng chung cho cả 2 kênh; giọng đọc, video, SEO làm riêng từng ngôn ngữ. Bước đã xong sẽ bỏ qua phần có sẵn – chỉ tạo lại phần thiếu.</p></div>
    <div class="tabs" id="eptabs">${[["scenes", "Phân cảnh"], ["output", "Video & Thumbnail"], ["seo", "SEO & Đăng tải"]].map(([k, v]) => `<a data-k="${k}" class="${STATE.epTab === k ? "on" : ""}">${v}</a>`).join("")}</div>
    <div id="eptab"></div>`;
  $$("#eptabs a").forEach(a => a.onclick = () => { STATE.epTab = a.dataset.k; renderEpisode(); });
  ({ scenes: tabScenes, output: tabOutput, seo: tabSeo })[STATE.epTab](d);
  if (soft) window.scrollTo(0, scroll);
}
const btn = (k, label, onclick, status) => `<button onclick="${onclick}"><span class="st ${status}"></span> ${label}</button>`;

function tabScenes(d) {
  const L = STATE.lang;
  const shots = ["establishing", "wide", "medium", "closeup", "extreme_closeup", "action", "pov", "insert"];
  const motions = ["auto", "zoom_in", "zoom_out", "pan_left", "pan_right", "pan_up", "pan_down"];
  const opt = (arr, v) => arr.map(x => `<option ${x === v ? "selected" : ""}>${x}</option>`).join("");
  $("#eptab").innerHTML = d.scenes.map(s => `<div class="scene" id="sc${s.no}">
    <div>${s.image ? `<img src="${s.image}" loading="lazy">` : `<div class="noimg">chưa có ảnh</div>`}
      <div class="row" style="margin-top:6px"><b>#${s.no}</b>
        <button class="sm" onclick="regenImage(${s.no})">Tạo lại ảnh</button>
        ${s.audio[L] ? `<audio controls src="${s.audio[L]}" style="height:28px;width:170px"></audio>` : `<span class="muted small">chưa có giọng</span>`}</div></div>
    <div>
      <label>Lời dẫn VN<textarea rows="2" data-f="narration_vi">${esc(s.narration_vi)}</textarea></label>
      <label>Lời dẫn EN<textarea rows="2" data-f="narration_en">${esc(s.narration_en)}</textarea></label>
      <label>Prompt ảnh (EN)<textarea rows="2" data-f="image_prompt">${esc(s.image_prompt)}</textarea></label>
      <div class="row"><select data-f="shot">${opt(shots, s.shot)}</select><select data-f="motion">${opt(motions, s.motion)}</select>
        <input data-f="mood" value="${esc(s.mood)}" style="width:110px"><input data-f="characters" value="${esc(s.characters.join(","))}" title="id nhân vật, cách nhau dấu phẩy" style="width:160px">
        <button class="sm primary" onclick="saveScene(${s.no})">Lưu</button></div>
    </div></div>`).join("");
}
async function saveScene(no) {
  const el = $(`#sc${no}`), data = {};
  $$("[data-f]", el).forEach(i => data[i.dataset.f] = i.dataset.f === "characters" ? i.value.split(",").map(x => x.trim()).filter(Boolean) : i.value);
  try { await api(`/api/series/${STATE.slug}/ep/${STATE.ep}/scene/${no}`, { method: "PUT", body: data }); el.style.borderColor = "var(--green)"; }
  catch (e) { toast(e.message); }
}
function regenImage(no) { runJob(`/api/series/${STATE.slug}/ep/${STATE.ep}/run`, { step: "images", scenes: [no], force: true }); }

function tabOutput(d) {
  const L = STATE.lang, outs = d.outputs;
  const vids = outs.filter(o => o.name.endsWith(".mp4") && o.name.includes(L));
  const thumbs = outs.filter(o => o.name.startsWith(`thumb_${L}`));
  const srt = outs.find(o => o.name === `${L}.srt`);
  $("#eptab").innerHTML = `<div class="grid2">${vids.map(v => `<div class="card"><b>${v.name}</b><video controls preload="metadata" src="${v.url}"></video>
    <a href="${v.url}" download>Tải về</a></div>`).join("") || `<p class="muted">Chưa có video ${L.toUpperCase()}.</p>`}</div>
    ${srt ? `<p><a href="${srt.url}" download>Tải phụ đề ${L}.srt</a> <span class="muted small">– tải lên YouTube làm CC để YouTube tự dịch sang nhiều ngôn ngữ</span></p>` : ""}
    <h3>Thumbnail (A/B test 3 mẫu bằng "Test & Compare" trong YouTube Studio)</h3>
    <div class="thumbs">${thumbs.map(t => `<a href="${t.url}" download><img src="${t.url}"></a>`).join("") || `<span class="muted">Chưa có.</span>`}</div>`;
}

async function tabSeo(d) {
  const L = STATE.lang, m = d.marketing[L];
  if (!m) { $("#eptab").innerHTML = `<p class="muted">Chưa có SEO pack cho ${L.toUpperCase()} – bấm "4. SEO pack".</p>`; return; }
  let sh = null; try { sh = await api(`/api/series/${STATE.slug}/ep/${STATE.ep}/sheet/${L}`); } catch {}
  const pub = d.publish[L] || {};
  const box = (t, v) => `<h3>${t}</h3><div class="copy"><pre class="box">${esc(v)}</pre><button class="sm" onclick="copyText(this)">Copy</button></div>`;
  $("#eptab").innerHTML = `<div class="grid2"><div>
    <h3>Tiêu đề (chọn 1, giữ các cái còn lại để đổi nếu CTR thấp sau 48h)</h3>
    ${m.titles.map(t => `<div class="copy card" style="padding:10px 70px 10px 12px">${esc(t)} <span class="muted small">(${t.length})</span><button class="sm" onclick="copyText(this)">Copy</button></div>`).join("")}
    ${box("Mô tả (đã có chương + timestamp)", sh?.description || m.description)}
    ${box("Tags", m.tags.join(", "))}
    ${box("Bình luận ghim", m.pinned_comment)}${box("Community post", m.community_post)}
    </div><div>
    <h3>Checklist trước khi đăng</h3><div class="card">${(sh?.checklist || []).map(c => `<label class="inline" style="display:flex;margin:6px 0"><input type="checkbox"> ${esc(c)}</label>`).join("")}</div>
    <h3>Kế hoạch Shorts</h3>${m.shorts.map(s => `<div class="card small"><b>Cảnh ${s.scene_from}–${s.scene_to}</b> · Hook: ${esc(s.hook)}<div class="muted">${esc(s.caption)}</div></div>`).join("")}
    <h3>Đánh dấu đã đăng</h3><div class="card">
      <label>Link video<input id="pub-url" value="${esc(pub.url || "")}" placeholder="https://youtu.be/..."></label>
      <label>Ngày đăng<input id="pub-date" type="date" value="${esc(pub.date || new Date().toISOString().slice(0, 10))}"></label>
      <label>Tiêu đề đã dùng<input id="pub-title" value="${esc(pub.title || m.titles[0])}"></label>
      <button class="primary" onclick="markPublished()">Lưu</button></div>
    </div></div>`;
}
function copyText(b) { const t = b.parentElement.querySelector("pre")?.innerText ?? b.parentElement.childNodes[0].textContent.trim(); navigator.clipboard.writeText(t); b.textContent = "✓"; setTimeout(() => b.textContent = "Copy", 1200); }
async function markPublished() {
  await api(`/api/series/${STATE.slug}/ep/${STATE.ep}/publish`, { method: "POST", body: { lang: STATE.lang, url: $("#pub-url").value, date: $("#pub-date").value, title: $("#pub-title").value } });
  toast("Đã lưu"); renderEpisode();
}

// ---------------------------------------------------------------- marketing
async function renderMarketing() {
  const o = STATE.overview || await loadOverview();
  $$("#mk-tabs a").forEach(a => a.onclick = () => { $$("#mk-tabs a").forEach(x => x.classList.toggle("on", x === a)); $$(".mk").forEach(m => m.hidden = m.dataset.t !== a.dataset.t); });
  const seeds = Object.values(o.channels).flatMap(c => c.keywords_seed.map(k => [k, c.language]));
  $("#kw-seeds").innerHTML = seeds.map(([k, l]) => `<span class="chip" onclick="$('#kw-q').value='${esc(k)}';$('#kw-lang').value='${l}';kwSearch()">${esc(k)}</span>`).join("");
  $("#cp-ch").innerHTML = Object.values(o.channels).map(c => `<option value="${c.id}">${esc(c.name)}</option>`).join("");
  $("#cp-ch").onchange = renderCompList; renderCompList();
  ["#tp-text", "#tp-title"].forEach(s => $(s).oninput = phonePrev); phonePrev();
  renderRevenue();
}
async function kwSearch() {
  $("#kw-out").innerHTML = `<p class="muted">Đang tải…</p>`;
  try {
    const r = await api(`/api/tools/suggest?q=${encodeURIComponent($("#kw-q").value)}&lang=${$("#kw-lang").value}&expand=${$("#kw-expand").checked}`);
    $("#kw-out").innerHTML = Object.entries(r).filter(([, v]) => v.length).map(([k, v]) => `<div><b class="small muted">${esc(k)}</b><ul>${v.map(x => `<li onclick="navigator.clipboard.writeText('${esc(x)}')">${esc(x)}</li>`).join("")}</ul></div>`).join("");
  } catch (e) { $("#kw-out").innerHTML = `<p class="warn">${esc(e.message)}</p>`; }
}
async function genTitles() {
  $("#tt-out").innerHTML = `<p class="muted">Claude đang nghĩ…</p>`;
  try {
    const r = await api("/api/tools/titles", { method: "POST", body: { topic: $("#tt-topic").value, lang: $("#tt-lang").value } });
    $("#tt-out").innerHTML = `<div class="grid2"><div><h3>Tiêu đề</h3><ol>${r.titles.map(t => `<li>${esc(t)} <span class="muted small">(${t.length})</span></li>`).join("")}</ol></div>
      <div><h3>Chữ thumbnail</h3><div class="chips">${r.thumbnail_texts.map(t => `<span class="chip" onclick="$('#tp-text').value='${esc(t)}';phonePrev()">${esc(t)}</span>`).join("")}</div></div></div>`;
  } catch (e) { $("#tt-out").innerHTML = `<p class="warn">${esc(e.message)}</p>`; }
}
function phonePrev() { $("#tp-prev").innerHTML = `<div class="th"><span>${esc($("#tp-text").value)}</span></div><div class="t">${esc($("#tp-title").value)}</div><div class="muted small">Mặc Sơn Kể Truyện · 12 N lượt xem</div>`; }
async function genIdeas() {
  $("#id-out").innerHTML = `<p class="muted">Claude đang nghĩ…</p>`;
  try {
    const r = await api("/api/tools/ideas", { method: "POST", body: { context: $("#id-ctx").value } });
    $("#id-out").innerHTML = r.items.map(i => `<div class="card"><b>${esc(i.title_vi)}</b><div class="muted small">${esc(i.title_en)}</div><p>${esc(i.hook)}</p>
      <div class="chips">${i.tropes.map(t => `<span class="chip">${esc(t)}</span>`).join("")}</div><p class="small muted">${esc(i.why_it_works)}</p>
      <button class="sm" onclick="useIdea(this)" data-b="${esc(i.title_vi + ': ' + i.hook)}">Dùng ý tưởng này →</button></div>`).join("");
  } catch (e) { $("#id-out").innerHTML = `<p class="warn">${esc(e.message)}</p>`; }
}
function useIdea(b) { show("series"); setTimeout(() => { $("#newseries").hidden = false; $("#ns-brief").value = b.dataset.b; }, 300); }
function renderCompList() {
  const c = STATE.overview.channels[$("#cp-ch").value];
  $("#cp-list").innerHTML = (c.competitors || []).map(id => `<span class="chip" title="bấm để xoá" onclick="rmComp('${id}')">${esc(id)} ✕</span>`).join("") || `<span class="muted small">Chưa có đối thủ nào.</span>`;
}
async function saveChannel(c) { await api(`/api/channels/${c.id}`, { method: "PUT", body: c }); }
async function addComp() { const c = STATE.overview.channels[$("#cp-ch").value]; const v = $("#cp-add").value.trim(); if (!v) return; c.competitors = [...new Set([...(c.competitors || []), v])]; await saveChannel(c); $("#cp-add").value = ""; renderCompList(); }
async function rmComp(id) { const c = STATE.overview.channels[$("#cp-ch").value]; c.competitors = c.competitors.filter(x => x !== id); await saveChannel(c); renderCompList(); }
const vidRow = v => `<div class="vid"><a href="https://youtu.be/${v.id}" target="_blank"><img src="${v.thumb}"></a><div><b>${esc(v.title)}</b>
  <div class="small muted">${esc(v.channel)} · ${v.published} · ${fmt(v.views)} view${v.views_per_day != null ? ` · ${fmt(v.views_per_day)}/ngày` : ""}</div>
  ${v.outlier != null ? `<span class="badge ${v.outlier >= 3 ? "hot" : ""}">outlier ×${v.outlier}</span>` : ""}</div></div>`;
async function loadComp() {
  $("#cp-out").innerHTML = `<p class="muted">Đang tải…</p>`;
  try { const r = await api(`/api/tools/competitors/${$("#cp-ch").value}`); $("#cp-out").innerHTML = r.map(vidRow).join("") || `<p class="muted">Không có dữ liệu.</p>`; }
  catch (e) { $("#cp-out").innerHTML = `<p class="warn">${esc(e.message)}</p>`; }
}
async function searchOut() {
  $("#so-out").innerHTML = `<p class="muted">Đang tìm…</p>`;
  try { const r = await api(`/api/tools/search?q=${encodeURIComponent($("#so-q").value)}&lang=${$("#so-lang").value}&days=${$("#so-days").value}`); $("#so-out").innerHTML = r.map(vidRow).join(""); }
  catch (e) { $("#so-out").innerHTML = `<p class="warn">${esc(e.message)}</p>`; }
}
function renderRevenue() {
  const chs = Object.values(STATE.overview.channels);
  $("#rev-in").innerHTML = chs.map(c => `<div class="card"><b>${esc(c.name)}</b>
    <label>View video dài / tháng<input type="number" data-c="${c.id}" data-k="views" value="${c.language === "vi" ? 300000 : 150000}"></label>
    <label>RPM video dài (USD)<input type="number" step="0.05" data-c="${c.id}" data-k="rpm" value="${c.rpm_usd}"></label>
    <label>View Shorts / tháng<input type="number" data-c="${c.id}" data-k="sviews" value="1000000"></label>
    <label>RPM Shorts (USD)<input type="number" step="0.01" data-c="${c.id}" data-k="srpm" value="${c.language === "vi" ? 0.02 : 0.06}"></label></div>`).join("");
  const calc = () => {
    const v = k => id => +$(`[data-c="${id}"][data-k="${k}"]`).value;
    const rows = chs.map(c => [c.name, v("views")(c.id) / 1000 * v("rpm")(c.id) + v("sviews")(c.id) / 1000 * v("srpm")(c.id)]);
    const total = rows.reduce((a, [, x]) => a + x, 0);
    $("#rev-out").innerHTML = rows.map(([n, x]) => `<div class="kpi"><span>${esc(n)} / tháng</span><b>$${fmt(Math.round(x))}</b></div>`).join("") +
      `<div class="kpi"><span>Tổng / tháng</span><b>$${fmt(Math.round(total))}</b><span>≈ ${fmt(Math.round(total * 25500))}₫</span></div>`;
  };
  $$("#rev-in input").forEach(i => i.oninput = calc); calc();
}

// ----------------------------------------------------------------- calendar
async function renderCalendar() {
  const o = STATE.overview || await loadOverview();
  const items = await api("/api/calendar");
  const start = new Date(); start.setDate(start.getDate() - ((start.getDay() + 6) % 7));
  const days = [...Array(35)].map((_, i) => { const d = new Date(start); d.setDate(d.getDate() + i); return d.toISOString().slice(0, 10); });
  $("#cal").innerHTML = `<div class="cal">${["T2", "T3", "T4", "T5", "T6", "T7", "CN"].map(d => `<div class="muted small" style="text-align:center">${d}</div>`).join("")}
    ${days.map(d => `<div class="d"><div class="n">${d.slice(8)}/${d.slice(5, 7)}</div>${items.map((it, i) => [it, i]).filter(([it]) => it.date === d).map(([it, i]) =>
      `<div class="it ${it.lang} ${it.done ? "done" : ""}" onclick="toggleCal(${i})" title="bấm để đánh dấu xong">${it.time} ${it.type === "short" ? "📱" : "🎬"} ${esc(it.label)}</div>`).join("")}</div>`).join("")}</div>`;
  STATE.cal = items;
}
async function toggleCal(i) { STATE.cal[i].done = !STATE.cal[i].done; await api("/api/calendar", { method: "PUT", body: STATE.cal }); renderCalendar(); }
async function autoPlan() {
  const o = STATE.overview || await loadOverview();
  const eps = o.episodes.filter(e => e.status["render:vi"] === "done" || e.status["script:all"] === "done");
  const dayIdx = { T2: 1, T3: 2, T4: 3, T5: 4, T6: 5, T7: 6, CN: 0, Mon: 1, Tue: 2, Wed: 3, Thu: 4, Fri: 5, Sat: 6, Sun: 0 };
  const items = [];
  for (const c of Object.values(o.channels)) {
    const wanted = c.posting.days.map(d => dayIdx[d]); let n = 0;
    for (let i = 0; i < 28; i++) {
      const d = new Date(); d.setDate(d.getDate() + i); const iso = d.toISOString().slice(0, 10);
      if (wanted.includes(d.getDay())) { const e = eps[n++]; items.push({ date: iso, time: c.posting.best_times[0], lang: c.language, type: "long", label: e ? `Tập ${e.ep}` : "Tập mới" }); }
      if (c.posting.shorts_per_day) items.push({ date: iso, time: c.posting.best_times.at(-1), lang: c.language, type: "short", label: `Short ${c.language.toUpperCase()}` });
    }
  }
  await api("/api/calendar", { method: "PUT", body: items }); renderCalendar();
}

// ----------------------------------------------------------------- channels
async function renderChannels() {
  const o = await loadOverview();
  $("#chforms").innerHTML = Object.values(o.channels).map(c => `<div class="card" data-ch="${c.id}">
    <h3 style="margin-top:0">${esc(c.name)} <span class="badge">${c.language}</span></h3>
    <label>Tên kênh<input data-k="name" value="${esc(c.name)}"></label>
    <label>YouTube Channel ID (UC...)<input data-k="youtube_channel_id" value="${esc(c.youtube_channel_id)}"></label>
    <div class="grid2" style="grid-template-columns:1fr 1fr"><label>Giờ xem 12 tháng (nhập từ Studio)<input type="number" data-k="watch_hours" value="${c.watch_hours || 0}"></label>
    <label>RPM ước tính (USD)<input type="number" step="0.05" data-k="rpm_usd" value="${c.rpm_usd}"></label></div>
    <label>Giọng edge-tts<input data-v="edge_voice" value="${esc(c.voice.edge_voice)}"></label>
    <div class="grid2" style="grid-template-columns:1fr 1fr 1fr"><label>Tốc độ<input data-v="rate" value="${esc(c.voice.rate)}"></label><label>Cao độ<input data-v="pitch" value="${esc(c.voice.pitch)}"></label>
    <label>Nhà cung cấp<select data-v="provider"><option ${c.voice.provider === "edge" ? "selected" : ""}>edge</option><option ${c.voice.provider === "elevenlabs" ? "selected" : ""}>elevenlabs</option></select></label></div>
    <label>ElevenLabs voice ID (khi dùng elevenlabs)<input data-v="elevenlabs_voice_id" value="${esc(c.voice.elevenlabs_voice_id)}"></label>
    <div class="grid2" style="grid-template-columns:1fr 1fr"><label>Âm lượng nhạc nền<input type="number" step="0.01" data-k="music_volume" value="${c.music_volume}"></label>
    <label class="inline" style="margin-top:28px"><input type="checkbox" data-k="burn_subtitles" ${c.burn_subtitles ? "checked" : ""}> Gắn cứng phụ đề</label></div>
    <label>Chân mô tả<textarea data-k="description_footer" rows="3">${esc(c.description_footer)}</textarea></label>
    <div class="row"><button class="primary" onclick="saveChForm('${c.id}')">Lưu</button></div>
    <h3>Nghe thử giọng</h3><textarea class="vp-text" rows="2">${c.language === "vi" ? "Đêm đó, một chữ viết bằng máu đã khiến thiên tài Trúc Cơ quỳ sụp xuống đất." : "That night, a single word written in blood forced a genius to his knees."}</textarea>
    <div class="row"><button onclick="previewVoice('${c.id}','${c.language}')">▶ Nghe thử (lưu trước nếu đổi giọng)</button><audio class="vp-audio" controls></audio></div>
    <p class="muted small">Giọng nữ miễn phí gợi ý: VN – vi-VN-HoaiMyNeural · EN – en-US-AvaMultilingualNeural, en-US-EmmaMultilingualNeural, en-US-JennyNeural, en-GB-SoniaNeural. Tốc độ VD: -5%, +8%.</p></div>`).join("");
}
async function saveChForm(id) {
  const el = $(`[data-ch="${id}"]`), c = structuredClone(STATE.overview.channels[id]);
  $$("[data-k]", el).forEach(i => c[i.dataset.k] = i.type === "checkbox" ? i.checked : i.type === "number" ? +i.value : i.value);
  $$("[data-v]", el).forEach(i => c.voice[i.dataset.v] = i.value);
  await saveChannel(c); STATE.overview.channels[id] = c; toast("Đã lưu");
}
async function previewVoice(id, lang) {
  const el = $(`[data-ch="${id}"]`);
  try { const r = await api("/api/tools/voice-preview", { method: "POST", body: { lang, text: $(".vp-text", el).value } });
    $(".vp-audio", el).src = URL.createObjectURL(await r.blob()); $(".vp-audio", el).play(); } catch (e) { toast(e.message); }
}

// ----------------------------------------------------------------- settings
const LEVEL = { required: ["BẮT BUỘC", "hot"], recommended: ["KHUYẾN NGHỊ", ""], optional: ["TUỲ CHỌN", ""] };
async function renderSettings() {
  const s = await api("/api/settings");
  const req = s.services.filter(x => x.level === "required"), rec = s.services.filter(x => x.level === "recommended");
  const can = [
    ["Dựng video, phụ đề, nhạc", true], ["Giọng đọc", true], ["Gợi ý từ khoá YouTube", true],
    ["Ảnh thật (Gemini hoặc OpenAI)", s.services.some(x => (x.key === "GEMINI_API_KEY" || x.key === "OPENAI_API_KEY") && x.has) && s.settings.IMAGE_PROVIDER !== "placeholder"],
    ["Viết truyện, SEO trong app", s.services.find(x => x.key === "ANTHROPIC_API_KEY").has],
    ["Theo dõi kênh & đối thủ", s.services.find(x => x.key === "YOUTUBE_API_KEY").has],
  ];
  $("#readiness").innerHTML = `<div class="row between"><div><span class="muted small">Mức sẵn sàng</span>
    <div style="font-size:24px;font-weight:700">${req.filter(x => x.has).length} / ${req.length} bắt buộc · ${rec.filter(x => x.has).length} / ${rec.length} khuyến nghị</div></div>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:4px 20px">${can.map(([t, ok]) => `<span style="color:${ok ? "var(--green)" : "#f0a593"}">${ok ? "✓" : "✗"} ${esc(t)}</span>`).join("")}</div></div>
    ${s.settings.IMAGE_PROVIDER === "placeholder" ? `<div class="warn" style="margin-top:12px">Đang dùng <b>ảnh mẫu</b>. Sau khi có key Gemini, chọn "gemini" ở mục Lựa chọn bên dưới.</div>` : ""}`;
  $("#keycards").innerHTML = s.services.map(x => `<div class="card" data-key="${x.key}">
    <div class="row between"><b style="font-size:16px">${esc(x.name)}</b>
      <span class="badge ${x.has ? "" : LEVEL[x.level][1]}" style="${x.has ? "background:var(--green);color:#0f1f15;border-color:var(--green)" : ""}">${x.has ? "ĐÃ CÓ " + esc(x.masked) : LEVEL[x.level][0] + " · CHƯA CÓ"}</span></div>
    <p class="small" style="color:#c9cdd4;margin:8px 0">${esc(x.purpose)}</p>
    ${x.model ? `<div class="small muted">Model: <code>${esc(x.model)}</code></div>` : ""}
    <label>${x.has ? "Thay key mới" : "Dán API key"}<input type="password" class="k-in" autocomplete="off" placeholder="${x.has ? "để trống nếu giữ key cũ" : "dán key vào đây"}"></label>
    <div class="row" style="margin-top:8px">
      <button class="primary" onclick="saveKey('${x.key}')">Lưu</button>
      <button onclick="testKey('${x.key}')" ${x.has ? "" : "disabled"}>Kiểm tra (miễn phí)</button>
      ${x.has ? `<button onclick="removeKey('${x.key}')">Xoá</button>` : ""}
      <a href="${x.url}" target="_blank" class="small">Lấy key ở đâu?</a></div>
    <div class="k-out small" style="margin-top:8px"></div></div>`).join("");
  const opt = (name, label, values) => `<label>${label}<select data-set="${name}">${values.map(v => `<option ${v === s.settings[name] ? "selected" : ""}>${v}</option>`).join("")}</select></label>`;
  const txt = (name, label) => `<label>${label}<input data-set="${name}" value="${esc(s.settings[name])}"></label>`;
  $("#choices").innerHTML = `<div class="grid2" style="grid-template-columns:repeat(auto-fill,minmax(260px,1fr))">
    ${opt("IMAGE_PROVIDER", "Nguồn tạo ảnh", s.options.IMAGE_PROVIDER)}
    ${opt("TTS_PROVIDER", "Giọng đọc mặc định", s.options.TTS_PROVIDER)}
    ${txt("GEMINI_IMAGE_MODEL", "Model ảnh Gemini")}
    ${txt("OPENAI_IMAGE_MODEL", "Model ảnh OpenAI")}
    ${txt("CLAUDE_MODEL", "Model Claude")}
    ${txt("ELEVENLABS_MODEL", "Model ElevenLabs")}</div>
    <div class="row" style="margin-top:12px"><button class="primary" onclick="saveChoices()">Lưu lựa chọn</button>
    <span class="muted small">Có hiệu lực ngay, không cần mở lại app.</span></div>`;
}
async function putSettings(body) {
  try { await api("/api/settings", { method: "PUT", body }); await loadOverview(); return true; }
  catch (e) { toast(e.message); return false; }
}
async function saveKey(key) {
  const v = $(`[data-key="${key}"] .k-in`).value.trim();
  if (!v) return toast("Chưa dán key");
  if (await putSettings({ [key]: v })) { await renderSettings(); testKey(key); }
}
async function removeKey(key) {
  if (!confirm("Xoá key này khỏi máy?")) return;
  if (await putSettings({ [key]: null })) renderSettings();
}
async function testKey(key) {
  const out = $(`[data-key="${key}"] .k-out`);
  out.innerHTML = `<span class="muted">Đang kiểm tra…</span>`;
  const r = await api(`/api/settings/test/${key}`, { method: "POST" });
  out.innerHTML = `<span style="color:${r.ok ? "var(--green)" : "#f0a593"}">${r.ok ? "✓" : "✗"} ${esc(r.message)}</span>`;
}
async function saveChoices() {
  const body = {};
  $$("[data-set]").forEach(i => body[i.dataset.set] = i.value.trim());
  if (await putSettings(body)) { toast("Đã lưu"); renderSettings(); }
}

// -------------------------------------------------------------------- guide
function renderGuide() {
  $("#guide").innerHTML = `
  <h3>Quy trình 1 tập (≈ 1–2 giờ công sức người)</h3><ol>
   <li><b>Kịch bản</b>: Series & Tập → "Viết kịch bản" (hoặc nhờ Claude Code). Đọc lại toàn bộ, sửa lời dẫn cho tự nhiên – đây là chỗ tạo khác biệt lớn nhất.</li>
   <li><b>Ảnh</b>: chạy "Tạo ảnh", duyệt từng cảnh, tạo lại cảnh lỗi (tay, mặt, sai nhân vật). Sửa prompt nếu cần.</li>
   <li><b>Giọng → Video</b> cho từng kênh. Xem lại 1 lượt ở tốc độ 1.5x.</li>
   <li><b>SEO + Thumbnail</b>: chọn tiêu đề, A/B 3 thumbnail bằng Test & Compare.</li>
   <li><b>Đăng</b> đúng giờ vàng, ghim bình luận, cắt 3 Shorts kéo khán giả về tập dài.</li></ol>
  <h3>Chính sách YouTube cần nắm (quan trọng nhất)</h3><ul>
   <li><b>Nội dung không chân thực / lặp lại (inauthentic, mass-produced)</b>: kênh làm hàng loạt video khuôn mẫu, chỉ thay chữ, giọng máy đọc kịch bản hời hợt sẽ bị từ chối/tắt kiếm tiền. Phòng tránh: truyện gốc có chiều sâu, chỉnh sửa thủ công, nhịp dựng đa dạng, thương hiệu kênh rõ ràng, tương tác cộng đồng.</li>
   <li><b>Bản quyền</b>: không đọc lại/tóm tắt truyện có bản quyền, không dùng ảnh manhwa thật. Hệ thống này chỉ dùng <i>trope</i> (mô-típ chung) và luôn sáng tác cốt truyện, nhân vật, thế giới mới.</li>
   <li><b>Ảnh tĩnh</b>: video gồm ảnh đứng yên dễ bị đánh giá chất lượng thấp. Pipeline luôn có chuyển động camera, grain, chuyển cảnh, phụ đề động.</li>
   <li><b>Nhãn nội dung AI</b>: YouTube yêu cầu khai báo khi nội dung trông <i>thật</i> mà bị chỉnh sửa/tạo bằng AI. Tranh manhwa kỳ ảo rõ ràng là hư cấu thường không cần, nhưng nên ghi "hình minh hoạ có hỗ trợ AI" ở mô tả cho minh bạch.</li>
   <li><b>Không mua view/sub, không reup chéo</b> cùng 1 video giữa 2 kênh – mỗi kênh có giọng, tiêu đề, thumbnail riêng.</li></ul>
  <h3>Chiến lược 2 thị trường</h3><ul>
   <li><b>VN</b>: RPM thấp (~$0.2–0.6) nhưng dễ tăng sub, khán giả nghe truyện dài khi làm việc/lái xe → video 30–90 phút, gộp tập ("Full Arc") rất hiệu quả. Tên Hán-Việt, phụ đề cứng.</li>
   <li><b>EN</b>: RPM cao (~$1.5–5), cạnh tranh mạnh với kênh "manhwa recap". Hook mạnh, nhịp nhanh, 15–40 phút, thumbnail cực kỳ quan trọng. Upload .srt để YouTube tự dịch (mở rộng sang PH, IN, ID...).</li>
   <li>Dùng chung kịch bản + ảnh cho 2 kênh = chi phí ảnh chia đôi. Nhưng lời dẫn EN được viết lại, không dịch máy.</li>
   <li>Shorts: dùng để kéo sub nhanh, mỗi Short kết thúc bằng câu "xem full ở tập dài". Doanh thu Shorts thấp, đừng coi là nguồn thu chính.</li></ul>
  <h3>Chỉ số cần theo dõi trong YouTube Studio</h3><ul>
   <li><b>CTR</b> &gt; 5% (EN) / &gt; 7% (VN) – nếu thấp sau 48h: đổi thumbnail trước, tiêu đề sau.</li>
   <li><b>Retention 30 giây đầu</b> &gt; 70% – nếu thấp: hook yếu, cắt bớt phần mở đầu.</li>
   <li><b>Average view duration</b> – mục tiêu 35–50% với video 20 phút.</li>
   <li>Tập nào có retention tốt → làm thêm arc tương tự; tập nào sụt → xem đoạn rơi để sửa công thức.</li></ul>
  <h3>Chi phí ước tính / tập 15 phút (~95 ảnh)</h3><ul>
   <li>Kịch bản + SEO (Claude): ~$0.5–1.5 · Ảnh: Gemini ~$0.04/ảnh ≈ $4, gpt-image medium ≈ $4–7 · Giọng edge-tts: $0 (ElevenLabs: ~$1–3).</li>
   <li>⇒ ~$5–10/tập cho cả 2 kênh. Tạo lại ~10–15% ảnh lỗi là bình thường.</li></ul>
  <h3>Làm việc với Claude Code</h3><ul>
   <li>Mở thư mục dự án trong Claude Code và nói: <i>"viết tập 2 cho series mac-than-ky"</i> – agent <code>ink-writer</code> sẽ viết thẳng script.json theo đúng schema (không cần ANTHROPIC_API_KEY).</li>
   <li><i>"review tập 1 trước khi đăng"</i> – agent <code>ink-reviewer</code> kiểm tra hook, nhịp, lỗi chính tả, rủi ro chính sách.</li>
   <li><i>"phân tích đối thủ và đề xuất series mới"</i> – agent <code>ink-strategist</code>.</li></ul>`;
}

// --------------------------------------------------------------------- boot
loadOverview().then(() => show((location.hash || "#overview").slice(1)));
pollJobs();
