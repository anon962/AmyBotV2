import { LogEntry } from "./lib/logDb/schema.ts"
import { AllSummaryStats } from "./lib/summary"
import { HvLog } from "./lib/ui/hvlog/hvLog.tsx"
import { mountReact } from "./lib/utils/userscriptUtils.ts"

async function main() {
    await mountReact(HvLog, {})
}

declare global {
    interface Window {
        HV_LOG: {
            apiData?: {
                prices: Record<string, number>
                log: {
                    id: string
                    name: string | null
                    created_at: string
                    parsed: {
                        versionString: string
                        events: LogEntry<any>[]
                    } & Pick<
                        AllSummaryStats,
                        "meta" | "drops" | "usage" | "combat"
                    >
                }
            }
        }
    }
}

main()
