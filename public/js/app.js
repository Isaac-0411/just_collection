import { api, admin } from "./api.js";
import { paletteFromImage, paletteFromHex, applyTheme, clearTheme, loadImage } from "./color.js";
import { openAutoplay } from "./player.js";

/* ------------------------------- utilities ------------------------------- */

const $ = (sel, root = document) => root.querySelector(sel);

function esc(str) {
  return String(str ?? "").replace(/[&<>"']/g, (c) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]
  ));
}

const ICON = {
  edit: '<svg viewBox="0 0 24 24" width="17" height="17" fill="currentColor"><path d="M3 17.25V21h3.75L17.8 9.94l-3.75-3.75L3 17.25ZM20.7 7.04a1 1 0 0 0 0-1.41l-2.34-2.34a1 1 0 0 0-1.41 0l-1.83 1.83 3.75 3.75 1.83-1.83Z"/></svg>',
  trash: '<svg viewBox="0 0 24 24" width="17" height="17" fill="currentColor"><path d="M6 19a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2V7H6v12ZM19 4h-3.5l-1-1h-5l-1 1H5v2h14V4Z"/></svg>',
  plus: '<svg viewBox="0 0 24 24" width="18" height="18" fill="currentColor"><path d="M11 5h2v6h6v2h-6v6h-2v-6H5v-2h6V5Z"/></svg>',
  back: '<svg viewBox="0 0 24 24" width="18" height="18" fill="currentColor"><path d="M15.4 7.4 14 6l-6 6 6 6 1.4-1.4L10.8 12l4.6-4.6Z"/></svg>',
  play: '<svg viewBox="0 0 24 24" width="22" height="22" fill="currentColor"><path d="M8 5.5v13l11-6.5-11-6.5Z"/></svg>',
  yt: '<svg viewBox="0 0 24 24" width="16" height="16" fill="currentColor"><path d="M14 3h7v7h-2V6.4l-7 7-1.4-1.4 7-7H14V3ZM5 5h6v2H7v10h10v-4h2v6H5V5Z"/></svg>',
  grip: '<svg viewBox="0 0 24 24" width="16" height="16" fill="currentColor"><circle cx="9" cy="6" r="1.7"/><circle cx="15" cy="6" r="1.7"/><circle cx="9" cy="12" r="1.7"/><circle cx="15" cy="12" r="1.7"/><circle cx="9" cy="18" r="1.7"/><circle cx="15" cy="18" r="1.7"/></svg>',
};

let toastTimer;
function toast(msg, isError = false) {
  const el = $("#toast");
  el.textContent = msg;
  el.classList.toggle("error", isError);
  el.classList.remove("hidden");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.add("hidden"), 3200);
}

/* --------------------------------- modal --------------------------------- */

function closeModal() {
  const root = $("#modal-root");
  root.classList.add("hidden");
  root.setAttribute("aria-hidden", "true");
  $("#modal-content").innerHTML = "";
}

function openModal(html, { onMount } = {}) {
  const root = $("#modal-root");
  const content = $("#modal-content");
  content.innerHTML = html;
  root.classList.remove("hidden");
  root.setAttribute("aria-hidden", "false");
  const first = content.querySelector("input, textarea, button");
  if (first) setTimeout(() => first.focus(), 40);
  onMount?.(content);
}
window.addEventListener("keydown", (e) => {
  if (e.key === "Escape") closeModal();
});

/* ----------------------------- folder rendering -------------------------- */

function folderCard(folder) {
  const img = folder.image
    ? `<img src="${esc(folder.image)}" alt="" loading="lazy" />`
    : `<div class="folder-thumb is-empty" style="width:100%;height:100%">&#127925;</div>`;
  const count = folder.videos.length;
  const playable = folder.videos.some((video) => video.embeddable !== false);
  const adminBar = admin.on
    ? `<div class="card-admin">
         <button data-edit title="Edit folder">${ICON.edit}</button>
         <button data-del class="danger" title="Delete folder">${ICON.trash}</button>
       </div>`
    : "";
  return `
    <article class="folder-card" data-id="${esc(folder.id)}">
      ${adminBar}
      <a class="folder-card-link" href="#/folder/${esc(folder.id)}">
        <div class="folder-thumb">${img}</div>
        <div class="folder-body">
          <span class="folder-name">${esc(folder.name)}</span>
          <span class="folder-count">${count} ${count === 1 ? "video" : "videos"}</span>
        </div>
      </a>
      ${playable ? `<button class="card-play" data-autoplay
        title="Autoplay this album" aria-label="Autoplay ${esc(folder.name)}">${ICON.play}</button>` : ""}
    </article>`;
}

