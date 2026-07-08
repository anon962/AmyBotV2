import { Config } from "./config"
import { qa } from "./utils"

export function monitorJpxLog(config: Config) {
    const abort = new AbortController()

    const resp = new Promise((resolve) => {
        const obs = new MutationObserver(async () => {
            const logHref = qa<HTMLAnchorElement>(
                document,
                "a[download]",
            ).filter((el) => !!/log/i.test(el.textContent))[0]?.href
            if (!logHref) {
                return
            }

            const logResp = await fetch(logHref)
            const lines: string[] = await logResp.json()

            const sorted: string[] = []
            let buffer: string[] = []
            const flushBuffer = () => {
                sorted.push(...buffer.reverse())
                buffer = []
            }
            for (const ln of lines) {
                if (ln.startsWith("-----") || ln.startsWith("+++++")) {
                    flushBuffer()
                } else {
                    buffer.push(ln)
                }
            }
            flushBuffer()

            const resp = await fetch("https://hvdata.gisadan.dev/battle_logs", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                },
                body: JSON.stringify(
                    {
                        log: sorted.join("\n"),
                        id_user: "test",
                        key_user: "123",
                        publish_at_dawn: config.publish_at_dawn,
                        hide_user: config.hide_user,
                    },
                    null,
                    2,
                ),
                signal: abort.signal,
            })

            resolve(resp)
        })

        obs.observe(document.body, {
            childList: true,
            subtree: true,
        })

        abort.signal.onabort = () => {
            obs.disconnect()
            resolve(null)
        }
    })

    return [resp, () => abort.abort()]
}
