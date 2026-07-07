import "@/lib/ui/global.css"
import { RootComponent } from "@/lib/utils/userscriptUtils"
import { StrictMode } from "react"
import { LogDetailsPane } from "./logDetailsPane"
import { LogStatsProvider } from "./logStatsContext"
import { SummaryDbProvider } from "./summaryDbContext"

export const HvLog: RootComponent = ({}) => {
    return (
        <StrictMode>
            <SummaryDbProvider>
                <LogStatsProvider>
                    <HvLogInner />
                </LogStatsProvider>
            </SummaryDbProvider>
        </StrictMode>
    )
}

function HvLogInner() {
    return (
        <div className="max-w-[60rem] mx-auto">
            <LogDetailsPane log={window.web_log} />
        </div>
    )
}
