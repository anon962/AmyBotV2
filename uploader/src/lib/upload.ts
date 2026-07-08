import { Config } from "./config"
import { qa } from "./utils"

export function monitorJpxLog(config: Config) {
    const abort = new AbortController()

    let didUpload = false

    const monitor = new Promise((resolve) => {
        const obs = new MutationObserver(async (_, obs) => {
            const logDownloadEl = qa<HTMLAnchorElement>(
                document,
                "a[download]",
            ).filter((el) => !!/log/i.test(el.textContent))[0]
            const logHref = logDownloadEl?.href
            if (!logHref) {
                return
            }

            if (didUpload) {
                return
            } else {
                didUpload = true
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

            const user = config.users.find((u) => u.id === config.activeUserId)!

            const resp = await fetch("https://hvdata.gisadan.dev/battle_logs", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                },
                body: JSON.stringify(
                    {
                        log: sorted.join("\n"),
                        id_user: user.id,
                        key_user: user.key,
                        publish_at_dawn: config.publish_at_dawn,
                        hide_user: config.hide_user,
                    },
                    null,
                    2,
                ),
                signal: abort.signal,
            })

            if (!resp.ok) {
                alert("Upload of log to HvData failed!")
                resolve(null)
            } else {
                const data = await resp.json()

                const viewLogEl = document.createElement("a")
                logDownloadEl.insertAdjacentElement("afterend", viewLogEl)
                viewLogEl.textContent = "View Uploaded Log"
                viewLogEl.href = `https://hvdata.gisadan.dev/logs/${data["id"]}`
                viewLogEl.style =
                    "font-size: 200%; display: block; text-align: left;"
                viewLogEl.target = "_blank"

                resolve(data)
            }

            obs.disconnect()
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

    return [monitor, () => abort.abort()]
}
