// @ts-ignore
import "@/lib/ui/global.css"
import { humanizeBattleType } from "@/lib/stats/metaStats"
import { useAsync } from "@/lib/utils/miscUtils"
import { readUrl, RootComponent } from "@/lib/utils/userscriptUtils"
import { StrictMode } from "react"
import { LogDetailsPane } from "./logDetailsPane"
import { LOG_SOURCE } from "./logList/logSource"

// @fixme: log list
//    filter
//    pagination
//    search
// @todo: mob leaderboard
//    appearance (per million)
//    survival rate (avg 1.34)
//    damage
//    cast rate
//    attack rate
//    trainer table vs mob table (searchable)
// @fixme: item world
// @fixme: monsters killed
// @fixme: income per round
// @fixme: search endpoint
// @fixme: price endpoint

// @todo: equip drop search
// @todo: global equip drops
// @todo: local nav
// @todo: per round / avgs (config?)
// @todo: effect blame
// @todo: chart utils
// @todo: consistent chart colors
// @todo: profit history

export const HvLog: RootComponent = ({}) => {
    return (
        <StrictMode>
            <LOG_SOURCE.Provider>
                <LogDetailsRoute />
            </LOG_SOURCE.Provider>
        </StrictMode>
    )
}

function Router() {
    const { parts } = readUrl()

    if (parts[0] === "logs") {
        return <LogDetailsRoute />
    }

    return <LogListRoute />
}

function LogListRoute() {
    return <></>
}

function LogDetailsRoute() {
    const apiData = window.HV_LOG.apiData!

    const logSource = LOG_SOURCE.useContext()
    const srcData = useAsync(async () => {
        const log = await logSource.fetchLog(apiData.log.id)
        const stats = await logSource.fetchStats(apiData.log.id)
        // const s = v91.summarize(log)
        // const stats = {
        //     ...s,
        //     finances: summarizeFinances(
        //         s.meta,
        //         s.drops,
        //         s.usage,
        //         apiData.prices,
        //     ),
        //     indexMap: new IndexMap(
        //         s.meta.turnIndices,
        //         s.meta.roundIndices,
        //         s.meta.eventCount,
        //     ),
        // }
        return { log, stats }
    }, null)

    const d = new Date(apiData.log.created_at)
    const zfill = (x: number, n = 2) => x.toString().padStart(n, "0")
    const title = `${humanizeBattleType(apiData.log.parsed.meta!.battleType, apiData.log.parsed.meta!.round?.end ?? null)} - ${apiData.log.name || "(anonymous)"} - ${d.getFullYear()}-${zfill(d.getMonth())}-${zfill(d.getDate())} ${zfill(d.getHours())}:${zfill(d.getMinutes())}`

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
                    log={srcData.data?.log ?? null}
                    prices={apiData.prices}
                    stats={srcData.data?.stats ?? null}
                />
            </div>
        </div>
    )
}
