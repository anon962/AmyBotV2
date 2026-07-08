import { loadConfig, saveConfig } from "./lib/config"
import {
    createUser,
    registerSettingsCommand,
} from "./lib/registerSettingsCommand"
import { registerViewLogsCommand } from "./lib/registerViewLogsCommand"
import { monitorJpxLog } from "./lib/upload"

async function main() {
    const config = loadConfig()
    if (config.users.length === 0) {
        const user = await createUser()
        config.users.push(user)
        config.activeUserId = user.id
        saveConfig(config)
    }
    console.log("Loaded config", config)

    const shadowContainer = document.createElement("div")
    document.body.appendChild(shadowContainer)
    const shadow = shadowContainer.attachShadow({ mode: "open" })

    registerSettingsCommand(config, shadow)
    registerViewLogsCommand(config)
    monitorJpxLog(config)
}

main()
