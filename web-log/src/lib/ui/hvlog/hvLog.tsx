import { CompleteLog } from "@/lib/logDb/schema"
import { summarizeFinances } from "@/lib/stats/dropStats"
import "@/lib/ui/global.css"
import { RootComponent } from "@/lib/utils/userscriptUtils"
import { v91 } from "@/lib/v91/v91"
import { StrictMode } from "react"
import { LogDetailsPane } from "./logDetailsPane"
import { IndexMap } from "@/lib/stats/indexMap"
import { humanizeBattleType } from "@/lib/stats/metaStats"
import { AllSummaryStats } from "@/lib/summary"

// @fixme: insufficient spirit
// @fixme: damage taken
//    enemy cast rate
// @fixme: log list
//    filter
//    pagination
//    search
// @todo: mob leaderboard
//    appearance (per million)
//    survival rate
//    damage
//    cast rate
//    attack rate
// @fixme: item world

// @todo: income per round
// @todo: spell availability
// @todo: per round / avgs (config?)
// @todo: effect blame
// @todo: monsters killed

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
