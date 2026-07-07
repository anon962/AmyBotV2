import { GM_registerMenuCommand } from "vite-plugin-monkey/dist/client"
import { LogDb } from "../logDb/logDb"
import { ExportDialog } from "../ui/exportDialog/exportDialog"
import { ImportDialog } from "../ui/importDialog/importDialog"
import { mountReact } from "../utils/userscriptUtils"
import { App } from "./app"

export function registerLogExport(app: App) {
    GM_registerMenuCommand(
        "Export Logs",
        () => openDialog(app, "export"),
        {
            id: "export_logs",
        }
    )

    GM_registerMenuCommand(
        "Import Logs",
        () => openDialog(app, "import"),
        {
            id: "import_logs",
        }
    )
}

async function openDialog(app: App, type: "import" | "export") {
    const oldEl = document.querySelector("#hvlog_import_export")
    if (oldEl !== null) {
        oldEl.dispatchEvent(new CustomEvent("unmountme"))
    }

    const rootEl = document.createElement("div")
    rootEl.id = "hvlog_import_export"
    document.body.appendChild(rootEl)

    const component = type === "export" ? ExportDialog : ImportDialog
    mountReact(
        component,
        {
            app,
            persistentDb: new LogDb({ world: "persistent" }),
            isekaiDb: new LogDb({ world: "isekai" }),
        },
        { targetEl: rootEl }
    )
}
