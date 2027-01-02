const main = document.querySelector("main");

const account = document.querySelector(".account");
if (account) {
  const appearance = account.querySelector("[data-appearance]");
  appearance.hidden = false;
  appearance.onclick = () => {
    const mode = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    const secure = location.protocol === "https:" ? "; Secure" : "";
    document.cookie = `appearance=${mode}; Path=/; Max-Age=31536000; SameSite=Lax${secure}`;
    document.documentElement.dataset.theme = mode;
    appearance.setAttribute("aria-checked", String(mode === "dark"));
  };
  function closeOutside(event) {
    if (account.open && !account.contains(event.target)) account.open = false;
  }
  document.addEventListener("click", closeOutside);
  document.addEventListener("focusin", closeOutside);
  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && account.open) {
      account.open = false;
      account.querySelector("summary").focus();
    }
  });
}

function closePlanOptions(event) {
  for (const details of main.querySelectorAll(".plan-options[open]")) {
    if (event.key === "Escape") {
      details.open = false;
      details.querySelector("summary").focus();
    } else if (!details.contains(event.target)) {
      details.open = false;
    }
  }
}
document.addEventListener("click", closePlanOptions);
document.addEventListener("focusin", closePlanOptions);
document.addEventListener("keydown", event => {
  if (event.key === "Escape") closePlanOptions(event);
});

function installSharing() {
  const copyName = main.querySelector("[data-copy-username]");
  if (copyName) {
    const field = main.querySelector("#username");
    const status = main.querySelector("#copy-status");
    field.oninput = () => {
      copyName.hidden = field.value !== copyName.dataset.copyUsername;
      status.textContent = "";
    };
    field.oninput();
    copyName.onclick = async () => {
      try {
        await navigator.clipboard.writeText(field.value);
        status.textContent = "Username copied.";
      } catch {
        field.select();
        status.textContent = "Copy the selected username.";
      }
    };
  }
  const permissions = main.querySelector("[data-permissions]");
  if (permissions) {
    const member = permissions.elements.username;
    member.onkeydown = event => {
      if (event.key === "Enter" && !event.isComposing) {
        event.preventDefault();
        permissions.requestSubmit(permissions.querySelector('[value="invite"]'));
      }
    };
    permissions.oninput = () => {
      const saved = Number(permissions.elements.previous.value);
      const selected = Number(permissions.elements.questions.checked) + 2 * Number(permissions.elements.suggestions.checked);
      const changed = saved !== selected;
      permissions.toggleAttribute("data-dirty", changed || !!permissions.elements.username.value);
      const current = permissions.querySelector("[data-current]");
      if (current) current.hidden = changed;
      const status = main.querySelector("#share-status");
      if (status) status.textContent = changed ? "Save permissions before sharing." : "";
      for (const button of main.querySelectorAll("[data-copy], [data-share]")) button.disabled = changed;
    };
    permissions.oninput();
  }
  const shareURL = main.querySelector("#share-url");
  if (!shareURL) return;
  const feedback = document.querySelector("#share-status");
  document.querySelector("[data-copy]").onclick = async () => {
    try {
      await navigator.clipboard.writeText(shareURL.value);
      feedback.textContent = "Link copied.";
    } catch {
      shareURL.focus();
      shareURL.select();
      feedback.textContent = "Copy the selected link.";
    }
  };
  const share = document.querySelector("[data-share]");
  if (navigator.share) {
    share.hidden = false;
    share.onclick = async () => {
      try {
        await navigator.share({url: shareURL.value});
      } catch (error) {
        if (error.name !== "AbortError") feedback.textContent = "Copy the link to share it.";
      }
    };
  }
}

installSharing();

const planKey = "itinerary:" + location.pathname;
let layout = {};
try {
  layout = JSON.parse(sessionStorage.getItem(planKey)) || {};
} catch { /* Storage can be disabled. Navigation still uses real links. */ }

