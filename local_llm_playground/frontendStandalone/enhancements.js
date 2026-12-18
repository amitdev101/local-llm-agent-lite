// Shared chat tools. Theme files continue to own appearance, not behavior.
import { initModelDownloads } from "./downloads.js?v=2";
import { initConversationTools } from "./conversation-tools.js?v=6";
import { initAddons } from "./addons.js?v=4";
export function initEnhancements(hooks) {
  const { text, api, refreshThemeContent } = hooks;
  const $ = id => document.getElementById(id);
  const memory = new Map();
  let presets = { profiles: [], prompts: [] }, libraryTab = "profiles", editing = null, usageChat = null, usageRevision = 0, wasGenerating = false;
  const libraryKey = "playground.library.v1", preferenceKey = "playground.preferences.v1";
  function read(key, fallback) {
    if (memory.has(key)) return memory.get(key);
    try { const value = JSON.parse(localStorage.getItem(key)); return value && typeof value === "object" ? value : fallback; }
    catch (_) { return fallback; }
  }
  function save(key, value) {
    memory.set(key, value);
    try { localStorage.setItem(key, JSON.stringify(value)); memory.delete(key); return true; }
    catch (_) { hooks.notify(text("storageUnavailable")); return false; }
  }
  function dialog(id, title, body, footer = "") {
    const node = document.createElement("dialog"); node.id = id; node.className = "workbench-dialog";
    node.setAttribute("aria-labelledby", id + "Title");
    node.innerHTML = `<header><h2 id="${id}Title" data-text="${title}"></h2><button class="icon-button" data-close data-title="close"><span data-icon="close"></span></button></header>${body}${footer ? `<footer>${footer}</footer>` : ""}`;
    document.body.append(node);
    node.querySelector("[data-close]").onclick = () => node.close();
    refreshThemeContent(node);
    return node;
  }
  function open(node) { hooks.closePanels(); if (!node.open) node.showModal(); }
  function element(tag, content, className = "") {
    const node = document.createElement(tag); node.textContent = content; node.className = className; return node;
  }

  const addons = initAddons(hooks);
  const workspaces = new Map();
  const toolsButton = $("workspaceToolsButton");
  const workspaceDialog = dialog("workspaceDialog", "workspaceTitle", `
    <form id="workspaceForm">
      <p class="setting-help" data-text="workspaceToolsHelp"></p>
      <label for="workspacePath" data-text="workspaceFolder"></label>
      <input id="workspacePath" autocomplete="off" spellcheck="false" required>
      <label class="library-thinking-field"><input id="allowWorkspaceChanges" type="checkbox"><span data-text="allowWorkspaceChanges"></span></label>
      <p id="workspaceError" class="setting-help" role="status"></p>
    </form>`,
    '<button id="disableWorkspace" class="secondary-button" data-text="disableWorkspace"></button><button id="enableWorkspace" class="primary-button" type="submit" form="workspaceForm" data-text="enableWorkspace"></button>');
  function updateWorkspaceButton() {
    const state = hooks.getState();
    const access = workspaces.get(state.chatId);
    const label = access ? "workspaceToolsOn" : "workspaceTools";
    $("toolsButtonLabel").dataset.text = label;
    $("toolsButtonLabel").textContent = text(label);
    toolsButton.toggleAttribute("data-workspace", Boolean(access));
    toolsButton.setAttribute("aria-label", text(access?.allow_changes ? "workspaceToolsEditMode" : label));
    toolsButton.disabled = state.chatReadOnly;
    $("workspaceState").hidden = !access;
    $("workspaceState").textContent = text("workspaceOn");
    $("configureWorkspace").title = access?.path || "";
  }
  $("configureWorkspace").onclick = () => {
    const access = workspaces.get(hooks.getState().chatId);
    $("workspacePath").value = access?.path || "";
    $("allowWorkspaceChanges").checked = Boolean(access?.allow_changes);
    $("workspaceError").textContent = "";
    $("disableWorkspace").hidden = !access;
    open(workspaceDialog);
    $("workspacePath").focus();
  };
  workspaceDialog.addEventListener("close", () => toolsButton.focus({ preventScroll: true }));
  $("disableWorkspace").onclick = () => {
    workspaces.delete(hooks.getState().chatId);
    updateWorkspaceButton();
    workspaceDialog.close();
  };
  $("workspaceForm").onsubmit = async event => {
    event.preventDefault();
    const chatId = hooks.getState().chatId;
    const button = $("enableWorkspace");
    button.disabled = true;
    try {
      const access = await api("/api/workspace-tools/folder", { method: "POST",
        body: JSON.stringify({ path: $("workspacePath").value.trim(), allow_changes: $("allowWorkspaceChanges").checked }) });
      if (workspaceDialog.open && hooks.getState().chatId === chatId) {
        workspaces.set(chatId, access);
        updateWorkspaceButton();
        workspaceDialog.close();
      }
    } catch (error) { $("workspaceError").textContent = error.message; }
    finally { button.disabled = false; }
  };

  function showToolActivity(message, item, chatId, live = false) {
    if (!message.toolCards) {
      const list = element("div", "", "tool-activity");
      message.querySelector(".content").before(list);
      message.toolCards = new Map();
      message.toolActivityList = list;
    }
    let details = message.toolCards.get(item.id);
    if (!details) {
      details = document.createElement("details");
      details.append(element("summary", ""), element("pre", "", "library-preview"), element("div", "", "settings-actions tool-actions"));
      message.toolCards.set(item.id, details);
      message.toolActivityList.append(details);
    }
    const label = text("workspace_" + item.name);
    const name = label === "workspace_" + item.name ? item.name : label;
    details.querySelector("summary").textContent = [name, item.target, text("workspace_" + item.status)].filter(Boolean).join(" · ");
    details.querySelector("pre").textContent = item.output || "";
    const actions = details.querySelector(".tool-actions");
    actions.replaceChildren();
    if (item.name === "web_search" && item.status === "OK" && Array.isArray(item.sources)) {
      const list = element("ol", "", "web-sources");
      list.setAttribute("aria-label", text("webSearchSources"));
      item.sources.forEach((source, index) => {
        if (!source || typeof source.url !== "string" || typeof source.title !== "string") return;
        try {
          const url = new URL(source.url);
          if (!["http:", "https:"].includes(url.protocol) || url.username || url.password) return;
          const link = element("a", source.title);
          link.href = url.href; link.target = "_blank"; link.rel = "noopener noreferrer";
          const sourceItem = element("li", "");
          sourceItem.value = index + 1;
          sourceItem.append(link);
          list.append(sourceItem);
        } catch (_) { /* A restored chat can contain invalid URLs. */ }
      });
      actions.append(list);
      details.open = true;
    }
    if (live && item.status === "approval") {
      details.open = true;
      for (const approved of [false, true]) {
        const button = element("button", text(approved ? "approveWorkspaceAction" : "denyWorkspaceAction"),
          approved ? "primary-button" : "secondary-button");
        button.onclick = async () => {
          for (const control of actions.querySelectorAll("button")) control.disabled = true;
          try {
            await api(`/api/chats/${chatId}/tool-approval/${item.id}`, { method: "POST", body: JSON.stringify({ approved }) });
          } catch (error) {
            for (const control of actions.querySelectorAll("button")) control.disabled = false;
            hooks.notify(error.message);
          }
        };
        actions.append(button);
      }
    } else if (item.undo === true) {
      const button = element("button", text("undoWorkspaceEdit"), "secondary-button");
      button.onclick = async () => {
        button.disabled = true;
        try {
          const result = await api(`/api/chats/${chatId}/tool-undo/${item.id}`, { method: "POST", body: "{}" });
          showToolActivity(message, { ...item, status: "UNDONE", output: result.output, undo: false }, chatId);
          hooks.notify(result.output);
        } catch (error) {
          button.disabled = false;
          hooks.notify(error.message);
        }
      };
      actions.append(button);
    }
  }

  const editor = dialog("composerDialog", "expandComposer", '<p class="setting-help" data-text="expandedHelp"></p><p id="expandedDraftWarning" class="draft-warning" role="status" data-text="draftUnavailable" hidden></p><div id="expandedComposerSlot"></div>', '<button id="composerDone" class="secondary-button" data-text="done"></button><button id="composerSend" class="primary-button" data-text="send"></button>');
  const mirrorDraftWarning = () => { $("expandedDraftWarning").hidden = $("draftWarning").hidden; };
  new MutationObserver(mirrorDraftWarning).observe($("draftWarning"), { attributes: true, attributeFilter: ["hidden"] });
  mirrorDraftWarning();
  const prompt = $("prompt"), promptHome = document.createComment("composer textarea"); prompt.before(promptHome);
  const attachmentList = $("draftAttachments"), attachmentPanel = $("draftAttachmentPanel");
  const attachmentHome = document.createComment("draft attachments"); attachmentPanel.before(attachmentHome);
  editor.addEventListener("close", () => { promptHome.after(prompt); attachmentHome.after(attachmentPanel); hooks.resize(); prompt.focus(); });
  $("expandComposer").onclick = () => { open(editor); $("expandedComposerSlot").append(prompt, attachmentPanel); prompt.style.height = ""; prompt.focus(); };
  $("composerDone").onclick = () => editor.close();
  $("composerSend").onclick = () => { editor.close(); hooks.send(); };

  const attachment = dialog("attachTextDialog", "attachmentPreviewTitle",
    '<p id="attachTextStatus" class="setting-help"></p><pre id="attachTextPreview" class="library-preview"></pre>');
  const pdfPages = dialog("pdfPagesDialog", "pdfPageTitle", `
    <p id="pdfPageHelp" class="setting-help"></p>
    <form id="pdfPageForm" aria-describedby="pdfPageHelp">
      <div class="grid-two">
        <label><span data-text="pdfFirstPage"></span><input id="pdfFirstPage" type="number" min="1" required></label>
        <label><span data-text="pdfLastPage"></span><input id="pdfLastPage" type="number" min="1" required></label>
      </div>
      <p id="pdfPageError" class="setting-help" role="status"></p>
    </form>`,
    '<button id="attachPdfPages" type="submit" form="pdfPageForm" class="primary-button" data-text="attachPdfPages"></button>');
  const attachmentFile = $("attachTextFile");
  const attachmentReads = new Map();
  let pdfChoice = null;

  function readPdf(file, query = "") {
    return api("/api/attachments/pdf" + query, {
      method: "POST", headers: { "Content-Type": "application/pdf" }, body: file,
    });
  }

  function choosePdfPages(file, count) {
    if (pdfChoice) throw new Error(text("pdfPageChoiceBusy"));
    const first = $("pdfFirstPage"), last = $("pdfLastPage");
    first.max = last.max = count;
    first.value = 1;
    last.value = Math.min(5, count);
    $("attachPdfPages").disabled = false;
    $("pdfPageError").textContent = "";
    $("pdfPageHelp").textContent = text("pdfPageHelp", { name: file.name, count });
    return new Promise(resolve => {
      pdfChoice = { file, resolve, contents: null };
      open(pdfPages);
      first.focus();
    });
  }

  pdfPages.addEventListener("close", () => {
    const choice = pdfChoice;
    pdfChoice = null;
    choice?.resolve(choice.contents);
  });
  $("pdfPageForm").onsubmit = async event => {
    event.preventDefault();
    const choice = pdfChoice;
    const first = $("pdfFirstPage").valueAsNumber, last = $("pdfLastPage").valueAsNumber;
    const submit = $("attachPdfPages"), status = $("pdfPageError");
    if (!choice || submit.disabled) return;
    if (last < first) { status.textContent = text("pdfPageOrder"); return; }
    submit.disabled = true;
    status.textContent = text("attachmentsReading");
    try {
      const result = await readPdf(choice.file, `?start_page=${first}&end_page=${last}`);
      if (pdfChoice === choice && pdfPages.open) {
        choice.contents = result.contents;
        pdfPages.close();
      }
    } catch (error) {
      if (pdfChoice === choice) status.textContent = error.message;
    } finally {
      if (pdfChoice === choice) submit.disabled = false;
    }
  };

  function renderPdfLinkHint() {
    const state = hooks.getState();
    const name = !state.chatReadOnly && hooks.unattachedPdfName();
    $("pdfLinkHint").hidden = !name;
    $("pdfLinkHelp").textContent = name ? text("pdfLinkHelp", { name }) : "";
    $("attachPdfLink").disabled = Boolean(attachmentReads.get(state.chatId)?.pending);
  }

  function renderAttachmentStatus() {
    const batch = attachmentReads.get(hooks.getState().chatId);
    const status = $("draftAttachmentStatus");
    status.textContent = batch?.pending ? text("attachmentsReading") : batch?.error || "";
    status.hidden = !status.textContent;
    renderPdfLinkHint();
  }

  async function readAttachment(file, chatId) {
    const officeExtension = /\.(docx|xlsx|pptx)$/i.exec(file.name)?.[0].toLowerCase();
    if (officeExtension) {
      if (file.size > 10 * 1024 * 1024) throw new Error(text("attachmentOfficeTooLarge"));
      const result = await api("/api/attachments/office?extension=" + officeExtension, {
        method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: file,
      });
      return result.contents;
    }
    if (file.type === "application/pdf" || /\.pdf$/i.test(file.name)) {
      if (file.size > 10 * 1024 * 1024) throw new Error(text("attachmentPdfTooLarge"));
      const result = await readPdf(file);
      if (result.page_count) {
        return hooks.getState().chatId === chatId ? choosePdfPages(file, result.page_count) : null;
      }
      return result.contents;
    }
    if (file.size > 64 * 1024) throw new Error(text("attachmentTextTooLarge"));
    try {
      const contents = new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer());
      if (contents.trim() && !/[\x00-\x08\x0b\x0c\x0e-\x1f]/.test(contents)) return contents;
    } catch (_) { /* Report unreadable text with the same guidance as invalid UTF-8. */ }
    throw new Error(text("attachmentTextInvalid"));
  }

  async function addAttachments(files, chatId) {
    if (!files.length) return;
    const batch = attachmentReads.get(chatId) || { pending: 0, error: "" };
    attachmentReads.set(chatId, batch);
    batch.pending += 1;
    batch.error = "";
    renderAttachmentStatus();
    const accepted = [], skipped = [];
    try {
      for (const file of files) {
        const name = file.name.replace(/[\r\n]/g, " ");
        try {
          const contents = await readAttachment(file, chatId);
          if (contents) accepted.push({ name, contents });
        }
        catch (error) { skipped.push(text("attachmentFileError", { name, reason: error.message })); }
      }
      const state = hooks.getState();
      if (state.chatId !== chatId || state.chatReadOnly) return hooks.notify(text("attachmentChatChanged"));
      if (accepted.length) hooks.setAttachments([...state.attachments, ...accepted]);
      if (skipped.length) {
        batch.error = skipped.length === 1 ? skipped[0] : `${text("attachmentsSkipped", { count: skipped.length })} ${skipped[0]}`;
      }
    } finally {
      batch.pending -= 1;
      if (!batch.pending && !batch.error) attachmentReads.delete(chatId);
      renderAttachmentStatus();
    }
  }
  let pickerChat = null;
  function openAttachmentPicker(accept = "") {
    pickerChat = hooks.getState().chatId;
    attachmentFile.accept = accept;
    attachmentFile.value = "";
    attachmentFile.click();
  }
  $("attachTextButton").onclick = () => openAttachmentPicker();
  $("attachPdfLink").onclick = () => openAttachmentPicker(".pdf,application/pdf");
  attachmentFile.onchange = () => addAttachments([...attachmentFile.files], pickerChat);
  for (const target of [document.querySelector(".composer-box"), editor]) {
    target.addEventListener("dragover", event => {
      if (event.dataTransfer.types.includes("Files")) event.preventDefault();
    });
    target.addEventListener("drop", event => {
      const files = [...event.dataTransfer.files];
      if (!files.length) return;
      event.preventDefault();
      const state = hooks.getState();
      if (!state.chatReadOnly) void addAttachments(files, state.chatId);
    });
  }
  function renderAttachments() {
    renderAttachmentStatus();
    const { attachments, chatReadOnly } = hooks.getState();
    attachmentList.hidden = !attachments.length;
    attachmentList.replaceChildren();
    const estimate = file => Math.ceil((file.name.length + file.contents.length + 8) / 4);
    attachments.forEach((file, index) => {
      const chip = element("div", "", "attachment-chip");
      const preview = element("button", file.name, "attachment-name");
      preview.setAttribute("aria-label", text("previewAttachment", { name: file.name }));
      preview.title = file.name;
      preview.onclick = () => {
        $("attachTextStatus").textContent = text("attachTextEstimate", { name: file.name, tokens: estimate(file).toLocaleString() });
        $("attachTextPreview").textContent = file.contents;
        open(attachment);
      };
      const remove = element("button", "×", "attachment-remove");
      remove.setAttribute("aria-label", text("removeAttachment", { name: file.name }));
      remove.disabled = chatReadOnly;
      remove.onclick = () => {
        hooks.setAttachments(attachments.filter((_, itemIndex) => itemIndex !== index));
        prompt.focus();
      };
      chip.append(preview, remove);
      attachmentList.append(chip);
    });
    if (attachments.length) attachmentList.append(element("span", text("attachmentTotalTokens", {
      tokens: attachments.reduce((sum, file) => sum + estimate(file), 0).toLocaleString()
    }), "attachment-estimate"));
  }

  const editDialog = dialog("editPromptDialog", "editResend", '<p class="setting-help" data-text="editHelp"></p><textarea id="editedPrompt" rows="12" maxlength="100000" required data-label="messageLabel"></textarea><p id="editPromptError" class="model-load-error" role="alert"></p>', '<button id="cancelEdit" class="secondary-button" data-text="cancel"></button><button id="sendEdit" class="primary-button" data-text="editResend"></button>');
  $("cancelEdit").onclick = () => editDialog.close();
  $("editedPrompt").oninput = () => $("editedPrompt").setCustomValidity("");
  $("sendEdit").onclick = () => {
    if (!$("editedPrompt").value.trim()) { $("editedPrompt").setCustomValidity(text("emptyPrompt")); $("editedPrompt").reportValidity(); return; }
    if (hooks.getState().generating) { $("editPromptError").textContent = text("generationBusy"); return; }
    const selected = editing; editDialog.close(); hooks.edit($("editedPrompt").value.trim(), selected);
  };
  const queueEditor = dialog("queueEditor", "editQueueTitle", `
    <form id="editQueueForm">
      <label for="queuedMessage" data-text="messageLabel"></label>
      <textarea id="queuedMessage" rows="8" required></textarea>
    </form>`, '<button class="primary-button" form="editQueueForm" type="submit" data-text="saveQueuedPrompt"></button>');
  let queueEditDone = null, queuedMessage = null;
  $("editQueueForm").onsubmit = event => {
    event.preventDefault();
    const field = $("queuedMessage");
    const message = field.value.trim();
    if (!message) { field.setCustomValidity(text("emptyPrompt")); field.reportValidity(); return; }
    queuedMessage = message;
    queueEditor.close();
  };
  $("queuedMessage").oninput = () => $("queuedMessage").setCustomValidity("");
  queueEditor.addEventListener("close", () => {
    const done = queueEditDone, message = queuedMessage;
    queueEditDone = queuedMessage = null;
    done?.(message);
  });

  const library = dialog("libraryDialog", "library", '<p class="setting-help" data-text="libraryHelp"></p><div class="tool-tabs"><button id="profilesTab" data-text="responseProfiles"></button><button id="promptsTab" data-text="savedPrompts"></button><button id="setsTab" data-text="promptSets"></button></div><p id="libraryStatus" role="status"></p><form id="saveLibraryForm"><label for="libraryName" data-text="itemName"></label><input id="libraryName" maxlength="80" required autocomplete="off"><button id="saveLibraryItem" class="secondary-button"></button></form><button id="createPromptSet" class="secondary-button" data-text="createPromptSet" hidden></button><p id="promptSetRunHelp" class="setting-help" data-text="promptSetRunHelp" hidden></p><div id="libraryItems" class="library-items"></div>');
  const samplingFields = [
    ["temperatureNumber", "temperature", "temperatureTitle"],
    ["topP", "top_p", "Top-p"], ["topK", "top_k", "Top-k"], ["minP", "min_p", "Min-p"],
    ["repeatPenalty", "repeat_penalty", "repeatPenalty"], ["seed", "seed", "seed"],
  ];
  const libraryEditor = dialog("libraryEditor", "editSavedPrompt", `
    <form id="editLibraryForm">
      <label for="libraryEditName" data-text="itemName"></label>
      <input id="libraryEditName" maxlength="80" required autocomplete="off">
      <div id="libraryPromptFields">
        <label for="libraryEditContent" data-text="savedPromptText"></label>
        <textarea id="libraryEditContent" required></textarea>
        <p class="setting-help" data-text="promptVariableHelp"></p>
      </div>
      <fieldset id="libraryProfileFields" class="library-profile-fields">
        <p class="setting-help" data-text="editProfileHelp"></p>
        <label for="libraryEditSystem" data-text="systemPrompt"></label>
        <textarea id="libraryEditSystem" rows="4" data-placeholder="systemPlaceholder"></textarea>
        <label class="library-thinking-field"><input id="libraryEditThinking" type="checkbox"><span data-text="qwenThinking"></span></label>
        <label for="libraryEditLfmThinking" data-text="lfmThinking"></label>
        <select id="libraryEditLfmThinking">
          <option value="" data-text="thinkingModelDefault"></option>
          <option value="on" data-text="thinkingOn"></option>
          <option value="off" data-text="thinkingOff"></option>
        </select>
        <div id="librarySamplingFields" class="grid-two"></div>
      </fieldset>
      <p id="libraryEditStatus" class="setting-help" role="status"></p>
    </form>`, `
    <button id="cancelLibraryEdit" type="button" class="secondary-button" data-text="cancel"></button>
    <button id="saveLibraryEdit" type="submit" form="editLibraryForm" class="primary-button" data-text="saveLibraryChanges"></button>`);
  const profileInputs = samplingFields.map(([id, key, label]) => {
    const field = $(id).cloneNode(false);
    field.removeAttribute("id");
    const caption = element("span", text(label));
    caption.dataset.text = label;
    const group = document.createElement("label");
    group.append(caption, field);
    $("librarySamplingFields").append(group);
    return [key, field];
  });
  let libraryEditTarget = null;

  function savedLibrary(value = read(libraryKey, {})) {
    const items = (kind, valid) => (Array.isArray(value[kind]) ? value[kind] : [])
      .filter(item => item && typeof item.id === "string" && typeof item.name === "string" && valid(item));
    return {
      profiles: items("profiles", item => item.settings && typeof item.settings === "object" && !Array.isArray(item.settings)),
      prompts: items("prompts", item => typeof item.content === "string"),
      sets: items("sets", item => Array.isArray(item.prompts) && item.prompts.length > 0 && item.prompts.length <= hooks.maxQueuedPrompts
        && item.prompts.every(prompt => typeof prompt === "string" && prompt.trim() && prompt.length <= 100000)),
    };
  }
  function libraryNameExists(kind, items, name, excludedId) {
    const normalized = name.toLowerCase();
    const matches = item => typeof item?.name === "string" && item.name.toLowerCase() === normalized;
    return (presets[kind] || []).some(matches) || items.some(item => item.id !== excludedId && matches(item));
  }
  function editLibraryItem(kind, item, copy) {
    libraryEditTarget = { kind, item, copy };
    const isProfile = kind === "profiles";
    const title = copy ? (isProfile ? "customizeResponseProfile" : "customizeSavedPrompt") : (isProfile ? "editResponseProfile" : "editSavedPrompt");
    $("libraryEditorTitle").dataset.text = title;
    $("saveLibraryEdit").dataset.text = copy ? "saveLibraryCopy" : "saveLibraryChanges";
    const nameInput = $("libraryEditName");
    nameInput.value = copy ? text("libraryCopyName", { name: item.name }).slice(0, nameInput.maxLength) : item.name;
    $("libraryPromptFields").hidden = $("libraryEditContent").disabled = isProfile;
    $("libraryProfileFields").hidden = $("libraryProfileFields").disabled = !isProfile;
    if (isProfile) {
      $("libraryEditSystem").value = item.settings.system_prompt ?? "";
      $("libraryEditThinking").checked = Boolean(item.settings.thinking);
      $("libraryEditLfmThinking").value = item.settings.lfm_thinking == null ? "" : item.settings.lfm_thinking ? "on" : "off";
      for (const [key, input] of profileInputs) input.value = item.settings[key] ?? input.defaultValue;
    } else {
      $("libraryEditContent").value = item.content;
    }
    $("libraryEditStatus").textContent = "";
    libraryEditor.scrollTop = 0;
    refreshThemeContent(libraryEditor);
    open(libraryEditor);
    nameInput.focus();
    nameInput.select();
  }
  $("cancelLibraryEdit").onclick = () => libraryEditor.close();
  $("editLibraryForm").oninput = () => { $("libraryEditStatus").textContent = ""; };
  $("editLibraryForm").onsubmit = event => {
    event.preventDefault();
    const { kind, item, copy } = libraryEditTarget;
    const name = $("libraryEditName").value.trim();
    const content = $("libraryEditContent").value;
    const status = $("libraryEditStatus");
    if (!name) { status.textContent = text("libraryNameRequired"); $("libraryEditName").focus(); return; }
    if (kind === "prompts" && !content.trim()) { status.textContent = text("libraryPromptRequired"); $("libraryEditContent").focus(); return; }
    const values = savedLibrary();
    const index = copy ? -1 : values[kind].findIndex(entry => entry.id === item.id);
    if (!copy && (index === -1 || JSON.stringify(values[kind][index]) !== JSON.stringify(item))) {
      status.textContent = text("libraryItemChanged");
      return;
    }
    if (libraryNameExists(kind, values[kind], name, copy ? undefined : item.id)) {
      status.textContent = text("nameExists"); $("libraryEditName").focus(); return;
    }
    const updated = copy ? { id: crypto.randomUUID(), name } : { ...item, name };
    if (kind === "profiles") {
      updated.settings = { ...item.settings, system_prompt: $("libraryEditSystem").value, thinking: $("libraryEditThinking").checked };
      const lfmThinking = $("libraryEditLfmThinking").value;
      updated.settings.lfm_thinking = lfmThinking ? lfmThinking === "on" : null;
      for (const [key, input] of profileInputs) updated.settings[key] = input.valueAsNumber;
    } else {
      updated.content = content;
    }
    if (copy) values[kind].push(updated);
    else values[kind][index] = updated;
    $("libraryStatus").textContent = save(libraryKey, values) ? text("librarySaved") : text("storageUnavailable");
    libraryEditor.close();
    renderLibrary(updated.id);
  };
  const setEditor = dialog("promptSetEditor", "createPromptSet", `
    <form id="promptSetForm">
      <label for="promptSetName" data-text="itemName"></label><input id="promptSetName" required maxlength="80">
      <p class="setting-help" data-text="promptSetHelp"></p>
      <div id="promptSetFields"></div>
      <button id="addSetPrompt" type="button" class="secondary-button" data-text="addSetPrompt"></button>
      <p id="promptSetStatus" class="setting-help" role="status"></p>
    </form>`, '<button class="primary-button" type="submit" form="promptSetForm" data-text="saveLibraryChanges"></button>');
  let editingSet = null;
  const setFields = $("promptSetFields");
  function updateSetFields() {
    const count = setFields.children.length;
    [...setFields.children].forEach((row, index) => {
      row.querySelector("span").textContent = text("promptSetNumber", { number: index + 1 });
      row.querySelector("button").disabled = count === 1;
    });
    $("addSetPrompt").disabled = count >= hooks.maxQueuedPrompts;
  }
  function addSetField(content = "") {
    const row = element("div", ""), label = document.createElement("label");
    const field = document.createElement("textarea"), remove = element("button", text("remove"), "text-button");
    field.required = true; field.maxLength = 100000; field.rows = 3; field.value = content;
    remove.type = "button";
    remove.onclick = () => { row.remove(); updateSetFields(); $("addSetPrompt").focus(); };
    label.append(element("span", ""), field);
    row.append(label, remove); setFields.append(row);
    updateSetFields();
    return field;
  }
  function editPromptSet(item = null) {
    editingSet = item;
    $("promptSetEditorTitle").dataset.text = item ? "editPromptSet" : "createPromptSet";
    $("promptSetName").value = item?.name || "";
    $("promptSetStatus").textContent = "";
    setFields.replaceChildren();
    (item?.prompts || [""]).forEach(addSetField);
    refreshThemeContent(setEditor);
    open(setEditor);
    $("promptSetName").focus();
  }
  $("createPromptSet").onclick = () => editPromptSet();
  $("addSetPrompt").onclick = () => addSetField().focus();
  $("promptSetForm").onsubmit = event => {
    event.preventDefault();
    const name = $("promptSetName").value.trim(), status = $("promptSetStatus");
    const prompts = [...setFields.querySelectorAll("textarea")].map(field => field.value.trim());
    if (!name || prompts.some(prompt => !prompt)) {
      status.textContent = text(name ? "libraryPromptRequired" : "libraryNameRequired");
      return;
    }
    const values = savedLibrary();
    const index = editingSet ? values.sets.findIndex(entry => entry.id === editingSet.id) : -1;
    if (editingSet && (index < 0 || JSON.stringify(values.sets[index]) !== JSON.stringify(editingSet))) {
      status.textContent = text("libraryItemChanged"); return;
    }
    if (libraryNameExists("sets", values.sets, name, editingSet?.id)) { status.textContent = text("nameExists"); return; }
    const updated = { id: editingSet?.id || crypto.randomUUID(), name, prompts };
    if (index < 0) values.sets.push(updated);
    else values.sets[index] = updated;
    $("libraryStatus").textContent = save(libraryKey, values) ? text("librarySaved") : text("storageUnavailable");
    setEditor.close();
    renderLibrary(updated.id);
  };
  let pendingPrompt = "";
  const draftChoice = dialog("promptChoiceDialog", "usePrompt", '<p data-text="draftExists"></p>', '<button id="cancelPromptChoice" class="secondary-button" data-text="cancel"></button><button id="appendPromptChoice" class="secondary-button" data-text="appendDraft"></button><button id="replacePromptChoice" class="primary-button" data-text="replaceDraft"></button>');
  const variables = dialog("promptVariablesDialog", "promptVariables", '<form id="promptVariablesForm"></form>',
    '<button id="applyPromptVariables" class="primary-button" type="submit" form="promptVariablesForm" data-text="usePrompt"></button>');
  const variablePattern = /\{\{\s*([A-Za-z_][\w-]{0,39})\s*\}\}/g;
  function fillPromptVariables(templates, apply, action = "usePrompt") {
    const names = new Set(templates.flatMap(template => [...template.matchAll(variablePattern)].map(match => match[1])));
    if (!names.size) return apply(templates);
    const form = $("promptVariablesForm");
    const fields = new Map();
    form.replaceChildren();
    for (const name of names) {
      const label = element("label", name);
      const input = document.createElement("input");
      input.required = true;
      input.autocomplete = "off";
      input.oninput = () => input.setCustomValidity("");
      label.append(input);
      form.append(label);
      fields.set(name, input);
    }
    form.onsubmit = event => {
      event.preventDefault();
      const empty = [...fields.values()].find(input => !input.value.trim());
      if (empty) { empty.setCustomValidity(text("promptVariableEmpty")); empty.reportValidity(); return; }
      const resolved = templates.map(template => template.replace(variablePattern, (_, name) => fields.get(name).value));
      variables.close();
      apply(resolved);
    };
    $("applyPromptVariables").dataset.text = action;
    $("applyPromptVariables").textContent = text(action);
    open(variables);
    fields.values().next().value.focus();
  }
  function insertPrompt(content) {
    if (hooks.getState().draft) { pendingPrompt = content; open(draftChoice); }
    else hooks.setDraft(content);
  }
  function usePrompt(content) {
    if (library.open) library.close();
    fillPromptVariables([content], ([resolved]) => insertPrompt(resolved));
  }
  $("cancelPromptChoice").onclick = () => draftChoice.close();
  $("appendPromptChoice").onclick = () => { hooks.setDraft(hooks.getState().draft + "\n\n" + pendingPrompt); draftChoice.close(); prompt.focus(); };
  $("replacePromptChoice").onclick = () => { hooks.setDraft(pendingPrompt); draftChoice.close(); prompt.focus(); };
  function renderLibrary(focusId) {
    const custom = savedLibrary(), items = [...custom[libraryTab], ...(presets[libraryTab] || [])];
    const isSet = libraryTab === "sets";
    $("libraryItems").replaceChildren();
    $("profilesTab").setAttribute("aria-pressed", String(libraryTab === "profiles"));
    $("promptsTab").setAttribute("aria-pressed", String(libraryTab === "prompts"));
    $("setsTab").setAttribute("aria-pressed", String(isSet));
    $("saveLibraryForm").hidden = isSet;
    $("createPromptSet").hidden = $("promptSetRunHelp").hidden = !isSet;
    $("saveLibraryItem").textContent = text(libraryTab === "profiles" ? "saveProfile" : "savePrompt");
    if (!items.length) $("libraryItems").append(element("p", text("libraryEmpty"), "setting-help"));
    for (const item of items) {
      if (!item || typeof item.name !== "string" || (libraryTab === "prompts" && typeof item.content !== "string")
          || (libraryTab === "profiles" && (!item.settings || typeof item.settings !== "object"))) continue;
      const row = element("section", "", "library-item"), details = document.createElement("details");
      details.append(element("summary", item.name));
      if (item.description) details.append(element("p", item.description, "setting-help"));
      if (isSet) {
        const list = document.createElement("ol");
        item.prompts.forEach(content => {
          const entry = document.createElement("li");
          entry.append(element("pre", content, "library-preview")); list.append(entry);
        });
        details.append(list);
      } else if (libraryTab === "prompts") details.append(element("pre", item.content, "library-preview"));
      else {
        const preview = element("dl", "", "profile-preview");
        for (const [key, label] of [["system_prompt", "systemPrompt"], ["thinking", "qwenThinking"], ...samplingFields.map(([, key, label]) => [key, label])]) {
          preview.append(element("dt", text(label)), element("dd", key === "thinking" ? text(item.settings[key] ? "thinkingOn" : "thinkingOff") : String(item.settings[key] ?? "")));
        }
        const lfmMode = item.settings.lfm_thinking == null ? "thinkingModelDefault" : item.settings.lfm_thinking ? "thinkingOn" : "thinkingOff";
        preview.append(element("dt", text("lfmThinking")), element("dd", text(lfmMode)));
        details.append(preview);
      }
      row.append(details);
      const actions = element("div", "", "settings-actions"), use = element("button", text(isSet ? "runPromptSet" : libraryTab === "profiles" ? "useProfile" : "usePrompt"), "secondary-button");
      use.onclick = () => {
        if (isSet) {
          library.close();
          return fillPromptVariables(item.prompts, hooks.runPromptSet, "runPromptSet");
        }
        if (libraryTab === "prompts") return usePrompt(item.content);
        hooks.applyProfile(item.settings); library.close(); hooks.notify(text("profileApplied"));
      };
      const isCustom = custom[libraryTab].includes(item);
      const edit = element("button", text(isCustom ? "editLibraryAction" : "customizeLibraryAction"), "secondary-button");
      edit.setAttribute("aria-label", text(isCustom ? "editLibraryItem" : "customizeLibraryItem", { name: item.name }));
      edit.onclick = () => isSet ? editPromptSet(item) : editLibraryItem(libraryTab, item, !isCustom);
      actions.append(use, edit);
      if (isCustom) {
        const remove = element("button", text("delete"), "text-button danger");
        remove.setAttribute("aria-label", text("delete") + " " + item.name);
        remove.onclick = () => {
          const latest = savedLibrary(); latest[libraryTab] = latest[libraryTab].filter(value => value.id !== item.id);
          $("libraryStatus").textContent = save(libraryKey, latest) ? "" : text("storageUnavailable"); renderLibrary();
        };
        actions.append(remove);
      }
      row.append(actions); $("libraryItems").append(row);
      if (isCustom && item.id === focusId) edit.focus();
    }
  }
  $("profilesTab").onclick = () => { libraryTab = "profiles"; renderLibrary(); };
  $("promptsTab").onclick = () => { libraryTab = "prompts"; renderLibrary(); };
  $("setsTab").onclick = () => { libraryTab = "sets"; renderLibrary(); };
  $("libraryButton").onclick = () => { renderLibrary(); open(library); };
  $("saveLibraryForm").onsubmit = event => {
    event.preventDefault(); const name = $("libraryName").value.trim(), state = hooks.getState();
    if (libraryTab === "sets") return;
    if (!name) { $("libraryName").setCustomValidity(text("itemName")); return $("libraryName").reportValidity(); }
    const values = savedLibrary();
    if (libraryTab === "prompts" && !state.draft.trim()) { $("libraryStatus").textContent = text("emptyPrompt"); return; }
    if (libraryTab === "profiles" && !hooks.validSettings()) { $("libraryStatus").textContent = text("invalidResponseSettings"); return; }
    if (libraryNameExists(libraryTab, values[libraryTab], name)) { $("libraryStatus").textContent = text("nameExists"); return; }
    const value = { id: crypto.randomUUID(), name, ...(libraryTab === "profiles" ? { settings: state.settings } : { content: state.draft }) };
    values[libraryTab].push(value);
    $("libraryStatus").textContent = save(libraryKey, values) ? text("librarySaved") : text("storageUnavailable");
    $("libraryName").value = ""; renderLibrary();
  };
  $("libraryName").oninput = () => $("libraryName").setCustomValidity("");
  fetch("/assets/presets.json", { cache: "no-store" }).then(response => {
    if (!response.ok) throw new Error("presets"); return response.json();
  }).then(value => {
    if (!Array.isArray(value.profiles) || !Array.isArray(value.prompts)) throw new Error("presets");
    presets = value; renderLibrary();
    $("starterPrompts").replaceChildren(...presets.prompts.slice(0, 3).filter(item => typeof item.content === "string").map(item => {
      const button = element("button", item.name, "secondary-button"); button.onclick = () => usePrompt(item.content); return button;
    }));
  }).catch(() => { $("libraryStatus").textContent = text("libraryUnavailable"); renderLibrary(); });

  const preferenceDefaults = { size: "default", spacing: "default", send: "enter" };
  let preferences = { ...preferenceDefaults, ...read(preferenceKey, {}) };
  function applyPreferences() {
    const size = ["default", "large", "larger"].includes(preferences.size) ? preferences.size : "default";
    preferences = { size, spacing: preferences.spacing === "comfortable" ? "comfortable" : "default", send: preferences.send === "modifier" ? "modifier" : "enter" };
    document.documentElement.style.setProperty("--reading-scale", { default: "1", large: "1.15", larger: "1.3" }[size]);
    document.documentElement.dataset.readingSpacing = preferences.spacing === "comfortable" ? "comfortable" : "default";
    $("readingSize").value = size; $("readingSpacing").value = preferences.spacing; $("sendBehavior").value = preferences.send;
    const shortcuts = document.querySelectorAll(".keyboard-help dd kbd");
    if (shortcuts[0]) shortcuts[0].textContent = preferences.send === "modifier" ? "Ctrl / Cmd + Enter" : "Enter";
    if (shortcuts[1]) shortcuts[1].textContent = preferences.send === "modifier" ? "Enter" : "Shift + Enter";
    $("sendButton").setAttribute("aria-keyshortcuts", preferences.send === "modifier" ? "Control+Enter Meta+Enter" : "Enter");
  }
  for (const [id, key] of [["readingSize", "size"], ["readingSpacing", "spacing"], ["sendBehavior", "send"]]) {
    $(id).onchange = () => { preferences[key] = $(id).value; applyPreferences(); save(preferenceKey, preferences); };
  }
  applyPreferences();
  $("resetSampling").onclick = () => hooks.resetSampling();
  for (const [id, key, label] of samplingFields) {
    const reset = element("button", text("reset"), "parameter-reset text-button"); reset.type = "button";
    const name = text(label);
    reset.setAttribute("aria-label", text("resetParameter", { name })); reset.title = text("resetParameter", { name });
    reset.onclick = () => hooks.resetSampling(key); $(id).closest("label").append(reset);
  }

  const usage = dialog("usageDialog", "tokenUsage", '<div class="tool-tabs"><button id="usageAll" data-text="allChats"></button><button id="usageCurrent" data-text="thisChat"></button><button id="usageRefresh" data-text="refresh"></button></div><p id="usageStatus" role="status"></p><h3 id="usageScope"></h3><dl id="usageTotals" class="usage-totals"></dl><div class="usage-scroll"><div id="usageRows" role="table" data-label="tokenUsage"></div></div><p class="usage-legend"><span data-text="usageLess"></span><i data-level="1"></i><i data-level="2"></i><i data-level="3"></i><i data-level="4"></i><span data-text="usageMore"></span></p><p class="setting-help" data-text="usageHelp"></p>');
  usage.classList.add("usage-dialog");
  async function loadUsage(chatId = usageChat) {
    usageChat = chatId; const revision = ++usageRevision;
    $("usageStatus").textContent = text("usageLoading"); $("usageRows").replaceChildren(); $("usageTotals").replaceChildren();
    $("usageAll").setAttribute("aria-pressed", String(!chatId));
    $("usageCurrent").setAttribute("aria-pressed", String(Boolean(chatId) && chatId === hooks.getState().chatId));
    $("usageCurrent").disabled = !hooks.getState().chatId;
    try {
      const data = await api("/api/usage" + (chatId ? "?chat_id=" + encodeURIComponent(chatId) : ""));
      if (revision !== usageRevision || !usage.open) return;
      $("usageScope").textContent = chatId ? data.chats[0]?.title || text("thisChat") : text("allChats");
      const total = data.totals;
      for (const [label, count] of [["inputTokens", total.prompt_tokens], ["outputTokens", total.completion_tokens], ["totalTokens", total.prompt_tokens + total.completion_tokens], ["responses", total.responses]]) {
        const block = document.createElement("div"); block.append(element("dt", text(label)), element("dd", Number(count).toLocaleString())); $("usageTotals").append(block);
      }
      const rows = chatId ? data.records : data.chats;
      $("usageStatus").textContent = rows.length ? text(chatId ? "usageIntensityChat" : "usageIntensity") : text("noUsage");
      const header = element("div", "", "usage-row usage-heading"); header.setAttribute("role", "row");
      for (const label of ["usageChat", "inputTokens", "outputTokens", "totalTokens"]) { const cell = element("span", text(label)); cell.setAttribute("role", "columnheader"); header.append(cell); }
      $("usageRows").append(header);
      const maximum = Math.max(1, ...rows.map(row => row.prompt_tokens + row.completion_tokens));
      rows.forEach((row, index) => {
        const line = element("div", "", "usage-row"); line.setAttribute("role", "row");
        const label = element(chatId ? "span" : "button", chatId ? text("responseNumber", { number: index + 1 }) : row.title, "usage-name");
        if (chatId) label.append(element("small", new Date(row.time).toLocaleString() + " · " + row.status));
        else label.onclick = () => loadUsage(row.id);
        const nameCell = document.createElement("div"); nameCell.setAttribute("role", "rowheader"); nameCell.append(label); line.append(nameCell);
        for (const value of [row.prompt_tokens, row.completion_tokens, row.prompt_tokens + row.completion_tokens]) {
          const cell = element("span", "", "usage-cell"); cell.setAttribute("role", "cell");
          cell.append(element("span", value.toLocaleString())); const color = document.createElement("i");
          color.dataset.level = String(value ? Math.max(1, Math.ceil(value / maximum * 4)) : 0); color.setAttribute("aria-hidden", "true");
          cell.append(color); line.append(cell);
        }
        $("usageRows").append(line);
      });
    } catch (_) { if (revision === usageRevision) $("usageStatus").textContent = text("usageUnavailable"); }
  }
  function openUsage(chatId = null) { open(usage); loadUsage(chatId); }
  $("usageButton").onclick = () => openUsage();
  $("usageSidebar").onclick = () => openUsage();
  $("chatUsageButton").onclick = () => openUsage(hooks.getState().chatId);
  $("usageAll").onclick = () => loadUsage(null);
  $("usageCurrent").onclick = () => loadUsage(hooks.getState().chatId);
  $("usageRefresh").onclick = () => loadUsage();
  usage.addEventListener("close", () => { usageRevision++; });

  const downloader = initModelDownloads({ ...hooks, element, dialog, open });
  const conversations = initConversationTools({ ...hooks, element, dialog, open,
    browserBackup: () => ({ library: savedLibrary(), preferences, appearance: { theme: $("themeSelect").value, mode: $("colorModeSelect").value } }),
    restoreBrowserBackup(data, restorePreferences) {
      const current = savedLibrary(), imported = savedLibrary(data.library);
      let added = 0, duplicateItems = 0, invalidItems = 0;
      for (const kind of ["prompts", "profiles", "sets"]) {
        invalidItems += (Array.isArray(data.library[kind]) ? data.library[kind].length : 0) - imported[kind].length;
        for (const item of imported[kind]) {
          const name = item.name.trim();
          if (!name || name.length > 80 || (kind === "prompts" && !item.content.trim())) { invalidItems++; continue; }
          if (current[kind].some(entry => entry.id === item.id) || libraryNameExists(kind, current[kind], name)) {
            duplicateItems++; continue;
          }
          if (kind === "profiles") {
            if (item.settings.system_prompt != null && typeof item.settings.system_prompt !== "string") { invalidItems++; continue; }
            const valid = profileInputs.every(([key, field]) => {
              const input = field.cloneNode(false);
              input.value = item.settings[key] ?? input.defaultValue;
              return input.checkValidity();
            });
            if (!valid) { invalidItems++; continue; }
          }
          current[kind].push({ ...item, name });
          added++;
        }
      }
      let persisted = !added || save(libraryKey, current);
      if (restorePreferences && data.preferences) {
        preferences = { ...preferenceDefaults, ...data.preferences };
        applyPreferences();
        persisted = save(preferenceKey, preferences) && persisted;
      }
      if (restorePreferences && ["light", "dark", "system"].includes(data.appearance?.mode)) {
        hooks.applyAppearance(data.appearance.theme, data.appearance.mode);
      }
      renderLibrary();
      return { added, duplicateItems, invalidItems, persisted };
    },
  });
  renderAttachments();
  return {
    compareResponse: conversations.compareResponse,
    captureSearch: addons.captureSearch,
    consumeSearch: addons.consumeSearch,
    refreshAddons: addons.refresh,
    toolAccess: id => workspaces.get(id),
    transferToolAccess(id) {
      addons.transferDraft(id);
      if (workspaces.has(null)) {
        workspaces.set(id, workspaces.get(null));
        workspaces.delete(null);
      }
    },
    showToolActivity,
    renderAttachments,
    renderPdfLinkHint,
    attachmentsPending: id => Boolean(attachmentReads.get(id)?.pending),
    isExpanded: () => editor.open, modifierSends: () => preferences.send === "modifier",
    finishCompose() { if (editor.open) editor.close(); },
    editPrompt(target) { editing = target; $("editedPrompt").value = target.message; $("editPromptError").textContent = ""; open(editDialog); $("editedPrompt").focus(); },
    editQueuedPrompt(message, done) {
      queueEditDone = done;
      const field = $("queuedMessage");
      field.value = message; field.setCustomValidity("");
      open(queueEditor); field.focus();
    },
    update() {
      const state = hooks.getState();
      updateWorkspaceButton();
      addons.update();
      $("chatUsageButton").disabled = !state.chatId;
      $("attachTextButton").disabled = state.chatReadOnly;
      $("optionsAttachText").disabled = state.chatReadOnly;
      const queueMode = state.generating || state.queuePending;
      $("composerSend").disabled = state.chatReadOnly || (queueMode && !state.canQueuePrompt);
      $("composerSend").dataset.text = queueMode ? "queuePrompt" : "send";
      $("composerSend").textContent = text($("composerSend").dataset.text);
      if (wasGenerating && !state.generating && usage.open) loadUsage();
      wasGenerating = state.generating;
      downloader.update();
    },
    themeChanged() { [workspaceDialog, editor, attachment, pdfPages, editDialog, queueEditor, library, libraryEditor, setEditor, variables, draftChoice, usage].forEach(node => refreshThemeContent(node)); updateWorkspaceButton(); addons.render(); renderAttachments(); updateSetFields(); renderLibrary(); if (usage.open) loadUsage(); downloader.themeChanged(); conversations.themeChanged(); }
  };
}
