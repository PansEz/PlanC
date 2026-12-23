// Shared behaviour: mobile menu, profile menu and the landing page's fade-in.
const toggle = document.querySelector(".nav-toggle");
const links = document.querySelector(".nav-links");

function setMenu(open) {
  links.classList.toggle("open", open);
  toggle.setAttribute("aria-expanded", String(open));
}
toggle.addEventListener("click", () => setMenu(!links.classList.contains("open")));
links.addEventListener("click", (event) => {
  if (event.target.closest("a")) setMenu(false);
});

const userMenu = document.querySelector(".user-menu");
if (userMenu) {
  document.addEventListener("click", (event) => {
    if (!userMenu.contains(event.target)) userMenu.open = false;
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") userMenu.open = false;
  });
}

const observer = new IntersectionObserver((entries) => {
  for (const entry of entries) {
    if (!entry.isIntersecting) continue;
    entry.target.classList.add("visible");
    observer.unobserve(entry.target);
  }
}, { threshold: 0.15 });
document.querySelectorAll("[data-animate]").forEach((element) => observer.observe(element));

// Checkout: the pay button works once the box is ticked.
const agree = document.getElementById("agree");
if (agree) {
  const pay = document.getElementById("payBtn");
  const sync = () => { pay.disabled = !agree.checked; };
  agree.addEventListener("change", sync);
  sync();
}
