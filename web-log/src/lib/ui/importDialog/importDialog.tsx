import { LOG_DATA_VERSION } from "@/lib/logDb/logDb"
import { migrateCompleteLogs } from "@/lib/logDb/migrateLogs"
import { DbLog, LogDbBackup } from "@/lib/logDb/schema"
import "@/lib/ui/global.css"
import { enumerate } from "@/lib/utils/miscUtils"
import { RootComponent } from "@/lib/utils/userscriptUtils"
import { last, sleep } from "radash"
import { FormEvent, ReactNode, useRef, useState } from "react"
import { AppContextProvider } from "../appContext"
import { DbContextProvider, useDbContext } from "../dbContext"
import { LogContextProvider } from "../hvlog/logContext"
import { XIcon } from "../icons/tailwind"
import { Button } from "../shadcn/button"

export const ImportDialog: RootComponent = ({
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
                    <ImportDialogInner />
                </LogContextProvider>
            </DbContextProvider>
        </AppContextProvider>
    )
}

function ImportDialogInner() {
    const dialogEl = useRef<HTMLDialogElement>(null)

    const [files, setFiles] = useState<File[]>([])

    const { status, upload } = useImporter()

    let statusEl = <span></span>
    switch (status.type) {
        case "loading":
            statusEl = <span>{status.detail}</span>
            break
        case "error":
            statusEl = (
                <span className="text-red-500">{status.detail}</span>
            )
            break
        case "result":
            statusEl = (
                <span>
                    Done! Imported {status.count} logs.
                    <br />
                    Please refresh the page if any logs are missing.
                </span>
            )
            break
        default:
            statusEl = <span></span>
            break
    }

    function onClose() {
        dialogEl.current?.dispatchEvent(
            new CustomEvent("unmountme", {
                bubbles: true,
                composed: true,
            })
        )
    }

    function onSubmit(ev: FormEvent) {
        ev.preventDefault()

        if (!files) {
            return
        }

        upload(files)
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
                className="max-w-[30rem] min-w-max h-max! z-20 flex flex-col items-center justify-center"
            >
                <form
                    onSubmit={(ev) => onSubmit(ev)}
                    className="size-full text-base flex flex-col"
                >
                    {/* Title */}
                    <div className="flex h-16 justify-between items-center border-b border-black pl-8! pr-4! bg-gray-400 text-gray-100">
                        <span className="font-bold text-xl">
                            Import Backup
                        </span>

                        <Button
                            onClick={() => onClose()}
                            variant="ghost"
                            className="rounded-full cursor-pointer size-12 p-3! hover:bg-white/20 hover:text-inherit"
                            type="button"
                        >
                            <XIcon className="size-full" />
                        </Button>
                    </div>

                    {/* Body */}
                    <div className="px-4! pb-6! flex flex-col items-center">
                        <span className="text-red-700 py-4!">
                            This will replace all logs!{" "}
                            <span className="font-bold">
                                Export a backup first!
                            </span>
                        </span>

                        <div className="flex flex-col gap-1 items-center justify-center w-full">
                            <input
                                onChange={(ev) =>
                                    setFiles([
                                        ...(ev.target.files ?? []),
                                    ])
                                }
                                accept=".gz"
                                type="file"
                                multiple
                                className="rounded-sm cursor-pointer"
                                style={{
                                    border: "1.5px solid rgba(0,0,0,50%)",
                                    backgroundColor:
                                        "rgba(0,0,0,10%)",
                                }}
                                disabled={status.type === "loading"}
                            />
                        </div>
                    </div>

                    {/* Actions */}
                    <div className="w-full flex justify-between items-center p-4! border-t border-black">
                        {statusEl}

                        <Button
                            className="cursor-pointer h-auto font-semibold bg-blue-500 hover:bg-blue-600 text-white px-6"
                            disabled={
                                files === null ||
                                status.type === "loading"
                            }
                        >
                            Import
                        </Button>
                    </div>
                </form>
            </dialog>
        </div>
    )
}

