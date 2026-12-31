const main = document.querySelector("main");

const account = document.querySelector(".account");
if (account) {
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

function showItineraryDay(itinerary) {
  const filters = [...itinerary.querySelectorAll("[data-day-filter]")];
  if (!filters.length) return;

  const requested = new URLSearchParams(location.search).get("day");
  const current = filters.find(link => link.dataset.dayFilter === requested) || filters[0];
  const day = current.dataset.dayFilter;
  const allDays = day === "all";
  for (const link of filters) {
    if (link === current) link.setAttribute("aria-current", "page");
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
  const link = event.target.closest("a[data-day-filter]");
  if (!link || event.defaultPrevented || event.button !== 0 ||
      event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  if (location.href !== link.href) history.pushState(null, "", link.href);
  showItineraryDay(link.closest("[data-itinerary]"));
});

window.addEventListener("popstate", () => {
  const itinerary = main.querySelector("[data-itinerary]");
  if (itinerary) showItineraryDay(itinerary);
});

function localizeInstants(root) {
  if (!window.Intl?.DateTimeFormat) return;
  for (const node of root.querySelectorAll("time[data-instant]")) {
    node.textContent = new Date(node.dateTime).toLocaleString(undefined, {
      dateStyle: "medium", timeStyle: "short",
    });
  }
}

localizeInstants(main);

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
      if (fresh.hasAttribute("data-itinerary")) showItineraryDay(fresh);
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

main.addEventListener("submit", async event => {
  const form = event.target;
  if (!form.matches("[data-save]")) return;
  event.preventDefault();
  if (saving) return;
  saving = true;
  const status = main.querySelector("#status");
  status.textContent = "Saving…";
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
