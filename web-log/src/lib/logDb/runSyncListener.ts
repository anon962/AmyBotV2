import { sleep } from "radash"
import { PermissionPrompt } from "../ui/permissionsPrompt/permissionsPrompt"
import { uuidWithFallback } from "../utils/miscUtils"
import { mountReact } from "../utils/userscriptUtils"
import { LogDb } from "./logDb"
import { CompleteLog, HvWorld, LogDbSchema, LogId } from "./schema"

export async function openSyncFrame(): Promise<HTMLIFrameElement> {
    const frameEl = document.createElement("iframe")
    document.body.prepend(frameEl)
    frameEl.style.width = "0"
    frameEl.style.height = "0"

    // // iframe by itself doesn't trigger the "allow mixed content" button in FF
    // // so load a img from http url
    // const imgEl = document.createElement("img")
    // document.body.prepend(imgEl)
    // imgEl.style.height = "0"
    // imgEl.src =
    //     "http://alt.hentaiverse.org/y/character/persona_create_clone_d.png"

    // Set src
    frameEl.src = getTargetOrigin() + "/hvlog/sync"

    // Await iframe load
    let status = { done: false }
    let idx = 0
    while (true) {
        idx += 1
        await sleep(500)

        try {
            sendSyncRequest(frameEl.contentWindow!, "Ping", {}).then(
                () => (status.done = true)
            )

            if (status.done) {
                break
            } else if (idx >= 60) {
                throw new Error()
            }
        } catch (e) {
            console.error(e)
            if (idx >= 60) {
                console.error(
                    `Failed to open sync frame after ${idx} tries`,
                    e
                )
                frameEl.remove()
                throw e
            }
        }
    }

    return frameEl
}

export async function runSyncListener() {
    window.addEventListener("message", async (ev) => {
        const req = ev.data as SyncRequest
        if (!req) return
        console.debug("Got sync request", req, window.location.origin)

        let respData: SyncResponse["data"]
        switch (req.type) {
            case "Ping": {
                respData = {}
                break
            }
            case "ReadLive": {
                respData = await handleReadLive(req.data)
                break
            }
            case "ClearLive": {
                respData = await handleClearLive(req.data)
                break
            }
            case "ReadLogIds": {
                respData = await handleReadLogIds(req.data)
                break
            }
            case "ReadLog": {
                respData = await handleReadLog(req.data)
                break
            }
            case "DeleteLog": {
                respData = await handleDeleteLog(req.data)
                break
            }
            // case "FlushLogs": {
            //     respData = await handleFlushLogs(req.data)
            //     break
            // }
            case "ShowPermissionsUi": {
                respData = await handleShowPermissionsUi(req.data)
                break
            }
            case "CheckPermissions": {
                respData = await handleCheckPermissions(req.data)
                break
            }
        }

        const resp = {
            id: req.id,
            messageType: "response",
            type: req.type,
            data: respData,
        }

        console.debug(
            "Sending sync response",
            resp,
            window.location.origin
        )
        ev.source!.postMessage(resp, {
            targetOrigin: "*",
        })
    })
}

export async function sendSyncRequest<T extends SyncRequest["type"]>(
    target: Window,
    type: T,
    reqData: SReq<T>["data"]
): Promise<SResp<T>["data"]> {
    return new Promise((resolve) => {
        const id = uuidWithFallback()
        const controller = new AbortController()

        window.addEventListener(
            "message",
            (ev) => {
                const resp = ev.data as SResp<T>
                if (!resp || resp.id !== id) {
                    return
                }

                console.debug(
                    "Got sync response",
                    resp,
                    window.location.origin
                )
                // @ts-ignore ???
                resolve(resp.data)

                controller.abort()
            },
            {
                signal: controller.signal,
            }
        )

        const request = {
            id,
            type,
            messageType: "request",
            data: reqData,
        }
        console.debug(
            "Sending sync request",
            request,
            window.location.origin
        )
        target.postMessage(request, "*")
    })
}

function getTargetOrigin() {
    const isAlt = window.location.host.startsWith("alt")
    const otherOrigin = isAlt
        ? "https://hentaiverse.org"
        : "http://alt.hentaiverse.org"
    return otherOrigin
}

const handleReadLive: MsgHandler<"ReadLive"> = async (reqData) => {
    const db = new LogDb({ world: reqData.world })
    return {
        live: await db.readLiveLog(),
    }
}

