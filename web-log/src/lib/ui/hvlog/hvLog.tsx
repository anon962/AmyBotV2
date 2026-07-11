import { CompleteLog } from "@/lib/logDb/schema"
import { summarizeFinances } from "@/lib/stats/dropStats"
import "@/lib/ui/global.css"
import { RootComponent } from "@/lib/utils/userscriptUtils"
import { v91 } from "@/lib/v91/v91"
import { StrictMode } from "react"
import { LogDetailsPane } from "./logDetailsPane"
import { IndexMap } from "@/lib/stats/indexMap"
import { humanizeBattleType } from "@/lib/stats/summaryStats"

// @todo: per round / avgs (config?)
// @todo: new avoidance rate
// @todo: fix spell cast grammar
// @todo: uptime
// @todo: log pagination
// @todo: log search
// @todo: log list filter
// @todo: errors instead of unknown
// @todo: fix parsers
// @todo: enemy cast rate

export const HvLog: RootComponent = ({}) => {
    return (
        <StrictMode>
            <HvLogInner />
        </StrictMode>
    )
}

function HvLogInner() {
    const log: CompleteLog<any> = {
        id: "",
        meta: {
            start: "",
            lastUpdate: "",
            version: 0,
            world: "persistent",
        },
        compressed: false,
        entries: window.apiLog.parsed.events,
    }

    const prices = window.prices

    const meta = log ? v91.summarizeMeta(log) : null
    const drops = log ? v91.summarizeItemDrops(log) : null
    const usage = log ? v91.summarizeItemUsage(log) : null
    const combat = log ? v91.summarizeCombatUsage(log) : null
    const finances =
        meta && drops && usage && prices
            ? summarizeFinances(meta, drops, usage, prices)
            : null
    const indexMap = meta
        ? new IndexMap(meta.turnIndices, meta.roundIndices, meta.eventCount)
        : null

    const d = new Date(window.apiLog.created_at)
    const zfill = (x: number, n = 2) => x.toString().padStart(n, "0")
    const title = `${humanizeBattleType(meta!)} - ${window.apiLog.name || "(anonymous)"} - ${d.getFullYear()}-${zfill(d.getMonth())}-${zfill(d.getDate())} ${zfill(d.getHours())}:${zfill(d.getMinutes())}`

    return (
        <div className="w-full h-full flex flex-col overflow-hidden gap-4 p-4 pb-8">
            <div className="flex justify-between gap-4">
                <a href="/logs" className="max-w-1/4">
                    Back
                </a>

                <span className="font-bold">{title}</span>

                <span></span>
            </div>

            <div className="w-full max-w-[60rem] h-full mx-auto">
                <LogDetailsPane
                    log={log}
                    prices={window.prices}
                    meta={meta}
                    drops={drops}
                    usage={usage}
                    combat={combat}
                    finances={finances}
                    indexMap={indexMap}
                />
            </div>
        </div>
    )
}