function useImporter() {
    const [status, setStatus] = useState<
        | { type: "idle" }
        | { type: "loading"; detail: ReactNode }
        | { type: "error"; detail: ReactNode }
        | { type: "result"; count: number }
    >({
        type: "idle",
    })

    const { persistentDb, isekaiDb } = useDbContext()

    async function upload(files: File[]) {
        if (status.type === "loading") {
            return
        }
        setStatus({
            type: "loading",
            detail: "",
        })

        const toDelete = {
            persistent: new Set(await persistentDb.getLogIds()),
            isekai: new Set(await isekaiDb.getLogIds()),
        }

        let logCount = 0
        let fileIdx
        for (fileIdx = 0; fileIdx < files.length; fileIdx++) {
            const file = files[fileIdx]

            let backup
            try {
                setStatus({
                    type: "loading",
                    detail: `Reading file ${fileIdx + 1} / ${
                        files.length
                    } ...`,
                })
                backup = await readFile(file)
            } catch (e) {
                console.error(e)
                setStatus({
                    type: "error",
                    detail: "Failed to read file",
                })
                return
            }

            try {
                // Old indexed db backups (v3 and earlier) had global version as first line
                // @todo: Remove support for old backups eventually
                const versionOverride = (backup[0] as any)?.version
                const isOldBackup = !!versionOverride

                let xs
                if (isOldBackup) {
                    xs = backup.slice(1)
                } else {
                    xs = backup
                }

                const toPush = {
                    persistent: [] as DbLog[],
                    isekai: [] as DbLog[],
                }
                for (let [logIdx, x] of enumerate(xs)) {
                    setStatus({
                        type: "loading",
                        detail: `Importing file ${fileIdx + 1} / ${
                            files.length
                        }, log ${logIdx + 1} / ${xs.length} ...`,
                    })
                    await sleep(1)

                    let log, version, world
                    if (isOldBackup) {
                        version = versionOverride
                        log = (x as any).log
                        world = (x as any).type
                    } else {
                        version = x.meta.version
                        log = x
                        world = x.meta.world
                    }

                    let v = version
                    while (v < LOG_DATA_VERSION) {
                        ;[log] = await migrateCompleteLogs([log], v, {
                            world,
                        })
                        v += 1
                    }

                    const key =
                        world === "persistent"
                            ? ("persistent" as const)
                            : ("isekai" as const)

                    toPush[key].push(log)
                    toDelete[key].delete(log.id)
                }

                await persistentDb.putAllLogs(toPush.persistent)
                await isekaiDb.putAllLogs(toPush.isekai)
                logCount +=
                    toPush.persistent.length + toPush.isekai.length
            } catch (e) {
                console.error(e)
                setStatus({
                    type: "error",
                    detail: "Failed to import logs.",
                })
                return
            }
        }

        try {
            setStatus({
                type: "loading",
                detail: "Deleting old logs ...",
            })
            await sleep(1)

            await persistentDb.deleteLogs([
                ...toDelete.persistent.values(),
            ])
            await isekaiDb.deleteLogs([...toDelete.isekai.values()])
        } catch (e) {
            console.error(e)
            setStatus({
                type: "error",
                detail: "Failed to delete old logs.",
            })
            return
        }

        setStatus({
            type: "result",
            count: logCount,
        })
    }

    async function readFile(file: File): Promise<LogDbBackup> {
        const fr = new FileReader()
        const frPromise: Promise<ArrayBuffer> = new Promise(
            (resolve, reject) => {
                fr.onload = () => resolve(fr.result as any)
                fr.onerror = () => reject(fr.error)
            }
        )
        fr.readAsArrayBuffer(file)

        const asCompressedBytes = await frPromise
        const asStream = new ReadableStream({
            start(controller) {
                controller.enqueue(asCompressedBytes)
                controller.close()
            },
        })
            .pipeThrough(new DecompressionStream("gzip"))
            .getReader()

        let lines = []
        let buffer = ""
        const textDecoder = new TextDecoder()
        while (true) {
            const { done, value } = (await asStream.read()) as {
                done: boolean
                value: Uint8Array
            }

            if (done) {
                break
            }

            buffer += textDecoder.decode(value)

            const parts = buffer.split("\n")
            for (let idx = 0; idx < parts.length - 1; idx++) {
                lines.push(JSON.parse(parts[idx]))
            }

            buffer = last(parts)!
        }

        if (buffer.length) {
            lines.push(JSON.parse(buffer))
        }

        return lines as LogDbBackup
    }

    return {
        status,
        upload(files: File[]) {
            upload(files)
        },
    }
}
