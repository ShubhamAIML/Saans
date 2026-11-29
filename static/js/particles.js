/** Ambient particle, cloud, star, and parallax rain canvas renderer driven by AQI level and sky condition. */

const LEVEL_SPECS = [
  {
    count: 95, speedY: 0.22, speedX: 0.12, sizeMin: 0.5, sizeMax: 1.35,
    dark: ["rgba(45,190,114,0.55)", "rgba(100,220,160,0.45)", "rgba(255,255,255,0.35)"],
    light: ["rgba(255,255,255,0.82)", "rgba(180,245,225,0.72)", "rgba(135,230,185,0.62)"],
  },
  {
    count: 175, speedY: 0.28, speedX: 0.24, sizeMin: 0.5, sizeMax: 1.5,
    dark: ["rgba(140,198,63,0.5)", "rgba(200,230,120,0.38)", "rgba(255,255,210,0.32)"],
    light: ["rgba(250,250,235,0.78)", "rgba(180,230,170,0.68)", "rgba(235,225,140,0.62)"],
  },
  {
    count: 280, speedY: 0.36, speedX: 0.42, sizeMin: 0.55, sizeMax: 1.75,
    dark: ["rgba(242,197,0,0.55)", "rgba(220,170,50,0.45)", "rgba(160,150,100,0.38)"],
    light: ["rgba(245,210,95,0.78)", "rgba(225,180,75,0.72)", "rgba(195,195,195,0.48)"],
  },
  {
    count: 420, speedY: 0.48, speedX: 0.72, sizeMin: 0.65, sizeMax: 2.0,
    dark: ["rgba(242,140,27,0.58)", "rgba(200,100,30,0.5)", "rgba(130,100,80,0.42)"],
    light: ["rgba(245,130,45,0.8)", "rgba(220,110,40,0.75)", "rgba(150,130,120,0.62)"],
  },
  {
    count: 580, speedY: 0.62, speedX: 0.98, sizeMin: 0.75, sizeMax: 2.2,
    dark: ["rgba(209,47,38,0.62)", "rgba(170,60,40,0.55)", "rgba(100,70,65,0.48)"],
    light: ["rgba(230,60,60,0.85)", "rgba(195,85,45,0.8)", "rgba(120,100,95,0.72)"],
  },
  {
    count: 760, speedY: 0.78, speedX: 1.25, sizeMin: 0.85, sizeMax: 2.4,
    dark: ["rgba(142,27,46,0.68)", "rgba(180,50,30,0.62)", "rgba(70,50,50,0.52)"],
    light: ["rgba(190,25,45,0.9)", "rgba(225,75,40,0.85)", "rgba(80,70,70,0.82)"],
  },
];

