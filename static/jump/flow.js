(() => {
  "use strict";
  const $ = (s) => document.querySelector(s),
    $$ = (s) => [...document.querySelectorAll(s)];
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  document.documentElement.classList.add("js");
  const nav = $("#nav"),
    menu = $("#menu");
  function navState() {
    nav.classList.toggle("scrolled", scrollY > 24);
  }
  addEventListener("scroll", navState, { passive: true });
  navState();
  function closeMenu() {
    nav.classList.remove("open");
    menu.setAttribute("aria-expanded", "false");
    menu.textContent = "☰";
  }
  menu.addEventListener("click", () => {
    const open = nav.classList.toggle("open");
    menu.setAttribute("aria-expanded", String(open));
    menu.textContent = open ? "×" : "☰";
  });
  $$(".navlinks a").forEach((a) => a.addEventListener("click", closeMenu));
  const sections = $$("main section[id]");
  const spy = () => {
    let id = "home";
    for (const s of sections) {
      if (!s.hidden && s.getBoundingClientRect().top <= innerHeight * 0.38)
        id = s.id;
    }
    $$(".navlinks a").forEach((a) =>
      a.classList.toggle("active", a.hash === "#" + id),
    );
  };
  addEventListener("scroll", spy, { passive: true });
  spy();
  const io = new IntersectionObserver(
    (entries) =>
      entries.forEach((e) => {
        if (e.isIntersecting) {
          e.target.classList.add("visible");
          io.unobserve(e.target);
        }
      }),
    { threshold: 0.08 },
  );
  $$(".reveal").forEach((el) => {
    if (reduced) el.classList.add("visible");
    else io.observe(el);
  });
})();
