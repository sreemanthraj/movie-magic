/**
 * Movie Magic 3D Auditorium Perspective & Hall Orbit Engine (Smooth Edition)
 * - Smooth 60fps requestAnimationFrame camera transitions between seats and Seat <-> Hall modes
 * - Shaded 3D seats with headrests, armrests, acoustic wall bays, radial sconce lighting,
 *   pleated curtains, screen ambient light spill, aisle LEDs, and Hall hover/click picking
 */
(function (global) {
  "use strict";

  const ROWS = ["A", "B", "C", "D", "E", "F"];
  const COLS = 10;

  const HALL = {
    width: 7.6,
    halfW: 3.8,
    ceilY: 4.85,
    depth: 10.6,
    screenW: 5.2,
    screenH: 5.2 / 2.39,
    screenBottomY: 1.25,
    frontSetback: 3.2,
    rowDepth: 1.12,
    stepHeight: 0.30,
    seatPitch: 0.56,
    aisleHalf: 0.42,
    eyeHeight: 1.15,
  };

  function lerp(a, b, t) {
    return a + (b - a) * t;
  }

  function lerpAngle(a, b, t) {
    let diff = ((b - a + Math.PI) % (Math.PI * 2)) - Math.PI;
    if (diff < -Math.PI) diff += Math.PI * 2;
    return a + diff * t;
  }

  function getSeatCoords(code) {
    const rowChar = code[0].toUpperCase();
    const col = parseInt(code.slice(1), 10);
    const rIdx = ROWS.indexOf(rowChar);
    if (rIdx < 0 || Number.isNaN(col)) return null;

    const z = HALL.frontSetback + rIdx * HALL.rowDepth;
    const floorY = rIdx * HALL.stepHeight;
    let x;
    if (col <= 5) {
      x = -(HALL.aisleHalf + (5 - col) * HALL.seatPitch + 0.28);
    } else {
      x = HALL.aisleHalf + (col - 6) * HALL.seatPitch + 0.28;
    }
    return { code, rowChar, rIdx, col, x, floorY, z };
  }

  function computeSeatMetrics(code) {
    const pos = getSeatCoords(code);
    if (!pos) return null;

    const eyeY = pos.floorY + HALL.eyeHeight;
    const screenCenterY = HALL.screenBottomY + HALL.screenH / 2;
    const dz = pos.z;
    const dx = pos.x;
    const dy = screenCenterY - eyeY;

    const distance = Math.sqrt(dx * dx + dy * dy + dz * dz);

    const leftAngle = Math.atan2(-HALL.screenW / 2 - dx, dz);
    const rightAngle = Math.atan2(HALL.screenW / 2 - dx, dz);
    const fovDeg = Math.abs((rightAngle - leftAngle) * (180 / Math.PI));

    const offCenterDeg = Math.atan2(Math.abs(dx), dz) * (180 / Math.PI);
    const horizDist = Math.sqrt(dx * dx + dz * dz);
    const tiltDeg = Math.atan2(dy, horizDist) * (180 / Math.PI);

    const idealFov = 45;
    const fovDiff = Math.abs(fovDeg - idealFov);
    const fillScore = Math.max(
      0,
      100 - (fovDiff > 10 ? 10 * 1.4 + (fovDiff - 10) * 3.1 : fovDiff * 1.4)
    );
    const centerScore = Math.max(0, 100 - offCenterDeg * 2.4);
    const neckScore = Math.max(0, 100 - Math.max(0, Math.abs(tiltDeg) - 4) * 5.2);

    const score = Math.round(
      Math.max(18, Math.min(99, fillScore * 0.42 + centerScore * 0.38 + neckScore * 0.20))
    );

    let verdict = "Good · Balanced view";
    if (score >= 92) verdict = "Excellent · Sweet spot";
    else if (fovDeg > 62) verdict = "Close · Screen fills wide FOV, neck tilts up";
    else if (offCenterDeg >= 18) verdict = "Good · Noticeably off to the side";
    else if (score >= 85) verdict = "Great · Recommended zone";
    else if (pos.rIdx >= 4) verdict = "Good · Panoramic back-row framing";

    let fillLabel = "balanced";
    if (fovDeg > 60) fillLabel = "very wide";
    else if (fovDeg >= 40) fillLabel = "immersive";
    else fillLabel = "relaxed";

    const nearestAisleSeats = pos.col <= 5 ? 5 - pos.col : pos.col - 6;
    const sideDir =
      Math.abs(dx) < 0.85
        ? "Centred"
        : `${Math.round(offCenterDeg)}° ${dx < 0 ? "left" : "right"}`;
    const tiltLabel =
      Math.abs(tiltDeg) < 1.5
        ? "0° level"
        : `${Math.round(Math.abs(tiltDeg))}° ${tiltDeg > 0 ? "up" : "down"}`;

    return {
      code,
      score,
      verdict,
      distance: distance.toFixed(1),
      sideDir,
      fovDeg: Math.round(fovDeg),
      fillLabel,
      tiltLabel,
      rowNum: pos.rIdx + 1,
      totalRows: ROWS.length,
      nearestAisleSeats,
      pos,
    };
  }

  class Cinema3DViewer {
    constructor(canvas, options) {
      this.canvas = canvas;
      this.ctx = canvas.getContext("2d");
      this.options = options || {};

      this.mode = "seat"; // "seat" | "hall"
      this.bookedSet = new Set(options.bookedSeats || []);
      this.selectedSet = new Set();
      this.activeSeat = options.initialSeat || "C5";
      this.hoveredSeat = null;
      this.onSeatClick = options.onSeatClick || function () {};
      this.onModeChange = options.onModeChange || function () {};

      this.seatYawOffset = 0;
      this.seatPitchOffset = 0;

      this.hallAzimuth = 0.46;
      this.hallElevation = 0.52;
      this.hallDistance = 13.2;

      this.dragging = false;
      this.dragMoved = false;
      this.lastX = 0;
      this.lastY = 0;
      this.seatHitTargets = [];
      this._rafId = null;

      // Current smoothly-interpolated camera state
      this.currentCam = this._computeTargetCam();

      this._bindEvents();
      this.resize();
      this._renderFrame();
    }

    _bindEvents() {
      const c = this.canvas;

      c.addEventListener("pointerdown", (e) => {
        this.dragging = true;
        this.dragMoved = false;
        this.lastX = e.clientX;
        this.lastY = e.clientY;
        c.setPointerCapture(e.pointerId);
      });

      c.addEventListener("pointermove", (e) => {
        const rect = c.getBoundingClientRect();
        const px = e.clientX - rect.left;
        const py = e.clientY - rect.top;

        if (!this.dragging) {
          if (this.mode === "hall") {
            const hit = this._pickSeatAt(px, py);
            if (hit !== this.hoveredSeat) {
              this.hoveredSeat = hit;
              c.style.cursor = hit ? "pointer" : "grab";
              this._requestAnimation();
            }
          } else if (this.hoveredSeat) {
            this.hoveredSeat = null;
            c.style.cursor = "grab";
          }
          return;
        }

        const dx = e.clientX - this.lastX;
        const dy = e.clientY - this.lastY;
        if (Math.abs(dx) > 2 || Math.abs(dy) > 2) this.dragMoved = true;
        this.lastX = e.clientX;
        this.lastY = e.clientY;

        if (this.mode === "hall") {
          this.hallAzimuth -= dx * 0.008;
          this.hallElevation = Math.max(0.18, Math.min(1.22, this.hallElevation + dy * 0.007));
        } else {
          this.seatYawOffset = Math.max(-0.65, Math.min(0.65, this.seatYawOffset + dx * 0.0045));
          this.seatPitchOffset = Math.max(-0.35, Math.min(0.45, this.seatPitchOffset + dy * 0.004));
        }
        this._requestAnimation();
      });

      c.addEventListener("pointerup", (e) => {
        if (this.dragging && !this.dragMoved && this.mode === "hall") {
          const rect = c.getBoundingClientRect();
          const hit = this._pickSeatAt(e.clientX - rect.left, e.clientY - rect.top);
          if (hit) this.onSeatClick(hit);
        }
        this.dragging = false;
      });

      c.addEventListener("pointerleave", () => {
        if (this.hoveredSeat) {
          this.hoveredSeat = null;
          this._requestAnimation();
        }
      });

      c.addEventListener(
        "wheel",
        (e) => {
          if (this.mode !== "hall") return;
          e.preventDefault();
          this.hallDistance = Math.max(7.2, Math.min(17.5, this.hallDistance + e.deltaY * 0.01));
          this._requestAnimation();
        },
        { passive: false }
      );

      global.addEventListener("resize", () => {
        this.resize();
        this._renderFrame();
      });
    }

    _pickSeatAt(px, py) {
      let best = null;
      let bestDist = 20;
      for (let i = this.seatHitTargets.length - 1; i >= 0; i--) {
        const t = this.seatHitTargets[i];
        const d = Math.hypot(px - t.x, py - t.y);
        if (d < bestDist) {
          bestDist = d;
          best = t.code;
        }
      }
      return best;
    }

    resize() {
      const parent = this.canvas.parentElement;
      if (!parent) return;
      const w = parent.clientWidth || 620;
      const h = Math.round(w * 0.56);
      const dpr = Math.min(global.devicePixelRatio || 1, 2);
      this.width = w;
      this.height = h;
      this.canvas.width = Math.round(w * dpr);
      this.canvas.height = Math.round(h * dpr);
      this.canvas.style.width = "100%";
      this.canvas.style.height = "auto";
      this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }

    setMode(mode) {
      this.mode = mode === "hall" ? "hall" : "seat";
      this.hoveredSeat = null;
      this.canvas.style.cursor = "grab";
      this.onModeChange(this.mode);
      this._requestAnimation();
    }

    resetCamera() {
      if (this.mode === "hall") {
        this.hallAzimuth = 0.46;
        this.hallElevation = 0.52;
        this.hallDistance = 13.2;
      } else {
        this.seatYawOffset = 0;
        this.seatPitchOffset = 0;
      }
      this._requestAnimation();
    }

    setActiveSeat(code) {
      if (getSeatCoords(code)) {
        this.activeSeat = code;
        this.seatYawOffset = 0;
        this.seatPitchOffset = 0;
        this._requestAnimation();
      }
    }

    updateState({ bookedSeats, selectedSeats, activeSeat }) {
      if (bookedSeats) this.bookedSet = new Set(bookedSeats);
      if (selectedSeats) this.selectedSet = new Set(selectedSeats);
      if (activeSeat && getSeatCoords(activeSeat)) {
        this.activeSeat = activeSeat;
        this.seatYawOffset = 0;
        this.seatPitchOffset = 0;
      }
      this._requestAnimation();
    }

    _computeTargetCam() {
      if (this.mode === "hall") {
        const target = { x: 0, y: 1.5, z: 5.0 };
        const cosE = Math.cos(this.hallElevation);
        const cx = target.x + this.hallDistance * cosE * Math.sin(this.hallAzimuth);
        const cy = target.y + this.hallDistance * Math.sin(this.hallElevation);
        const cz = target.z + this.hallDistance * cosE * Math.cos(this.hallAzimuth);
        const dx = target.x - cx;
        const dy = target.y - cy;
        const dz = target.z - cz;
        return {
          cx,
          cy,
          cz,
          yaw: Math.atan2(dx, -dz),
          pitch: Math.atan2(dy, Math.hypot(dx, dz)),
          fovDeg: 54,
        };
      }

      const pos = getSeatCoords(this.activeSeat) || getSeatCoords("C5");
      const cx = pos.x;
      const cy = pos.floorY + HALL.eyeHeight;
      const cz = pos.z;
      const screenCenterY = HALL.screenBottomY + HALL.screenH / 2;
      const dx = 0 - cx;
      const dy = screenCenterY - cy;
      const dz = 0 - cz;
      return {
        cx,
        cy,
        cz,
        yaw: Math.atan2(dx, -dz) + this.seatYawOffset,
        pitch: Math.atan2(dy, Math.hypot(dx, dz)) + this.seatPitchOffset,
        fovDeg: 78,
      };
    }

    _requestAnimation() {
      if (this._rafId !== null) return;
      const tick = () => {
        const target = this._computeTargetCam();
        const cur = this.currentCam;
        const speed = this.dragging ? 0.45 : 0.16;

        cur.cx = lerp(cur.cx, target.cx, speed);
        cur.cy = lerp(cur.cy, target.cy, speed);
        cur.cz = lerp(cur.cz, target.cz, speed);
        cur.yaw = lerpAngle(cur.yaw, target.yaw, speed);
        cur.pitch = lerp(cur.pitch, target.pitch, speed);
        cur.fovDeg = lerp(cur.fovDeg, target.fovDeg, speed);

        this._renderFrame();

        const delta =
          Math.abs(cur.cx - target.cx) +
          Math.abs(cur.cy - target.cy) +
          Math.abs(cur.cz - target.cz) +
          Math.abs(cur.yaw - target.yaw) +
          Math.abs(cur.pitch - target.pitch) +
          Math.abs(cur.fovDeg - target.fovDeg) * 0.05;

        if (delta > 0.0025) {
          this._rafId = global.requestAnimationFrame(tick);
        } else {
          this.currentCam = target;
          this._renderFrame();
          this._rafId = null;
        }
      };
      this._rafId = global.requestAnimationFrame(tick);
    }

    _toCamSpace(pt, cam) {
      const x = pt[0] - cam.cx;
      const y = pt[1] - cam.cy;
      const z = pt[2] - cam.cz;

      const cosY = Math.cos(-cam.yaw);
      const sinY = Math.sin(-cam.yaw);
      const x1 = x * cosY - z * sinY;
      const z1 = x * sinY + z * cosY;

      const cosP = Math.cos(-cam.pitch);
      const sinP = Math.sin(-cam.pitch);
      const y2 = y * cosP - z1 * sinP;
      const z2 = y * sinP + z1 * cosP;

      return [x1, y2, -z2];
    }

    _clipNear(polyCam, nearZ) {
      if (polyCam.length < 3) return [];
      const out = [];
      for (let i = 0; i < polyCam.length; i++) {
        const cur = polyCam[i];
        const prev = polyCam[(i + polyCam.length - 1) % polyCam.length];
        const curIn = cur[2] >= nearZ;
        const prevIn = prev[2] >= nearZ;

        if (curIn !== prevIn) {
          const t = (nearZ - prev[2]) / (cur[2] - prev[2]);
          out.push([
            prev[0] + t * (cur[0] - prev[0]),
            prev[1] + t * (cur[1] - prev[1]),
            nearZ,
          ]);
        }
        if (curIn) out.push(cur);
      }
      return out;
    }

    _project(camPt, focal) {
      const z = Math.max(0.15, camPt[2]);
      return [
        this.width / 2 + (camPt[0] / z) * focal,
        this.height / 2 - (camPt[1] / z) * focal,
        z,
      ];
    }

    _drawPoly3D(ptsWorld, cam, focal, fill, stroke, lineWidth) {
      const camPts = ptsWorld.map((p) => this._toCamSpace(p, cam));
      const clipped = this._clipNear(camPts, 0.22);
      if (clipped.length < 3) return null;

      const proj = clipped.map((p) => this._project(p, focal));
      const ctx = this.ctx;
      ctx.beginPath();
      ctx.moveTo(proj[0][0], proj[0][1]);
      for (let i = 1; i < proj.length; i++) {
        ctx.lineTo(proj[i][0], proj[i][1]);
      }
      ctx.closePath();
      if (fill) {
        ctx.fillStyle = fill;
        ctx.fill();
      }
      if (stroke) {
        ctx.strokeStyle = stroke;
        ctx.lineWidth = lineWidth || 1;
        ctx.stroke();
      }
      return proj;
    }

    _drawSeatBox(pos, cam, focal, isSeatMode) {
      const hw = 0.215;
      const seatY = pos.floorY + 0.42;
      const backTopY = pos.floorY + 0.90;
      const headTopY = pos.floorY + 1.01;
      const zFront = pos.z - 0.16;
      const zBack = pos.z + 0.17;

      const isSelected = this.selectedSet.has(pos.code);
      const isActive = pos.code === this.activeSeat;
      const isHovered = !isSeatMode && pos.code === this.hoveredSeat;
      const isBooked = this.bookedSet.has(pos.code);
      const isBest = (pos.rIdx === 2 || pos.rIdx === 3) && pos.col >= 3 && pos.col <= 8;

      // Subtle depth attenuation for realism
      const depthShade = Math.max(0.68, 1 - pos.rIdx * 0.04);

      let backColor, headColor, seatColor, strokeColor;
      if (isSeatMode) {
        if (isSelected) {
          backColor = "#e2c275";
          headColor = "#f3dba0";
          seatColor = "#b59648";
          strokeColor = "rgba(255,255,255,0.5)";
        } else if (isBooked) {
          backColor = "#42151c";
          headColor = "#521b23";
          seatColor = "#2c0d12";
          strokeColor = "rgba(255,255,255,0.07)";
        } else {
          const r = Math.round(118 * depthShade);
          const g = Math.round(28 * depthShade);
          const b = Math.round(38 * depthShade);
          backColor = `rgb(${r},${g},${b})`;
          headColor = `rgb(${Math.min(255, r + 22)},${g + 8},${b + 10})`;
          seatColor = `rgb(${Math.round(r * 0.7)},${Math.round(g * 0.7)},${Math.round(b * 0.7)})`;
          strokeColor = "rgba(255,255,255,0.14)";
        }
      } else {
        if (isSelected) {
          backColor = "#fb7185";
          headColor = "#fda4af";
          seatColor = "#e11d48";
          strokeColor = "#ffffff";
        } else if (isBooked) {
          backColor = "#272730";
          headColor = "#32323d";
          seatColor = "#1c1c23";
          strokeColor = "rgba(255,255,255,0.08)";
        } else if (isBest) {
          backColor = isHovered ? "#facc15" : "#eab308";
          headColor = "#fde047";
          seatColor = "#ca8a04";
          strokeColor = isHovered ? "#ffffff" : "rgba(254, 240, 138, 0.58)";
        } else {
          backColor = isHovered ? "#4ade80" : "#22c55e";
          headColor = "#86efac";
          seatColor = "#16a34a";
          strokeColor = isHovered ? "#ffffff" : "rgba(187, 247, 208, 0.35)";
        }
      }

      // Cushion
      this._drawPoly3D(
        [
          [pos.x - hw, seatY, zFront],
          [pos.x + hw, seatY, zFront],
          [pos.x + hw, seatY, zBack],
          [pos.x - hw, seatY, zBack],
        ],
        cam,
        focal,
        seatColor,
        strokeColor,
        0.65
      );

      // Backrest
      const backProj = this._drawPoly3D(
        [
          [pos.x - hw, seatY, zBack],
          [pos.x + hw, seatY, zBack],
          [pos.x + hw * 0.94, backTopY, zBack + 0.04],
          [pos.x - hw * 0.94, backTopY, zBack + 0.04],
        ],
        cam,
        focal,
        backColor,
        strokeColor,
        isActive && !isSeatMode ? 1.7 : 0.75
      );

      // Molded headrest cap
      this._drawPoly3D(
        [
          [pos.x - hw * 0.72, backTopY, zBack + 0.04],
          [pos.x + hw * 0.72, backTopY, zBack + 0.04],
          [pos.x + hw * 0.66, headTopY, zBack + 0.05],
          [pos.x - hw * 0.66, headTopY, zBack + 0.05],
        ],
        cam,
        focal,
        headColor,
        strokeColor,
        0.6
      );

      if (!isSeatMode && backProj && backProj.length >= 3) {
        let sx = 0;
        let sy = 0;
        backProj.forEach((p) => {
          sx += p[0];
          sy += p[1];
        });
        this.seatHitTargets.push({
          code: pos.code,
          x: sx / backProj.length,
          y: sy / backProj.length,
        });
      }

      // Seated patron silhouette on booked seats ahead in Seat mode
      if (isSeatMode && isBooked && pos.z < cam.cz - 0.55) {
        const shW = 0.21;
        const shY = pos.floorY + 0.72;
        const headCenter = this._toCamSpace([pos.x, pos.floorY + 1.13, pos.z + 0.04], cam);
        if (headCenter[2] > 0.35) {
          this._drawPoly3D(
            [
              [pos.x - shW, shY, pos.z + 0.03],
              [pos.x + shW, shY, pos.z + 0.03],
              [pos.x + shW * 0.76, pos.floorY + 0.97, pos.z + 0.03],
              [pos.x - shW * 0.76, pos.floorY + 0.97, pos.z + 0.03],
            ],
            cam,
            focal,
            "#14141a",
            "rgba(255,255,255,0.06)",
            0.5
          );
          const hp = this._project(headCenter, focal);
          const r = Math.max(3, (0.11 / headCenter[2]) * focal);
          this.ctx.beginPath();
          this.ctx.arc(hp[0], hp[1], r, 0, Math.PI * 2);
          this.ctx.fillStyle = "#101015";
          this.ctx.fill();
        }
      }
    }

    _drawScreen(cam, focal, isSeatMode) {
      const sw = HALL.screenW / 2;
      const y0 = HALL.screenBottomY;
      const y1 = HALL.screenBottomY + HALL.screenH;

      // Subtle screen glow halo on surrounding front wall
      const glowProj = this._drawPoly3D(
        [
          [-sw - 0.5, y0 - 0.35, 0.01],
          [sw + 0.5, y0 - 0.35, 0.01],
          [sw + 0.5, y1 + 0.45, 0.01],
          [-sw - 0.5, y1 + 0.45, 0.01],
        ],
        cam,
        focal,
        isSeatMode ? "rgba(217, 119, 66, 0.08)" : "rgba(59, 130, 246, 0.09)"
      );
      void glowProj;

      // Outer cinema bezel
      this._drawPoly3D(
        [
          [-sw - 0.14, y0 - 0.12, 0.02],
          [sw + 0.14, y0 - 0.12, 0.02],
          [sw + 0.14, y1 + 0.12, 0.02],
          [-sw - 0.14, y1 + 0.12, 0.02],
        ],
        cam,
        focal,
        "#050507",
        "rgba(255,255,255,0.22)",
        1.4
      );

      const scrProj = this._drawPoly3D(
        [
          [-sw, y0, 0.04],
          [sw, y0, 0.04],
          [sw, y1, 0.04],
          [-sw, y1, 0.04],
        ],
        cam,
        focal,
        isSeatMode ? "#1b1428" : "#17376e",
        isSeatMode ? "rgba(255,255,255,0.48)" : "#e2e8f0",
        1.4
      );

      if (!scrProj || scrProj.length < 4) return;

      const ctx = this.ctx;
      ctx.save();
      ctx.beginPath();
      ctx.moveTo(scrProj[0][0], scrProj[0][1]);
      for (let i = 1; i < scrProj.length; i++) ctx.lineTo(scrProj[i][0], scrProj[i][1]);
      ctx.closePath();
      ctx.clip();

      const minY = Math.min(...scrProj.map((p) => p[1]));
      const maxY = Math.max(...scrProj.map((p) => p[1]));
      const minX = Math.min(...scrProj.map((p) => p[0]));
      const maxX = Math.max(...scrProj.map((p) => p[0]));
      const w = maxX - minX;
      const h = maxY - minY;

      if (isSeatMode) {
        const sky = ctx.createLinearGradient(0, minY, 0, maxY);
        sky.addColorStop(0, "#141126");
        sky.addColorStop(0.55, "#5c2742");
        sky.addColorStop(0.84, "#de8448");
        sky.addColorStop(1, "#2a1828");
        ctx.fillStyle = sky;
        ctx.fillRect(minX, minY, w, h);

        // Subtle horizon sun glow
        const sunX = minX + w * 0.56;
        const sunY = minY + h * 0.72;
        const sunGrad = ctx.createRadialGradient(sunX, sunY, 2, sunX, sunY, Math.max(10, w * 0.28));
        sunGrad.addColorStop(0, "rgba(255, 224, 160, 0.65)");
        sunGrad.addColorStop(1, "rgba(255, 160, 90, 0)");
        ctx.fillStyle = sunGrad;
        ctx.fillRect(minX, minY, w, h);

        // Mountain layers
        ctx.fillStyle = "rgba(24, 16, 36, 0.72)";
        ctx.beginPath();
        ctx.moveTo(minX, maxY);
        ctx.lineTo(minX, minY + h * 0.68);
        ctx.lineTo(minX + w * 0.24, minY + h * 0.54);
        ctx.lineTo(minX + w * 0.48, minY + h * 0.70);
        ctx.lineTo(minX + w * 0.72, minY + h * 0.50);
        ctx.lineTo(maxX, minY + h * 0.64);
        ctx.lineTo(maxX, maxY);
        ctx.closePath();
        ctx.fill();

        ctx.fillStyle = "rgba(10, 9, 16, 0.94)";
        ctx.beginPath();
        ctx.moveTo(minX, maxY);
        ctx.lineTo(minX, minY + h * 0.78);
        ctx.lineTo(minX + w * 0.22, minY + h * 0.64);
        ctx.lineTo(minX + w * 0.42, minY + h * 0.78);
        ctx.lineTo(minX + w * 0.65, minY + h * 0.58);
        ctx.lineTo(minX + w * 0.85, minY + h * 0.74);
        ctx.lineTo(maxX, minY + h * 0.66);
        ctx.lineTo(maxX, maxY);
        ctx.closePath();
        ctx.fill();
      } else {
        const cx = (minX + maxX) / 2;
        const cy = (minY + maxY) / 2;
        ctx.strokeStyle = "rgba(255,255,255,0.22)";
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(minX, cy);
        ctx.lineTo(maxX, cy);
        ctx.moveTo(cx, minY);
        ctx.lineTo(cx, maxY);
        ctx.stroke();

        ctx.fillStyle = "#ffffff";
        ctx.font = "700 12px 'JetBrains Mono', monospace";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText("SCREEN", cx, cy);
      }
      ctx.restore();
    }

    _renderFrame() {
      const ctx = this.ctx;
      const w = this.width;
      const h = this.height;
      ctx.clearRect(0, 0, w, h);

      ctx.fillStyle = "#08080b";
      ctx.fillRect(0, 0, w, h);

      const cam = this.currentCam;
      const focal = (w / 2) / Math.tan((cam.fovDeg * Math.PI) / 360);
      const isSeatMode = this.mode === "seat";
      this.seatHitTargets = [];

      const hw = HALL.halfW;

      // Ceiling & Floor
      this._drawPoly3D(
        [[-hw, HALL.ceilY, 0], [hw, HALL.ceilY, 0], [hw, HALL.ceilY, HALL.depth], [-hw, HALL.ceilY, HALL.depth]],
        cam,
        focal,
        "#0b0b0f"
      );
      this._drawPoly3D(
        [[-hw, 0, 0], [hw, 0, 0], [hw, 0, HALL.depth], [-hw, 0, HALL.depth]],
        cam,
        focal,
        "#121218"
      );

      // Front wall & acoustic side walls
      this._drawPoly3D(
        [[-hw, 0, 0], [hw, 0, 0], [hw, HALL.ceilY, 0], [-hw, HALL.ceilY, 0]],
        cam,
        focal,
        "#09090d"
      );
      this._drawPoly3D(
        [[-hw, 0, 0], [-hw, 0, HALL.depth], [-hw, HALL.ceilY, HALL.depth], [-hw, HALL.ceilY, 0]],
        cam,
        focal,
        "#101016",
        "rgba(255,255,255,0.04)"
      );
      this._drawPoly3D(
        [[hw, 0, 0], [hw, 0, HALL.depth], [hw, HALL.ceilY, HALL.depth], [hw, HALL.ceilY, 0]],
        cam,
        focal,
        "#101016",
        "rgba(255,255,255,0.04)"
      );

      // Acoustic wall ribs + warm sconce light cones
      for (const zBay of [2.1, 4.7, 7.3, 9.6]) {
        for (const side of [-1, 1]) {
          const wx = side * (hw - 0.02);
          // Soft light cone
          this._drawPoly3D(
            [[wx, 1.25, zBay - 0.38], [wx, 1.25, zBay + 0.38], [wx, 3.35, zBay + 0.38], [wx, 3.35, zBay - 0.38]],
            cam,
            focal,
            "rgba(226, 194, 117, 0.07)"
          );
          this._drawPoly3D(
            [[wx, 1.85, zBay - 0.04], [wx, 1.85, zBay + 0.04], [wx, 2.75, zBay + 0.04], [wx, 2.75, zBay - 0.04]],
            cam,
            focal,
            "rgba(243, 219, 160, 0.85)"
          );
        }
      }

      // Flanking pleated curtains
      const sw = HALL.screenW / 2;
      for (const side of [-1, 1]) {
        const xStart = side === -1 ? -hw + 0.1 : sw + 0.14;
        const xEnd = side === -1 ? -sw - 0.14 : hw - 0.1;
        this._drawPoly3D(
          [[xStart, 0.2, 0.06], [xEnd, 0.2, 0.06], [xEnd, HALL.ceilY - 0.2, 0.06], [xStart, HALL.ceilY - 0.2, 0.06]],
          cam,
          focal,
          "#3b0d14"
        );
        const mid = (xStart + xEnd) / 2;
        this._drawPoly3D(
          [[xStart, 0.2, 0.07], [mid, 0.2, 0.07], [mid, HALL.ceilY - 0.2, 0.07], [xStart, HALL.ceilY - 0.2, 0.07]],
          cam,
          focal,
          "rgba(0,0,0,0.22)"
        );
      }

      // Green EXIT signs
      for (const side of [-1, 1]) {
        const wx = side * (hw - 0.03);
        this._drawPoly3D(
          [[wx, 0.95, 0.75], [wx, 0.95, 1.15], [wx, 1.18, 1.15], [wx, 1.18, 0.75]],
          cam,
          focal,
          "rgba(34, 197, 94, 0.88)"
        );
      }

      this._drawScreen(cam, focal, isSeatMode);

      const rowOrder = [5, 4, 3, 2, 1, 0];
      rowOrder.sort((a, b) => {
        const za = HALL.frontSetback + a * HALL.rowDepth;
        const zb = HALL.frontSetback + b * HALL.rowDepth;
        return Math.abs(zb - cam.cz) - Math.abs(za - cam.cz);
      });

      for (const rIdx of rowOrder) {
        const rz = HALL.frontSetback + rIdx * HALL.rowDepth;
        const ry = rIdx * HALL.stepHeight;

        this._drawPoly3D(
          [[-hw + 0.2, ry, rz - 0.52], [hw - 0.2, ry, rz - 0.52], [hw - 0.2, ry, rz + 0.52], [-hw + 0.2, ry, rz + 0.52]],
          cam,
          focal,
          "#17171f",
          "rgba(255,255,255,0.04)"
        );

        // Aisle LED step strips
        this._drawPoly3D(
          [[-0.36, ry + 0.01, rz - 0.5], [0.36, ry + 0.01, rz - 0.5], [0.36, ry + 0.01, rz - 0.45], [-0.36, ry + 0.01, rz - 0.45]],
          cam,
          focal,
          "rgba(226, 194, 117, 0.55)"
        );

        // Floor row label in Hall mode
        if (!isSeatMode) {
          const lblCam = this._toCamSpace([0, ry + 0.02, rz], cam);
          if (lblCam[2] > 0.4) {
            const lp = this._project(lblCam, focal);
            ctx.fillStyle = "rgba(255,255,255,0.45)";
            ctx.font = "700 10px 'JetBrains Mono', monospace";
            ctx.textAlign = "center";
            ctx.textBaseline = "middle";
            ctx.fillText(ROWS[rIdx], lp[0], lp[1]);
          }
        }

        const cols = Array.from({ length: COLS }, (_, i) => i + 1);
        cols.sort((c1, c2) => {
          const p1 = getSeatCoords(`${ROWS[rIdx]}${c1}`);
          const p2 = getSeatCoords(`${ROWS[rIdx]}${c2}`);
          return Math.abs(p2.x - cam.cx) - Math.abs(p1.x - cam.cx);
        });

        for (const col of cols) {
          const code = `${ROWS[rIdx]}${col}`;
          const pos = getSeatCoords(code);
          if (isSeatMode && pos.code === this.activeSeat && !this.dragging && this._rafId === null) {
            continue;
          }
          if (isSeatMode && pos.z > cam.cz + 0.35) continue;
          this._drawSeatBox(pos, cam, focal, isSeatMode);
        }
      }

      if (!isSeatMode) {
        const pos = getSeatCoords(this.activeSeat);
        if (pos) {
          const pSeat = this._toCamSpace([pos.x, pos.floorY + 0.9, pos.z], cam);
          const pScr = this._toCamSpace([0, HALL.screenBottomY + HALL.screenH / 2, 0.1], cam);
          if (pSeat[2] > 0.2 && pScr[2] > 0.2) {
            const a = this._project(pSeat, focal);
            const b = this._project(pScr, focal);
            ctx.save();
            ctx.setLineDash([5, 5]);
            ctx.strokeStyle = "rgba(251, 113, 133, 0.78)";
            ctx.lineWidth = 1.6;
            ctx.beginPath();
            ctx.moveTo(a[0], a[1]);
            ctx.lineTo(b[0], b[1]);
            ctx.stroke();
            ctx.restore();
          }
        }
      }
    }
  }

  global.Cinema3D = {
    Cinema3DViewer,
    computeSeatMetrics,
  };
})(window);
