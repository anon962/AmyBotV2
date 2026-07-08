import { GM_registerMenuCommand } from "vite-plugin-monkey/dist/client"
import { openDialog } from "./dialog"
import settingsFormTemplate from "./settingsForm.html?raw"
import { qa, renderHTML, throwOnStatus } from "./utils"
import { Config, saveConfig } from "./config"

export async function registerSettingsCommand(
    config: Config,
    shadow: ShadowRoot,
) {
    GM_registerMenuCommand("Settings", () => {
        open()
    })

    function open() {
        const update: Config = JSON.parse(JSON.stringify(config))

        const { dialog } = openDialog(shadow, (dialog) => {
            if (JSON.stringify(update) === JSON.stringify(config)) {
                dialog.close()
            }
        })
        dialog.appendChild(renderHTML(settingsFormTemplate))

        // Save on close
        const usersToDelete: User[] = []
        dialog.addEventListener("close", async () => {
            if (dialog.returnValue !== undefined) {
                for (const user of usersToDelete) {
                    deleteUser(user)
                }

                for (const user of update.users) {
                    const oldUser = config.users.find((u) => u.id === user.id)
                    if (!oldUser) continue
                    if (oldUser.name === user.name) continue

                    await updateUser(user)
                }

                Object.assign(config, update)
                saveConfig(config)
            } else {
                for (const user of update.users) {
                    if (!config.users.some((u) => u.id === user.id)) {
                        deleteUser(user)
                    }
                }
            }

            dialog.remove()
        })

        // Checkboxes
        for (const el of qa<HTMLElement>(dialog, ".label-container")) {
            const inputEl = el.querySelector("input")!

            el.onclick = (ev) => {
                const target = ev.target as HTMLElement
                if (target === inputEl) {
                    return
                }

                inputEl.checked = !inputEl.checked
            }
        }

        const publishAtDawnEl =
            dialog.querySelector<HTMLInputElement>(".delay-dawn input")!
        publishAtDawnEl.onchange = () => {
            update.publish_at_dawn = publishAtDawnEl.checked
        }

        const hideNameEl =
            dialog.querySelector<HTMLInputElement>(".hide-name input")!
        hideNameEl.onchange = () => {
            update.hide_user = hideNameEl.checked
        }

        // User list
        const usersListEl = dialog.querySelector(".users .list")!
        const userRowTemplate = usersListEl.querySelector(".user-row.template")!
        const userRows: any[] = []

        const renderUser = (user: User) => {
            const rowEl = userRowTemplate.cloneNode(true) as HTMLElement
            rowEl.style.display = "contents"

            const [nameEl, idEl, keyEl, activeEl, deleteEl] = [
                ...rowEl.children,
            ] as [
                HTMLInputElement,
                HTMLInputElement,
                HTMLInputElement,
                HTMLInputElement,
                HTMLButtonElement,
            ]
            nameEl.value = user.name
            idEl.value = user.id
            keyEl.value = user.key

            nameEl.oninput = () => {
                user.name = nameEl.value.trim()
            }
            nameEl.onkeydown =
                nameEl.onkeyup =
                nameEl.onkeypress =
                    (ev) => {
                        ev.stopImmediatePropagation()
                    }

            activeEl.onchange = () => {
                update.activeUserId = user.id
                renderActiveUserRadio()
            }

            deleteEl.onclick = () => {
                const idx = update.users.findIndex((u) => u.id === user.id)
                const deletedUser = update.users.splice(idx, 1)[0]
                userRows.splice(idx, 1)
                rowEl.remove()

                usersToDelete.push(deletedUser)

                if (deletedUser.id === update.activeUserId) {
                    update.activeUserId = update.users[0].id
                }

                renderActiveUserRadio()
                renderDeleteUserButton()
            }

            usersListEl.appendChild(rowEl)
            userRows.push({
                user,
                rowEl,
                nameEl,
                activeEl,
                deleteEl,
            })
        }

        const renderActiveUserRadio = () => {
            for (const row of userRows) {
                row.activeEl.checked = row.user.id === update.activeUserId
            }
        }

        const renderDeleteUserButton = () => {
            for (const row of userRows) {
                ;(row.deleteEl as HTMLButtonElement).disabled =
                    userRows.length === 1
            }
        }

        for (const user of update.users) {
            renderUser(user)
        }
        renderActiveUserRadio()
        renderDeleteUserButton()

        const addUserEl = dialog.querySelector(
            "button.add-user",
        ) as HTMLButtonElement
        addUserEl.onclick = async () => {
            const user = await createUser()
            update.users.push(user)
            renderUser(user)
            renderDeleteUserButton()
        }

        // Save and cancel buttons
        const saveEl = dialog.querySelector(".save")!
        saveEl.addEventListener("click", () => {
            dialog.close("save")
        })
        const cancelEl = dialog.querySelector(".cancel")!
        cancelEl.addEventListener("click", () => {
            dialog.close()
        })
    }
}

export interface User {
    id: string
    key: string
    name: string
}

export async function createUser(): Promise<User> {
    const resp = await fetch("https://hvdata.gisadan.dev/users", {
        method: "POST",
    })

    if (resp.status !== 200) {
        throw new Error(String(resp.status) + " " + resp.statusText)
    }

    return await resp.json()
}

export async function updateUser(user: User) {
    return await fetch("https://hvdata.gisadan.dev/users", {
        method: "PATCH",
        headers: {
            "Content-Type": "application/json",
        },
        body: JSON.stringify(user),
    })
}

export async function deleteUser(opts: Pick<User, "id" | "key">) {
    return await fetch("https://hvdata.gisadan.dev/users", {
        method: "DELETE",
        headers: {
            "Content-Type": "application/json",
        },
        body: JSON.stringify({
            id: opts.id,
            key: opts.key,
        }),
    })
}
