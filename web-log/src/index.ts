import { CompleteLog } from "./lib/logDb/schema.ts"
import { HvLog } from "./lib/ui/hvlog/hvLog.tsx"
import { mountReact } from "./lib/utils/userscriptUtils.ts"

async function main() {
    await mountReact(HvLog, {})
}

declare global {
    interface Window {
        web_log: CompleteLog
        prices: Record<string, number>
        web_title: string
    }
}

main()
