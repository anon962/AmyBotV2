import path from "path"
import { CompleteLog, LogEntry } from "./lib/logDb/schema"
import { parseLog } from "./lib/parseLog"
import { v91 } from "./lib/v91/v91"
import { createWriteStream } from "fs"
import { fileURLToPath } from "url"

export {}

const write = (x: string) => process.stdout.write(x + "\n")

const __file__ = fileURLToPath(import.meta.url)
const ROOT_DIR = path.dirname(path.dirname(path.dirname(__file__)))
const logFile = path.join(
    // process.cwd(),
    // "web_cli.log",
    ROOT_DIR,
    "data",
    "logs",
    "web_cli.log",
)
const logStream = createWriteStream(logFile, { flags: "a" })

for (const level of ["log", "info", "warn", "debug", "error"] as const) {
    const now = new Date().toISOString()
    console[level] = (...args: unknown[]) => {
        logStream.write(
            `[${level.toUpperCase().padEnd(5)}] [${now}] - ` +
                args
                    .map((x) => {
                        try {
                            return JSON.stringify(x)
                        } catch (e) {
                            return String(x)
                        }
                    })
                    .join(" ") +
                "\n",
        )
    }
}
console.log(
    path.join(
        // process.cwd(),
        ROOT_DIR,
        "data",
        "logs",
        "web_cli.log",
    ),
)

async function main() {
    try {
        while (true) {
            const stdin = await readLine()
            if (!stdin) {
                return
            }

            const cmd = JSON.parse(stdin)
            console.log(cmd["type"])
            switch (cmd.type) {
                case "parse":
                    await _parseLog(cmd)
                    break
                case "stats":
                    await _summarizeLog(cmd)
                    break
                default:
                    console.error(process.argv)
                    throw new Error(`Unknown command ${cmd}`)
            }
        }
    } catch (e) {
        console.error(e)
        throw e
    }
}

async function _parseLog(opts: { logText: string; createdAt?: string }) {
    let createdAtDate: Date | null = null
    if (opts.createdAt) {
        createdAtDate = new Date(opts.createdAt)
    }

    const { entries, versionString } = parseLog(opts.logText, createdAtDate)

    write(
        JSON.stringify({
            entries,
            versionString,
        }),
    )
}

async function _summarizeLog(opts: {
    entries: Array<LogEntry<any>>
    version: string
}) {
    const log: CompleteLog<any> = {
        id: "",
        meta: {
            start: "",
            lastUpdate: "",
            version: 0,
            world: "persistent",
        },
        compressed: false,
        entries: opts.entries,
    }

    const { meta, drops, usage, combat } = v91.summarize(log)
    // const finances =
    //     meta && drops && usage && prices
    //         ? summarizeFinances(meta, drops, usage, prices)
    //         : null
    // const indexMap = meta
    //     ? new IndexMap(meta.turnIndices, meta.roundIndices, meta.eventCount)
    //     : null

    write(
        JSON.stringify({
            meta,
            drops,
            usage,
            combat,
            // finances,
        }),
    )
}

async function readStdIn(): Promise<string> {
    return await new Promise((resolve) => {
        const chunks: Buffer[] = []
        process.stdin.on("data", (c) => {
            chunks.push(c)
        })
        process.stdin.on("end", () => {
            resolve(Buffer.concat(chunks).toString("utf-8"))
        })
    })
}

async function readLine(): Promise<string> {
    let buffer = ""
    return new Promise((resolve) => {
        const onData = (chunk: Buffer) => {
            const idx = chunk.indexOf(10) // '\n'
            if (idx !== -1) {
                cleanup()
                process.stdin.pause()
                buffer += chunk.toString("utf-8")
                const nl = buffer.indexOf("\n")
                resolve(buffer.slice(0, nl))
                buffer = buffer.slice(nl + 1)
            } else {
                buffer += chunk.toString("utf-8")
            }
        }
        const onEnd = () => {
            cleanup()
            resolve(buffer)
        }
        const cleanup = () => {
            process.stdin.off("data", onData)
            process.stdin.off("end", onEnd)
        }
        process.stdin.on("data", onData)
        process.stdin.on("end", onEnd)
        process.stdin.resume()
    })
}

await main()
