(() => {
  "use strict";

  const dropzone = document.getElementById("dropzone");
  const input = document.getElementById("file-input");
  const scanlineEl = dropzone.querySelector(".scanline");
  const statusEl = document.getElementById("status");
  const resultsEl = document.getElementById("results");
  const readout = document.getElementById("stats-readout");

  // Server-rendered strings for the chosen language (see jobs/i18n.py).
  const I18N = JSON.parse(document.getElementById("i18n").textContent);

  const ACCEPTED = ["application/pdf", "image/jpeg", "image/png"];
  const POLL_DELAYS = [1000, 1500, 2000, 3000];
  const MAX_POLLS = 30;
  const STATS_INTERVAL_MS = 15000;

  const fmt = new Intl.NumberFormat(I18N.locale);
  const brl = new Intl.NumberFormat(I18N.locale, { style: "currency", currency: "BRL" });
  const sessionId = crypto.randomUUID(); // in-memory only; resets each visit
  let busy = false;

  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

  // {mb}/{pages} resolve from the server-provided limits, anything else from params.
  const fill = (tpl, params = {}) =>
    tpl.replace(/\{(\w+)\}/g, (match, key) => params[key] ?? I18N.limits[key] ?? match);
  const t = (key, params) => fill(I18N[key], params);
  // API errors carry a machine-readable code; translate when we know it,
  // otherwise fall back to the server's message (pt-BR, the API's language).
  const apiMessage = (body, fallbackKey) => {
    const known = I18N.errors[body.error];
    return known ? fill(known) : body.message || t(fallbackKey);
  };

  // ---------- language toggle ----------

  for (const button of document.querySelectorAll(".lang-btn:not(.active)")) {
    button.addEventListener("click", () => {
      document.cookie = `lang=${button.dataset.lang}; max-age=31536000; path=/; SameSite=Lax`;
      location.reload();
    });
  }

  // ---------- upload flow ----------

  // Shared scanning lifecycle for both entry points: local uploads and jobs
  // already created by the share-target endpoint.
  async function trackJob(startJob, statusText) {
    busy = true;
    setScanning(true);
    clearResults();
    showStatus(statusText);

    try {
      await poll(await startJob());
    } catch (err) {
      showError(err.message);
    } finally {
      busy = false;
      setScanning(false);
      input.value = "";
    }
  }

  async function handleFile(file) {
    if (busy || !file) return;
    if (file.size > I18N.limits.mb * 1024 * 1024) {
      showError(fill(I18N.errors.file_too_large));
      return;
    }
    if (file.type && !ACCEPTED.includes(file.type)) {
      showError(fill(I18N.errors.unsupported_file_type));
      return;
    }

    await trackJob(async () => {
      const form = new FormData();
      form.append("file", file);
      const res = await fetch("/api/jobs/", { method: "POST", body: form });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(apiMessage(body, "upload_failed"));
      return body.job_id;
    }, t("scanning", { name: file.name }));
  }

  async function poll(jobId) {
    for (let attempt = 0; attempt < MAX_POLLS; attempt++) {
      await sleep(POLL_DELAYS[Math.min(attempt, POLL_DELAYS.length - 1)]);
      const res = await fetch(`/api/jobs/${jobId}/`);
      const body = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(apiMessage(body, "job_missing"));
      if (body.status === "done") {
        showResults(body.results);
        return;
      }
      if (body.status === "error") {
        throw new Error(apiMessage(body, "job_failed"));
      }
    }
    throw new Error(t("still_processing"));
  }

  // ---------- rendering ----------

  function setScanning(on) {
    dropzone.classList.toggle("scanning", on);
    scanlineEl.hidden = !on;
  }

  function showStatus(text, isError = false) {
    statusEl.textContent = text;
    statusEl.classList.toggle("error", isError);
    statusEl.hidden = false;
  }

  function showError(message) {
    showStatus(message, true);
  }

  function clearResults() {
    resultsEl.textContent = "";
    resultsEl.hidden = true;
  }

  function showResults(results) {
    const label = results.length === 1 ? t("found_one") : t("found_many", { n: results.length });
    showStatus(`${label}${t("copy_hint")}`);
    resultsEl.textContent = "";

    for (const item of results) {
      const article = document.createElement("article");
      article.className = "result";

      const head = document.createElement("div");
      head.className = "result-head";

      const meta = document.createElement("span");
      meta.className = "result-meta";
      const badge = document.createElement("span");
      badge.className = "kind-badge";
      badge.textContent = I18N.kinds[item.kind] || item.kind || "";
      const pageLabel = document.createElement("span");
      pageLabel.textContent = t("page", { n: item.page });
      meta.append(badge, pageLabel);

      const button = document.createElement("button");
      button.type = "button";
      button.className = "copy-btn";
      button.textContent = t("copy");
      button.addEventListener("click", () => copyPayload(button, item.payload));

      head.append(meta, button);

      const code = document.createElement("code");
      code.className = "payload";
      code.textContent = item.payload;

      article.append(head, ...inspectionBlock(item), code);
      resultsEl.append(article);
    }

    const again = document.createElement("button");
    again.type = "button";
    again.className = "again-btn";
    again.textContent = t("again");
    again.addEventListener("click", () => {
      clearResults();
      statusEl.hidden = true;
      input.click();
    });
    resultsEl.append(again);

    resultsEl.hidden = false;
  }

  // Typed fields + safety warnings for one result (jobs/inspect.py contract).
  // Returns [] for plain text, so the card looks exactly like before.
  function inspectionBlock(item) {
    const nodes = [];
    const fields = item.fields || {};

    const dl = document.createElement("dl");
    dl.className = "fields";
    // Iterate the label map, not the fields: jsonb scrambles key order, and
    // the map's order (payee/amount first) is the display order we want.
    for (const [key, label] of Object.entries(I18N.field_labels)) {
      const value = fields[key];
      if (value === undefined || typeof value === "boolean" || value === "") continue;
      const dt = document.createElement("dt");
      dt.textContent = label;
      const dd = document.createElement("dd");
      dd.textContent = item.kind === "pix" && key === "amount" ? brl.format(value) : value;
      if (item.kind === "wifi" && key === "password") {
        const mini = document.createElement("button");
        mini.type = "button";
        mini.className = "copy-btn mini";
        mini.textContent = t("copy");
        mini.addEventListener("click", () => copyPayload(mini, value));
        dd.append(" ", mini);
      }
      dl.append(dt, dd);
    }
    if (dl.childElementCount > 0) nodes.push(dl);

    const warnings = [];
    if (item.kind === "pix" && fields.crc_ok === false) warnings.push(t("warn_crc"));
    if (item.kind === "url") {
      if (!fields.https) warnings.push(t("warn_http"));
      if (fields.shortener) warnings.push(t("warn_shortener"));
      if (fields.punycode) warnings.push(t("warn_punycode"));
    }
    if (item.kind === "otp") warnings.push(t("warn_otp"));
    for (const warning of warnings) {
      const p = document.createElement("p");
      p.className = "field-warn";
      p.textContent = `! ${warning}`;
      nodes.push(p);
    }
    return nodes;
  }

  async function copyPayload(button, payload) {
    let copied = false;
    try {
      await navigator.clipboard.writeText(payload);
      copied = true;
    } catch {
      // clipboard API unavailable (e.g. non-HTTPS): fall back to a hidden textarea
      const textarea = document.createElement("textarea");
      textarea.value = payload;
      textarea.style.position = "fixed";
      textarea.style.opacity = "0";
      document.body.append(textarea);
      textarea.select();
      copied = document.execCommand("copy");
      textarea.remove();
    }
    button.textContent = copied ? t("copied") : t("copy_failed");
    button.classList.toggle("copied", copied);
    setTimeout(() => {
      button.textContent = t("copy");
      button.classList.remove("copied");
    }, 2000);
  }

  // ---------- drop zone wiring ----------

  dropzone.addEventListener("click", (event) => {
    if (event.target.closest("label")) return; // label already opens the picker
    input.click();
  });

  dropzone.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      input.click();
    }
  });

  input.addEventListener("change", () => handleFile(input.files[0]));

  for (const type of ["dragenter", "dragover"]) {
    dropzone.addEventListener(type, (event) => {
      event.preventDefault();
      dropzone.classList.add("dragover");
    });
  }
  for (const type of ["dragleave", "drop"]) {
    dropzone.addEventListener(type, (event) => {
      event.preventDefault();
      dropzone.classList.remove("dragover");
    });
  }
  dropzone.addEventListener("drop", (event) => {
    handleFile(event.dataTransfer.files[0]);
  });

  // Paste a screenshot (or copied file) anywhere on the page.
  document.addEventListener("paste", (event) => {
    const file = event.clipboardData && event.clipboardData.files[0];
    if (file) {
      event.preventDefault();
      handleFile(file);
    }
  });

  // ---------- share-target hand-off ----------

  // /share redirects here with ?job=<id> (created, poll it) or
  // ?share_error=<code> (rejected, localize it). Clean the URL either way.
  {
    const params = new URLSearchParams(location.search);
    const sharedJob = params.get("job");
    const shareError = params.get("share_error");
    if (sharedJob || shareError) {
      history.replaceState(null, "", "/");
      if (sharedJob) {
        trackJob(() => sharedJob, t("scanning_shared"));
      } else {
        showError(apiMessage({ error: shareError }, "job_failed"));
      }
    }
  }

  // ---------- live stats + presence ----------

  async function statsTick() {
    fetch("/api/presence/", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: sessionId }),
    }).catch(() => {});

    try {
      const res = await fetch("/api/stats/");
      if (!res.ok) throw new Error();
      const s = await res.json();
      const people = s.online_now === 1 ? t("one_online") : t("many_online");
      const bar = "▓".repeat(Math.max(1, Math.min(s.online_now, 12)));
      readout.textContent =
        `> ${fmt.format(s.files_processed)} ${t("stats_files")}\n` +
        `> ${fmt.format(s.qr_codes_found)} ${t("stats_qr")}\n` +
        `> ${bar} ${fmt.format(s.online_now)} ${people}`;
    } catch {
      readout.textContent = t("stats_offline");
    }
  }

  statsTick();
  setInterval(statsTick, STATS_INTERVAL_MS);

  // ---------- PWA ----------

  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }
})();