async function renderLanding() {
  clearTheme();
  const app = $("#app");
  app.innerHTML = `
    <section class="hero">
      <h1>Voices &amp; Bands</h1>
      <p>Pick an album to open its playlist of performances.</p>
    </section>
    <div class="spinner"></div>`;

  let folders;
  try {
    folders = await api.listFolders();
  } catch {
    app.innerHTML = `<div class="empty"><div class="big">&#128268;</div><h2>Can't reach the server</h2></div>`;
    return;
  }

  const grid = folders.length
    ? `<div class="folder-grid">${folders.map(folderCard).join("")}</div>`
    : `<div class="empty">
         <div class="big">&#128193;</div>
         <h2>No albums yet</h2>
         <p>${admin.on ? "Add your first folder to get started." : "Enable admin mode in Settings to add folders."}</p>
       </div>`;

  app.innerHTML = `
    <section class="hero">
      <span class="eyebrow"><span class="eyebrow-dot"></span>The collection</span>
      <h1>Voices <span class="amp">&amp;</span> Bands</h1>
      <p>Pick an album to open its playlist of performances.</p>
    </section>
    ${grid}
    ${admin.on ? `<button id="fab" class="btn btn-primary fab">${ICON.plus} New folder</button>` : ""}`;

  $("#fab")?.addEventListener("click", () => folderForm());

  app.querySelectorAll(".folder-card").forEach((card) => {
    const id = card.dataset.id;
    const folder = folders.find((f) => f.id === id);
    card.querySelector("[data-autoplay]")?.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      openAutoplay(folder).catch((err) => toast(err.message, true));
    });
    card.querySelector("[data-edit]")?.addEventListener("click", (e) => {
      e.preventDefault();
      folderForm(folder);
    });
    card.querySelector("[data-del]")?.addEventListener("click", async (e) => {
      e.preventDefault();
      if (!confirm(`Delete the album "${folder.name}" and all its videos?`)) return;
      try {
        await api.deleteFolder(id);
        toast("Album deleted");
        renderLanding();
      } catch (err) {
        handleAuthError(err) || toast(err.message, true);
      }
    });
  });
}

/* ------------------------------ folder page ------------------------------ */

let renderToken = 0;

