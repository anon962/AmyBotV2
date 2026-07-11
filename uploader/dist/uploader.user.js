// ==UserScript==
// @name     Log Uploader (HvData)
// @version  1.0
// @match    https://hentaiverse.org/*
// @match    http://alt.hentaiverse.org/*
// @match    https://alt.hentaiverse.org/*
// @exclude  https://hentaiverse.org/isekai/*
// @exclude  http://alt.hentaiverse.org/isekai/*
// @exclude  https://alt.hentaiverse.org/isekai/*
// @grant    GM_addStyle
// @grant    GM_registerMenuCommand
// @grant    unsafeWindow
// ==/UserScript==

(function () {
  'use strict';

  const DEFAULT_CONFIG = () => ({
    publish_at_dawn: false,
    hide_user: false,
    users: [],
    activeUserId: ""
  });
  const STORAGE_PREFIX = "hvdata_uploader_";
  function loadConfig() {
    const key = STORAGE_PREFIX + "config";
    let config = DEFAULT_CONFIG();
    try {
      const configRaw = localStorage.getItem(key);
      if (configRaw) {
        const fromStorage = JSON.parse(configRaw);
        const fromStorageSafe = validateObject(fromStorage, (k, v) => {
          switch (k) {
            case "publish_at_dawn":
            case "hide_user":
              return { value: !!v };
            case "activeUserId":
              return { value: String(v) };
            case "users":
              if (!Array.isArray(v)) {
                break;
              }
              const us = [];
              for (const u of v) {
                const uSafe = validateObject(u, (k2, v2) => {
                  switch (k2) {
                    case "id":
                    case "key":
                    case "name":
                      return { value: String(v2) };
                  }
                  return null;
                });
                const dummyUser = {
                  id: "",
                  key: "",
                  name: ""
                };
                if (Object.keys(dummyUser).every(
                  (k2) => k2 in uSafe
                )) {
                  us.push(uSafe);
                }
              }
              return { value: us };
          }
          return null;
        });
        Object.assign(config, fromStorageSafe);
        if (config.users.length > 0 && !config.users.some((u) => u.id === config.activeUserId)) {
          config.activeUserId = config.users[0].id;
        }
        saveConfig(config);
      }
    } catch (e) {
      alert("Invalid HvData Uploader config");
      console.error(e);
    }
    return config;
  }
  function validateObject(x, fn) {
    const safe = {};
    if (x === null || x === void 0) {
      return safe;
    }
    for (let kv of Object.entries(x)) {
      const k = kv[0];
      const v = kv[1];
      const result = fn(k, v);
      if (result !== null) {
        safe[k] = result.value;
      }
    }
    return safe;
  }
  function saveConfig(update) {
    localStorage.setItem(
      STORAGE_PREFIX + "config",
      JSON.stringify(update, null, 2)
    );
  }
  var _GM_registerMenuCommand = /* @__PURE__ */ (() => typeof GM_registerMenuCommand != "undefined" ? GM_registerMenuCommand : void 0)();
  const dialogTemplate = "<dialog>\n    <style>\n        dialog::backdrop {\n            background: rgba(0, 0, 0, 0.9);\n            cursor: pointer;\n        }\n\n        dialog {\n            color: rgb(255, 255, 255);\n            height: 100%;\n            width: 100%;\n            max-height: 30rem;\n            max-width: 30rem;\n            overflow: auto;\n            background: hsla(0, 0%, 20%, 0.95);\n\n            border: 0.125rem solid hsla(0, 0%, 30%, 1);\n            border-radius: 0.5rem;\n        }\n    </style>\n</dialog>\n";
  function qa(el, selector) {
    return [...el.querySelectorAll(selector)];
  }
  function renderHTML(template) {
    const templateEl = document.createElement("template");
    templateEl.innerHTML = template.trim();
    return templateEl.content.firstElementChild;
  }
  function openDialog(shadow, onClose) {
    const root = renderHTML(dialogTemplate);
    shadow.appendChild(root);
    const dialog = shadow.querySelector("dialog");
    dialog.showModal();
    dialog.addEventListener("click", (ev) => {
      const r = dialog.getBoundingClientRect();
      if (![
        r.top <= ev.clientY,
        ev.clientY <= r.top + r.height,
        r.left <= ev.clientX,
        ev.clientX <= r.left + r.width
      ].every((x) => x)) {
        onClose(dialog);
      }
    });
    return { shadow, root, dialog };
  }
  const settingsFormTemplate = '<form>\n    <style>\n        form {\n            font-family: monospace;\n            font-size: 0.75rem;\n            display: flex;\n            flex-flow: column;\n            height: 100%;\n        }\n\n        .form-body {\n            display: flex;\n            flex-flow: column;\n            gap: 1rem;\n            min-height: 0;\n            flex-grow: 1;\n            overflow: auto;\n            padding: 1rem;\n            padding-bottom: 0;\n        }\n        .form-footer {\n            display: flex;\n            justify-content: end;\n            align-items: center;\n            gap: 0.5rem;\n            padding: 0.5rem;\n        }\n\n        .label-container {\n            display: grid;\n            gap: 0.125rem 0.25rem;\n            align-items: center;\n            justify-items: start;\n            grid-template-areas:\n                "input label"\n                "blank desc";\n            grid-template-columns: max-content 1fr;\n            cursor: pointer;\n            text-align: left;\n        }\n        .label-container input {\n            grid-area: input;\n        }\n        .label-container label {\n            grid-area: label;\n            cursor: pointer;\n        }\n        .label-container p {\n            grid-area: desc;\n            margin: 0;\n            font-size: 0.6rem;\n            color: rgba(200, 200, 200);\n        }\n\n        button {\n            cursor: pointer;\n            font-weight: bold;\n            border-radius: 0.25rem;\n            transition: 0.075s all ease-in-out;\n        }\n\n        .users {\n            display: grid;\n            grid-template-columns: 2fr 1fr 1fr max-content max-content;\n            gap: 0.5rem;\n            align-items: center;\n        }\n        .users input {\n            min-width: 0rem;\n        }\n        .users .list {\n            display: contents;\n        }\n        .users .add-user {\n            grid-column: 1 / 6;\n            padding: 0.25rem 1.5rem;\n            width: max-content;\n            justify-self: center;\n            margin-top: 0.25rem;\n            font-size: 0.65rem;\n            background: rgba(255, 255, 255, 0.15);\n            border: 0.0625rem solid rgba(255, 255, 255, 0.5);\n            color: white;\n        }\n        .users .add-user:hover {\n            background: rgba(255, 255, 255, 0.3);\n        }\n\n        .users .delete-user {\n            background: none;\n            border: 0;\n            font-size: 1.5rem;\n            border-radius: 99rem;\n            width: 1.5rem;\n            height: 1.5rem;\n            display: flex;\n            align-items: center;\n            justify-content: center;\n            padding: 0;\n            color: hsl(0, 86%, 48%);\n        }\n        .users .delete-user:hover {\n            background: rgba(255, 255, 255, 0.1);\n        }\n        .delete-user:disabled {\n            pointer-events: none;\n            color: hsl(0, 0%, 38%);\n        }\n\n        .form-footer button {\n            width: 5rem;\n            padding: 0.5rem;\n            border: 0.0625rem solid rgba(255, 255, 255, 0.5);\n        }\n        .save {\n            background: hsl(314, 80%, 40%);\n            color: rgb(250, 250, 250);\n        }\n        .save:hover {\n            background: hsl(314, 80%, 30%);\n        }\n    </style>\n\n    <div class="form-body">\n        <div class="delay-dawn label-container">\n            <input type="checkbox" />\n            <label>Hide logs until next dawn</label>\n            <p>New logs will not be visible to others until dawn.</p>\n        </div>\n\n        <div class="hide-name label-container">\n            <input type="checkbox" />\n            <label>Hide name</label>\n            <p>\n                New logs will not include the name unless url also contains api\n                key. Does not apply to already-submitted logs.\n            </p>\n        </div>\n\n        <fieldset class="users">\n            <span>Display Name</span>\n            <span>Id</span>\n            <span>Key</span>\n            <span>Active?</span>\n            <span></span>\n\n            <div class="list">\n                <div class="user-row template" style="display: none">\n                    <input type="text" />\n                    <input type="text" disabled />\n                    <input type="text" disabled />\n                    <input type="radio" />\n                    <button class="delete-user" type="button">×</button>\n                </div>\n            </div>\n\n            <button class="add-user" type="button">Add User</button>\n        </fieldset>\n    </div>\n\n    <div class="form-footer">\n        <button type="button" class="cancel">Cancel</button>\n        <button type="button" class="save">Save</button>\n    </div>\n</form>\n';
  async function registerSettingsCommand(config, shadow) {
    _GM_registerMenuCommand("Settings", () => {
      open();
    });
    function open() {
      const update = JSON.parse(JSON.stringify(config));
      const { dialog } = openDialog(shadow, (dialog2) => {
        if (JSON.stringify(update) === JSON.stringify(config)) {
          dialog2.close();
        }
      });
      dialog.appendChild(renderHTML(settingsFormTemplate));
      const usersToDelete = [];
      dialog.addEventListener("close", async () => {
        if (dialog.returnValue !== void 0) {
          for (const user of usersToDelete) {
            deleteUser(user);
          }
          for (const user of update.users) {
            const oldUser = config.users.find((u) => u.id === user.id);
            if (!oldUser) continue;
            if (oldUser.name === user.name) continue;
            await updateUser(user);
          }
          Object.assign(config, update);
          saveConfig(config);
        } else {
          for (const user of update.users) {
            if (!config.users.some((u) => u.id === user.id)) {
              deleteUser(user);
            }
          }
        }
        dialog.remove();
      });
      for (const el of qa(dialog, ".label-container")) {
        const inputEl = el.querySelector("input");
        el.onclick = (ev) => {
          const target = ev.target;
          if (target === inputEl) {
            return;
          }
          inputEl.checked = !inputEl.checked;
        };
      }
      const publishAtDawnEl = dialog.querySelector(".delay-dawn input");
      publishAtDawnEl.onchange = () => {
        update.publish_at_dawn = publishAtDawnEl.checked;
      };
      const hideNameEl = dialog.querySelector(".hide-name input");
      hideNameEl.onchange = () => {
        update.hide_user = hideNameEl.checked;
      };
      const usersListEl = dialog.querySelector(".users .list");
      const userRowTemplate = usersListEl.querySelector(".user-row.template");
      const userRows = [];
      const renderUser = (user) => {
        const rowEl = userRowTemplate.cloneNode(true);
        rowEl.style.display = "contents";
        const [nameEl, idEl, keyEl, activeEl, deleteEl] = [
          ...rowEl.children
        ];
        nameEl.value = user.name;
        idEl.value = user.id;
        keyEl.value = user.key;
        nameEl.oninput = () => {
          user.name = nameEl.value.trim();
        };
        nameEl.onkeydown = nameEl.onkeyup = nameEl.onkeypress = (ev) => {
          ev.stopImmediatePropagation();
        };
        activeEl.onchange = () => {
          update.activeUserId = user.id;
          renderActiveUserRadio();
        };
        deleteEl.onclick = () => {
          const idx = update.users.findIndex((u) => u.id === user.id);
          const deletedUser = update.users.splice(idx, 1)[0];
          userRows.splice(idx, 1);
          rowEl.remove();
          usersToDelete.push(deletedUser);
          if (deletedUser.id === update.activeUserId) {
            update.activeUserId = update.users[0].id;
          }
          renderActiveUserRadio();
          renderDeleteUserButton();
        };
        usersListEl.appendChild(rowEl);
        userRows.push({
          user,
          rowEl,
          nameEl,
          activeEl,
          deleteEl
        });
      };
      const renderActiveUserRadio = () => {
        for (const row of userRows) {
          row.activeEl.checked = row.user.id === update.activeUserId;
        }
      };
      const renderDeleteUserButton = () => {
        for (const row of userRows) {
          row.deleteEl.disabled = userRows.length === 1;
        }
      };
      for (const user of update.users) {
        renderUser(user);
      }
      renderActiveUserRadio();
      renderDeleteUserButton();
      const addUserEl = dialog.querySelector(
        "button.add-user"
      );
      addUserEl.onclick = async () => {
        const user = await createUser();
        update.users.push(user);
        renderUser(user);
        renderDeleteUserButton();
      };
      const saveEl = dialog.querySelector(".save");
      saveEl.addEventListener("click", () => {
        dialog.close("save");
      });
      const cancelEl = dialog.querySelector(".cancel");
      cancelEl.addEventListener("click", () => {
        dialog.close();
      });
    }
  }
  async function createUser() {
    const resp = await fetch("https://hvdata.gisadan.dev/users", {
      method: "POST"
    });
    if (resp.status !== 200) {
      throw new Error(String(resp.status) + " " + resp.statusText);
    }
    return await resp.json();
  }
  async function updateUser(user) {
    return await fetch("https://hvdata.gisadan.dev/users", {
      method: "PATCH",
      headers: {
        "Content-Type": "application/json"
      },
      body: JSON.stringify(user)
    });
  }
  async function deleteUser(opts) {
    return await fetch("https://hvdata.gisadan.dev/users", {
      method: "DELETE",
      headers: {
        "Content-Type": "application/json"
      },
      body: JSON.stringify({
        id: opts.id,
        key: opts.key
      })
    });
  }
  function registerViewLogsCommand(config) {
    _GM_registerMenuCommand("View My Logs", () => {
      window.open(
        `https://hvdata.gisadan.dev/logs?id_user=${config.activeUserId}`,
        "_blank",
        "noopener,noreferrer"
      );
    });
    _GM_registerMenuCommand("View Public Logs", () => {
      window.open(
        `https://hvdata.gisadan.dev/logs/`,
        "_blank",
        "noopener,noreferrer"
      );
    });
  }
  function monitorJpxLog(config) {
    const abort = new AbortController();
    let didUpload = false;
    const monitor = new Promise((resolve) => {
      const obs = new MutationObserver(async (_, obs2) => {
        const logDownloadEl = qa(
          document,
          "a[download]"
        ).filter((el) => !!/log/i.test(el.textContent))[0];
        const logHref = logDownloadEl == null ? void 0 : logDownloadEl.href;
        if (!logHref) {
          return;
        }
        if (didUpload) {
          return;
        } else {
          didUpload = true;
        }
        const logResp = await fetch(logHref);
        const lines = await logResp.json();
        const sorted = [];
        let buffer = [];
        const flushBuffer = () => {
          sorted.push(...buffer.reverse());
          buffer = [];
        };
        for (const ln of lines) {
          if (ln.startsWith("-----") || ln.startsWith("+++++")) {
            flushBuffer();
          } else {
            buffer.push(ln);
          }
        }
        flushBuffer();
        const user = config.users.find((u) => u.id === config.activeUserId);
        const body = JSON.stringify(
          {
            log: sorted.join("\n"),
            id_user: user.id,
            key_user: user.key,
            publish_at_dawn: config.publish_at_dawn,
            hide_user: config.hide_user
          },
          null,
          2
        );
        const bodyCompressed = await new Response(
          new Blob([body]).stream().pipeThrough(new CompressionStream("gzip"))
        ).blob();
        const resp = await fetch("https://hvdata.gisadan.dev/battle_logs", {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "Content-Encoding": "gzip"
          },
          body: bodyCompressed,
          signal: abort.signal
        });
        if (!resp.ok) {
          console.error("Upload of log to HvData failed!");
          resolve(null);
        } else {
          const data = await resp.json();
          setTimeout(() => {
            const logDownloadEl2 = qa(
              document,
              "a[download]"
            ).filter((el) => !!/log/i.test(el.textContent))[0];
            const viewLogEl = document.createElement("a");
            logDownloadEl2.insertAdjacentElement("afterend", viewLogEl);
            viewLogEl.textContent = "View Uploaded Log";
            viewLogEl.href = `https://hvdata.gisadan.dev/logs/${data["id"]}`;
            viewLogEl.style = "font-size: 200%; display: block; text-align: left;";
            viewLogEl.target = "_blank";
          }, 500);
          resolve(data);
        }
        obs2.disconnect();
      });
      obs.observe(document.body, {
        childList: true,
        subtree: true
      });
      abort.signal.onabort = () => {
        obs.disconnect();
        resolve(null);
      };
    });
    return [monitor, () => abort.abort()];
  }
  async function main() {
    const config = loadConfig();
    if (config.users.length === 0) {
      const user = await createUser();
      config.users.push(user);
      config.activeUserId = user.id;
      saveConfig(config);
    }
    console.log("Loaded config", config);
    const shadowContainer = document.createElement("div");
    document.body.appendChild(shadowContainer);
    const shadow = shadowContainer.attachShadow({ mode: "open" });
    registerSettingsCommand(config, shadow);
    registerViewLogsCommand(config);
    monitorJpxLog(config);
  }
  main();

})();