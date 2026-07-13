import { CompleteLog } from "@/lib/logDb/schema"
import { summarizeFinances } from "@/lib/stats/dropStats"
import "@/lib/ui/global.css"
import { RootComponent } from "@/lib/utils/userscriptUtils"
import { v91 } from "@/lib/v91/v91"
import { StrictMode } from "react"
import { LogDetailsPane } from "./logDetailsPane"
import { IndexMap } from "@/lib/stats/indexMap"
import { humanizeBattleType } from "@/lib/stats/summaryStats"
import { AllSummaryStats } from "@/lib/summary"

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
// @todo: mob leaderboard
//        appearance (per million)
//        survival rate
//        damage
//        cast rate
//        attack rate
// @todo: effect blame
// @todo: spell availability
// @todo: damage taken
// @todo: turns per round
// @todo: normalize casts to per round
// @todo: insufficient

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

    const s = v91.summarize(log)
    const stats: AllSummaryStats = {
        ...s,
        finances: summarizeFinances(s.meta, s.drops, s.usage, prices),
        indexMap: new IndexMap(
            s.meta.turnIndices,
            s.meta.roundIndices,
            s.meta.eventCount,
        ),
    }

    const d = new Date(window.apiLog.created_at)
    const zfill = (x: number, n = 2) => x.toString().padStart(n, "0")
    const title = `${humanizeBattleType(s.meta!)} - ${window.apiLog.name || "(anonymous)"} - ${d.getFullYear()}-${zfill(d.getMonth())}-${zfill(d.getDate())} ${zfill(d.getHours())}:${zfill(d.getMinutes())}`

    return (
        <div className="w-full h-full flex flex-col overflow-hidden gap-4 p-4 pb-8">
            <div className="flex justify-between gap-4">
                <a href="/logs/" className="max-w-1/4">
                    Back
                </a>

                <span className="font-bold">{title}</span>

                <span></span>
            </div>

            <div className="w-full max-w-[60rem] h-full mx-auto">
                <LogDetailsPane
                    log={log}
                    prices={window.prices}
                    stats={stats}
                />
            </div>
        </div>
    )
}
