(() => {
  const API = "https://kblog-mauve.vercel.app";
  document.documentElement.dataset.voteScript = "loaded";
  try {
    const boxes = document.querySelectorAll(".vote");
    document.documentElement.dataset.voteBoxes = String(boxes.length);
    if (!boxes.length) return;

    // сеть до API иногда «мигает»: короткий таймаут и пара повторов
    const get = async (url, tries = 3) => {
      let lastErr;
      for (let i = 0; i < tries; i++) {
        const ctl = new AbortController();
        const timer = setTimeout(() => ctl.abort(), 7000);
        try {
          const r = await fetch(url, {
            cache: "no-store",
            headers: { accept: "application/json" },
            signal: ctl.signal,
          });
          clearTimeout(timer);
          if (!r.ok) throw new Error("http " + r.status);
          return await r.json();
        } catch (e) {
          clearTimeout(timer);
          lastErr = e;
          if (i < tries - 1) await new Promise((res) => setTimeout(res, 600));
        }
      }
      throw lastErr;
    };

    boxes.forEach((box) => {
      const slug = box.dataset.slug;
      const btn = {
        up: box.querySelector('[data-dir="up"]'),
        down: box.querySelector('[data-dir="down"]'),
      };
      const num = {
        up: box.querySelector('[data-num="up"]'),
        down: box.querySelector('[data-num="down"]'),
      };
      const KEY = "vote:" + slug;
      let mine = localStorage.getItem(KEY);

      const paint = (counts, my) => {
        num.up.textContent = counts.up ?? 0;
        num.down.textContent = counts.down ?? 0;
        btn.up.classList.toggle("on", my === "up");
        btn.down.classList.toggle("on", my === "down");
        btn.up.setAttribute("aria-pressed", String(my === "up"));
        btn.down.setAttribute("aria-pressed", String(my === "down"));
      };

      get(API + "/api/vote?slug=" + encodeURIComponent(slug))
        .then((c) => {
          if (c.error) return;
          // состояние с сервера важнее локальной памяти (она могла устареть)
          mine = c.myVote || null;
          if (mine) localStorage.setItem(KEY, mine);
          else localStorage.removeItem(KEY);
          paint(c, mine);
        })
        .catch(() => {});

      Object.entries(btn).forEach(([dir, el]) => {
        el.addEventListener("click", (ev) => {
          ev.preventDefault();
          el.classList.add("busy");
          get(API + "/api/vote?slug=" + encodeURIComponent(slug) + "&dir=" + dir)
            .then((c) => {
              if (c.error) throw new Error(c.error);
              mine = c.myVote || null;
              if (mine) localStorage.setItem(KEY, mine);
              else localStorage.removeItem(KEY);
              paint(c, mine);
            })
            .catch((e) => {
              document.documentElement.dataset.voteError = String(e && e.message ? e.message : e);
            })
            .finally(() => {
              el.classList.remove("busy");
            });
        });
      });
    });
  } catch (e) {
    document.documentElement.dataset.voteError = String(e && e.message ? e.message : e);
  }
})();
