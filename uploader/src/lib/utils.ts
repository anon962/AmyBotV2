export function qa<T extends Element>(
    el: Element | Document,
    selector: string,
): T[] {
    return [...el.querySelectorAll(selector)] as T[]
}

export function renderHTML<T extends HTMLElement = HTMLElement>(
    template: string,
) {
    const templateEl = document.createElement("template")
    templateEl.innerHTML = template.trim()
    return templateEl.content.firstElementChild as T
}

export function throwOnStatus(resp: Response) {
    if (!resp.ok) {
        throw new Error(`${resp.status} ${resp.statusText} for ${resp.url}`)
    }
}
