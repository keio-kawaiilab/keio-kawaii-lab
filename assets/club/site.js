// Club pages only. Existing analytics, identity and PDF handling stay in script.js.
(() => {
  const drawer = document.getElementById("drawer");
  document
    .querySelector(".menu")
    .addEventListener("click", () => drawer.showModal());
  drawer.addEventListener("click", (event) => {
    if (
      event.target === drawer &&
      event.clientX < drawer.getBoundingClientRect().left
    )
      drawer.close();
  });
  window.addEventListener("pagehide", () => {
    document
      .querySelectorAll("dialog[open]")
      .forEach((dialog) => dialog.close());
  });

  const hero = document.querySelector(".hero");
  if (!hero) return;

  const counter = hero.querySelector(".controls span");
  hero.querySelectorAll(".controls button").forEach((button) => {
    button.addEventListener("click", () => {
      const night = hero.classList.toggle("dark");
      counter.firstChild.textContent = night ? "02 " : "01 ";
      hero.querySelector(".day").alt = night
        ? ""
        : "横浜みなとみらいの街並みと港";
      hero.querySelector(".night").alt = night
        ? "みなとみらいの夜景と観覧車"
        : "";
    });
  });

  // Keep the shortcut off the hero, the calendar block and footer.
  if ("IntersectionObserver" in window) {
    const quick = document.querySelector(".quick");
    const occupied = new Set();
    const observer = new IntersectionObserver((entries) => {
      for (const entry of entries) {
        if (entry.isIntersecting) occupied.add(entry.target);
        else occupied.delete(entry.target);
      }
      quick.hidden = occupied.size > 0;
    });
    [
      hero,
      document.querySelector('#play a[href="schedule.html"]'),
      document.querySelector(".schedule-spotlight"),
      document.querySelector("footer"),
    ].forEach((el) => observer.observe(el));
  }

  const prints = [...document.querySelectorAll(".print")];
  const viewer = document.querySelector("#photo");
  const image = viewer.querySelector("img");
  let current = 0;
  function show(index) {
    current = index;
    const source = prints[index].querySelector("img");
    image.src = source.src;
    image.alt = source.alt;
    viewer.querySelector("p").textContent = source.alt;
  }
  prints.forEach((item, index) => {
    item.onclick = () => {
      show(index);
      viewer.showModal();
    };
  });
  viewer.querySelector(".switch").onclick = () =>
    show((current + 1) % prints.length);
  viewer.onclick = (event) => {
    if (event.target !== viewer) return;
    const rect = viewer.getBoundingClientRect();
    if (
      event.clientX < rect.left ||
      event.clientX > rect.right ||
      event.clientY < rect.top ||
      event.clientY > rect.bottom
    )
      viewer.close();
  };
})();
