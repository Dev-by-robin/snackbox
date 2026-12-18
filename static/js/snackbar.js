/* Snackbox — live verversen, licht/donker, taggen en lightbox */

(function () {
  "use strict";

  const POLL_INTERVAL_MS = Number(document.body.dataset.refreshMs) || 2000;
  let lastKnownTotalCount = null;
  let lightboxOpen = false;
  let reloadPending = false;

  // Licht/donker. Zonder eigen keuze volgt de pagina het apparaat.
  const root = document.documentElement;
  const darkQuery = window.matchMedia("(prefers-color-scheme: dark)");
  const themeToggle = document.getElementById("theme-toggle");
  if (themeToggle) {
    themeToggle.addEventListener("click", () => {
      const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      root.setAttribute("data-theme", next);
      localStorage.setItem("snackbox_theme", next);
    });
  }
  darkQuery.addEventListener("change", (e) => {
    const saved = localStorage.getItem("snackbox_theme");
    if (saved !== "light" && saved !== "dark") {
      root.setAttribute("data-theme", e.matches ? "dark" : "light");
    }
  });

  const liveEl = document.getElementById("live");
  function setLive(ok) {
    if (!liveEl) return;
    liveEl.classList.toggle("is-off", !ok);
    liveEl.textContent = ok ? "Live" : "Offline";
  }

  const toastEl = document.getElementById("toast");
  let toastTimer = null;

  function showToast(message) {
    if (!toastEl) return;
    toastEl.textContent = message;
    toastEl.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toastEl.classList.remove("show"), 3000);
  }

  function escapeHtml(str) {
    const div = document.createElement("div");
    div.textContent = String(str);
    return div.innerHTML;
  }

  function setText(id, text) {
    const el = document.getElementById(id);
    if (el) el.textContent = text;
  }

  function datumKort(datum, tijd) {
    // "2026-12-18", "12:41:07" -> "18-12 · 12:41"
    return `${datum.slice(8, 10)}-${datum.slice(5, 7)} · ${tijd.slice(0, 5)}`;
  }

  function updateScale(bakStatus) {
    if (!bakStatus) return;
    setText("lcd-weight", `${Number(bakStatus.huidig_gewicht).toFixed(1)} g`);
    const pct = Number(bakStatus.vulpercentage);
    const laag = pct < 20; // zelfde grens als in templates/dashboard.html
    setText("scale-pct", `${pct}% vol${laag ? " · bijna leeg" : ""}`);
    const tegel = document.getElementById("kpi-scale");
    if (tegel) {
      tegel.style.setProperty("--vul", `${pct}%`);
      tegel.classList.toggle("is-low", laag);
    }
  }

  // Dezelfde opbouw als templates/dashboard.html; houd die twee gelijk.
  function updateDashboard(data) {
    const stats = data.stats;
    if (!stats) return;

    setText("kpi-today-count", `${stats.vandaag.aantal}x`);
    setText("kpi-today-grams", `${Number(stats.vandaag.totaal_gram).toFixed(1)} g`);
    setText("kpi-peak-hour", stats.piekuur.label);
    setText("kpi-peak-sub", `${stats.piekuur.aantal}x in dit uur`);
    setText("kpi-total-grams", `${Math.round(stats.totaal.totaal_gram)} g`);
    setText("kpi-total-sub", `${stats.totaal.aantal}x · gem. ${Number(stats.totaal.gem_gram).toFixed(1)} g`);

    const dailyChart = document.getElementById("daily-chart");
    if (dailyChart && Array.isArray(stats.per_dag)) {
      const maxG = Math.max(10, ...stats.per_dag.map((d) => d.totaal_gram));
      const laatste = stats.per_dag.length - 1;
      dailyChart.innerHTML = stats.per_dag
        .map((d, i) => `
          <div class="col${i === laatste ? " is-hl" : ""}" title="${escapeHtml(d.datum)}: ${d.aantal}x (${d.totaal_gram} g)">
            <span class="col-val">${Math.round(d.totaal_gram)}</span>
            <div class="col-track"><div class="col-fill" style="height: ${Math.round((d.totaal_gram / maxG) * 100)}%;"></div></div>
            <span class="col-lbl">${i === laatste ? "Vandaag" : escapeHtml(d.dag_kort)}</span>
          </div>`)
        .join("");
    }

    const hourChart = document.getElementById("hour-chart");
    if (hourChart && Array.isArray(stats.piekuren)) {
      const maxC = Math.max(1, ...stats.piekuren.map((h) => h.aantal));
      hourChart.innerHTML = stats.piekuren
        .map((h) => `
          <div class="col${h.aantal === maxC && h.aantal > 0 ? " is-hl" : ""}" title="${escapeHtml(h.label)}:00 — ${h.aantal}x (${h.totaal_gram} g)">
            <div class="col-track"><div class="col-fill" style="height: ${Math.round((h.aantal / maxC) * 100)}%;"></div></div>
            <span class="col-lbl">${h.uur % 3 === 0 ? escapeHtml(h.label) : ""}</span>
          </div>`)
        .join("");
    }

    const snackerList = document.getElementById("snacker-list");
    if (snackerList && Array.isArray(stats.top_snackers)) {
      const maxS = (stats.top_snackers[0] && stats.top_snackers[0].totaal_gram) || 1;
      snackerList.innerHTML = stats.top_snackers.length
        ? stats.top_snackers
            .map((s) => `
              <li class="rank-row">
                <span class="rank-name">${escapeHtml(s.persoon)}</span>
                <span class="rank-val">${Math.round(s.totaal_gram)} g · ${s.aantal}x</span>
                <span class="rank-bar"><i style="width: ${Math.round((s.totaal_gram / maxS) * 100)}%;"></i></span>
              </li>`)
            .join("")
        : `<li class="empty">Nog geen pakmomenten</li>`;
    }

    const receiptList = document.getElementById("receipt-list");
    if (receiptList && Array.isArray(data.recent_events)) {
      receiptList.innerHTML = data.recent_events.length
        ? data.recent_events
            .map((ev) => `
              <li class="feed-row">
                <span class="avatar" aria-hidden="true">${escapeHtml(ev.persoon.slice(0, 1).toUpperCase())}</span>
                <span class="feed-main">
                  <strong>${escapeHtml(ev.persoon)}</strong>
                  <small>${escapeHtml(datumKort(ev.datum, ev.tijd))}</small>
                </span>
                <span class="feed-val">&minus;${Number(ev.gram).toFixed(1)} g</span>
              </li>`)
            .join("")
        : `<li class="empty">Nog geen pakmomenten gemeten.</li>`;
    }
  }

  async function refreshLive() {
    try {
      const res = await fetch("/api/stats", { cache: "no-store" });
      if (!res.ok) {
        setLive(false);
        return;
      }
      const data = await res.json();
      setLive(true);
      updateScale(data.bak_status);
      if (typeof data.buzzer_aan === "boolean") toonBuzzer(data.buzzer_aan);

      const page = document.body.dataset.page;
      if (page === "dashboard") {
        updateDashboard(data);
      } else if (page === "hall_of_shame") {
        const currentTotal = data.stats?.totaal?.aantal ?? null;
        if (lastKnownTotalCount !== null && currentTotal !== null && currentTotal > lastKnownTotalCount) {
          if (lightboxOpen) {
            reloadPending = true;
          } else {
            window.location.reload();
          }
        }
        lastKnownTotalCount = currentTotal;
      }
    } catch (_) {
      setLive(false); // tijdelijke netwerkonderbreking (NFR 2), volgende ronde opnieuw
    }
  }

  // POST met JSON. Stuurt het CSRF-token mee (alleen aanwezig als je bent ingelogd).
  // Is de sessie verlopen (401), dan ga je terug naar de loginpagina.
  const csrfMeta = document.querySelector("meta[name='csrf-token']");
  async function postJson(url, body = {}) {
    const headers = { "Content-Type": "application/json" };
    if (csrfMeta) headers["X-CSRF-Token"] = csrfMeta.content;
    const res = await fetch(url, { method: "POST", headers, body: JSON.stringify(body) });
    if (res.status === 401) {
      window.location.href = `/login?next=${encodeURIComponent(window.location.pathname)}`;
      return { ok: false, error: "Log opnieuw in" };
    }
    return res.json();
  }

  // Buzzer aan/uit op het dashboard. Alleen de beheerder kan schakelen (er is dan een CSRF-token);
  // wie niet is ingelogd gaat naar de login en komt daarna terug op het dashboard.
  const buzzerBtn = document.getElementById("buzzer-toggle");
  let buzzerBezig = false;

  function toonBuzzer(aan) {
    if (!buzzerBtn || buzzerBezig) return;
    buzzerBtn.classList.toggle("is-off", !aan);
    buzzerBtn.setAttribute("aria-pressed", aan ? "true" : "false");
    setText("buzzer-label", aan ? "Buzzer aan" : "Buzzer uit");
    if (csrfMeta) buzzerBtn.title = `Klik om de buzzer ${aan ? "uit" : "aan"} te zetten`;
  }

  if (buzzerBtn) {
    buzzerBtn.addEventListener("click", async () => {
      if (!csrfMeta) {
        window.location.href = buzzerBtn.dataset.loginUrl;
        return;
      }
      const nieuw = buzzerBtn.getAttribute("aria-pressed") !== "true";
      buzzerBezig = true;
      buzzerBtn.disabled = true;
      try {
        const data = await postJson("/api/settings", { BUZZER_ENABLED: nieuw });
        buzzerBezig = false;
        if (data.ok) {
          toonBuzzer(data.settings.BUZZER_ENABLED);
          showToast(data.settings.BUZZER_ENABLED ? "Buzzer staat aan" : "Buzzer staat uit");
        } else {
          showToast(data.error || "Schakelen mislukt");
        }
      } catch (_) {
        showToast("Geen verbinding met de Snackbox");
      } finally {
        buzzerBezig = false;
        buzzerBtn.disabled = false;
      }
    });
  }

  // Inline taggen op Hall of Shame
  document.querySelectorAll(".tag-form").forEach((form) => {
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const eventId = form.dataset.eventId;
      const input = form.querySelector("input[name='persoon']");
      const persoon = (input?.value || "").trim() || "Onbekend";
      const res = await postJson(`/api/events/${eventId}/tag`, { persoon });
      if (res.ok) {
        const badge = document.getElementById(`tag-label-${eventId}`);
        if (badge) badge.textContent = res.persoon;
        showToast(`Getagd als ${res.persoon}`);
      }
    });
  });

  // Foto vergroten (Hall of Shame)
  const lightbox = document.getElementById("lightbox");
  const lightboxImg = document.getElementById("lightbox-img");
  const lightboxCaption = document.getElementById("lightbox-caption");

  function openLightbox(img) {
    const card = img.closest(".shot");
    const parts = [".shot-who", ".shot-date", ".shot-gram"]
      .map((sel) => card.querySelector(sel))
      .map((el) => (el ? el.textContent.trim() : ""))
      .filter(Boolean);
    lightboxImg.src = img.src;
    lightboxImg.alt = img.alt;
    lightboxCaption.textContent = parts.join(" · ");
    lightbox.classList.add("open");
    lightboxOpen = true;
  }

  function closeLightbox() {
    lightbox.classList.remove("open");
    lightboxOpen = false;
    if (reloadPending) {
      window.location.reload();
    }
  }

  if (lightbox) {
    document.getElementById("shame-grid").addEventListener("click", (e) => {
      const img = e.target.closest(".shot-media img");
      if (img) openLightbox(img);
    });
    lightbox.addEventListener("click", (e) => {
      if (e.target !== lightboxImg) closeLightbox();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && lightboxOpen) closeLightbox();
    });
  }

  // Instellingenpagina
  const settingsForm = document.getElementById("settings-form");
  if (settingsForm) {
    settingsForm.querySelectorAll("input[data-type='bool']").forEach((box) => {
      box.addEventListener("change", () => {
        box.nextElementSibling.textContent = box.checked ? "Aan" : "Uit";
      });
    });

    function formValues() {
      const out = {};
      settingsForm.querySelectorAll("input[data-type]").forEach((el) => {
        out[el.name] = el.dataset.type === "bool" ? el.checked : el.value;
      });
      return out;
    }

    function fillForm(values) {
      settingsForm.querySelectorAll("input[data-type]").forEach((el) => {
        if (!(el.name in values)) return;
        if (el.dataset.type === "bool") {
          el.checked = !!values[el.name];
          el.nextElementSibling.textContent = el.checked ? "Aan" : "Uit";
        } else {
          el.value = values[el.name];
        }
      });
    }

    settingsForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const data = await postJson("/api/settings", formValues());
        if (data.ok) {
          fillForm(data.settings); // laat zien wat er echt is opgeslagen (binnen min/max)
          showToast("Instellingen opgeslagen");
        } else {
          showToast(data.error || "Opslaan mislukt");
        }
      } catch (_) {
        showToast("Geen verbinding met de Snackbox");
      }
    });

    document.getElementById("btn-reset").addEventListener("click", async () => {
      if (!window.confirm("Alle instellingen terugzetten naar de standaardwaarden?")) return;
      const data = await postJson("/api/settings/reset");
      if (data.ok) {
        fillForm(data.settings);
        showToast("Standaardwaarden hersteld");
      }
    });

    const testBtn = document.getElementById("btn-test-buzzer");
    if (testBtn) {
      testBtn.addEventListener("click", async () => {
        // eerst opslaan, zodat de test de ingevulde waarden gebruikt
        settingsForm.requestSubmit();
        await new Promise((r) => setTimeout(r, 400));
        try {
          const data = await postJson("/api/settings/test-buzzer");
          showToast(data.ok ? "Buzzer test gestart" : data.error || "Test mislukt");
        } catch (_) {
          showToast("Geen verbinding met de Snackbox");
        }
      });
    }

    const wisInput = document.getElementById("wis-bevestig");
    const wisBtn = document.getElementById("btn-wis");
    wisInput.addEventListener("input", () => {
      wisBtn.disabled = wisInput.value.trim() !== "WISSEN";
    });
    wisBtn.addEventListener("click", async () => {
      const res = await postJson("/api/data/wis", { bevestiging: wisInput.value.trim() });
      if (res.ok) {
        showToast(`${res.verwijderd} pakmomenten gewist`);
        wisInput.value = "";
        wisBtn.disabled = true;
      } else {
        showToast(res.error || "Wissen mislukt");
      }
    });
  }

  refreshLive();
  setInterval(refreshLive, POLL_INTERVAL_MS);
})();
