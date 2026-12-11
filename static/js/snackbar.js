/* Snackbox — Live polling, thema-wissel, taggen en lightbox */

(function () {
  "use strict";

  const POLL_INTERVAL_MS = Number(document.body.dataset.refreshMs) || 2000;
  let lastKnownTotalCount = null;
  let lightboxOpen = false;
  let reloadPending = false;

  // Thema-dropdown (Basis / Twix / Mars / Bounty)
  const themeSelect = document.getElementById("theme-select");
  if (themeSelect) {
    const savedTheme = localStorage.getItem("snackbox_theme") || "basis";
    themeSelect.value = savedTheme;
    document.documentElement.setAttribute("data-theme", savedTheme);
    themeSelect.addEventListener("change", () => {
      const chosen = themeSelect.value;
      document.documentElement.setAttribute("data-theme", chosen);
      localStorage.setItem("snackbox_theme", chosen);
    });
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
    div.textContent = str;
    return div.innerHTML;
  }

  function updateScale(bakStatus) {
    if (!bakStatus) return;
    const weightEl = document.getElementById("lcd-weight");
    const meterEl = document.getElementById("scale-meter-fill");
    if (weightEl) {
      weightEl.textContent = `${Number(bakStatus.huidig_gewicht).toFixed(1)} g`;
    }
    if (meterEl) {
      meterEl.style.width = `${bakStatus.vulpercentage}%`;
    }
  }

  function updateDashboard(data) {
    const stats = data.stats;
    if (!stats) return;

    const todayCount = document.getElementById("kpi-today-count");
    const todayGrams = document.getElementById("kpi-today-grams");
    const peakHour = document.getElementById("kpi-peak-hour");
    const peakSub = document.getElementById("kpi-peak-sub");
    const totalGrams = document.getElementById("kpi-total-grams");
    const totalSub = document.getElementById("kpi-total-sub");

    if (todayCount) todayCount.textContent = `${stats.vandaag.aantal}x`;
    if (todayGrams) todayGrams.textContent = `${Number(stats.vandaag.totaal_gram).toFixed(1)} g`;
    if (peakHour) peakHour.textContent = stats.piekuur.label;
    if (peakSub) peakSub.textContent = `${stats.piekuur.aantal}x pakmomenten in dit uur`;
    if (totalGrams) totalGrams.textContent = `${Math.round(stats.totaal.totaal_gram)} g`;
    if (totalSub) {
      totalSub.textContent = `${stats.totaal.aantal}x • gem. ${Number(stats.totaal.gem_gram).toFixed(1)} g/keer`;
    }

    // 01 — Gram per dag
    const dailyChart = document.getElementById("daily-chart");
    if (dailyChart && Array.isArray(stats.per_dag)) {
      const maxG = Math.max(10, ...stats.per_dag.map((d) => d.totaal_gram));
      dailyChart.innerHTML = stats.per_dag
        .map((d) => {
          const pct = Math.round((d.totaal_gram / maxG) * 100);
          return `
            <div class="mix-bcol" title="${escapeHtml(d.datum)}: ${d.aantal}x (${d.totaal_gram}g)">
              <span>${Math.round(d.totaal_gram)}g</span>
              <div class="mix-btrack"><div class="mix-bfill" style="height: ${pct}%;"></div></div>
              <span>${escapeHtml(d.dag_kort)} <small>(${d.aantal}x)</small></span>
            </div>`;
        })
        .join("");
    }

    // 02 — Pakmomenten per uur
    const hourChart = document.getElementById("hour-chart");
    if (hourChart && Array.isArray(stats.piekuren)) {
      const maxC = Math.max(1, ...stats.piekuren.map((h) => h.aantal));
      hourChart.innerHTML = stats.piekuren
        .map((h) => {
          const pct = Math.round((h.aantal / maxC) * 100);
          const isPeak = h.aantal === maxC && h.aantal > 0;
          return `
            <div class="mix-hcol" title="${escapeHtml(h.label)}:00 — ${h.aantal}x (${h.totaal_gram}g)">
              <div class="mix-htrack">
                <div class="mix-hfill ${isPeak ? "peak" : ""}" style="height: ${pct}%;"></div>
              </div>
              <span class="mix-hlbl">${h.uur % 3 === 0 ? escapeHtml(h.label) : ""}</span>
            </div>`;
        })
        .join("");
    }

    // Laatste pakmomenten
    const receiptList = document.getElementById("receipt-list");
    if (receiptList && Array.isArray(data.recent_events)) {
      if (data.recent_events.length === 0) {
        receiptList.innerHTML = `<div class="mix-row"><span>Nog geen pakmomenten gemeten.</span></div>`;
      } else {
        receiptList.innerHTML = data.recent_events
          .map(
            (ev) => `
            <div class="mix-row">
              <span>${escapeHtml(ev.persoon)} • ${escapeHtml(ev.datum.slice(5))} ${escapeHtml(ev.tijd.slice(0, 5))}</span>
              <strong>-${Number(ev.gram).toFixed(1)} g</strong>
            </div>`
          )
          .join("");
      }
    }

    // Top snackers
    const snackerList = document.getElementById("snacker-list");
    if (snackerList && Array.isArray(stats.top_snackers)) {
      if (stats.top_snackers.length === 0) {
        snackerList.innerHTML = `<div class="mix-row"><span>Nog geen pakmomenten</span></div>`;
      } else {
        snackerList.innerHTML = stats.top_snackers
          .map(
            (s, i) => `
            <div class="mix-row">
              <span>#${i + 1} ${escapeHtml(s.persoon)}</span>
              <strong>${Number(s.totaal_gram).toFixed(1)} g (${s.aantal}x)</strong>
            </div>`
          )
          .join("");
      }
    }
  }

  async function refreshLive() {
    try {
      const res = await fetch("/api/stats", { cache: "no-store" });
      if (!res.ok) return;
      const data = await res.json();
      updateScale(data.bak_status);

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
      // Negeer tijdelijke netwerkonderbreking (NFR 2)
    }
  }

  async function postJson(url, body = {}) {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    return res.json();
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
    const card = img.closest(".polaroid");
    const parts = [
      card.querySelector(".polaroid-meta strong"),
      card.querySelector(".gram-sticker"),
      card.querySelector(".tag-badge"),
    ]
      .map((el) => (el ? el.textContent.trim() : ""))
      .filter(Boolean);
    lightboxImg.src = img.src;
    lightboxImg.alt = img.alt;
    lightboxCaption.textContent = parts.join(" • ");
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
      const img = e.target.closest(".polaroid-img-wrap img");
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
        const res = await fetch("/api/settings", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(formValues()),
        });
        const data = await res.json();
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
          const res = await fetch("/api/settings/test-buzzer", { method: "POST" });
          const data = await res.json();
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