async function renderFolder(id) {
  const app = $("#app");
  const token = ++renderToken;
  app.innerHTML = `<div class="spinner"></div>`;

  let folder;
  try {
    folder = await api.getFolder(id);
  } catch {
    folder = null;
  }
  if (token !== renderToken) return; // a newer navigation happened

  if (!folder) {
    clearTheme();
    app.innerHTML = `<div class="empty"><div class="big">&#128533;</div>
      <h2>Album not found</h2>
      <p><a class="btn btn-ghost" href="#/">Back to all albums</a></p></div>`;
    return;
  }

  // Theme from the cover image (or an explicit colour override).
  if (folder.color) {
    applyTheme(paletteFromHex(folder.color));
  } else if (folder.image) {
    const img = await loadImage(folder.image);
    if (token !== renderToken) return;
    applyTheme(img ? paletteFromImage(img) : null);
  } else {
    applyTheme(null);
  }

  const adminActions = admin.on
    ? `<button class="btn btn-ghost" data-edit-folder>${ICON.edit} Edit album</button>`
    : "";

  const videos = folder.videos.length
    ? `<div class="video-grid">${folder.videos.map((v) => videoCard(folder, v)).join("")}</div>`
    : `<div class="empty"><div class="big">&#127911;</div><h2>No videos here yet</h2>
       <p>${admin.on ? "Use “Add video” to embed a YouTube link." : "Check back soon."}</p></div>`;

  const count = folder.videos.length;
  const playable = folder.videos.some((video) => video.embeddable !== false);
  app.innerHTML = `
    <div class="folder-view">
      <div class="folder-header">
        ${folder.image ? `<img class="folder-header-img" src="${esc(folder.image)}" alt="" />` : ""}
        <div class="folder-header-veil"></div>
        <div class="folder-header-inner">
          <span class="eyebrow"><span class="eyebrow-dot"></span>Album</span>
          <h1>${esc(folder.name)}</h1>
          ${folder.description ? `<p>${esc(folder.description)}</p>` : ""}
        </div>
      </div>
      <div class="folder-meta">
        <a class="back-btn" href="#/">${ICON.back} All albums</a>
        <span class="count">${count} ${count === 1 ? "video" : "videos"}</span>
        <div class="folder-meta-actions">
          ${playable ? `<button class="btn btn-autoplay" data-autoplay>${ICON.play} Autoplay album</button>` : ""}
          ${adminActions}
        </div>
      </div>
      ${admin.on && folder.videos.length > 1
        ? `<p class="admin-hint">${ICON.grip} Drag videos by the grip to reorder them — the new order saves automatically.</p>`
        : ""}
      ${videos}
      ${admin.on ? `<button id="fab" class="btn btn-primary fab">${ICON.plus} Add video</button>` : ""}
    </div>`;

  $("#fab")?.addEventListener("click", () => videoForm(folder));
  $("[data-edit-folder]")?.addEventListener("click", () => folderForm(folder));
  $("[data-autoplay]")?.addEventListener("click", () => {
    openAutoplay(folder).catch((err) => toast(err.message, true));
  });

  app.querySelectorAll(".video-card").forEach((card) => {
    const video = folder.videos.find((v) => v.id === card.dataset.id);
    card.querySelector("[data-edit-video]")?.addEventListener("click", () => videoForm(folder, video));
    card.querySelector("[data-del-video]")?.addEventListener("click", async () => {
      if (!confirm("Remove this video?")) return;
      try {
        await api.deleteVideo(folder.id, video.id);
        toast("Video removed");
        renderFolder(id);
      } catch (err) {
        handleAuthError(err) || toast(err.message, true);
      }
    });
  });

  if (admin.on) enableVideoDrag(folder);
}

function videoCard(folder, video) {
  const title = video.title
    ? `<span class="video-title">${esc(video.title)}</span>`
    : `<span class="video-title muted">Untitled video</span>`;
  const watchUrl = `https://www.youtube.com/watch?v=${esc(video.youtubeId)}`;
  const actions = admin.on
    ? `<div class="video-actions">
         <button data-edit-video title="Edit">${ICON.edit}</button>
         <button data-del-video title="Remove">${ICON.trash}</button>
       </div>`
    : "";

  // If YouTube forbids embedding this video, show a thumbnail that links out
  // to YouTube instead of a dead black player.
  const embedSrc = video.embedUrl || `https://www.youtube.com/embed/${esc(video.youtubeId)}`;
  const player = video.embeddable === false
    ? `<a class="video-frame video-fallback" href="${watchUrl}" target="_blank" rel="noopener"
          title="Open on YouTube">
         <img src="https://i.ytimg.com/vi/${esc(video.youtubeId)}/hqdefault.jpg" alt="" loading="lazy" />
         <span class="play-badge" aria-hidden="true">${ICON.play}</span>
         <span class="watch-hint">Watch on YouTube</span>
       </a>`
    : `<div class="video-frame">
         <iframe src="${esc(embedSrc)}"
                 title="${esc(video.title || "YouTube video")}"
                 loading="lazy" allowfullscreen
                 allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"></iframe>
       </div>`;

  const handle = admin.on
    ? `<span class="drag-handle" title="Drag to reorder" aria-hidden="true">${ICON.grip}</span>`
    : "";

  return `
    <div class="video-card" data-id="${esc(video.id)}"${admin.on ? ' draggable="true"' : ""}>
      ${player}
      <div class="video-body">
        ${handle}
        ${title}
        <div class="video-side">
          <a class="video-watch" href="${watchUrl}" target="_blank" rel="noopener"
             title="Watch on YouTube">${ICON.yt}</a>
          ${actions}
        </div>
      </div>
    </div>`;
}

/* --------------------------- drag-to-reorder ---------------------------- */

