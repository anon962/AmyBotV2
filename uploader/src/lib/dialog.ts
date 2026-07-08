import dialogTemplate from "./dialog.html?raw"
import { renderHTML } from "./utils"

export function openDialog(
    shadow: ShadowRoot,
    onClose: (dialog: HTMLDialogElement) => void,
) {
    const root = renderHTML(dialogTemplate)
    shadow.appendChild(root)

    const dialog = shadow.querySelector("dialog")!

    dialog.showModal()

    // Clsoe on backdrop click
    dialog.addEventListener("click", (ev) => {
        const r = dialog.getBoundingClientRect()
        if (
            ![
                r.top <= ev.clientY,
                ev.clientY <= r.top + r.height,
                r.left <= ev.clientX,
                ev.clientX <= r.left + r.width,
            ].every((x) => x)
        ) {
            onClose(dialog)
        }
    })

    return { shadow, root, dialog }
}
