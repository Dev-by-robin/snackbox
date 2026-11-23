/* Snackbox: verversen, testknoppen en taggen */

(function () {
  "use strict";

  const POLL_INTERVAL_MS = Number(document.body.dataset.refreshMs) || 2000;
  let lastKnownTotalCount = null;
  let lightboxOpen = false;
  let reloadPending = false;

  const toastEl = document.getElementById("toast");
  let toastTimer = null;

  function showToast(message) {
    if (!toastEl) return;
    toastEl.textContent = message;
    toastEl.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toastEl.classList.remove("show"), 3200);
  }

  function escapeHtml(str) {
    const div = document.createElement("div");
    div.textContent = str;
    return div.innerHTML;
  }

  function updateScaleStrip(bakStatus) {
    if (!bakStatus) return;
    const weightEl = document.getElementById("lcd-weight");
    const meterEl = document.getElementById("scale-meter-fill");
    const msgEl = document.getElementById("sensor-msg");

    if (weightEl) {
      weightEl.textContent = `${Number(bakStatus.huidig_gewicht).toFixed(1)} g`;
    }
    if (meterEl) {
      meterEl.style.width = `${bakStatus.vulpercentage}%`;
    }
    if (msgEl && bakStatus.laatste_melding) {
      msgEl.textContent = bakStatus.laatste_melding;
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

    // Gram per dag
    const dailyChart = document.getElementById("daily-chart");
    if (dailyChart && Array.isArray(stats.per_dag)) {
      const maxG = Math.max(10, ...stats.per_dag.map((d) => d.totaal_gram));
      dailyChart.innerHTML = stats.per_dag
        .map((d, idx) => {
          const pct = Math.round((d.totaal_gram / maxG) * 100);
          const isLast = idx === stats.per_dag.length - 1;
          return `
            <div class="bar-col" title="${escapeHtml(d.datum)}: ${d.aantal}x (${d.totaal_gram}g)">
              <span class="bar-val">${Math.round(d.totaal_gram)}g</span>
              <div class="bar-track">
                <div class="bar-fill ${isLast ? "mustard" : ""}" style="height: ${pct}%;"></div>
              </div>
              <span class="bar-lbl">${escapeHtml(d.dag_kort)}<small>${d.aantal}x</small></span>
            </div>`;
        })
        .join("");
    }

    // Pakmomenten per uur
    const hourChart = document.getElementById("hour-chart");
    if (hourChart && Array.isArray(stats.piekuren)) {
      const maxC = Math.max(1, ...stats.piekuren.map((h) => h.aantal));
      hourChart.innerHTML = stats.piekuren
        .map((h) => {
          const pct = Math.round((h.aantal / maxC) * 100);
          const isPeak = h.aantal === maxC && h.aantal > 0;
          return `
            <div class="hour-col" title="${escapeHtml(h.label)}:00 — ${h.aantal}x (${h.totaal_gram}g)">
              <div class="hour-track">
                <div class="hour-fill ${isPeak ? "peak" : ""}" style="height: ${pct}%;"></div>
              </div>
              <span class="hour-lbl">${h.uur % 3 === 0 ? escapeHtml(h.label) : ""}</span>
            </div>`;
        })
        .join("");
    }

    // Laatste pakmomenten
    const receiptList = document.getElementById("receipt-list");
    if (receiptList && Array.isArray(data.recent_events)) {
      if (data.recent_events.length === 0) {
        receiptList.innerHTML = `<li class="receipt-item"><span>Nog geen pakmomenten gemeten.</span></li>`;
      } else {
        receiptList.innerHTML = data.recent_events
          .map(
            (ev) => `
            <li class="receipt-item">
              <div>
                <span class="receipt-who">${escapeHtml(ev.persoon)}</span>
                <span class="receipt-time">${escapeHtml(ev.datum.slice(5))} ${escapeHtml(ev.tijd.slice(0, 5))}</span>
              </div>
              <span class="receipt-gram">-${Number(ev.gram).toFixed(1)} g</span>
            </li>`
          )
          .join("");
      }
    }

    // Top snackers
    const snackerList = document.getElementById("snacker-list");
    if (snackerList && Array.isArray(stats.top_snackers)) {
      if (stats.top_snackers.length === 0) {
        snackerList.innerHTML = `<div class="snacker-row"><span>Nog geen pakmomenten</span></div>`;
      } else {
        snackerList.innerHTML = stats.top_snackers
          .map(
            (s, i) => `
            <div class="snacker-row">
              <span>#${i + 1} ${escapeHtml(s.persoon)}</span>
              <span><strong>${Number(s.totaal_gram).toFixed(1)} g</strong> (${s.aantal}x)</span>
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
      updateScaleStrip(data.bak_status);

      const page = document.body.dataset.page;
      if (page === "dashboard") {
        updateDashboard(data);
      } else if (page === "hall_of_shame") {
        const currentTotal = data.stats?.totaal?.aantal ?? null;
        if (lastKnownTotalCount !== null && currentTotal !== null && currentTotal > lastKnownTotalCount) {
          // niet verversen terwijl er een foto vergroot open staat
          if (lightboxOpen) reloadPending = true;
          else window.location.reload();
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

  // Simulator knoppen
  const btnGrab = document.getElementById("btn-sim-grab");
  const btnHand = document.getElementById("btn-sim-hand");
  const btnRefill = document.getElementById("btn-sim-refill");

  if (btnGrab) {
    btnGrab.addEventListener("click", async () => {
      const res = await postJson("/api/simulate/grab");
      if (res.ok) {
        showToast(`Pakmoment opgeslagen: -${Number(res.gram).toFixed(1)} g`);
        if (document.body.dataset.page === "hall_of_shame") {
          window.location.reload();
        } else {
          await refreshLive();
        }
      }
    });
  }

  if (btnHand) {
    btnHand.addEventListener("click", async () => {
      const res = await postJson("/api/simulate/hand");
      if (res.ok) {
        updateScaleStrip(res.bak_status);
        showToast("Hand in bak zonder afname, genegeerd");
      }
    });
  }

  if (btnRefill) {
    btnRefill.addEventListener("click", async () => {
      const res = await postJson("/api/simulate/refill", { gram: 150 });
      if (res.ok) {
        updateScaleStrip(res.bak_status);
        showToast("Bak bijgevuld (+150 g), geen pakmoment");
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
    const card = img.closest(".polaroid");
    const parts = [
      card.querySelector(".polaroid-meta strong"),
      card.querySelector(".gram-sticker"),
      card.querySelector(".tag-badge"),
    ].map((el) => (el ? el.textContent.trim() : "")).filter(Boolean);
    lightboxImg.src = img.src;
    lightboxImg.alt = img.alt;
    lightboxCaption.textContent = parts.join(" • ");
    lightbox.classList.add("open");
    lightboxOpen = true;
  }

  function closeLightbox() {
    lightbox.classList.remove("open");
    lightboxOpen = false;
    if (reloadPending) window.location.reload();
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

  // Direct laden, daarna herhalen
  refreshLive();
  setInterval(refreshLive, POLL_INTERVAL_MS);
})();
