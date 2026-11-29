/** Canvas AQI summary card rendering, email report delivery, and WhatsApp sharing. */
import { byId } from "./dom.js";
import { I18N } from "./i18n.js";

function drawWrappedText(ctx, text, x, startY, maxWidth, lineHeight, maxY = Infinity) {
  let line = "";
  let y = startY;
  for (const w of String(text || "").split(/\s+/)) {
    const test = line ? `${line} ${w}` : w;
    if (ctx.measureText(test).width > maxWidth) {
      if (y > maxY) { line += "…"; break; }
      ctx.fillText(line, x, y);
      line = w;
      y += lineHeight;
    } else {
      line = test;
    }
  }
  if (line && y <= maxY + 30) {
    ctx.fillText(line, x, y);
    y += lineHeight;
  }
  return y;
}

/** Render a shareable dark-or-light PNG AQI summary card on an offscreen HTML5 Canvas. */
export async function buildAqiCardBlob(air, plan, { fmtTime, num }) {
  const n = air.current.naqi, c = air.current;
  const dark = document.documentElement.dataset.theme === "dark";
  const bands = ["#2DBE72", "#8CC63F", "#F2C500", "#F28C1B", "#D12F26", "#8E1B2E"];
  const bandColor = bands[n.level] || bands[2];
  const W = 900, H = 480;
  const canvas = document.createElement("canvas");
  canvas.width = W;
  canvas.height = H;
  const ctx = canvas.getContext("2d");

  const bgGrad = ctx.createLinearGradient(0, 0, W, H);
  if (dark) { bgGrad.addColorStop(0, "#0A171F"); bgGrad.addColorStop(1, "#122530"); }
  else { bgGrad.addColorStop(0, "#F5F8FA"); bgGrad.addColorStop(1, "#E4ECF0"); }
  ctx.fillStyle = bgGrad;
  ctx.fillRect(0, 0, W, H);

  const glow = ctx.createRadialGradient(W - 180, 140, 20, W - 180, 140, 320);
  glow.addColorStop(0, bandColor + "38");
  glow.addColorStop(1, bandColor + "00");
  ctx.fillStyle = glow;
  ctx.fillRect(0, 0, W, H);

  const ink = dark ? "#E6EEF2" : "#0D1F28";
  const ink2 = dark ? "#8AA4B0" : "#3D5560";

  ctx.fillStyle = ink2;
  ctx.font = "600 18px system-ui, sans-serif";
  ctx.fillText(`SAANS  •  ${air.location.name.toUpperCase()}  •  ${fmtTime(air.source.observed_at)}`, 48, 62);

  ctx.fillStyle = ink;
  ctx.font = "700 40px Georgia, serif";
  const yAfterHeadline = drawWrappedText(ctx, plan.headline, 48, 128, 500, 48);

  ctx.fillStyle = ink2;
  ctx.font = "400 20px system-ui, sans-serif";
  drawWrappedText(ctx, plan.summary, 48, yAfterHeadline + 12, 500, 29, 300);

  ctx.fillStyle = ink;
  ctx.font = "700 24px system-ui, sans-serif";
  const metrics = [
    `PM2.5: ${num(c.pm25)} µg/m³`,
    `PM10: ${num(c.pm10)} µg/m³`,
    `≈ ${plan.cigarettes} cigs/day`,
    plan.breathing_score != null ? `Score: ${plan.breathing_score}/100` : "",
  ].filter(Boolean).join("   •   ");
  ctx.fillText(metrics, 48, H - 56);

  const cx = W - 175, cy = H / 2 - 10, r = 108;
  ctx.lineWidth = 14;
  ctx.strokeStyle = dark ? "#1E3240" : "#C3CED3";
  ctx.beginPath(); ctx.arc(cx, cy, r, 0, Math.PI * 2); ctx.stroke();
  ctx.strokeStyle = bandColor;
  ctx.lineCap = "round";
  const frac = Math.min(1, Math.max(0.04, n.value / 500));
  ctx.beginPath(); ctx.arc(cx, cy, r, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * frac); ctx.stroke();

  ctx.textAlign = "center";
  ctx.fillStyle = ink;
  ctx.font = "700 68px Georgia, serif";
  ctx.fillText(String(Math.round(n.value)), cx, cy + 16);
  ctx.font = "700 18px system-ui, sans-serif";
  ctx.fillText(n.category.toUpperCase(), cx, cy + 48);
  ctx.fillStyle = ink2;
  ctx.font = "500 15px system-ui, sans-serif";
  ctx.fillText(`${n.dominant} AQI`, cx, cy + 72);
  ctx.textAlign = "left";

  return new Promise((resolve) => canvas.toBlob(resolve, "image/png"));
}