function rememberLayout() {
  try { sessionStorage.setItem(planKey, JSON.stringify(layout)); } catch { /* optional */ }
}

function setExpanded(section, open) {
  section.querySelector("[data-collapse]")?.setAttribute("aria-expanded", String(open));
  section.querySelector(".day-body").hidden = !open;
}

function updateItinerary(root) {
  const url = new URL(location.href);
  const timeline = url.searchParams.get("view") === "timeline";
  const dates = [...root.querySelectorAll(".date-strip a")];
  const index = dates.findIndex(a => a.dataset.dayFilter === url.searchParams.get("day"));
  const day = dates[index]?.dataset.dayFilter;
  root.classList.toggle("timeline", timeline);
  const sections = root.querySelectorAll("[data-itinerary-day]");
  sections.forEach((section, i) => {
    const date = section.dataset.itineraryDay;
    section.hidden = !!day && day !== date;
    const heading = section.querySelector("[data-focus-day]");
    if (heading) {
      heading.hidden = !!day;
      section.querySelector("[data-heading-date]").hidden = !day;
    }
    const toggle = section.querySelector("[data-collapse]");
    if (toggle) toggle.hidden = !!day;
    setExpanded(section, !!day || (layout.days?.[date] ?? (sections.length <= 7 || i === 0)));
  });
  const unscheduled = root.querySelector("#unscheduled");
  if (unscheduled) unscheduled.hidden = !!day;
  for (const empty of root.querySelectorAll("[data-empty-day]")) empty.hidden = !day;
  for (const action of root.querySelectorAll("[data-overview-only]")) {
    action.hidden = !!day || !dates.length;
  }

  for (const step of root.querySelectorAll("[data-step]")) {
    step.hidden = false;
    step.disabled = !!day && !dates[index + Number(step.dataset.step)];
    const direction = Number(step.dataset.step) < 0 ? "Previous" : "Next";
    step.setAttribute("aria-label", direction + (day ? " day" : " dates"));
  }
  // Keep real hrefs current for keyboard, copy-link and open-in-new-tab.
  for (const link of root.querySelectorAll("[data-day-filter], [data-view], [data-focus-day], [data-keep-day], [data-fixed-date]")) {
    const field = link.matches("form") ? "action" : "href";
    const target = new URL(link.getAttribute(field), location.href);
    target.searchParams.delete("view");
    const {dayFilter, view, focusDay, fixedDate} = link.dataset;
    const date = fixedDate ?? focusDay ?? dayFilter ?? day;
    const mode = view || (timeline ? "timeline" : "list");
    if (date) target.searchParams.set("day", date);
    else target.searchParams.delete("day");
    if (fixedDate && !day) target.searchParams.set("from", "all");
    else target.searchParams.delete("from");
    if (mode === "timeline") target.searchParams.set("view", mode);
    link.setAttribute(field, target.pathname + target.search + target.hash);
    if (link.matches(".day-nav a, [data-view]")) {
      const active = view ? timeline === (view === "timeline") : dayFilter === (day || "all");
      if (active) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    }
  }
  sizeDates(root);
}

function sizeDates(root) {
  const strip = root.querySelector(".date-strip");
  if (!strip) return;
  const nav = strip.parentElement;
  const current = strip.querySelector("[aria-current]");
  const rem = parseFloat(getComputedStyle(document.documentElement).fontSize);
  const width = rem * (matchMedia("(max-width: 39.99rem)").matches ? 3.8 : 7);
  const fullWidth = nav.clientWidth - nav.firstElementChild.offsetWidth;
  const count = strip.childElementCount;
  const showSteps = count * width > fullWidth && fullWidth >= width + 5.5 * rem;
  for (const step of nav.querySelectorAll("[data-step]")) step.hidden = !showSteps;
  const columns = Math.max(1, Math.min(count, Math.floor(strip.clientWidth / width)));
  strip.style.setProperty("--column", (100 / columns) + "%");
  if (current) {
    strip.scrollLeft = current.offsetLeft - Math.floor((columns - 1) / 2) * current.offsetWidth;
  }
  updateStepButtons(strip);
}

