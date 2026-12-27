// Кнопка «наверх»: показывается, когда прокрутили вниз
(() => {
  const b = document.querySelector(".totop");
  if (!b) return;
  const upd = () => b.classList.toggle("show", window.scrollY > 400);
  addEventListener("scroll", upd, { passive: true });
  upd();
})();
