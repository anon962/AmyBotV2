import { CompleteLog } from "./lib/logDb/schema.ts"
import { HvLog } from "./lib/ui/hvlog/hvLog.tsx"
import { mountReact } from "./lib/utils/userscriptUtils.ts"

async function main() {
    await mountReact(HvLog, {})
}

declare global {
    interface Window {
        apiLog: {
            name: string | null
            created_at: string
            parsed: {
                meta: {
                    type: string
                    type_alias: string | null
                }
                events: any[]
            }
        }
        prices: Record<string, number>
    }
}

main()