function updateStepButtons(strip) {
  if (strip.querySelector("[aria-current]")) return;
  strip.previousElementSibling.disabled = strip.scrollLeft < 1;
  strip.nextElementSibling.disabled = strip.scrollWidth - strip.scrollLeft - strip.clientWidth < 1;
}

function feedback(message) {
  const status = main.querySelector("#status");
  status.classList.add("confirmation");
  status.textContent = message;
  setTimeout(() => {
    if (status.textContent === message) status.textContent = "";
    status.classList.remove("confirmation");
  }, 3200);
}

function restoreItinerary(root) {
  updateItinerary(root);
  const url = new URL(location.href);
  const params = url.searchParams;
  const saved = params.get("saved");
  const removed = params.get("removed");
  const returning = layout.returnTo;
  delete layout.returnTo;
  rememberLayout();
  const result = saved ? document.getElementById("item-" + saved) : null;
  const neighbor = removed && returning?.neighbor && document.getElementById(returning.neighbor);
  const fallback = removed === "unscheduled" ? "unscheduled" : "day-" + removed;
  const target = result || neighbor || document.getElementById(removed ? fallback : url.hash.slice(1));
  const section = target?.closest("[data-itinerary-day]");
  if (section) {
    setExpanded(section, true);
    (layout.days ??= {})[section.dataset.itineraryDay] = true;
    rememberLayout();
  }
  if (target) {
    const focus = target.querySelector(".edit-stop, h2") || target;
    focus.focus({preventScroll: true});
    target.scrollIntoView({block: result || neighbor ? "center" : "start"});
    if (result) {
      result.classList.add("just-saved");
      setTimeout(() => result.classList.remove("just-saved"), 2200);
    }
  } else if (returning && returning.query === url.search && !url.hash) {
    window.scrollTo(0, returning.y);
    document.getElementById(returning.item)?.querySelector(".edit-stop")?.focus({preventScroll:true});
  }
  if (removed) feedback("Activity removed.");
  const confirmation = main.querySelector("#status").textContent;
  if (confirmation && !removed) feedback(confirmation);
  for (const key of ["saved", "removed", "sent", "asked"]) params.delete(key);
  if (params.get("day") === "all") params.delete("day");
  history.replaceState(history.state, "", url);
}

const itineraryView = main.querySelector("[data-itinerary]");
if (itineraryView) {
  restoreItinerary(itineraryView);
  // Text zoom and late font loading can resize the strip without a window resize.
  new ResizeObserver(() => sizeDates(main)).observe(main);
  main.addEventListener("scroll", event => {
    if (event.target.matches?.(".date-strip")) updateStepButtons(event.target);
  }, true);
}

