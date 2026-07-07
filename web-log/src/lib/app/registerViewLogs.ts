import { GM_registerMenuCommand } from "vite-plugin-monkey/dist/client"
import {
    calcStorageStrategy,
    openHvLogTab,
} from "../utils/userscriptUtils"
import { App } from "./app"

export function registerViewLogs(app: App) {
    const { preferredDomain } = calcStorageStrategy(app.config)

    GM_registerMenuCommand(
        "Persistent Logs",
        () => openHvLogTab((preferredDomain ?? "") + "/hvlog/logs"),
        {
            id: "persistent_logs",
            title: "/hvlog/logs",
        }
    )

    GM_registerMenuCommand(
        "Isekai Logs",
        () =>
            openHvLogTab(
                (preferredDomain ?? "") + "/isekai/hvlog/logs"
            ),
        {
            id: "isekai_logs",
            title: "/isekai/hvlog/logs",
        }
    )
}
