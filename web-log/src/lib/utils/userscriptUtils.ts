import React from "react"
import { createRoot } from "react-dom/client"
import { App, AppConfig } from "../app/app"
import { LogDb } from "../logDb/logDb"
import { ALT_DOMAIN, MAIN_DOMAIN } from "../ui/constants"

export interface MountReactOptions {
    targetEl?: HTMLElement
}

export async function mountReact<T extends React.JSXElementConstructor<any>>(
    component: T,
    props: React.ComponentProps<T>,
    { targetEl }: MountReactOptions = {},
) {
    if (!targetEl) {
        document.body.innerHTML = `
            <div id="root" className="h-full w-full">

            </div>
        `
        targetEl = document.querySelector<HTMLDivElement>("#root")!
        document.body.classList.add("dark")
        document.title = "HvLog"
    }

    const rootComponent = React.createElement(component, props)
    const reactEl = createRoot(targetEl)
    reactEl.render(rootComponent)

    targetEl.addEventListener("unmountme", () => {
        reactEl.unmount()
        targetEl.remove()
    })

    return reactEl
}

export function readUrl(override?: string) {
    const parts = (override ?? window.location.pathname)
        .split("/")
        .filter((part) => !!part.length)
        .map((part) => part.toLowerCase())

    let isIsekai = false
    if (parts[0] === "isekai") {
        isIsekai = true
        parts.shift()
    }

    const isAlt = window.location.origin === ALT_DOMAIN

    const url = new URL(window.location.href)

    return {
        isAlt,
        isIsekai,
        parts,
        params: url.searchParams,
    }
}

export type RootComponent<T = {}> = React.FC<
    {
        app: App
        persistentDb: LogDb
        isekaiDb: LogDb
    } & T
>

export function isChrome() {
    return !!(window as any).chrome
}

export function calcStorageStrategy(config: AppConfig) {
    let storageStrategy = config.storageStrategy
    if (storageStrategy === "auto") {
        storageStrategy = isChrome() ? "separate" : "syncToAlt"
    }

    const isAlt = readUrl().isAlt
    const isMain = !isAlt

    // prettier-ignore
    const isSyncOrigin = 
        false
        || storageStrategy === 'syncToAlt' && isAlt
        || storageStrategy === 'syncToMain' && isMain

    // prettier-ignore
    const isFlushOrigin = 
        false
        || storageStrategy === 'flushToAlt' && isAlt
        || storageStrategy === 'flushToMain' && isMain
        || storageStrategy === 'separate'

    let preferredDomain
    let forceRedirect
    if (storageStrategy === "syncToMain") {
        preferredDomain = MAIN_DOMAIN
        forceRedirect = true
    } else if (storageStrategy === "syncToAlt") {
        preferredDomain = ALT_DOMAIN
        forceRedirect = true
    } else if (storageStrategy === "flushToMain") {
        preferredDomain = MAIN_DOMAIN
        forceRedirect = false
    } else {
        // flushToAlt
        preferredDomain = ALT_DOMAIN
        forceRedirect = false
    }

    return {
        storageStrategy,
        isSyncOrigin,
        isFlushOrigin,
        isAlt,
        isMain,
        preferredDomain,
        forceRedirect,
    }
}

export function readLocation() {
    if (!!document.querySelector("#textlog")) {
        return "battle"
    } else if (!!document.querySelector("#riddlemaster")) {
        return "riddlemaster"
    } else if (readUrl().parts[0] === "hvlog") {
        return "hvlog"
    } else {
        return "oob"
    }
}