main.addEventListener("click", event => {
  const root = event.target.closest("[data-itinerary]");
  if (!root || event.defaultPrevented || event.button !== 0 ||
      event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  const toggle = event.target.closest("[data-collapse]");
  if (toggle) {
    const section = toggle.closest("section");
    const open = toggle.getAttribute("aria-expanded") !== "true";
    (layout.days ??= {})[section.dataset.itineraryDay] = open;
    setExpanded(section, open);
    rememberLayout();
    return;
  }
  const step = event.target.closest("[data-step]");
  if (step) {
    const strip = root.querySelector(".date-strip");
    const current = strip.querySelector("[aria-current]");
    const forward = Number(step.dataset.step) > 0;
    if (current) (forward ? current.nextElementSibling : current.previousElementSibling)?.click();
    else strip.scrollBy(Number(step.dataset.step) * strip.clientWidth, 0);
    return;
  }
  const link = event.target.closest("a");
  if (!link) return;
  if (!link.matches("[data-day-filter], [data-view], [data-focus-day]")) {
    if (!link.hash) {
      const row = link.closest(".item");
      const rows = [...(row?.parentElement.querySelectorAll(".item") || [])];
      const index = rows.indexOf(row);
      layout.returnTo = {y: scrollY, query: location.search, item: row?.id,
        neighbor: (rows[index+1] || rows[index-1])?.id};
      rememberLayout();
    }
    return;
  }
  event.preventDefault();
  if (link.href !== location.href) history.pushState(null, "", link.href);
  updateItinerary(root);
  if (link.hash) document.getElementById(link.hash.slice(1))?.scrollIntoView();
  else if (!link.dataset.view) {
    const selected = root.querySelector(".date-strip [aria-current]");
    if (link.dataset.focusDay) selected?.focus({preventScroll:true});
    if (root.querySelector(".day-nav")?.getBoundingClientRect().top <= 1 || link.dataset.focusDay) {
      root.querySelector(".agenda").scrollIntoView({block:"start"});
    }
  }
});

window.addEventListener("popstate", () => {
  const root = main.querySelector("[data-itinerary]");
  if (root) updateItinerary(root);
});

// The inclusive end date is a calendar day, regardless of the server's timezone.
function groupPastPlans(root, current) {
  const past = root.querySelector("[data-past]");
  if (!past) return;
  const now = new Date();
  const today = [now.getFullYear(), String(now.getMonth() + 1).padStart(2, "0"),
    String(now.getDate()).padStart(2, "0")].join("-");
  for (const row of root.querySelectorAll(".current-plans [data-ends]")) {
    if (row.dataset.ends < today) past.querySelector("ul").append(row);
  }
  past.hidden = !past.querySelector("li");
  const shared = root.querySelector(".shared-plans");
  if (shared) shared.hidden = !shared.querySelector("li");
  root.querySelector("[data-no-active]").hidden = !!root.querySelector(".current-plans li, .questions li");
  if (current) {
    for (const selector of ["[data-past]", "[data-archived]"]) {
      if (current.querySelector(selector)?.open) root.querySelector(selector)?.setAttribute("open", "");
    }
  }
}

groupPastPlans(main);

function localizeInstants(root) {
  if (!window.Intl?.DateTimeFormat) return;
  for (const node of root.querySelectorAll("time[data-instant]")) {
    node.textContent = new Date(node.dateTime).toLocaleString(undefined, {
      dateStyle: "medium", timeStyle: "short",
    });
  }
}

localizeInstants(main);

function continueAdding() {
  if (!main.querySelector(".saved-item")) return;
  const url = new URL(location.href);
  url.searchParams.delete("added");
  feedback("Activity added. Ready for the next one.");
  main.querySelector(".saved-item").remove();
  history.replaceState(history.state, "", url);
  main.querySelector("#name").focus();
}
continueAdding();

// Submission confirmations belong to this visit, not later reloads or tab checks.
if (main.querySelector("[data-permissions] [role=status]")) {
  const url = new URL(location.href);
  url.searchParams.delete("invited");
  history.replaceState(history.state, "", url);
}

async function parse(response) {
  const doc = new DOMParser().parseFromString(await response.text(), "text/html");
  localizeInstants(doc);
  return doc;
}
let refreshing = false;
let saving = false;

function showResponse(doc) {
  document.title = doc.title;
  // Keep the surrounding page and its event listeners during form validation.
  main.replaceChildren(...doc.querySelector("main").childNodes);
  installSharing();
  installSchedule();
  if (!main.querySelector(".saved-item")) focusFeedback(true);
}

function focusFeedback(includeHeading = false) {
  const recovery = main.querySelector("[data-recovery-heading]");
  if (recovery) {
    recovery.focus();
    const button = main.querySelector("[data-copy-draft]");
    button.hidden = false;
    button.onclick = async () => {
      const fields = main.querySelector(".draft-fields");
      const status = main.querySelector("[data-copy-status]");
      try {
        await navigator.clipboard.writeText(fields.innerText);
        status.textContent = "Draft copied.";
      } catch {
        window.getSelection().selectAllChildren(fields);
        status.textContent = "Select Copy to copy the highlighted draft.";
      }
    };
    return;
  }
  const target = main.querySelector('[aria-invalid="true"]') ||
    main.querySelector("[role=alert]") ||
    (includeHeading && main.querySelector("h1"));
  if (!target) return;
  if (!target.matches("input, textarea")) target.tabIndex = -1;
  target.focus();
}

function clearPrivateView(response) {
  document.body.replaceChildren();
  document.title = "Roamigo";
  location.replace(response.redirected || response.status === 401 ? "/" : location.href);
}

// Compare server content independently of selection, expanded days and transient feedback.
// Questions and permissions can change without advancing the plan revision.
function itineraryContent(root) {
  return JSON.stringify([root.dataset.revision, root.textContent,
    [...root.querySelectorAll("[id], a, form")].map(node =>
      [node.id, new URL(node.getAttribute("href") || node.getAttribute("action") || "", location.href).pathname])]);
}

async function refresh() {
  if (refreshing || saving) return;
  const editor = main.querySelector("[data-editor]");
  const view = main.querySelector("[data-refresh]");
  if (!editor && !view) return;
  refreshing = true;
  const status = main.querySelector("#status");
  try {
    const response = await fetch(editor?.dataset.source || location.href);
    if (saving || !status.isConnected) return;
    if ([401, 403, 404].includes(response.status) || response.redirected) {
      clearPrivateView(response);
      return;
    }
    if (!response.ok) throw Error();
    const doc = await parse(response);
    if (saving || !status.isConnected) return;
    const logoutToken = 'form[action="/logout"] input[name="csrf"]';
    const sessionChanged = doc.querySelector(logoutToken)?.value !==
      document.querySelector(logoutToken)?.value;
    if (sessionChanged) {
      location.reload();
      return;
    }
    if (editor) {
      const revision = doc.querySelector("[data-revision]")?.dataset.revision;
      status.textContent = editor.elements?.revision && revision && revision !== editor.elements.revision.value
        ? "The plan changed. Save to compare with your draft before applying changes." : "";
    } else {
      const fresh = doc.querySelector("[data-refresh]");
      if (!fresh) throw Error();
      groupPastPlans(fresh, view);
      const changed = view.hasAttribute("data-sharing")
        ? view.dataset.sharing !== fresh.dataset.sharing ||
          view.querySelector("#people")?.textContent !== fresh.querySelector("#people")?.textContent
        : view.hasAttribute("data-itinerary")
          ? itineraryContent(view) !== itineraryContent(fresh)
          : !view.isEqualNode(fresh);
      document.title = doc.title;
      if (changed && view.querySelector("[data-dirty]")) {
        status.textContent = "Sharing changed. Check the current settings before saving.";
        return;
      }
      if (changed) {
        const scroll = view.querySelector(".date-strip")?.scrollLeft;
        const anchor = [...view.querySelectorAll(".item, [data-itinerary-day]")].find(el => {
          const top = el.getBoundingClientRect().top;
          return top > 0 && top < innerHeight;
        });
        const offset = anchor?.getBoundingClientRect().top;
        const focused = document.activeElement.closest(".item")?.id;
        view.replaceWith(fresh);
        if (fresh.hasAttribute("data-itinerary")) {
          updateItinerary(fresh);
          if (scroll && !fresh.querySelector(".date-strip [aria-current]")) fresh.querySelector(".date-strip")?.scrollTo(scroll, 0);
          const next = anchor && document.getElementById(anchor.id);
          if (next && scrollY) window.scrollBy(0, next.getBoundingClientRect().top - offset);
          if (focused) document.getElementById(focused)?.querySelector("a")?.focus({preventScroll:true});
        }
        installSharing();
      }
      status.textContent = "";
    }
  } catch {
    if (!status.isConnected) return;
    status.textContent = "This page may be out of date.";
  } finally {
    refreshing = false;
  }
}

focusFeedback();
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) refresh();
});
window.addEventListener("pageshow", event => {
  if (event.persisted) {
    if (account) account.open = false;
    saving = false;
    refresh();
  }
});
window.addEventListener("online", refresh);

