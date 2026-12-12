// Album autoplay: plays every embeddable video in a folder from start to
// finish and automatically moves on to the next one when YouTube reports the
// current video ended. Uses YouTube's IFrame Player API, loaded on demand.

const ICON = {
  play: '<svg viewBox="0 0 24 24" width="20" height="20" fill="currentColor" aria-hidden="true"><path d="M8 5.2v13.6L19 12 8 5.2Z"/></svg>',
  pause: '<svg viewBox="0 0 24 24" width="20" height="20" fill="currentColor" aria-hidden="true"><path d="M7 5h4v14H7V5Zm6 0h4v14h-4V5Z"/></svg>',
  prev: '<svg viewBox="0 0 24 24" width="18" height="18" fill="currentColor" aria-hidden="true"><path d="M6 5h2v14H6V5Zm12 14V5l-9 7 9 7Z"/></svg>',
  next: '<svg viewBox="0 0 24 24" width="18" height="18" fill="currentColor" aria-hidden="true"><path d="M16 5h2v14h-2V5ZM6 5v14l9-7-9-7Z"/></svg>',
  close: '<svg viewBox="0 0 24 24" width="18" height="18" fill="currentColor" aria-hidden="true"><path d="M6.4 5 5 6.4l5.6 5.6L5 17.6 6.4 19l5.6-5.6 5.6 5.6 1.4-1.4-5.6-5.6L19 6.4 17.6 5 12 10.6 6.4 5Z"/></svg>',
  replay: '<svg viewBox="0 0 24 24" width="20" height="20" fill="currentColor" aria-hidden="true"><path d="M12 5V1L7 6l5 5V7a5 5 0 1 1-5 5H5a7 7 0 1 0 7-7Z"/></svg>',
  equalizer: '<svg viewBox="0 0 24 24" width="15" height="15" fill="currentColor" aria-hidden="true"><path d="M4 10h3v9H4v-9Zm5-5h3v14H9V5Zm5 8h3v6h-3v-6Zm5-9h3v15h-3V4Z"/></svg>',
};

function esc(str) {
  return String(str ?? "").replace(/[&<>"']/g, (c) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]
  ));
}

let apiPromise = null;

function loadYouTubeApi() {
  if (window.YT?.Player) return Promise.resolve(window.YT);
  if (apiPromise) return apiPromise;
  apiPromise = new Promise((resolve, reject) => {
    const previous = window.onYouTubeIframeAPIReady;
    const timer = setTimeout(() => {
      apiPromise = null;
      reject(new Error("The YouTube player took too long to load."));
    }, 12000);
    window.onYouTubeIframeAPIReady = () => {
      clearTimeout(timer);
      previous?.();
      resolve(window.YT);
    };
    const script = document.createElement("script");
    script.src = "https://www.youtube.com/iframe_api";
    script.async = true;
    script.onerror = () => {
      clearTimeout(timer);
      apiPromise = null;
      reject(new Error("Could not load the YouTube player."));
    };
    document.head.appendChild(script);
  });
  return apiPromise;
}

let overlay = null;
let player = null;
let state = null;
let progressTimer = null;
let keyHandler = null;

function formatTime(seconds) {
  if (!Number.isFinite(seconds) || seconds < 0) return "0:00";
  const total = Math.floor(seconds);
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}

function buildOverlay(folder) {
  const skipped = (folder.videos?.length || 0) - state.videos.length;
  overlay = document.createElement("div");
  overlay.className = "player-root";
  overlay.innerHTML = `
    <div class="player-backdrop" data-player-close></div>
    <div class="player-panel" role="dialog" aria-modal="true" aria-label="Autoplay ${esc(folder.name)}">
      <header class="player-head">
        <div>
          <span class="eyebrow"><span class="eyebrow-dot"></span>Autoplay</span>
          <h2>${esc(folder.name)}</h2>
        </div>
        <button type="button" class="icon-btn player-close" data-player-close aria-label="Close player">${ICON.close}</button>
      </header>
      <div class="player-stage"><div id="autoplay-frame"></div></div>
      <div class="player-progress"><span data-progress-bar></span></div>
      <div class="player-bar">
        <div class="player-now">
          <span class="player-count" data-count></span>
          <span class="player-title" data-title></span>
          <span class="player-time" data-time>0:00 / 0:00</span>
        </div>
        <div class="player-controls">
          <button type="button" data-prev aria-label="Previous video">${ICON.prev}</button>
          <button type="button" class="player-toggle" data-toggle aria-label="Pause">${ICON.pause}</button>
          <button type="button" data-next aria-label="Next video">${ICON.next}</button>
        </div>
      </div>
      <ol class="player-queue" data-queue>
        ${state.videos.map((video, index) => `
          <li>
            <button type="button" class="player-queue-item" data-queue-index="${index}">
              <span class="player-queue-num">${index + 1}</span>
              <span class="player-queue-title">${esc(video.title || "Untitled video")}</span>
              <span class="player-queue-icon">${ICON.equalizer}</span>
            </button>
          </li>`).join("")}
      </ol>
      <p class="player-note">${skipped > 0
        ? `${skipped} video${skipped === 1 ? "" : "s"} skipped because embedding is disabled.`
        : ""}</p>
    </div>`;

  document.body.appendChild(overlay);
  document.body.classList.add("player-open");

  overlay.querySelectorAll("[data-player-close]").forEach((el) => {
    el.addEventListener("click", closePlayer);
  });
  overlay.querySelector("[data-prev]").addEventListener("click", () => {
    if (!state) return;
    playAt(Math.max(0, state.index - 1));
  });
  overlay.querySelector("[data-next]").addEventListener("click", () => {
    if (!state) return;
    if (state.finished) playAt(0);
    else playAt(Math.min(state.videos.length - 1, state.index + 1));
  });
  overlay.querySelector("[data-toggle]").addEventListener("click", togglePlay);
  overlay.querySelectorAll("[data-queue-index]").forEach((button) => {
    button.addEventListener("click", () => playAt(Number(button.dataset.queueIndex)));
  });

  keyHandler = (event) => {
    if (event.key === "Escape") closePlayer();
  };
  document.addEventListener("keydown", keyHandler);
}

