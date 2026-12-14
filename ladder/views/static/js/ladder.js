// Small progressive enhancements. The site works without JavaScript.
document.addEventListener("DOMContentLoaded", () => {
  // One-time confetti after onboarding.
  const party = document.querySelector("[data-celebrate]");
  if (party) celebrate(party, 5000);

  // Ask before destructive actions, in a box in the middle of the screen.
  document.addEventListener("submit", (e) => {
    const form = e.target;
    const button = e.submitter;
    const source = button && button.dataset.confirm ? button : form;
    if (!source.dataset.confirm) return;
    if (form.dataset.confirmed) {
      delete form.dataset.confirmed;
      return;
    }
    e.preventDefault();
    const label = button ? button.textContent.trim() : "Continue";
    askToConfirm(source.dataset.confirm, label, () => {
      form.dataset.confirmed = "yes";
      form.requestSubmit(button);
    });
  });

  document.querySelectorAll("form[data-wizard]").forEach(wizard);
  document.querySelectorAll("input[data-pdf]").forEach(pdfInput);

  // Filters apply as soon as a select changes.
  document.querySelectorAll("select[data-autosubmit]").forEach((sel) => {
    sel.addEventListener("change", () => sel.form && sel.form.submit());
  });

  // Live character counters for long text areas.
  document.querySelectorAll("textarea[data-min]").forEach((area) => {
    const min = parseInt(area.dataset.min, 10);
    const note = document.createElement("p");
    note.className = "hint";
    area.insertAdjacentElement("afterend", note);
    const update = () => {
      const n = area.value.trim().length;
      note.textContent = n >= min ? `${n} characters` : `${n} of ${min} characters minimum`;
    };
    area.addEventListener("input", update);
    update();
  });
});

// Shows the overlay for `ms` milliseconds with confetti, then removes it. Click to skip.
function celebrate(overlay, ms) {
  overlay.hidden = false;
  let frame = 0;
  const close = () => {
    cancelAnimationFrame(frame);
    overlay.remove();
  };
  overlay.addEventListener("click", close);
  setTimeout(() => overlay.classList.add("is-leaving"), ms - 300);
  setTimeout(close, ms);

  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;  // message only

  const canvas = overlay.querySelector("canvas");
  const ctx = canvas.getContext("2d");
  const w = (canvas.width = window.innerWidth);
  const h = (canvas.height = window.innerHeight);
  const colors = ["#2f45ff", "#ffe14d", "#0f8f66", "#d63a43", "#ff8a3d", "#b25cff"];
  const unit = Math.min(w, h) / 800;
  // Two cannons in the bottom corners plus a shower from the top.
  const pieces = Array.from({ length: 220 }, (_, i) => {
    const kind = i % 3;  // 0 left cannon, 1 right cannon, 2 shower
    return {
      x: kind === 0 ? 0 : kind === 1 ? w : Math.random() * w,
      y: kind === 2 ? -Math.random() * h * 0.5 : h,
      vx: kind === 2 ? (Math.random() - 0.5) * 120 : (kind === 0 ? 1 : -1) * (0.15 + Math.random() * 0.55) * w,
      vy: kind === 2 ? h * (0.25 + Math.random() * 0.3) : -(0.7 + Math.random() * 0.8) * h,
      size: (7 + Math.random() * 9) * Math.max(unit, 0.7),
      spin: (Math.random() - 0.5) * 14,
      angle: Math.random() * Math.PI,
      color: colors[i % colors.length],
    };
  });
  const start = performance.now();
  let last = start;
  const draw = (now) => {
    const dt = Math.max(0, Math.min((now - last) / 1000, 0.05));
    last = now;
    ctx.clearRect(0, 0, w, h);
    for (const p of pieces) {
      p.vy += h * 0.9 * dt;  // gravity
      p.vx *= 1 - 0.9 * dt;  // air drag
      p.x += p.vx * dt;
      p.y += p.vy * dt;
      p.angle += p.spin * dt;
      // Keep it raining: pieces that fall off come back at the top until near the end.
      if (p.y > h + p.size && p.vy > 0 && now - start < ms - 1800) {
        p.x = Math.random() * w;
        p.y = -p.size;
        p.vx = (Math.random() - 0.5) * 120;
        p.vy = h * (0.2 + Math.random() * 0.3);
      }
      ctx.save();
      ctx.translate(p.x, p.y);
      ctx.rotate(p.angle);
      ctx.fillStyle = p.color;
      ctx.fillRect(-p.size / 2, -p.size / 4, p.size, p.size / 2);
      ctx.restore();
    }
    frame = requestAnimationFrame(draw);
  };
  frame = requestAnimationFrame(draw);
}