function installSchedule() {
  const cancel = main.querySelector("[data-cancel-remove]");
  if (cancel) {
    cancel.hidden = false;
    cancel.onclick = () => {
      const disclosure = cancel.closest("details");
      disclosure.open = false;
      disclosure.querySelector("summary").focus();
    };
  }
  const current = main.querySelector(".preview-stop[aria-current]");
  if (current) {
    const list = current.closest("ul");
    const center = () => {
      list.scrollTop += current.getBoundingClientRect().top - list.getBoundingClientRect().top -
        (list.clientHeight - current.offsetHeight) / 2;
    };
    current.closest("details").addEventListener("toggle", center);
    center();
  }
  const form = main.querySelector(".clock-fields")?.closest("form");
  if (!form) return;
  const update = () => {
    showWeekday(form);
    checkSchedule(form);
  };
  for (const input of form.querySelectorAll('input[name="day"], input[type="time"]')) {
    input.addEventListener("input", update);
    input.addEventListener("change", update);
  }
  // Input may already have happened while the deferred script was loading.
  if (form.querySelector("#clock-error").textContent) {
    showWeekday(form);
    for (const field of form.querySelectorAll('input[type="time"]')) field.required = !!form.elements.day.value;
  }
  else update();
}

function showWeekday(form) {
  const label = form.querySelector("[data-weekday]");
  if (!label) return;
  // A date input exposes midnight UTC. Read the same calendar day everywhere.
  const date = form.querySelector("#day").valueAsDate;
  const weekday = date?.toLocaleDateString("en-US", {weekday: "short", month: "short", day: "numeric", timeZone: "UTC"}) || "";
  if (label.textContent !== weekday) label.textContent = weekday;
}