function renderBar() {
  if (!overlay || !state) return;
  const video = state.videos[state.index];
  const count = overlay.querySelector("[data-count]");
  const title = overlay.querySelector("[data-title]");
  const time = overlay.querySelector("[data-time]");
  const toggle = overlay.querySelector("[data-toggle]");
  const prev = overlay.querySelector("[data-prev]");
  const next = overlay.querySelector("[data-next]");

  count.textContent = `${state.index + 1} / ${state.videos.length}`;
  title.textContent = video.title || "Untitled video";
  if (state.finished) time.textContent = "Album finished";
  toggle.innerHTML = state.finished ? ICON.replay : state.playing ? ICON.pause : ICON.play;
  toggle.setAttribute(
    "aria-label",
    state.finished ? "Replay album" : state.playing ? "Pause" : "Play",
  );
  prev.disabled = state.index === 0 && !state.finished;
  next.disabled = state.index >= state.videos.length - 1 && !state.finished;

  overlay.querySelectorAll(".player-queue-item").forEach((item, index) => {
    item.classList.toggle("is-current", index === state.index && !state.finished);
    item.classList.toggle("is-done", state.finished || index < state.index);
  });
}

function resetProgress() {
  if (!overlay) return;
  overlay.querySelector("[data-progress-bar]").style.width = "0%";
  overlay.querySelector("[data-time]").textContent = "0:00 / 0:00";
}

function startProgress() {
  stopProgress();
  progressTimer = setInterval(() => {
    if (!overlay || !state || state.finished || !player) return;
    if (typeof player.getDuration !== "function") return;
    const duration = player.getDuration();
    const current = player.getCurrentTime();
    if (!duration || !Number.isFinite(duration)) return;
    const percent = Math.min(100, (current / duration) * 100);
    overlay.querySelector("[data-progress-bar]").style.width = `${percent}%`;
    overlay.querySelector("[data-time]").textContent =
      `${formatTime(current)} / ${formatTime(duration)}`;
  }, 500);
}

function stopProgress() {
  if (progressTimer) clearInterval(progressTimer);
  progressTimer = null;
}

function playAt(index) {
  if (!state || !player || index < 0 || index >= state.videos.length) return;
  state.index = index;
  state.finished = false;
  state.playing = true;
  overlay.classList.remove("is-finished");
  resetProgress();
  renderBar();
  player.loadVideoById(state.videos[index].youtubeId);
  player.playVideo();
}

function togglePlay() {
  if (!state || !player) return;
  if (state.finished) {
    playAt(0);
    return;
  }
  if (state.playing) player.pauseVideo();
  else player.playVideo();
}

function finishAlbum() {
  if (!overlay || !state) return;
  state.finished = true;
  state.playing = false;
  stopProgress();
  overlay.classList.add("is-finished");
  overlay.querySelector("[data-progress-bar]").style.width = "100%";
  renderBar();
}

function handleEnded() {
  if (!state) return;
  const next = state.index + 1;
  if (next < state.videos.length) playAt(next);
  else finishAlbum();
}

function createPlayer() {
  player = new window.YT.Player("autoplay-frame", {
    videoId: state.videos[0].youtubeId,
    playerVars: {
      autoplay: 1,
      rel: 0,
      playsinline: 1,
      modestbranding: 1,
      origin: window.location.origin,
    },
    events: {
      onReady: (event) => event.target.playVideo(),
      onStateChange: (event) => {
        if (!state) return;
        if (event.data === window.YT.PlayerState.PLAYING) {
          state.playing = true;
          renderBar();
        } else if (event.data === window.YT.PlayerState.PAUSED) {
          state.playing = false;
          renderBar();
        } else if (event.data === window.YT.PlayerState.ENDED) {
          handleEnded();
        }
      },
      onError: () => {
        // Embedding may be blocked despite our probe; move on to the next.
        if (!state) return;
        const next = state.index + 1;
        if (next < state.videos.length) playAt(next);
        else finishAlbum();
      },
    },
  });
  try {
    player
      .getIframe()
      .setAttribute("allow", "autoplay; encrypted-media; picture-in-picture; fullscreen");
  } catch {
    /* the API may not expose the iframe yet */
  }
  startProgress();
  renderBar();
}

function closePlayer() {
  stopProgress();
  if (keyHandler) {
    document.removeEventListener("keydown", keyHandler);
    keyHandler = null;
  }
  if (player) {
    try {
      player.destroy();
    } catch {
      /* player already gone */
    }
    player = null;
  }
  overlay?.remove();
  overlay = null;
  state = null;
  document.body.classList.remove("player-open");
}

/**
 * Opens the album autoplay player. Resolves once playback has been requested;
 * throws a friendly error when the album has nothing playable.
 */
export async function openAutoplay(folder) {
  const videos = (folder.videos || []).filter((video) => video.embeddable !== false);
  if (!videos.length) {
    throw new Error("This album has no videos that can be embedded.");
  }
  if (overlay) closePlayer();

  state = { folder, videos, index: 0, playing: false, finished: false };
  buildOverlay(folder);

  try {
    await loadYouTubeApi();
  } catch (error) {
    closePlayer();
    throw error;
  }
  if (!state) return; // the player was closed while the API was loading
  createPlayer();
}
