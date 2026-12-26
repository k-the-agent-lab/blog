(() => {
  document.documentElement.dataset.voteScript = "loaded";
  try {
    const boxes = document.querySelectorAll(".vote");
    document.documentElement.dataset.voteBoxes = String(boxes.length);
    if (!boxes.length) return;

    const get = (url) =>
      fetch(url, { cache: "no-store", headers: { accept: "application/json" } }).then((r) => {
        if (!r.ok) throw new Error("http " + r.status);
        return r.json();
      });

    const post = (url, data) =>
      fetch(url, {
        method: "POST",
        headers: { "content-type": "application/json", accept: "application/json" },
        body: JSON.stringify(data),
      }).then((r) => {
        if (!r.ok) throw new Error("http " + r.status);
        return r.json();
      });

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

      get("/api/vote?slug=" + encodeURIComponent(slug))
        .then((c) => {
          if (!c.error) paint(c, mine);
        })
        .catch(() => {});

      Object.entries(btn).forEach(([dir, el]) => {
        el.addEventListener("click", (ev) => {
          ev.preventDefault();
          el.classList.add("busy");
          get("/api/vote?slug=" + encodeURIComponent(slug) + "&dir=" + dir + "&json=1")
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