/** Wire card PNG save, email report form, one-click Email me, and WhatsApp share handlers. */
export function initShareHandlers({ state, post, readProfile, showToast, fmtTime, num }) {
  let emailMsgTimer = null;

  function showActionMsg(msgEl, text, variant = "ok", durationMs = 3000) {
    if (emailMsgTimer) { clearTimeout(emailMsgTimer); emailMsgTimer = null; }
    if (!msgEl) return;
    msgEl.className = `fine email-status${variant === "error" ? " is-error" : variant === "ok" ? " is-ok" : ""}`;
    msgEl.textContent = text;
    if (durationMs > 0 && text) {
      emailMsgTimer = setTimeout(() => {
        msgEl.textContent = "";
        msgEl.className = "fine email-status";
        emailMsgTimer = null;
      }, durationMs);
    }
  }

  async function deliverEmailReport(to, { btn, msgEl, getIdleLabel, onSent } = {}) {
    const { air, plan } = state;
    if (!air || !plan) {
      showToast("Load an air quality location first.", "off", 3000);
      return;
    }
    const t = I18N[state.lang] || I18N.en;
    if (btn) { btn.disabled = true; btn.textContent = t.emailSending || "Sending email…"; }
    showActionMsg(msgEl, t.emailSending || "Sending email…", "pending", 0);
    try {
      const res = await post("/api/email-report", { email: to, location: state.loc, profile: readProfile() });
      if (res.sent) {
        const okText = `${t.emailSentSmtp || "Detailed report sent directly to"} ${to}.`;
        showActionMsg(msgEl, okText, "ok", 3000);
        showToast(okText, "on", 3000);
        if (onSent) onSent();
      } else {
        const setupText = t.emailSmtpNeeded || res.message || "Direct email requires SMTP setup in .env (SMTP_HOST, SMTP_USER, SMTP_PASS).";
        showActionMsg(msgEl, setupText, "error", 3000);
        showToast(setupText, "off", 3000);
      }
    } catch (err) {
      const errText = err.message || "Could not send email right now.";
      showActionMsg(msgEl, errText, "error", 3000);
      showToast(errText, "off", 3000);
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.textContent = getIdleLabel ? getIdleLabel() : (t.sendEmailBtn || "Send");
      }
    }
  }

  byId("share-card")?.addEventListener("click", async () => {
    const { air, plan } = state;
    if (!air || !plan) return;
    const t = I18N[state.lang] || I18N.en;
    const msg = byId("share-msg");
    try {
      const blob = await buildAqiCardBlob(air, plan, { fmtTime, num });
      if (!blob) throw new Error("canvas failed");
      const slug = (air.location.name || "india").toLowerCase().replace(/[^a-z0-9]+/g, "-");
      const file = new File([blob], `saans-${slug}-aqi.png`, { type: "image/png" });
      if (navigator.canShare && navigator.canShare({ files: [file] })) {
        await navigator.share({ files: [file], title: `${air.location.name} AQI ${air.current.naqi.value}`, text: plan.headline });
      } else {
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url; a.download = `saans-${slug}-aqi.png`;
        document.body.appendChild(a); a.click(); a.remove();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
        msg.textContent = t.cardSaved || "AQI card saved.";
      }
    } catch {
      msg.textContent = "Couldn't generate AQI card.";
    }
  });

  byId("one-click-email-btn")?.addEventListener("click", () => {
    if (!state.user?.email) return;
    deliverEmailReport(state.user.email, {
      btn: byId("one-click-email-btn"),
      msgEl: byId("email-msg"),
      getIdleLabel: () => "Email me",
    });
  });

  byId("sidebar-email-btn")?.addEventListener("click", () => {
    if (!state.user?.email) return;
    deliverEmailReport(state.user.email, {
      btn: byId("sidebar-email-btn"),
      msgEl: byId("email-msg"),
      getIdleLabel: () => "Email detailed report",
    });
  });

  byId("whatsapp-share-btn")?.addEventListener("click", async () => {
    const { air, plan } = state;
    if (!air || !plan) {
      showToast("Load an air quality location first.", "off", 3000);
      return;
    }
    const n = air.current.naqi, c = air.current;
    const psugs = (plan.personal_suggestions || []).slice(0, 3);
    const bw = plan.best_window
      ? `Cleanest window: ${plan.best_window.label}${plan.best_window.tomorrow ? " tomorrow" : ""} (AQI ~${plan.best_window.aqi})`
      : "";
    const reportText = [
      `*Saans Air Quality Report — ${air.location.name}*`,
      `AQI: *${n.value} (${n.category})* | Score: ${plan.breathing_score ?? "-"}/100`,
      `PM2.5: ${num(c.pm25)} µg/m³ | PM10: ${num(c.pm10)} µg/m³ | ≈ ${plan.cigarettes} cigs/day`,
      "",
      `*${plan.headline}*`,
      plan.summary,
      `Mask: ${plan.mask.text}`,
      bw,
      ...(psugs.length ? ["", "*Personalized Suggestions:*", ...psugs.map((s) => `• ${s.title}: ${s.detail}`)] : []),
    ].filter(Boolean).join("\n");

    const waBtn = byId("whatsapp-share-btn");
    const msgEl = byId("email-msg");
    if (waBtn) waBtn.disabled = true;
    try {
      const isMobile = /Android|iPhone|iPad|iPod/i.test(navigator.userAgent || "");
      const blobPromise = buildAqiCardBlob(air, plan, { fmtTime, num });
      if (isMobile && navigator.canShare) {
        const blob = await blobPromise;
        const slug = (air.location.name || "india").toLowerCase().replace(/[^a-z0-9]+/g, "-");
        const file = blob ? new File([blob], `saans-${slug}-aqi.png`, { type: "image/png" }) : null;
        if (file && navigator.canShare({ files: [file] })) {
          await navigator.share({
            files: [file],
            title: `Saans: ${air.location.name} AQI ${n.value}`,
            text: reportText,
          });
          showActionMsg(msgEl, "Shared AQI card & report.", "ok", 3000);
          showToast("Shared AQI card & report.", "on", 3000);
          return;
        }
      }
      let imageCopied = false;
      if (navigator.clipboard?.write && typeof ClipboardItem !== "undefined") {
        try {
          await navigator.clipboard.write([new ClipboardItem({ "image/png": blobPromise })]);
          imageCopied = true;
        } catch {
          try {
            const blob = await blobPromise;
            if (blob) {
              await navigator.clipboard.write([new ClipboardItem({ "image/png": blob })]);
              imageCopied = true;
            }
          } catch {
            imageCopied = false;
          }
        }
      }
      if (!imageCopied && navigator.clipboard?.writeText) {
        navigator.clipboard.writeText(reportText).catch(() => {});
      }
      window.open(`https://wa.me/?text=${encodeURIComponent(reportText)}`, "_blank", "noopener,noreferrer");
      const okTxt = imageCopied
        ? "WhatsApp opened with report — press Ctrl+V in chat to attach the copied AQI card."
        : "WhatsApp opened with report.";
      showActionMsg(msgEl, okTxt, "ok", 3000);
      showToast(okTxt, "on", 3000);
    } catch {
      window.open(`https://wa.me/?text=${encodeURIComponent(reportText)}`, "_blank", "noopener,noreferrer");
    } finally {
      if (waBtn) waBtn.disabled = false;
    }
  });

  const emailForm = byId("email-form");
  if (emailForm) {
    emailForm.addEventListener("submit", (e) => {
      e.preventDefault();
      const emailInput = byId("friend-email");
      const msg = byId("email-msg");
      const btn = byId("send-email-btn");
      const to = emailInput.value.trim();
      const tld = to.split("@")[1]?.split(".").pop() || "";
      const emailValid = to.length <= 120 && !to.includes("..") && /^[^\s@]+@[^\s@.]+(?:\.[^\s@.]+)+$/.test(to) && /^[A-Za-z]{2,24}$/.test(tld);
      if (!to || !emailValid) {
        const badMsg = "Invalid email address. Please enter a valid email like name@gmail.com.";
        showActionMsg(msg, badMsg, "error", 3000);
        showToast(badMsg, "off", 3000);
        emailInput.focus();
        return;
      }
      const t = I18N[state.lang] || I18N.en;
      deliverEmailReport(to, {
        btn,
        msgEl: msg,
        getIdleLabel: () => t.sendEmailBtn || "Send",
        onSent: () => { emailInput.value = ""; },
      });
    });
  }
}
