import { LOG_DATA_VERSION } from "@/lib/logDb/logDb"
import { LogDbBackup } from "@/lib/logDb/schema"
import "@/lib/ui/global.css"
import { compressGzip, enumerate } from "@/lib/utils/miscUtils"
import { RootComponent } from "@/lib/utils/userscriptUtils"
import { cluster } from "radash"
import { useEffect, useRef, useState } from "react"
import { AppContextProvider } from "../appContext"
import { DbContextProvider, useDbContext } from "../dbContext"
import { LogContextProvider } from "../hvlog/logContext"
import { XIcon } from "../icons/tailwind"
import { Button } from "../shadcn/button"

export const ExportDialog: RootComponent = ({
    app,
    persistentDb,
    isekaiDb,
}) => {
    return (
        <AppContextProvider app={app}>
            <DbContextProvider
                persistentDb={persistentDb}
                isekaiDb={isekaiDb}
            >
                <LogContextProvider>
                    <ExportDialogInner />
                </LogContextProvider>
            </DbContextProvider>
        </AppContextProvider>
    )
}

function ExportDialogInner() {
    const anchorEl = useRef<HTMLAnchorElement>(null)
    const dialogEl = useRef<HTMLDialogElement>(null)
    const { status, download } = useDownloader()

    useEffect(() => {
        if (anchorEl.current) {
            download(anchorEl.current)
        }
    }, [anchorEl.current])

    function onClose() {
        dialogEl.current?.dispatchEvent(
            new CustomEvent("unmountme", {
                bubbles: true,
                composed: true,
            })
        )
    }

    let statusEl
    switch (status.type) {
        case "idle":
            statusEl = <>Exporting 0 / ??? logs</>
            break
        case "loading":
            statusEl = <>{status.detail}</>
            break
        case "done":
            statusEl = <>Done! Exported {status.count} logs.</>
            break
        case "error":
            statusEl = <>Error. ${status.detail}</>
            break
    }

    return (
        <div
            onClick={() => onClose()}
            className="hvlog-dialog-container"
        >
            <dialog
                onClick={(ev) => ev.stopPropagation()}
                ref={dialogEl}
                open
                className="max-w-[30rem] max-h-[15rem] z-20 flex flex-col items-center justify-center"
            >
                <span className="text-lg font-mono pt-4 text-center">
                    {statusEl}
                </span>

                <Button
                    onClick={() => onClose()}
                    variant="ghost"
                    className="rounded-full cursor-pointer size-12 p-3! absolute top-4 right-4 hover:bg-white/40"
                    type="button"
                >
                    <XIcon className="size-full" />
                </Button>

                <a ref={anchorEl} className="hidden"></a>
            </dialog>
        </div>
    )
}

function useDownloader() {
    const [status, setStatus] = useState<
        | { type: "idle" }
        | { type: "loading"; detail: string }
        | { type: "done"; count: number }
        | { type: "error"; detail: string }
    >({
        type: "idle",
    })

    const { persistentDb, isekaiDb } = useDbContext()

    const now = new Date().toISOString()

    async function download(
        backup: LogDbBackup,
        anchorEl: HTMLAnchorElement,
        partIndex: number,
        numParts: number
    ) {
        const asStr = backup.map((x) => JSON.stringify(x)).join("\n")
        const asCompressed = await compressGzip(asStr)
        const asBlob = new Blob(asCompressed, {
            type: "application/octet-stream",
        })

        anchorEl.href = URL.createObjectURL(asBlob)

        const dbVersion = LOG_DATA_VERSION.toString().padStart(4, "0")
        const part = (partIndex + 1).toString().padStart(2, "0")
        const total = numParts.toString().padStart(2, "0")
        anchorEl.download = `hvlog_${now}_${dbVersion}_part${part}_of${total}.jsonl.gz`

        anchorEl.click()
    }

    async function exportLogs(anchorEl: HTMLAnchorElement) {
        setStatus({
            type: "loading",
            detail: "🪵 Gathering logs ... 🪵",
        })

        const targets = []
        for (const id of await persistentDb.getLogIds()) {
            targets.push({ type: "persistent" as const, id })
        }
        for (const id of await isekaiDb.getLogIds()) {
            targets.push({ type: "isekai" as const, id })
        }

        const BATCH_SIZE = 100
        const batches = cluster(targets, BATCH_SIZE)

        for (const [idx, batch] of enumerate(batches)) {
            const start = idx * BATCH_SIZE + 1
            const end = start + batch.length - 1

            setStatus({
                type: "loading",
                detail: `Exporting logs #${start} - #${end} of ${targets.length} ...`,
            })

            const backup = []
            for (const { id, type } of batch) {
                const db =
                    type === "persistent" ? persistentDb : isekaiDb
                backup.push(await db.getLog(id))
            }

            download(backup, anchorEl, idx, batches.length)
        }

        return targets.length
    }

    return {
        status,
        download: async (anchorEl: HTMLAnchorElement) => {
            if (status.type !== "idle") {
                return
            }

            const total = await exportLogs(anchorEl)

            setStatus({
                type: "done",
                count: total,
            })
        },
    }
}