installSchedule();

// Compare clock fields as HH:MM, without time zone conversion.
function checkSchedule(form) {
  const day = form.elements.day?.value || "";
  for (const note of form.querySelectorAll("[data-date-note]")) note.hidden = note.dataset.dateNote !== day;
  let schedule;
  for (const group of form.querySelectorAll("[data-schedule]")) {
    group.hidden = group.dataset.schedule !== day;
    if (!group.hidden) schedule = group;
  }
  const empty = form.querySelector("[data-empty-schedule]");
  if (empty) empty.hidden = !day || !!schedule;
  const start = form.querySelector("#start_time");
  const end = form.querySelector("#end_time");
  const feedback = form.querySelector("#clock-error");
  let invalid;
  let message = "";
  const clearing = !day && form.querySelector("[data-clear-times]");
  start.required = end.required = !!day;
  const notice = form.querySelector("[data-unschedule]");
  if (notice) {
    notice.hidden = !(clearing && (start.value || end.value));
    start.readOnly = end.readOnly = !!clearing;
  }
  if (!clearing && end.value && !start.value) {
    invalid = start;
    message = "Add a start time first.";
  } else if (!clearing && end.value && end.value <= start.value) {
    invalid = end;
    message = "Choose a later end time.";
  } else if (!clearing && !day && start.value) {
    invalid = start;
    message = "Choose a date before adding a time.";
  }
  // An overlap is advisory until the server checks the latest schedule under lock.
  if (!message && day && start.value && schedule) {
    for (const row of schedule.querySelectorAll('[data-start]:not([aria-current="true"])')) {
      const {start: from, end: until} = row.dataset;
      if (!from) continue;
      if (from === start.value || (from < start.value && start.value < until) ||
          (from > start.value && from < end.value)) {
        message = `Overlaps “${row.querySelector("strong").textContent}” (${row.querySelector("span").textContent}).`;
        break;
      }
    }
  }
  for (const input of [start, end]) {
    if (input === invalid) input.setAttribute("aria-invalid", "true");
    else input.removeAttribute("aria-invalid");
  }
  feedback.removeAttribute("role");
  if (feedback.textContent !== message) feedback.textContent = message;
  return invalid;
}

