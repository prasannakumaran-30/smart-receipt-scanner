// Single source of truth for the API base URL. The backend now serves these
// pages itself (visit http://127.0.0.1:5000/ directly), so the common case
// is same-origin -- no separate static server, no CORS, no second terminal.
// The override still exists for the old two-process setup or a different
// backend host.
window.API_BASE =
  window.localStorage.getItem("apiBase") ||
  (window.location.protocol === "file:" ? "http://127.0.0.1:5000" : "");