function dragAfterElement(grid, x, y) {
  const cards = [...grid.querySelectorAll(".video-card:not(.dragging)")];
  if (!cards.length) return null;

  let closest = null;
  let closestDistance = Infinity;
  for (const card of cards) {
    const rect = card.getBoundingClientRect();
    const distance = Math.hypot(
      x - (rect.left + rect.width / 2),
      y - (rect.top + rect.height / 2),
    );
    if (distance < closestDistance) {
      closestDistance = distance;
      closest = card;
    }
  }

  const rect = closest.getBoundingClientRect();
  const centerX = rect.left + rect.width / 2;
  const centerY = rect.top + rect.height / 2;
  const before = y < centerY - rect.height * 0.2
    || (Math.abs(y - centerY) <= rect.height * 0.2 && x < centerX);
  return before ? closest : closest.nextElementSibling;
}

function enableVideoDrag(folder) {
  const grid = $(".video-grid");
  if (!grid) return;

  let dragged = null;
  let startOrder = [];
  const currentOrder = () => [...grid.querySelectorAll(".video-card")].map((c) => c.dataset.id);

  grid.querySelectorAll(".video-card").forEach((card) => {
    card.addEventListener("dragstart", (event) => {
      dragged = card;
      startOrder = currentOrder();
      card.classList.add("dragging");
      grid.classList.add("is-dragging");
      event.dataTransfer.effectAllowed = "move";
      event.dataTransfer.setData("text/plain", card.dataset.id);
    });

    card.addEventListener("dragend", () => {
      card.classList.remove("dragging");
      grid.classList.remove("is-dragging");
      const moved = dragged;
      dragged = null;
      if (!moved) return;

      const order = currentOrder();
      if (order.join() === startOrder.join()) return;

      api.reorderVideos(folder.id, order)
        .then(() => toast("Video order saved"))
        .catch((err) => {
          handleAuthError(err) || toast(err.message, true);
          renderFolder(folder.id);
        });
    });
  });

  grid.addEventListener("dragover", (event) => {
    if (!dragged) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = "move";
    const after = dragAfterElement(grid, event.clientX, event.clientY);
    if (!after) {
      grid.appendChild(dragged);
    } else if (after !== dragged && after !== dragged.nextElementSibling) {
      grid.insertBefore(dragged, after);
    }
  });

  grid.addEventListener("drop", (event) => event.preventDefault());
}

/* ------------------------------- forms ----------------------------------- */

function handleAuthError(err) {
  if (err?.status === 401) {
    admin.clear();
    admin.on = false;
    updateAdminBadge();
    toast("Session expired — please enable admin mode again.", true);
    return true;
  }
  return false;
}