const handleClearLive: MsgHandler<"ClearLive"> = async (reqData) => {
    const db = new LogDb({ world: reqData.world })
    await db.clearLiveLog()
    return {}
}

const handleReadLogIds: MsgHandler<"ReadLogIds"> = async (
    reqData
) => {
    const db = new LogDb({ world: reqData.world })
    return { ids: await db.getLogIds() }
}

const handleReadLog: MsgHandler<"ReadLog"> = async (reqData) => {
    const db = new LogDb({ world: reqData.world })
    return { log: await db.getLog(reqData.id) }
}

const handleDeleteLog: MsgHandler<"DeleteLog"> = async (reqData) => {
    const db = new LogDb({ world: reqData.world })
    return { log: await db.deleteLogs([reqData.id]) }
}

// const handleFlushLogs: MsgHandler<"FlushLogs"> = async (reqData) => {
//     await new LogDb({ world: "persistent" }).flushLiveLogs()
//     await new LogDb({ world: "isekai" }).flushLiveLogs()
//     return {}
// }

const handleShowPermissionsUi: MsgHandler<
    "ShowPermissionsUi"
> = async (reqData) => {
    const alreadyMounted = !!document.querySelector("#root")
    if (alreadyMounted) {
        return {}
    }

    await mountReact(PermissionPrompt, {})

    return {}
}

const handleCheckPermissions: MsgHandler<"CheckPermissions"> = async (
    reqData
) => {
    return {
        storage: await document.hasStorageAccess(),
    }
}

type SyncRequest = { id: string; messageType: "request" } & (
    | PingRequest
    | ReadLiveRequest
    | ClearLiveRequest
    | ReadLogIdsRequest
    | ReadLogRequest
    | DeleteLogRequest
    | ShowPermissionsUiRequest
    | CheckPermissionsRequest
)
// | FlushLogsRequest
type SReq<T extends string> = Extract<SyncRequest, { type: T }>

type SyncResponse = { id: string; messageType: "response" } & (
    | PingResponse
    | ReadLiveResponse
    | ClearLiveResponse
    | ReadLogIdsResponse
    | ReadLogResponse
    | DeleteLogResponse
    | ShowPermissionsUiResponse
    | CheckPermissionsResponse
)
// | FlushLogsResponse
type SResp<T extends string> = Extract<SyncResponse, { type: T }>

interface PingRequest {
    type: "Ping"
    data: {}
}
interface PingResponse {
    type: "Ping"
    data: {}
}

interface ReadLiveRequest {
    type: "ReadLive"
    data: {
        world: HvWorld
    }
}
interface ReadLiveResponse {
    type: "ReadLive"
    data: {
        live: LogDbSchema["live"]
    }
}

interface ClearLiveRequest {
    type: "ClearLive"
    data: {
        world: HvWorld
    }
}
interface ClearLiveResponse {
    type: "ClearLive"
    data: {}
}

interface ReadLogIdsRequest {
    type: "ReadLogIds"
    data: {
        world: HvWorld
    }
}
interface ReadLogIdsResponse {
    type: "ReadLogIds"
    data: {
        ids: LogId[]
    }
}

interface ReadLogRequest {
    type: "ReadLog"
    data: {
        world: HvWorld
        id: LogId
    }
}
interface ReadLogResponse {
    type: "ReadLog"
    data: {
        log: CompleteLog
    }
}

interface DeleteLogRequest {
    type: "DeleteLog"
    data: {
        world: HvWorld
        id: LogId
    }
}
interface DeleteLogResponse {
    type: "DeleteLog"
    data: {}
}

interface FlushLogsRequest {
    type: "FlushLogs"
    data: {}
}
interface FlushLogsResponse {
    type: "FlushLogs"
    data: {}
}

interface ShowPermissionsUiRequest {
    type: "ShowPermissionsUi"
    data: {}
}
interface ShowPermissionsUiResponse {
    type: "ShowPermissionsUi"
    data: {}
}

interface CheckPermissionsRequest {
    type: "CheckPermissions"
    data: {}
}
interface CheckPermissionsResponse {
    type: "CheckPermissions"
    data: { storage: boolean }
}

type MsgHandler<T extends SyncRequest["type"]> = (
    reqData: Extract<SyncRequest, { type: T }>["data"]
) => Promise<Extract<SyncResponse, { type: T }>["data"]>
