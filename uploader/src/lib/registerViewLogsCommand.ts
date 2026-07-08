import { GM_registerMenuCommand } from "vite-plugin-monkey/dist/client"
import { Config } from "./config"

export function registerViewLogsCommand(config: Config) {
    GM_registerMenuCommand("View My Logs", () => {
        window.open(
            `https://hvdata.gisadan.dev/logs?id_user=${config.activeUserId}`,
            "_blank",
            "noopener,noreferrer",
        )
    })

    GM_registerMenuCommand("View Public Logs", () => {
        window.open(
            `https://hvdata.gisadan.dev/logs/`,
            "_blank",
            "noopener,noreferrer",
        )
    })
}