// Keep one active draft. Replace the editor only after a successful response.
async function openEditor(url, saved = false) {
  const editor = main.querySelector(".item-editor");
  const status = main.querySelector("#status");
  saving = true;
  editor.inert = true;
  try {
    const response = await fetch(url);
    if (response.redirected || response.status === 401) {
      clearPrivateView(response);
      return;
    }
    if (!response.ok) throw Error();
    const doc = await parse(response);
    if (!doc.querySelector("#item-editor")) throw Error();
    history.replaceState(history.state, "", response.url);
    showResponse(doc);
    if (!main.querySelector("[role=alert]")) main.querySelector("#name").focus();
    if (saved) main.querySelector("#status").textContent = "Changes saved.";
  } catch {
    status.textContent = saved
      ? "Changes saved. Couldn’t open the next item. Return to the plan to check the schedule."
      : "Couldn’t open that item. Your draft is still here.";
    status.scrollIntoView({block: "nearest"});
  } finally {
    editor.inert = false;
    saving = false;
  }
}

main.addEventListener("click", event => {
  const link = event.target.closest("#item-editor .schedule-preview a");
  if (!link || event.defaultPrevented || event.button !== 0 ||
      event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  if (saving) return;
  const form = link.closest("form");
  // Picking a date just to see available times does not create a draft.
  const adding = !!form.elements.submission_id;
  const changed = form.hasAttribute("data-draft") ||
    [...form.querySelectorAll("input, textarea")].some(field =>
      !(adding && field.name === "day") && field.value !== field.defaultValue);
  if (!changed) {
    openEditor(link.href);
    return;
  }
  const dialog = main.querySelector("[data-switch]");
  dialog.querySelector("[data-stay]").onclick = () => dialog.close();
  dialog.querySelector("[data-discard]").onclick = () => {
    dialog.close();
    openEditor(link.href);
  };
  dialog.querySelector("[data-save-switch]").onclick = () => {
    dialog.close();
    form.dataset.nextEditor = link.href;
    form.requestSubmit();
    delete form.dataset.nextEditor;
  };
  dialog.showModal();
});

main.addEventListener("submit", async event => {
  const form = event.target;
  if (!form.matches("[data-save]")) return;
  event.preventDefault();
  if (saving) return;
  const invalid = form.querySelector(".clock-fields") && checkSchedule(form);
  if (invalid) {
    invalid.focus();
    return;
  }
  saving = true;
  const status = main.querySelector("#status");
  status.classList.remove("confirmation");
  status.textContent = "Saving…";
  const nextEditor = form.dataset.nextEditor;
  const body = new FormData(form, event.submitter);
  if (nextEditor) body.delete("after_save");
  form.setAttribute("aria-busy", "true");
  try {
    const response = await fetch(form.getAttribute("action") || location.href, {method: "POST", body});
    if (response.status >= 500) throw Error();
    if (response.status === 429) {
      status.textContent = "Too many attempts. Wait a minute and try again.";
      status.scrollIntoView({block: "nearest"});
      return;
    }
    if (response.redirected) {
      if (nextEditor && response.ok && new URL(response.url).pathname === form.dataset.source) {
        await openEditor(nextEditor, true);
        return;
      }
      if (body.get("after_save") === "another") {
        const doc = await parse(response);
        if (doc.querySelector(".saved-item")) {
          history.replaceState(history.state, "", response.url);
          showResponse(doc);
          continueAdding();
          return;
        }
      }
      location.assign(response.url);
      return;
    }
    if (response.status === 401) {
      clearPrivateView(response);
      return;
    }
    showResponse(await parse(response));
  } catch {
    status.textContent = "Save unconfirmed. Your draft is here. Try again when connected.";
    status.scrollIntoView({block: "nearest"});
  } finally {
    form.removeAttribute("aria-busy");
    saving = false;
  }
});
