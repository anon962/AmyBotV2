const DEFAULT_CONFIG = () => ({
    url: "https://hvdata.gisadan.dev/battle_logs",
    publish_at_dawn: false,
    hide_user: false,
})

const config = DEFAULT_CONFIG()

let didUpload = false

new MutationObserver(async () => {
    if (didUpload) {
        return
    }

    const logHref = qa<HTMLAnchorElement>(document, "a[download]").filter(
        (el) => !!/log/i.test(el.textContent),
    )[0]?.href
    if (!logHref) {
        return
    }

    didUpload = true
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

    await fetch(config.url, {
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
    })
}).observe(document.body, {
    childList: true,
    subtree: true,
})

function qa<T extends Element>(el: Element | Document, selector: string): T[] {
    return [...el.querySelectorAll(selector)] as T[]
}
