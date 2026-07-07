import {
    openSyncFrame,
    sendSyncRequest,
} from "@/lib/logDb/runSyncListener"
import "@/lib/ui/global.css"
import { cn } from "@/lib/utils/shadcnUtils"
import React, { useState } from "react"
import { Button } from "../shadcn/button"

/**
 * FF, alt w/ main iframe || works as normal
 * FF, main w/ alt iframe || error, mixed content
 * Chrome                 || no storage access (partitioned, not overridable bc mixed content)
 *
 * So if we only allow first case, don't need this component
 */

export const PermissionPrompt: React.FC = () => {
    const [didPrompt, setDidPrompt] = useState(false)

    function onClick() {
        // @ts-ignore
        document.requestStorageAccess({
            indexedDB: true,
        })

        setDidPrompt(true)
    }

    return (
        <React.StrictMode>
            <div className="flex flex-col gap-2 p-2">
                <span>Please grant storage permissions</span>

                <Button
                    onClick={onClick}
                    className={cn(
                        "p-4 w-max",
                        didPrompt ? "" : "cursor-pointer"
                    )}
                    disabled={didPrompt}
                >
                    Grant Permissions
                </Button>

                <p>
                    Without this permission, only battles on the alt
                    site (http://alt.hentaiverse.org) will be
                    displayed. Battles from the main site
                    (https://hentaiverse.org) will not be displayed.
                </p>
            </div>
        </React.StrictMode>
    )
}

async function initSyncFrame() {
    let syncFrame
    try {
        syncFrame = await openSyncFrame()
    } catch (e) {
        alert(
            "Unable to load logs from http://alt.hentaiverse.org\n. If using Firefox, please try allowing mixed-content in site settings\nhttps://support.mozilla.org/en-US/kb/mixed-content-blocking-firefox#w_unblock-mixed-content"
        )
        throw e
    }

    // Await storage perms
    let hasUi = false
    while (true) {
        const { storage } = await sendSyncRequest(
            syncFrame.contentWindow!,
            "CheckPermissions",
            {}
        )
        if (storage) {
            break
        }

        if (!hasUi) {
            hasUi = true

            syncFrame.style.width = "100%"
            syncFrame.style.height = "auto"
            sendSyncRequest(
                syncFrame.contentWindow!,
                "ShowPermissionsUi",
                {}
            )
        }

        await sleep(500)
    }

    return syncFrame
}
