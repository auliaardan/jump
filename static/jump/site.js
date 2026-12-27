(() => {
  const all = (selector) => Array.from(document.querySelectorAll(selector));
  for (const link of all(".navlinks a, .navactions a")) {
    if (!link.hash && link.pathname === location.pathname)
      link.setAttribute("aria-current", "page");
  }
  const menu = document.querySelector(".more-nav");
  const toggle = document.querySelector("#menu");
  toggle.addEventListener("click", (event) => {
    if (!event.detail && toggle.getAttribute("aria-expanded") === "true")
      document.querySelector("#navlinks a").focus();
  });
  document.addEventListener("click", (event) => {
    if (!menu.contains(event.target) || event.target.closest("a"))
      menu.open = false;
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      if (menu.open) {
        menu.open = false;
        menu.querySelector("summary").focus();
      } else if (document.querySelector(".nav.open")) {
        toggle.click();
        toggle.focus();
      }
    }
  });

  for (const button of all("[data-dialog]")) {
    button.onclick = () =>
      document.getElementById(button.dataset.dialog).showModal();
  }
  for (const portrait of all(".welcome-portrait, .faculty-card img")) {
    portrait.addEventListener("error", () => portrait.remove());
    if (portrait.complete && !portrait.naturalWidth) portrait.remove();
  }

  // Long welcome addresses start folded. Without JavaScript they stay open.
  for (const toggle of all(".speech-toggle")) {
    const speech = document.getElementById(toggle.getAttribute("aria-controls"));
    const height = speech.scrollHeight;
    speech.classList.add("folded");
    // Folding away only a line or two isn't worth a click.
    if (height < speech.clientHeight * 1.4) {
      speech.classList.remove("folded");
      continue;
    }
    toggle.hidden = false;
    toggle.onclick = () => {
      const open = !speech.classList.toggle("folded");
      toggle.setAttribute("aria-expanded", String(open));
      toggle.textContent = open ? "Show less" : "Read more";
      const card = toggle.closest(".welcome-address");
      if (!open && card.getBoundingClientRect().top < 0)
        card.scrollIntoView({ block: "start" });
    };
  }

  const participantMenu = document.querySelector(".participant-nav details");
  if (participantMenu) {
    const compact = matchMedia("(max-width: 900px)");
    const syncMenu = () => { participantMenu.open = !compact.matches; };
    compact.addEventListener("change", syncMenu);
    syncMenu();
  }

  const search = document.querySelector(".faculty-search");
  if (search) {
    const faculty = all(".faculty-card");
    const filters = all(".faculty-filter");
    const groups = all(".faculty-group");
    const count = document.querySelector("#faculty-count");
    let category = "";
    function updateFaculty() {
      const term = search.value.trim().toLowerCase();
      let matches = 0;
      for (const group of groups) {
        const eligible = !category || group.dataset.category === category;
        let visible = 0;
        for (const card of group.querySelectorAll(".faculty-card")) {
          card.hidden = !eligible || !(
            group.dataset.category.includes(term) ||
            card.textContent.toLowerCase().includes(term)
          );
          if (!card.hidden) visible++;
        }
        group.hidden = !visible;
        matches += visible;
      }
      count.textContent = `Showing ${matches} of ${faculty.length} faculty`;
      for (const button of filters) {
        const selected = button.dataset.category === category;
        button.classList.toggle("active", selected);
        button.setAttribute("aria-pressed", String(selected));
      }
      document.querySelector("#no-faculty").hidden = matches > 0;
    }
    search.addEventListener("input", updateFaculty);
    for (const button of filters) {
      button.onclick = () => {
        category = button.dataset.category;
        updateFaculty();
      };
    }
    document.querySelector("#clear-faculty").onclick = () => {
      category = "";
      search.value = "";
      updateFaculty();
      search.focus();
    };
    updateFaculty();
  }

  const workshops = all(".work-item");
  if (workshops.length) {
    const mobile = matchMedia("(max-width:780px)");
    const list = document.querySelector(".work-list");
    let active = workshops[0];
    function select(row) {
      active = row;
      for (const link of workshops) {
        const preview = document.getElementById(
          link.getAttribute("aria-controls"),
        );
        const selected = row === link;
        link.classList.toggle("active", selected);
        link.setAttribute("aria-expanded", String(selected));
        preview.hidden = !selected;
        if (selected) {
          if (mobile.matches) link.after(preview);
          else list.before(preview);
        }
      }
    }
    for (const link of workshops) {
      link.onpointerenter = (e) => {
        if (!mobile.matches && e.pointerType === "mouse") select(link);
      };
      link.onfocus = () => {
        if (!mobile.matches) select(link);
      };
      link.onclick = (event) => {
        if (mobile.matches) {
          event.preventDefault();
          select(link);
          link.scrollIntoView({ block: "start" });
        }
      };
    }
    mobile.onchange = () => select(active);
    select(active);
  }

  const clock = document.querySelector("[data-countdown]");
  if (clock) {
    const target = Date.parse(clock.dataset.countdown);
    function tick() {
      const remaining = target - Date.now();
      if (!(remaining > 0)) {
        clock.closest(".countdown")?.remove();
        return;
      }
      const seconds = Math.ceil(remaining / 1000);
      const numbers = [
        seconds / 86400,
        (seconds / 3600) % 24,
        (seconds / 60) % 60,
        seconds % 60,
      ];
      clock
        .querySelectorAll("strong")
        .forEach(
          (cell, i) =>
            (cell.textContent = String(Math.floor(numbers[i])).padStart(
              2,
              "0",
            )),
        );
      setTimeout(tick, Math.min(remaining, 1000));
    }
    tick();
  }

  const months = all("[data-month]");
  const schedule = all("[data-date]");
  function showMonth(tab) {
    const month = tab.dataset.month;
    for (const button of months) {
      button.classList.toggle("active", button === tab);
      button.setAttribute("aria-pressed", String(button === tab));
    }
    document.querySelector(".calendar-title").textContent = tab.dataset.label;
    const days = document.querySelector(".days");
    days.replaceChildren();
    const addCell = (value, style) => {
      const cell = document.createElement("span");
      cell.textContent = value;
      cell.className = style;
      days.append(cell);
    };
    const dates = new Set();
    for (const link of schedule) {
      link.hidden = !link.dataset.date.startsWith(month);
      if (!link.hidden) dates.add(Number(link.dataset.date.slice(-2)));
    }
    const [year, number] = month.split("-").map(Number);
    ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"].forEach((d) =>
      addCell(d, "dow"),
    );
    const offset = (new Date(year, number - 1, 1).getDay() + 6) % 7;
    for (let i = 0; i < offset; i++) addCell("", "empty");
    const count = new Date(year, number, 0).getDate();
    for (let i = 1; i <= count; i++)
      addCell(i, dates.has(i) ? "day marked" : "day");
  }
  months.forEach((tab) => (tab.onclick = () => showMonth(tab)));
  if (months.length) {
    const first = document.querySelector(".calendar").dataset.start;
    showMonth(
      months.find((button) => button.dataset.month === first) ||
        months[months.length - 1],
    );
  }

  document
    .querySelector("#id_submission_type")
    ?.addEventListener("change", (e) => {
      const url = new URL(location.href);
      url.searchParams.set("type", e.target.value);
      location.assign(url);
    });

  // Keep prices, reservations and discount decisions on the server.
  for (const form of all(".add-ticket, #discount")) {
    form.onsubmit = async (event) => {
      event.preventDefault();
      const discount = form.id === "discount";
      const status = discount
        ? document.querySelector("#discount-feedback")
        : form.querySelector("[role=alert]");
      const data = new FormData(form);
      const button = form.querySelector("button");
      button.disabled = true;
      try {
        const response = await fetch(form.action, {
          method: "POST",
          headers: discount
            ? {
                "X-CSRFToken": data.get("csrfmiddlewaretoken"),
                "Content-Type": "application/json",
              }
            : {},
          body: discount
            ? JSON.stringify({ discount_code: data.get("discount_code") })
            : data,
        });
        if (response.redirected) {
          location.assign(response.url);
          return;
        }
        const result = await response.json();
        if (!result.success) {
          status.textContent = result.message;
          return;
        }
        if (!discount) {
          location.assign(document.querySelector("#cart-link").href);
          return;
        }
        document.querySelector("#total").textContent =
          result.new_total_formatted;
        document.querySelector("[name=discount_code_form]").value = "True";
        document.querySelector("[name=discount_code_name]").value =
          data.get("discount_code");
        form.querySelector("[name=discount_code]").readOnly = true;
        status.textContent = "Discount applied.";
      } catch {
        status.textContent =
          "Could not verify the request. Refresh the page to check your cart.";
      } finally {
        button.disabled =
          discount && form.querySelector("[name=discount_code]").readOnly;
      }
    };
  }
})();