/** Create and start the hero atmospheric particle/weather canvas controller. */
export function createParticleSystem(canvas) {
  if (!canvas) return { setLevel: () => {}, setSky: () => {} };
  const ctx = canvas.getContext("2d");
  let width = 0, height = 0, dpr = Math.min(window.devicePixelRatio || 1, 2);
  let level = 2;
  let sky = "";
  let particles = [];
  let clouds = [];
  let drops = [];
  let stars = [];
  let currentCfg = null;
  let windPhase = 0;

  function buildCloud(randomX = true) {
    const scale = (width < 520 ? 0.65 : 0.9) + Math.random() * 0.45;
    const wApprox = 220 * scale;
    const puffs = [
      { dx: -56, dy: 12, r: 36 },
      { dx: -24, dy: -6, r: 46 },
      { dx: 18, dy: -12, r: 52 },
      { dx: 56, dy: 4, r: 40 },
      { dx: 84, dy: 18, r: 28 },
      { dx: 4, dy: 18, r: 38 },
    ].map((p) => ({
      dx: p.dx * scale,
      dy: p.dy * scale + (Math.random() - 0.5) * 6,
      r: p.r * (scale * (0.9 + Math.random() * 0.18)),
    }));
    return {
      x: randomX ? Math.random() * (width + wApprox) - wApprox * 0.5 : -wApprox * 0.85,
      y: height * (0.06 + Math.random() * 0.25),
      scale,
      vx: (0.10 + Math.random() * 0.18) * (sky === "storm" ? 1.45 : 1),
      opacity: (sky === "partly_cloudy" ? 0.68 : 0.84) + Math.random() * 0.14,
      puffs,
    };
  }

  function spawnDrop(atTop = false) {
    const r = Math.random();
    const layer = r < 0.48 ? 0 : r < 0.86 ? 1 : 2;
    const stormBoost = sky === "storm" ? 1.32 : 1.0;
    const len = layer === 0 ? 11 + Math.random() * 7 : layer === 1 ? 24 + Math.random() * 14 : 42 + Math.random() * 20;
    const vy = (layer === 0 ? 6.2 + Math.random() * 2.5 : layer === 1 ? 11.5 + Math.random() * 3.8 : 17.5 + Math.random() * 4.5) * stormBoost;
    const vxBase = -(layer === 0 ? 0.85 : layer === 1 ? 1.65 : 2.55) * stormBoost;
    const alpha = layer === 0 ? 0.13 + Math.random() * 0.08 : layer === 1 ? 0.24 + Math.random() * 0.14 : 0.28 + Math.random() * 0.16;
    return {
      layer,
      x: Math.random() * (width + 140) - 30,
      y: atTop ? -Math.random() * 70 : Math.random() * height,
      len,
      vxBase,
      vy,
      lw: layer === 0 ? 0.55 : layer === 1 ? 0.88 : 1.15,
      alpha,
    };
  }

  function syncWeatherFx() {
    const wantClouds = ["partly_cloudy", "cloudy", "rain", "storm"].includes(sky);
    if (wantClouds) {
      const goalC = sky === "partly_cloudy" ? 3 : sky === "cloudy" ? 5 : 6;
      while (clouds.length < goalC) clouds.push(buildCloud(true));
      if (clouds.length > goalC) clouds.length = goalC;
    } else {
      clouds = [];
    }

    if (sky === "rain" || sky === "storm") {
      const targetDrops = Math.round((width < 520 ? 90 : 165) * (sky === "storm" ? 1.45 : 1));
      while (drops.length < targetDrops) drops.push(spawnDrop(false));
      if (drops.length > targetDrops) drops.length = targetDrops;
    } else {
      drops = [];
    }

    if (sky === "clear_night") {
      const targetStars = width < 520 ? 22 : 40;
      while (stars.length < targetStars) {
        stars.push({
          x: Math.random() * width,
          y: Math.random() * (height * 0.62),
          r: Math.random() * 1.2 + 0.6,
          phase: Math.random() * Math.PI * 2,
        });
      }
    } else {
      stars = [];
    }
  }

  function targetCount(cfg) {
    const factor = width < 520 ? 0.72 : width < 860 ? 0.88 : 1;
    return Math.round(cfg.count * factor);
  }

  function getLevelConfig(lvl) {
    const spec = LEVEL_SPECS[Math.max(0, Math.min(5, lvl))];
    const dark = document.documentElement.dataset.theme === "dark";
    return {
      count: spec.count,
      speedY: spec.speedY,
      speedX: spec.speedX,
      sizeMin: spec.sizeMin,
      sizeMax: spec.sizeMax,
      colors: dark ? spec.dark : spec.light,
    };
  }

  function spawnParticle(cfg, atTop = false) {
    const color = cfg.colors[Math.floor(Math.random() * cfg.colors.length)];
    return {
      x: Math.random() * width,
      y: atTop ? -Math.random() * 14 : Math.random() * height,
      vx: (Math.random() - 0.5) * 0.25 + cfg.speedX,
      vy: (Math.random() * 0.35 + 0.65) * cfg.speedY,
      size: Math.random() * (cfg.sizeMax - cfg.sizeMin) + cfg.sizeMin,
      color,
      alpha: Math.random() * 0.38 + 0.32,
      pulse: Math.random() * Math.PI * 2,
    };
  }

  function syncCount() {
    const goal = targetCount(currentCfg);
    if (particles.length < goal) {
      while (particles.length < goal) particles.push(spawnParticle(currentCfg, false));
    } else if (particles.length > goal) {
      particles.length = goal;
    }
  }

  function resize() {
    const rect = canvas.getBoundingClientRect();
    width = rect.width || window.innerWidth;
    height = rect.height || 360;
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = width * dpr;
    canvas.height = height * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    if (currentCfg) syncCount();
    syncWeatherFx();
  }

  function drawClouds(dark) {
    if (!clouds.length) return;
    const isStormy = sky === "rain" || sky === "storm";
    for (let i = 0; i < clouds.length; i++) {
      const cl = clouds[i];
      cl.x += cl.vx;
      if (cl.x - 160 * cl.scale > width + 60) Object.assign(cl, buildCloud(false));
      ctx.save();
      ctx.globalAlpha = cl.opacity;
      for (let j = 0; j < cl.puffs.length; j++) {
        const pf = cl.puffs[j];
        const px = cl.x + pf.dx;
        const py = cl.y + pf.dy;
        const g = ctx.createRadialGradient(px - pf.r * 0.18, py - pf.r * 0.35, pf.r * 0.1, px, py, pf.r);
        if (dark) {
          g.addColorStop(0, isStormy ? "rgba(96, 118, 140, 0.42)" : "rgba(155, 182, 206, 0.32)");
          g.addColorStop(0.58, isStormy ? "rgba(48, 66, 86, 0.28)" : "rgba(86, 110, 134, 0.16)");
          g.addColorStop(1, "rgba(30, 44, 60, 0)");
        } else if (isStormy) {
          g.addColorStop(0, "rgba(186, 200, 214, 0.72)");
          g.addColorStop(0.55, "rgba(116, 136, 156, 0.48)");
          g.addColorStop(1, "rgba(96, 116, 136, 0)");
        } else {
          g.addColorStop(0, "rgba(255, 255, 255, 0.85)");
          g.addColorStop(0.58, "rgba(220, 232, 242, 0.46)");
          g.addColorStop(1, "rgba(200, 218, 232, 0)");
        }
        ctx.fillStyle = g;
        ctx.beginPath();
        ctx.arc(px, py, pf.r, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();
    }
  }

  function updateAndDraw() {
    if (document.hidden) {
      requestAnimationFrame(updateAndDraw);
      return;
    }
    const dark = document.documentElement.dataset.theme === "dark";
    ctx.clearRect(0, 0, width, height);
    drawClouds(dark);

    const fadeStart = height * 0.58;
    const fadeRange = height - fadeStart || 1;
    const rainActive = sky === "rain" || sky === "storm";

    for (let i = 0; i < particles.length; i++) {
      const p = particles[i];
      p.x += p.vx;
      p.y += p.vy;
      p.pulse += 0.02;
      if (p.x > width + 16) p.x = -12;
      else if (p.x < -16) p.x = width + 12;
      if (p.y >= height) {
        Object.assign(p, spawnParticle(currentCfg, true));
        continue;
      }
      let fade = 1.0;
      if (p.y > fadeStart) fade = Math.max(0, 1 - (p.y - fadeStart) / fadeRange);
      else if (p.y < 20) fade = Math.max(0, Math.min(1, p.y / 20));
      if (fade <= 0.01) continue;

      ctx.beginPath();
      ctx.arc(p.x, p.y, p.size, 0, Math.PI * 2);
      ctx.fillStyle = p.color;
      ctx.globalAlpha = p.alpha * (rainActive ? 0.36 : 1) * fade * (0.86 + 0.14 * Math.sin(p.pulse));
      ctx.fill();
    }

    if (stars.length) {
      ctx.fillStyle = dark ? "#E8F0FF" : "#425B88";
      for (let i = 0; i < stars.length; i++) {
        const st = stars[i];
        st.phase += 0.025;
        ctx.globalAlpha = (dark ? 0.55 : 0.28) * (0.55 + 0.45 * Math.sin(st.phase));
        ctx.beginPath();
        ctx.arc(st.x, st.y, st.r, 0, Math.PI * 2);
        ctx.fill();
      }
    }
    ctx.globalAlpha = 1;

    if (drops.length) {
      windPhase += 0.012;
      const windSway = Math.sin(windPhase) * (sky === "storm" ? 0.95 : 0.42);
      const rainFadeY = height * 0.72;
      const rainFadeSpan = height - rainFadeY || 1;
      for (let i = 0; i < drops.length; i++) {
        const dr = drops[i];
        const gustScale = dr.layer === 0 ? 0.4 : dr.layer === 1 ? 0.85 : 1.15;
        const vx = dr.vxBase + windSway * gustScale;
        dr.x += vx;
        dr.y += dr.vy;
        if (dr.y > height + dr.len || dr.x < -50) {
          Object.assign(dr, spawnDrop(true));
          continue;
        }
        const vFade = dr.y > rainFadeY ? Math.max(0, 1 - (dr.y - rainFadeY) / rainFadeSpan) : 1;
        const alpha = dr.alpha * vFade;
        if (alpha <= 0.01) continue;

        const tailX = dr.x - vx * (dr.len / dr.vy);
        const tailY = dr.y - dr.len;
        const grad = ctx.createLinearGradient(tailX, tailY, dr.x, dr.y);
        if (dark) {
          grad.addColorStop(0, "rgba(186, 212, 236, 0)");
          grad.addColorStop(0.7, `rgba(198, 224, 246, ${(alpha * 0.65).toFixed(3)})`);
          grad.addColorStop(1, `rgba(232, 244, 255, ${alpha.toFixed(3)})`);
        } else {
          grad.addColorStop(0, "rgba(110, 145, 178, 0)");
          grad.addColorStop(0.7, `rgba(92, 134, 174, ${(alpha * 0.7).toFixed(3)})`);
          grad.addColorStop(1, `rgba(218, 236, 252, ${Math.min(0.65, alpha * 1.15).toFixed(3)})`);
        }
        ctx.strokeStyle = grad;
        ctx.lineWidth = dr.lw;
        ctx.lineCap = "round";
        ctx.beginPath();
        ctx.moveTo(tailX, tailY);
        ctx.lineTo(dr.x, dr.y);
        ctx.stroke();
      }
      const mistGrad = ctx.createLinearGradient(0, height * 0.76, 0, height);
      mistGrad.addColorStop(0, dark ? "rgba(38, 62, 86, 0)" : "rgba(180, 206, 226, 0)");
      mistGrad.addColorStop(1, dark ? "rgba(38, 62, 86, 0.18)" : "rgba(210, 226, 238, 0.22)");
      ctx.fillStyle = mistGrad;
      ctx.fillRect(0, height * 0.76, width, height * 0.24);
    }
    requestAnimationFrame(updateAndDraw);
  }

  window.addEventListener("resize", resize);
  currentCfg = getLevelConfig(level);
  resize();
  particles = [];
  syncCount();
  requestAnimationFrame(updateAndDraw);

  return {
    setLevel(lvl) {
      level = Math.max(0, Math.min(5, lvl));
      currentCfg = getLevelConfig(level);
      syncCount();
      particles.forEach((p) => {
        p.vx = (Math.random() - 0.5) * 0.25 + currentCfg.speedX;
        p.vy = (Math.random() * 0.35 + 0.65) * currentCfg.speedY;
        p.color = currentCfg.colors[Math.floor(Math.random() * currentCfg.colors.length)];
      });
    },
    setSky(nextSky) {
      sky = nextSky || "";
      syncWeatherFx();
    },
  };
}
