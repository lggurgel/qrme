(() => {
  "use strict";

  const dropzone = document.getElementById("dropzone");
  const input = document.getElementById("file-input");
  const scanlineEl = dropzone.querySelector(".scanline");
  const statusEl = document.getElementById("status");
  const resultsEl = document.getElementById("results");
  const readout = document.getElementById("stats-readout");

  const MAX_MB = 15;
  const ACCEPTED = ["application/pdf", "image/jpeg", "image/png"];
  const POLL_DELAYS = [1000, 1500, 2000, 3000];
  const MAX_POLLS = 30;
  const STATS_INTERVAL_MS = 15000;

  const fmt = new Intl.NumberFormat("pt-BR");
  const sessionId = crypto.randomUUID(); // in-memory only; resets each visit
  let busy = false;

  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

  // ---------- upload flow ----------

  async function handleFile(file) {
    if (busy || !file) return;
    if (file.size > MAX_MB * 1024 * 1024) {
      showError(`Arquivo muito grande (máx. ${MAX_MB} MB).`);
      return;
    }
    if (file.type && !ACCEPTED.includes(file.type)) {
      showError("Envie um PDF, JPG ou PNG.");
      return;
    }

    busy = true;
    setScanning(true);
    clearResults();
    showStatus(`escaneando ${file.name}…`);

    try {
      const form = new FormData();
      form.append("file", file);
      const res = await fetch("/api/jobs/", { method: "POST", body: form });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(body.message || "Falha no envio. Tente novamente.");
      await poll(body.job_id);
    } catch (err) {
      showError(err.message);
    } finally {
      busy = false;
      setScanning(false);
      input.value = "";
    }
  }

  async function poll(jobId) {
    for (let attempt = 0; attempt < MAX_POLLS; attempt++) {
      await sleep(POLL_DELAYS[Math.min(attempt, POLL_DELAYS.length - 1)]);
      const res = await fetch(`/api/jobs/${jobId}/`);
      const body = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(body.message || "Não encontramos esse trabalho.");
      if (body.status === "done") {
        showResults(body.results);
        return;
      }
      if (body.status === "error") {
        throw new Error(body.message || "Não foi possível processar o arquivo.");
      }
    }
    throw new Error("Ainda processando… aguarde alguns segundos e recarregue a página.");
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
    const label = results.length === 1 ? "1 código encontrado" : `${results.length} códigos encontrados`;
    showStatus(`${label} — toque em copiar e cole no app do seu banco.`);
    resultsEl.textContent = "";

    for (const item of results) {
      const article = document.createElement("article");
      article.className = "result";

      const head = document.createElement("div");
      head.className = "result-head";

      const pageLabel = document.createElement("span");
      pageLabel.textContent = `página ${item.page}`;

      const button = document.createElement("button");
      button.type = "button";
      button.className = "copy-btn";
      button.textContent = "copiar";
      button.addEventListener("click", () => copyPayload(button, item.payload));

      head.append(pageLabel, button);

      const code = document.createElement("code");
      code.className = "payload";
      code.textContent = item.payload;

      article.append(head, code);
      resultsEl.append(article);
    }

    const again = document.createElement("button");
    again.type = "button";
    again.className = "again-btn";
    again.textContent = "escanear outro arquivo";
    again.addEventListener("click", () => {
      clearResults();
      statusEl.hidden = true;
      input.click();
    });
    resultsEl.append(again);

    resultsEl.hidden = false;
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
    button.textContent = copied ? "copiado ✓" : "erro :(";
    button.classList.toggle("copied", copied);
    setTimeout(() => {
      button.textContent = "copiar";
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
      const people = s.online_now === 1 ? "pessoa on-line agora" : "pessoas on-line agora";
      const bar = "▓".repeat(Math.max(1, Math.min(s.online_now, 12)));
      readout.textContent =
        `> ${fmt.format(s.files_processed)} boletos lidos\n` +
        `> ${fmt.format(s.qr_codes_found)} qr codes decodificados\n` +
        `> ${bar} ${fmt.format(s.online_now)} ${people}`;
    } catch {
      readout.textContent = "> contadores indisponíveis no momento";
    }
  }

  statsTick();
  setInterval(statsTick, STATS_INTERVAL_MS);
})();
