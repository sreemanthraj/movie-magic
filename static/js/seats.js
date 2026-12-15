document.addEventListener("DOMContentLoaded", () => {
  const seatButtons = Array.from(document.querySelectorAll(".seat-btn[data-seat]"));
  const selectedSeatsInput = document.getElementById("selected-seats-input");
  const selectedSeatsLabel = document.getElementById("selected-seats-label");
  const seatCountLabel = document.getElementById("seat-count-label");
  const totalAmountLabel = document.getElementById("total-amount-label");
  const bookSubmitBtn = document.getElementById("book-submit-btn");
  const refreshBtn = document.getElementById("refresh-seats-btn");
  const seatMapRoot = document.getElementById("seat-map-root");

  // Seats.movie-style controls & 3D panel elements
  const ticketsMinusBtn = document.getElementById("tickets-minus-btn");
  const ticketsPlusBtn = document.getElementById("tickets-plus-btn");
  const ticketsCountEl = document.getElementById("tickets-count-val");
  const bestSeatsBtn = document.getElementById("auto-pick-best-btn");

  const canvas3d = document.getElementById("cinema3d-canvas");
  const modeSeatBtn = document.getElementById("cam-seat-btn");
  const modeHallBtn = document.getElementById("cam-hall-btn");
  const resetCamBtn = document.getElementById("cam-reset-btn");
  const hallLegendEl = document.getElementById("hall-legend-bar");

  const scoreRingEl = document.getElementById("score-ring-arc");
  const scoreValueEl = document.getElementById("score-value-num");
  const scoreSeatTitleEl = document.getElementById("score-seat-title");
  const scoreVerdictEl = document.getElementById("score-verdict-text");
  const seatPillsEl = document.getElementById("multi-seat-pills");

  const metricDistEl = document.getElementById("metric-distance");
  const metricSideEl = document.getElementById("metric-side");
  const metricFovEl = document.getElementById("metric-fov");
  const metricTiltEl = document.getElementById("metric-tilt");
  const metricRowEl = document.getElementById("metric-row");
  const metricAisleEl = document.getElementById("metric-aisle");

  if (!seatMapRoot) return;

  const basePrice = Number(seatMapRoot.dataset.basePrice || 0);
  const vipSurcharge = Number(seatMapRoot.dataset.vipSurcharge || 0);
  const maxSeats = 8;
  let targetTickets = 2;
  const selected = new Set();

  const initialBooked = seatButtons
    .filter((b) => b.disabled)
    .map((b) => b.dataset.seat);

  // Pick a smart default preview seat (first available in C/D center, else first available)
  function getDefaultPreviewSeat() {
    const best = seatButtons.find(
      (b) => !b.disabled && b.classList.contains("tier-best")
    );
    const any = seatButtons.find((b) => !b.disabled);
    return (best || any)?.dataset.seat || "C5";
  }

  let activePreviewSeat = getDefaultPreviewSeat();
  let viewer = null;

  function computeSeatPrice(btn) {
    const isVip = btn.dataset.vip === "true";
    return basePrice + (isVip ? vipSurcharge : 0);
  }

  function updateScoreCard(seatCode) {
    if (!globalThis.Cinema3D || !seatCode) return;
    const m = globalThis.Cinema3D.computeSeatMetrics(seatCode);
    if (!m) return;

    const btn = seatButtons.find((b) => b.dataset.seat === seatCode);
    const seatPrice = btn ? computeSeatPrice(btn) : basePrice;

    if (scoreValueEl) scoreValueEl.textContent = String(m.score);
    if (scoreRingEl) {
      const circumference = 2 * Math.PI * 20;
      const offset = circumference * (1 - m.score / 100);
      scoreRingEl.style.strokeDasharray = `${circumference}`;
      scoreRingEl.style.strokeDashoffset = `${offset}`;
      scoreRingEl.style.stroke =
        m.score >= 85 ? "#16a34a" : m.score >= 65 ? "#ca8a04" : "#dc2626";
    }
    if (scoreSeatTitleEl) {
      scoreSeatTitleEl.textContent = `${m.code} · INR ${seatPrice}`;
    }
    if (scoreVerdictEl) {
      scoreVerdictEl.textContent = m.verdict;
    }

    if (metricDistEl) metricDistEl.textContent = `${m.distance} m`;
    if (metricSideEl) metricSideEl.textContent = m.sideDir;
    if (metricFovEl) metricFovEl.textContent = `${m.fovDeg}° (${m.fillLabel})`;
    if (metricTiltEl) metricTiltEl.textContent = m.tiltLabel;
    if (metricRowEl) metricRowEl.textContent = `${m.rowNum} of ${m.totalRows}`;
    if (metricAisleEl) {
      metricAisleEl.textContent =
        m.nearestAisleSeats === 0
          ? "On aisle"
          : `${m.nearestAisleSeats} seat${m.nearestAisleSeats > 1 ? "s" : ""} away`;
    }
  }

  function renderSeatPills(ordered) {
    if (!seatPillsEl || !globalThis.Cinema3D) return;
    if (!ordered.length) {
      seatPillsEl.innerHTML = `<span class="preview-hint">Previewing seat <strong>${activePreviewSeat}</strong> — click seats on map to select</span>`;
      return;
    }
    let totalScore = 0;
    const pillsHtml = ordered
      .map((code) => {
        const m = globalThis.Cinema3D.computeSeatMetrics(code);
        if (m) totalScore += m.score;
        const activeCls = code === activePreviewSeat ? "active" : "";
        return `<button type="button" class="seat-switch-pill ${activeCls}" data-preview-seat="${code}">${code}</button>`;
      })
      .join("");
    const avg = Math.round(totalScore / ordered.length);
    seatPillsEl.innerHTML = `
      <span class="pills-label">Your ${ordered.length} seat${ordered.length > 1 ? "s" : ""}:</span>
      <span class="pills-row">${pillsHtml}</span>
      <span class="pills-avg">avg ${avg}</span>
    `;
    seatPillsEl.querySelectorAll("[data-preview-seat]").forEach((pillBtn) => {
      pillBtn.addEventListener("click", () => {
        activePreviewSeat = pillBtn.dataset.previewSeat;
        if (viewer) viewer.setActiveSeat(activePreviewSeat);
        updateScoreCard(activePreviewSeat);
        renderSeatPills(Array.from(selected).sort());
      });
    });
  }

  function toggleSeat(code) {
    const btn = seatButtons.find((b) => b.dataset.seat === code);
    if (!btn || btn.disabled) return;

    if (selected.has(code)) {
      selected.delete(code);
      btn.classList.remove("selected");
      if (activePreviewSeat === code) {
        const remaining = Array.from(selected).sort();
        activePreviewSeat = remaining[0] || getDefaultPreviewSeat();
      }
    } else {
      if (selected.size >= maxSeats) {
        alert(`You can select up to ${maxSeats} seats per booking.`);
        return;
      }
      selected.add(code);
      btn.classList.add("selected");
      activePreviewSeat = code;
    }
    updateSummary();
  }

  function updateSummary() {
    const ordered = Array.from(selected).sort();
    let total = 0;
    ordered.forEach((code) => {
      const btn = seatButtons.find((b) => b.dataset.seat === code);
      if (btn) total += computeSeatPrice(btn);
    });

    if (selectedSeatsInput) {
      selectedSeatsInput.value = ordered.join(",");
    }
    if (selectedSeatsLabel) {
      selectedSeatsLabel.textContent = ordered.length ? ordered.join(", ") : "None";
    }
    if (seatCountLabel) {
      seatCountLabel.textContent = String(ordered.length);
    }
    if (totalAmountLabel) {
      totalAmountLabel.textContent = `INR ${total}`;
    }
    if (bookSubmitBtn) {
      bookSubmitBtn.disabled = ordered.length === 0;
    }

    if (viewer) {
      viewer.updateState({
        bookedSeats: seatButtons.filter((b) => b.disabled).map((b) => b.dataset.seat),
        selectedSeats: ordered,
        activeSeat: activePreviewSeat,
      });
    }
    updateScoreCard(activePreviewSeat);
    renderSeatPills(ordered);
  }

  // Initialize 3D Viewer
  if (canvas3d && globalThis.Cinema3D) {
    viewer = new globalThis.Cinema3D.Cinema3DViewer(canvas3d, {
      bookedSeats: initialBooked,
      initialSeat: activePreviewSeat,
      onSeatClick: (code) => {
        toggleSeat(code);
      },
      onModeChange: (mode) => {
        if (modeSeatBtn) modeSeatBtn.classList.toggle("active", mode === "seat");
        if (modeHallBtn) modeHallBtn.classList.toggle("active", mode === "hall");
        if (hallLegendEl) hallLegendEl.style.display = mode === "hall" ? "flex" : "none";
      },
    });
  }

  if (modeSeatBtn && viewer) {
    modeSeatBtn.addEventListener("click", () => viewer.setMode("seat"));
  }
  if (modeHallBtn && viewer) {
    modeHallBtn.addEventListener("click", () => viewer.setMode("hall"));
  }
  if (resetCamBtn && viewer) {
    resetCamBtn.addEventListener("click", () => viewer.resetCamera());
  }

  // Ticket stepper
  function updateTicketStepper() {
    if (ticketsCountEl) ticketsCountEl.textContent = String(targetTickets);
  }
  if (ticketsMinusBtn) {
    ticketsMinusBtn.addEventListener("click", () => {
      targetTickets = Math.max(1, targetTickets - 1);
      updateTicketStepper();
    });
  }
  if (ticketsPlusBtn) {
    ticketsPlusBtn.addEventListener("click", () => {
      targetTickets = Math.min(maxSeats, targetTickets + 1);
      updateTicketStepper();
    });
  }

  // Seat click bindings
  seatButtons.forEach((btn) => {
    btn.addEventListener("click", () => {
      toggleSeat(btn.dataset.seat);
    });
  });

  // Best seats auto-picker: picks top-scoring contiguous block of `targetTickets` seats without crossing center aisle (5|6)
  if (bestSeatsBtn) {
    bestSeatsBtn.addEventListener("click", () => {
      selected.clear();
      seatButtons.forEach((b) => b.classList.remove("selected"));

      const rows = ["A", "B", "C", "D", "E", "F"];
      let bestBlock = null;
      let bestAvgScore = -1;

      for (const row of rows) {
        for (const sideCols of [
          [1, 2, 3, 4, 5],
          [6, 7, 8, 9, 10],
        ]) {
          for (let i = 0; i <= sideCols.length - targetTickets; i++) {
            const slice = sideCols.slice(i, i + targetTickets).map((c) => `${row}${c}`);
            const allAvailable = slice.every((code) => {
              const btn = seatButtons.find((b) => b.dataset.seat === code);
              return btn && !btn.disabled;
            });
            if (!allAvailable) continue;
            const avgScore =
              slice.reduce((sum, code) => {
                const m = globalThis.Cinema3D
                  ? globalThis.Cinema3D.computeSeatMetrics(code)
                  : { score: 80 };
                return sum + (m ? m.score : 0);
              }, 0) / slice.length;
            if (avgScore > bestAvgScore) {
              bestAvgScore = avgScore;
              bestBlock = slice;
            }
          }
        }
      }

      // Fallback: pick top `targetTickets` available seats anywhere if contiguous block > 5
      if (!bestBlock) {
        const available = seatButtons
          .filter((b) => !b.disabled)
          .map((b) => ({
            code: b.dataset.seat,
            score: globalThis.Cinema3D
              ? globalThis.Cinema3D.computeSeatMetrics(b.dataset.seat)?.score || 0
              : 0,
          }))
          .sort((a, b) => b.score - a.score)
          .slice(0, targetTickets)
          .map((x) => x.code);
        bestBlock = available;
      }

      bestBlock.forEach((code) => {
        const btn = seatButtons.find((b) => b.dataset.seat === code);
        if (btn) {
          selected.add(code);
          btn.classList.add("selected");
        }
      });
      if (bestBlock.length) {
        activePreviewSeat = bestBlock[Math.floor(bestBlock.length / 2)];
      }
      updateSummary();
    });
  }

  if (refreshBtn) {
    const apiUrl = refreshBtn.dataset.apiUrl;
    refreshBtn.addEventListener("click", async () => {
      refreshBtn.disabled = true;
      refreshBtn.textContent = "Refreshing...";
      try {
        const res = await fetch(apiUrl);
        if (!res.ok) throw new Error("Failed to fetch seat status");
        const data = await res.json();
        const bookedSet = new Set(data.booked_seats || []);
        seatButtons.forEach((btn) => {
          const code = btn.dataset.seat;
          if (bookedSet.has(code)) {
            btn.disabled = true;
            btn.classList.add("booked");
            btn.classList.remove("selected");
            selected.delete(code);
          } else {
            btn.disabled = false;
            btn.classList.remove("booked");
          }
        });
        updateSummary();
      } catch (err) {
        console.error(err);
      } finally {
        refreshBtn.disabled = false;
        refreshBtn.textContent = "Refresh Live Seats";
      }
    });
  }

  updateTicketStepper();
  updateSummary();
});