function folderForm(folder = null) {
  const editing = !!folder;
  openModal(`
    <h2>${editing ? "Edit album" : "New album"}</h2>
    <p class="sub">${editing ? "Update this folder's details." : "Create a folder for a singer or band."}</p>
    <form id="folder-form">
      <div class="field">
        <label for="f-name">Name</label>
        <input id="f-name" name="name" required placeholder="e.g. AURORA" value="${esc(folder?.name || "")}" />
      </div>
      <div class="field">
        <label for="f-desc">Description <span style="font-weight:400">(optional)</span></label>
        <textarea id="f-desc" name="description" placeholder="A short line about this artist…">${esc(folder?.description || "")}</textarea>
      </div>
      <div class="field">
        <label for="f-file">Cover image</label>
        <input id="f-file" name="image" type="file" accept="image/*" />
        <div class="hint">Upload a file, or paste an image URL below instead.</div>
      </div>
      <div class="field">
        <label for="f-url">…or image URL</label>
        <input id="f-url" name="imageUrl" type="url" placeholder="https://…" />
      </div>
      <div class="field">
        <label>Theme colour</label>
        <label style="display:flex;align-items:center;gap:9px;font-weight:500;color:var(--ink);cursor:pointer">
          <input type="checkbox" id="f-useColor" ${folder?.color ? "checked" : ""} style="width:auto" />
          <span>Pin a custom colour instead of auto-detecting from the cover</span>
        </label>
        <div class="color-row" id="color-row" style="margin-top:10px;${folder?.color ? "" : "display:none"}">
          <input id="f-color" name="color" type="color" value="${esc(folder?.color || "#7f9c87")}" />
          <span class="hint">Used for buttons and accents.</span>
        </div>
      </div>
      <div class="thumb-preview" id="thumb-preview">${folder?.image ? `<img src="${esc(folder.image)}" alt="" />` : ""}</div>
      <p class="error-text hidden" id="f-error"></p>
      <div class="modal-actions">
        <button type="button" class="btn btn-ghost" data-close-modal>Cancel</button>
        <button type="submit" class="btn btn-primary">${editing ? "Save" : "Create"}</button>
      </div>
    </form>`,
  {
    onMount(root) {
      const preview = $("#thumb-preview", root);
      if (folder?.image) preview.classList.add("on");
      $("#f-file", root).addEventListener("change", (e) => {
        const file = e.target.files?.[0];
        if (!file) return;
        preview.classList.add("on");
        preview.innerHTML = `<img src="${URL.createObjectURL(file)}" alt="" />`;
        $("#f-url", root).value = "";
      });
      $("#f-url", root).addEventListener("input", (e) => {
        const url = e.target.value.trim();
        if (!/^https?:\/\//.test(url)) return;
        preview.classList.add("on");
        preview.innerHTML = `<img src="${esc(url)}" alt="" />`;
        $("#f-file", root).value = "";
      });
      const colorRow = $("#color-row", root);
      $("#f-useColor", root).addEventListener("change", (e) => {
        colorRow.style.display = e.target.checked ? "" : "none";
      });
      $("#folder-form", root).addEventListener("submit", async (e) => {
        e.preventDefault();
        const form = e.target;
        const errEl = $("#f-error", root);
        errEl.classList.add("hidden");
        const fd = new FormData();
        fd.append("name", form.name.value.trim());
        fd.append("description", form.description.value.trim());
        const file = form.image.files?.[0];
        const url = form.imageUrl.value.trim();
        if (file) fd.append("image", file);
        else if (url) fd.append("imageUrl", url);
        fd.append("color", $("#f-useColor", root).checked ? form.color.value : "");
        const submit = form.querySelector('button[type="submit"]');
        submit.disabled = true;
        try {
          if (editing) await api.updateFolder(folder.id, fd);
          else await api.createFolder(fd);
          closeModal();
          toast(editing ? "Album updated" : "Album created");
          location.hash = "#/";
          renderLanding();
        } catch (err) {
          if (!handleAuthError(err)) {
            errEl.textContent = err.message;
            errEl.classList.remove("hidden");
          }
          submit.disabled = false;
        }
      });
    },
  });
}

function videoForm(folder, video = null) {
  const editing = !!video;
  const embedSrc = video?.embedUrl || (editing ? `https://www.youtube.com/embed/${video.youtubeId}` : "");
  const currentEmbed = embedSrc
    ? `<iframe width="560" height="315" src="${esc(embedSrc)}" title="YouTube video player"
        frameborder="0" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share" allowfullscreen></iframe>`
    : "";
  openModal(`
    <h2>${editing ? "Edit video" : "Add video"}</h2>
    <p class="sub">Paste the YouTube link <strong>or</strong> the &lt;iframe&gt; embed code — either works.</p>
    <form id="video-form">
      <div class="field">
        <label for="v-url">YouTube link</label>
        <input id="v-url" name="url" placeholder="https://youtu.be/…"
               value="${esc(editing ? `https://youtu.be/${video.youtubeId}` : "")}" />
        <div class="hint">Or paste the embed code below instead — you don't need both.</div>
      </div>
      <div class="field">
        <label for="v-iframe">…or embed code from YouTube</label>
        <textarea id="v-iframe" name="iframe" placeholder="&lt;iframe width=&quot;560&quot; height=&quot;315&quot; src=&quot;…&quot; …&gt;&lt;/iframe&gt;">${esc(currentEmbed)}</textarea>
      </div>
      <div class="field">
        <label for="v-title">Title <span style="font-weight:400">(optional)</span></label>
        <input id="v-title" name="title" placeholder="Song name" value="${esc(video?.title || "")}" />
        <div class="hint">Leave blank to auto-fetch the video's title.</div>
      </div>
      <p class="error-text hidden" id="v-error"></p>
      <div class="modal-actions">
        <button type="button" class="btn btn-ghost" data-close-modal>Cancel</button>
        <button type="submit" class="btn btn-primary">${editing ? "Save" : "Add"}</button>
      </div>
    </form>`,
  {
    onMount(root) {
      $("#video-form", root).addEventListener("submit", async (e) => {
        e.preventDefault();
        const form = e.target;
        const errEl = $("#v-error", root);
        errEl.classList.add("hidden");
        const payload = {
          url: form.url.value.trim(),
          iframe: form.iframe.value.trim(),
          title: form.title.value.trim(),
        };
        const submit = form.querySelector('button[type="submit"]');
        submit.disabled = true;
        try {
          if (editing) await api.updateVideo(folder.id, video.id, payload);
          else await api.addVideo(folder.id, payload);
          closeModal();
          toast(editing ? "Video updated" : "Video added");
          renderFolder(folder.id);
        } catch (err) {
          if (!handleAuthError(err)) {
            errEl.textContent = err.message;
            errEl.classList.remove("hidden");
          }
          submit.disabled = false;
        }
      });
    },
  });
}

/* ------------------------------ settings --------------------------------- */

function updateAdminBadge() {
  $("#admin-badge").classList.toggle("hidden", !admin.on);
}

function settingsModal() {
  const on = admin.on;
  openModal(`
    <h2>Settings</h2>
    <p class="sub">Admin mode lets you add and edit albums and videos. It needs a password.</p>
    <div class="seg">
      <button data-mode="off" class="${on ? "" : "active"}">Visitor</button>
      <button data-mode="on" class="${on ? "active" : ""}">Admin mode</button>
    </div>
    <p class="hint" id="settings-note" style="color:var(--muted);font-size:13px;margin-top:0">
      ${on ? "Admin mode is on for this browser session." : "Anyone can browse without a password."}
    </p>
    <div class="modal-actions">
      <button type="button" class="btn btn-ghost" data-close-modal>Done</button>
    </div>`,
  {
    onMount(root) {
      root.querySelectorAll("[data-mode]").forEach((btn) => {
        btn.addEventListener("click", () => {
          if (btn.dataset.mode === "on") {
            if (admin.on) return;
            passwordModal();
          } else {
            admin.clear();
            admin.on = false;
            updateAdminBadge();
            closeModal();
            toast("Admin mode off");
            route();
          }
        });
      });
    },
  });
}

function passwordModal() {
  openModal(`
    <h2>Admin password</h2>
    <p class="sub">Enter the admin password to unlock editing.</p>
    <form id="pw-form">
      <div class="field">
        <label for="pw">Password</label>
        <input id="pw" name="password" type="password" required autocomplete="current-password" placeholder="••••••••" />
      </div>
      <p class="error-text hidden" id="pw-error"></p>
      <div class="modal-actions">
        <button type="button" class="btn btn-ghost" data-close-modal>Cancel</button>
        <button type="submit" class="btn btn-primary">Unlock</button>
      </div>
    </form>`,
  {
    onMount(root) {
      $("#pw-form", root).addEventListener("submit", async (e) => {
        e.preventDefault();
        const errEl = $("#pw-error", root);
        errEl.classList.add("hidden");
        const submit = root.querySelector('button[type="submit"]');
        submit.disabled = true;
        try {
          await api.verifyAdmin($("#pw", root).value);
          admin.set($("#pw", root).value);
          admin.on = true;
          updateAdminBadge();
          closeModal();
          toast("Admin mode on");
          route();
        } catch (err) {
          errEl.textContent = err.message;
          errEl.classList.remove("hidden");
          submit.disabled = false;
        }
      });
    },
  });
}

/* ------------------------------- router ---------------------------------- */

function route() {
  const hash = location.hash || "#/";
  const match = hash.match(/^#\/folder\/(.+)$/);
  if (match) {
    renderFolder(decodeURIComponent(match[1]));
  } else {
    renderLanding();
  }
  window.scrollTo(0, 0);
}

$("#settings-btn").addEventListener("click", settingsModal);
$("#modal-root").addEventListener("click", (e) => {
  if (e.target.matches("[data-close-modal], .modal-backdrop")) closeModal();
});
window.addEventListener("hashchange", route);

updateAdminBadge();
route();
