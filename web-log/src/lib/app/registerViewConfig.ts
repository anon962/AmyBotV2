import { GM_registerMenuCommand } from "vite-plugin-monkey/dist/client"
import {
    calcStorageStrategy,
    openHvLogTab,
} from "../utils/userscriptUtils"
import { App } from "./app"

export function registerViewConfig(app: App) {
    const { redirectTo } = calcStorageStrategy(app.config)

    GM_registerMenuCommand(
        "Settings",
        () => openHvLogTab((redirectTo ?? "") + "/hvlog/config"),
        {
            id: "view_settings",
            title: "/hvlog/config",
        }
    )
}
