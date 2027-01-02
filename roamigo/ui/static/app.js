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

function showTimeline(itinerary, enabled) {
  const control = itinerary.querySelector("[data-timeline]");
  if (!control) return;
  control.hidden = false;
  control.setAttribute("aria-pressed", String(enabled));
  itinerary.classList.toggle("timeline", enabled);
}

const itineraryView = main.querySelector("[data-itinerary]");
if (itineraryView) {
  const url = new URL(location.href);
  showTimeline(itineraryView, url.searchParams.get("view") === "timeline");
}

function showItineraryDay(itinerary) {
  const filters = [...itinerary.querySelectorAll("[data-day-filter]")];
  if (!filters.length) return;

  const requested = new URLSearchParams(location.search).get("day");
  const picker = itinerary.querySelector("[data-jump]");
  const day = (picker
    ? [...picker.options].find(option => option.value === requested)?.value
    : filters.find(link => link.dataset.dayFilter === requested)?.dataset.dayFilter) || "all";
  if (picker) picker.value = day;
  const allDays = day === "all";
  for (const link of filters) {
    if (link.dataset.dayFilter === day) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  for (const section of itinerary.querySelectorAll("[data-itinerary-day]")) {
    section.hidden = !allDays && section.dataset.itineraryDay !== day;
  }
  for (const action of itinerary.querySelectorAll("[data-overview-only]")) {
    action.hidden = !allDays;
  }
  for (const message of itinerary.querySelectorAll("[data-day-only]")) {
    message.hidden = allDays;
  }

  for (const action of itinerary.querySelectorAll("[data-keep-day]")) {
    const url = new URL(action.getAttribute("href"), location.href);
    if (allDays) url.searchParams.delete("day");
    else url.searchParams.set("day", day);
    action.setAttribute("href", url.pathname + url.search);
  }
}

main.addEventListener("click", event => {
  const control = event.target.closest("[data-timeline]");
  if (control) {
    showTimeline(control.closest("[data-itinerary]"), control.getAttribute("aria-pressed") !== "true");
    return;
  }
  const link = event.target.closest("a[data-day-filter]");
  if (!link || event.defaultPrevented || event.button !== 0 ||
      event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  selectDay(link, link.dataset.dayFilter);
});

function selectDay(control, day) {
  const url = new URL(location.href);
  url.searchParams.set("day", day);
  if (url.href !== location.href) history.pushState(null, "", url);
  showItineraryDay(control.closest("[data-itinerary]"));
  const nav = control.closest(".long-trip");
  if (nav) {
    // A sticky picker can be far below its original position in All days.
    nav.nextElementSibling.scrollIntoView({block: "start"});
  }
}

main.addEventListener("change", event => {
  if (event.target.matches("[data-jump]")) selectDay(event.target, event.target.value);
});

window.addEventListener("popstate", () => {
  const itinerary = main.querySelector("[data-itinerary]");
  if (itinerary) showItineraryDay(itinerary);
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
  url.searchParams.delete("removed");
  history.replaceState(history.state, "", url);
  main.querySelector("#name").focus();
}
continueAdding();

// Submission confirmations belong to this visit, not later reloads or tab checks.
if (main.querySelector("article [role=status], [data-permissions] [role=status]")) {
  const url = new URL(location.href);
  url.searchParams.delete("asked");
  url.searchParams.delete("sent");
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
  focusFeedback(true);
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
      // The selected day may have changed while the background check was in flight.
      if (fresh.hasAttribute("data-itinerary")) {
        showItineraryDay(fresh);
        showTimeline(fresh, view.classList.contains("timeline"));
      }
      groupPastPlans(fresh, view);
      const changed = view.hasAttribute("data-sharing")
        ? view.dataset.sharing !== fresh.dataset.sharing ||
          view.querySelector("#people")?.textContent !== fresh.querySelector("#people")?.textContent
        : !view.isEqualNode(fresh);
      document.title = doc.title;
      if (changed && view.querySelector("[data-dirty]")) {
        status.textContent = "Sharing changed. Check the current settings before saving.";
        return;
      }
      if (changed) {
        const scroll = view.querySelector(".day-nav")?.scrollLeft;
        view.replaceWith(fresh);
        installSharing();
        if (scroll) fresh.querySelector(".day-nav")?.scrollTo(scroll, 0);
        status.textContent = "Plan updated.";
      } else {
        status.textContent = "";
      }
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
  if (form.querySelector("#clock-error").textContent) showWeekday(form);
  else update();
}

function showWeekday(form) {
  const label = form.querySelector("[data-weekday]");
  if (!label) return;
  // A date input exposes midnight UTC. Read the same calendar day everywhere.
  const date = form.querySelector("#day").valueAsDate;
  const weekday = date?.toLocaleDateString("en-US", {weekday: "long", timeZone: "UTC"}) || "";
  if (label.textContent !== weekday) label.textContent = weekday;
}

installSchedule();

// Compare clock fields as HH:MM, without time zone conversion.
function checkSchedule(form) {
  const day = form.elements.day?.value || "";
  let schedule;
  for (const group of form.querySelectorAll("[data-schedule]")) {
    group.hidden = group.dataset.schedule !== day;
    if (!group.hidden) schedule = group;
  }
  const start = form.querySelector("#start_time");
  const end = form.querySelector("#end_time");
  const feedback = form.querySelector("#clock-error");
  let invalid;
  let message = "";
  const clearing = !day && form.querySelector("[data-clear-times]");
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
  status.textContent = "Saving…";
  const nextEditor = form.dataset.nextEditor;
  const body = new FormData(form, event.submitter);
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
      if (event.submitter?.value === "another" || event.submitter?.name === "after_remove") {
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
