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
    const logText = (await logResp.json()).join("\n")
    await fetch(config.url, {
        method: "POST",
        headers: {
            "Content-Type": "application/json",
        },
        body: JSON.stringify(
            {
                log: logText,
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
