/* =============================================================================
   MODUL AUTENTIKASI JWT CLIENT (frontend/js/auth-client.js)
   Menangani penyimpanan token Bearer JWT, header otorisasi, & pembersihan sesi.
   ============================================================================= */
(function (global) {
  const TOKEN_KEY = "freshlog_jwt_token";

  function getFreshlogToken() {
    try {
      return localStorage.getItem(TOKEN_KEY) || "";
    } catch (e) {
      return "";
    }
  }

  function setFreshlogToken(token) {
    try {
      if (token) {
        localStorage.setItem(TOKEN_KEY, String(token));
      } else {
        localStorage.removeItem(TOKEN_KEY);
      }
    } catch (e) {}
  }

  function clearFreshlogToken() {
    try {
      localStorage.removeItem(TOKEN_KEY);
    } catch (e) {}
  }

  function getAuthHeaders(extraHeaders = {}) {
    const headers = Object.assign({}, extraHeaders);
    const token = getFreshlogToken();
    if (token) {
      headers["Authorization"] = `Bearer ${token}`;
    }
    return headers;
  }

  async function freshlogApiFetch(url, options = {}) {
    const opts = Object.assign({}, options);
    const isFormData = typeof FormData !== "undefined" && opts.body instanceof FormData;
    const baseHeaders = isFormData ? {} : { "Content-Type": "application/json" };
    opts.headers = getAuthHeaders(Object.assign(baseHeaders, opts.headers || {}));
    return fetch(url, opts);
  }

  global.getFreshlogToken = getFreshlogToken;
  global.setFreshlogToken = setFreshlogToken;
  global.clearFreshlogToken = clearFreshlogToken;
  global.getAuthHeaders = getAuthHeaders;
  global.freshlogApiFetch = freshlogApiFetch;
})(window);
