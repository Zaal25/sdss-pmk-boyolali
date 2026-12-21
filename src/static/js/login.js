(function () {
  "use strict";

  const AUTH_STORAGE_KEY = "sdss.auth.v1";
  const form = document.getElementById("login-form");
  const status = document.getElementById("login-status");

  function setStatus(message, isError) {
    if (!status) return;
    status.textContent = message || "";
    status.classList.toggle("is-error", Boolean(isError));
  }

  function safeNext(value) {
    const target = String(value || "/");
    if (!target.startsWith("/") || target.startsWith("//")) return "/";
    return target;
  }

  function normalizeUser(payload) {
    const user = payload?.user || payload?.data || {};
    return {
      id: user.id,
      username: user.username || "",
      role: String(user.role || "").toLowerCase(),
      nama: user.nama || user.nama_lengkap || user.username || "",
      unit_id: user.unit_id ?? null,
      permissions: Array.isArray(user.permissions) ? user.permissions : [],
      demo: false
    };
  }

  form?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const username = document.getElementById("login-username")?.value.trim() || "";
    const password = document.getElementById("login-password")?.value || "";

    if (!username || !password) {
      setStatus("Username dan password wajib diisi.", true);
      return;
    }

    const button = document.getElementById("btn-login");
    const fields = Array.from(form.querySelectorAll("input, button"));
    fields.forEach((field) => { field.disabled = true; });
    if (button) button.classList.add("is-loading");
    setStatus("Memeriksa akun…", false);

    try {
      const response = await fetch("/api/v1/auth/login", {
        method: "POST",
        credentials: "same-origin",
        headers: { Accept: "application/json", "Content-Type": "application/json" },
        body: JSON.stringify({ username, password })
      });
      const payload = await response.json().catch(() => ({}));

      if (!response.ok) {
        const message =
          response.status === 401 || response.status === 403
            ? payload?.error || "Username atau password salah."
            : payload?.error || `Login gagal (HTTP ${response.status}).`;
        setStatus(message, true);
        return;
      }

      const user = normalizeUser(payload);
      if (!user.role) {
        setStatus("Response login tidak memuat peran pengguna.", true);
        return;
      }

      try {
        sessionStorage.setItem(AUTH_STORAGE_KEY, JSON.stringify(user));
      } catch (error) {
        console.warn("[SDSS] Gagal menyimpan sesi:", error.message);
      }

      setStatus("Login berhasil. Mengalihkan…", false);
      window.location.assign(safeNext(form.dataset.next));
    } catch (error) {
      console.error("[SDSS] Login gagal:", error);
      setStatus("Gagal menghubungi server. Coba lagi.", true);
    } finally {
      fields.forEach((field) => { field.disabled = false; });
      button?.classList.remove("is-loading");
    }
  });

  document.getElementById("btn-toggle-password")?.addEventListener("click", (event) => {
    const input = document.getElementById("login-password");
    if (!input) return;
    const button = event.currentTarget;
    const show = input.type === "password";
    input.type = show ? "text" : "password";
    button.textContent = show ? "Sembunyi" : "Lihat";
    button.setAttribute("aria-label", show ? "Sembunyikan password" : "Tampilkan password");
    button.setAttribute("aria-pressed", String(show));
  });
})();
