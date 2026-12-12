// Thin wrapper around the backend. The admin password is held only in memory
// (and sessionStorage) and sent as a header — never baked into the page.
const KEY_STORAGE = "fanpage.adminKey";

export const admin = {
  get key() {
    return sessionStorage.getItem(KEY_STORAGE) || "";
  },
  set(key) {
    sessionStorage.setItem(KEY_STORAGE, key);
  },
  clear() {
    sessionStorage.removeItem(KEY_STORAGE);
  },
  get on() {
    return sessionStorage.getItem("fanpage.adminMode") === "1" && !!this.key;
  },
  set on(v) {
    sessionStorage.setItem("fanpage.adminMode", v ? "1" : "0");
  },
};

async function request(url, options = {}, adminRequest = false) {
  const headers = { ...(options.headers || {}) };
  if (adminRequest) headers["x-admin-key"] = admin.key;
  if (options.body && !(options.body instanceof FormData)) {
    headers["content-type"] = "application/json";
  }
  const res = await fetch(url, { ...options, headers });
  const isJson = (res.headers.get("content-type") || "").includes("application/json");
  const body = isJson ? await res.json() : {};
  if (!res.ok) {
    const err = new Error(body.error || `Request failed (${res.status})`);
    err.status = res.status;
    throw err;
  }
  return body;
}

export const api = {
  listFolders: () => request("/api/folders").then((r) => r.folders),

  getFolder: (id) =>
    request("/api/folders").then((r) => r.folders.find((f) => f.id === id) || null),

  verifyAdmin: (key) =>
    fetch("/api/admin/verify", {
      method: "POST",
      headers: { "x-admin-key": key },
    }).then((r) => {
      if (r.status === 401) throw new Error("Wrong password.");
      if (!r.ok) throw new Error("Could not reach the server.");
      return { ok: true };
    }),

  createFolder: (formData) =>
    request("/api/folders", { method: "POST", body: formData }, true).then((r) => r.folder),

  updateFolder: (id, formData) =>
    request(`/api/folders/${id}`, { method: "PATCH", body: formData }, true).then((r) => r.folder),

  deleteFolder: (id) => request(`/api/folders/${id}`, { method: "DELETE" }, true),

  addVideo: (folderId, payload) =>
    request(`/api/folders/${folderId}/videos`, {
      method: "POST",
      body: JSON.stringify(payload),
    }, true).then((r) => r.video),

  updateVideo: (folderId, videoId, payload) =>
    request(`/api/folders/${folderId}/videos/${videoId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }, true),

  reorderVideos: (folderId, videoIds) =>
    request(`/api/folders/${folderId}/videos/order`, {
      method: "PATCH",
      body: JSON.stringify({ videoIds }),
    }, true).then((r) => r.videos),

  deleteVideo: (folderId, videoId) =>
    request(`/api/folders/${folderId}/videos/${videoId}`, { method: "DELETE" }, true),
};
