import { sort } from "radash"
import { LogDb } from "../logDb/logDb"
import { LogEntry } from "../logDb/schema"
import { parseLine } from "../parsers"
import {
    readLocation,
    sleepWithRegistration,
} from "../utils/userscriptUtils"

export class BattleLogger {
    constructor(
        public db: LogDb,
        public useCrossDomainStorage: boolean
    ) {}

    public async attach(shouldFlush: boolean): Promise<void> {
        switch (readLocation()) {
            case "battle":
                while (true) {
                    await this.initialLogScan()
                    await this.watchLog()
                }
            case "oob":
                await this.db.markOutOfBattle()
                if (shouldFlush) await this.db.flushLiveLogs()
                return
            default:
                return
        }
    }

    private async initialLogScan(): Promise<void> {
        const logEl = document.querySelector("#textlog > tbody")!

        // Newest to oldest (top to bottom)
        const entries = [...logEl.children]
            .map((el) => el.textContent!)
            .map((text) => this.parseLogText(text))

        // Add new entries
        console.debug("Resuming log")
        await this.db.appendToLiveLog(
            entries.reverse(),
            true,
            this.useCrossDomainStorage
        )
    }

    private async watchLog(): Promise<void> {
        const logEl = document.querySelector("#textlog > tbody")!

        const newTurns: string[][] = []
        const observer = new MutationObserver((records) => {
            const lines = sort(
                records.flatMap(
                    (r) => [...r.addedNodes] as HTMLElement[]
                ),
                (el) => el.offsetTop,
                true
            )
                .map((el) => el.textContent!)
                .filter((text) => text.length > 0)
            newTurns.push(lines)
        })
        observer.observe(logEl, {
            childList: true,
            attributes: false,
            characterData: false,
        })

        let isActive = true
        const onSoftRefresh = () => {
            console.debug("Recreating observer")
            isActive = false
            observer.disconnect()
            document.removeEventListener(
                "DOMContentLoaded",
                onSoftRefresh
            )
        }
        document.addEventListener("DOMContentLoaded", onSoftRefresh)

        while (isActive) {
            const newTurnsParsed: LogEntry[][] = []
            while (newTurns.length) {
                const turns = newTurns.shift()!
                const entries = []
                for (const text of turns) {
                    const entry = this.parseLogText(text)
                    entries.push(entry)
                }
                newTurnsParsed.push(entries)
            }

            for (const turn of newTurnsParsed) {
                await this.db.appendToLiveLog(
                    turn,
                    false,
                    this.useCrossDomainStorage
                )
            }

            await sleepWithRegistration(1)
        }
    }

    private parseLogText(line: string): LogEntry {
        const [event, errors] = parseLine(line)
        return event
            ? { type: "event", event }
            : {
                  type: "error",
                  detail: errors.length
                      ? errors.join("\n")
                      : `No matching parser for ${line}`,
              }
    }
}
