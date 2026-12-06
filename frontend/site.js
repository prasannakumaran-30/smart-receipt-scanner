/* Shared page behaviour: entrance reveals, the giant wordmark, the
 * hero video and the live status dot. Every effect here is decoration over
 * content that is already readable without it -- no JS, or reduced
 * motion, and the page is simply there.
 */
(() => {
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // --- Headline reveal: each word slides up out of a mask and un-blurs ---
  // Walks child nodes rather than splitting innerHTML, so entities and
  // <br> survive and nothing is re-parsed as markup.
  function splitWords(el) {
    const baseDelay = parseFloat(el.dataset.revealDelay || "0");
    let index = 0;
    const nodes = Array.from(el.childNodes);
    el.textContent = "";
    for (const node of nodes) {
      if (node.nodeType === Node.ELEMENT_NODE && node.tagName === "BR") {
        el.appendChild(document.createElement("br"));
        continue;
      }
      const text = node.textContent;
      for (const part of text.split(/(\s+)/)) {
        if (part === "") continue;
        if (/^\s+$/.test(part)) {
          el.appendChild(document.createTextNode(" "));
          continue;
        }
        const wrapper = document.createElement("span");
        wrapper.className = "word-wrapper";
        const inner = document.createElement("span");
        inner.className = "word-inner";
        inner.textContent = part;
        inner.style.animationDelay = `${baseDelay + index * 0.1}s`;
        index += 1;
        wrapper.appendChild(inner);
        el.appendChild(wrapper);
      }
    }
  }

  // --- Wordmark reveal: each letter slides in from the left ---------------
  // The reference staggers nine letters 0.09s apart, so the last starts at
  // 0.72s. The step here is scaled so a longer name keeps that same spread
  // instead of taking three seconds to finish.
  function splitLetters(el) {
    const text = el.textContent.trim();
    el.textContent = "";
    // aria-label is not allowed on a paragraph, so screen readers get a
    // hidden copy of the name and the letter spans are hidden from them.
    const spoken = document.createElement("span");
    spoken.className = "sr-only";
    spoken.textContent = text;
    el.appendChild(spoken);
    const chars = [...text];
    const step = chars.length > 1 ? 0.72 / (chars.length - 1) : 0;
    chars.forEach((char, i) => {
      const wrapper = document.createElement("span");
      wrapper.className = "letter-wrapper";
      wrapper.setAttribute("aria-hidden", "true");
      const inner = document.createElement("span");
      inner.className = "letter-inner";
      inner.textContent = char === " " ? " " : char;
      inner.style.animationDelay = `${(i * step).toFixed(3)}s`;
      wrapper.appendChild(inner);
      el.appendChild(wrapper);
    });
  }

  // Size the wordmark so it spans its row exactly, whatever its length.
  function fitWordmark(el) {
    // The element's own width is its row's content box: padding on the
    // wrapper is already excluded, which measuring the parent was not.
    const box = el.clientWidth;
    if (!box) return;
    const probe = 100;
    el.style.fontSize = `${probe}px`;
    el.style.display = "inline-block";
    el.style.width = "auto";
    const natural = el.scrollWidth;
    el.style.display = "";
    el.style.width = "";
    if (!natural) return;
    const vw = window.innerWidth / 100;
    // 22vw is the reference's own size for a nine-letter word: a shorter
    // name never grows past it.
    const size = Math.min((probe * box) / natural, 22 * vw);
    el.style.fontSize = `${size.toFixed(2)}px`;
  }

  function initWordmarks() {
    const marks = document.querySelectorAll(".wordmark-giant");
    if (!marks.length) return;
    marks.forEach(splitLetters);

    const fitAll = () => marks.forEach(fitWordmark);
    fitAll();
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(fitAll);
    let resizeTimer;
    window.addEventListener("resize", () => {
      clearTimeout(resizeTimer);
      resizeTimer = setTimeout(fitAll, 120);
    });

    marks.forEach((mark) => {
      if (reduceMotion || mark.dataset.reveal === "load" || !("IntersectionObserver" in window)) {
        mark.classList.add("is-visible");
        return;
      }
      const io = new IntersectionObserver((entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          mark.classList.add("is-visible");
          io.disconnect();
        }
      }, { threshold: 0.35 });
      io.observe(mark);
    });
  }

  // --- Live dot: claims "ready" only when the API and OCR actually are ----
  async function initHealthDots() {
    const dots = document.querySelectorAll(".blinking-dot[data-health]");
    if (!dots.length) return;
    const offline = (reason) => dots.forEach((d) => {
      d.classList.add("is-offline");
      d.title = reason;
    });
    try {
      const res = await fetch(`${window.API_BASE || ""}/health`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const body = await res.json();
      if (!body.ocr_available) offline("The server is up but Tesseract was not found");
      else dots.forEach((d) => { d.title = "Scanner ready"; });
    } catch {
      offline("The scanner backend is not running");
    }
  }

  // --- Background capture: only plays while it is on screen ---------------
  function initVideo() {
    const video = document.getElementById("bg-video");
    if (!video) return;
    if (reduceMotion) {
      video.removeAttribute("autoplay");
      video.pause();
      return;
    }
    if (!("IntersectionObserver" in window)) return;
    new IntersectionObserver((entries) => {
      for (const e of entries) {
        if (e.isIntersecting) video.play().catch(() => {});
        else video.pause();
      }
    }).observe(video);
  }

  function init() {
    document.querySelectorAll(".reveal-words").forEach((el) => {
      if (!reduceMotion) splitWords(el);
    });
    initWordmarks();
    initHealthDots();
    initVideo();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
