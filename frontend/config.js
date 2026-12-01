// Single source of truth for the API base URL. The two pages previously
// disagreed -- index.html used localhost, analytics.html used 127.0.0.1 --
// which breaks CORS and session reuse in some browsers.
window.API_BASE = window.localStorage.getItem("apiBase") || "http://127.0.0.1:5000";