function askToConfirm(message, okLabel, onYes) {
  const box = document.createElement("dialog");
  box.className = "confirm";
  box.innerHTML = '<h2>Are you sure?</h2><p></p><div class="confirm__actions">' +
    '<button type="button" class="btn" data-no>Cancel</button><button type="button" class="btn btn--danger" data-yes></button></div>';
  box.querySelector("p").textContent = message;
  box.querySelector("[data-yes]").textContent = okLabel;
  box.querySelector("[data-no]").addEventListener("click", () => box.close());
  box.querySelector("[data-yes]").addEventListener("click", () => {
    box.close();
    onYes();
  });
  box.addEventListener("close", () => box.remove());
  document.body.appendChild(box);
  box.showModal();
  box.querySelector("[data-no]").focus();
}

// Shows one step at a time. Without JavaScript the whole form is one long page.
function wizard(form) {
  const steps = [...form.querySelectorAll("[data-step]")];
  const back = form.querySelector("[data-back]");
  const next = form.querySelector("[data-next]");
  const finish = form.querySelector("[data-finish]");
  const progress = form.querySelector("[data-progress]");
  let current = 0;
  form.noValidate = true;  // hidden steps are checked here instead
  progress.hidden = false;

  const show = (index) => {
    current = index;
    steps.forEach((step, i) => (step.hidden = i !== index));
    const last = index === steps.length - 1;
    back.hidden = index === 0;
    next.hidden = last;
    finish.hidden = !last;
    progress.querySelector("[data-progress-text]").textContent = `Step ${index + 1} of ${steps.length}`;
    progress.querySelector("i").style.width = `${((index + 1) / steps.length) * 100}%`;
  };
  const stepIsValid = (index) => {
    const bad = [...steps[index].querySelectorAll("input, select, textarea")].find((el) => !el.checkValidity());
    if (!bad) return true;
    show(index);
    bad.reportValidity();
    return false;
  };
  const forward = () => {
    if (!stepIsValid(current)) return;
    show(current + 1);
    const first = steps[current].querySelector("input, select, textarea");
    if (first) first.focus();
  };

  next.addEventListener("click", forward);
  back.addEventListener("click", () => show(current - 1));
  form.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && e.target.tagName === "INPUT" && current < steps.length - 1) {
      e.preventDefault();
      forward();
    }
  });
  form.addEventListener("submit", (e) => {
    if (!steps.every((_, i) => stepIsValid(i))) e.preventDefault();
  });
  show(Math.min(Math.max(Number(form.dataset.start) - 1, 0), steps.length - 1));
}

// Rejects the wrong file early and previews the chosen PDF right away.
function pdfInput(input) {
  const frame = document.getElementById(input.dataset.preview);
  input.addEventListener("change", () => {
    const file = input.files[0];
    let problem = "";
    if (file && !file.name.toLowerCase().endsWith(".pdf")) problem = "Choose a PDF file.";
    else if (file && file.size > 3 * 1024 * 1024 - 100 * 1024) problem = "Choose a PDF smaller than 2.9 MB.";
    input.setCustomValidity(problem);
    if (problem) input.reportValidity();
    if (!frame || !file || problem) return;
    frame.src = URL.createObjectURL(file);
    frame.hidden = false;
    const empty = document.querySelector(`[data-empty="${frame.id}"]`);
    if (empty) empty.hidden = true;
  });
}
