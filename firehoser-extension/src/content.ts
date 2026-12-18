console.log("Content script loaded!");

const seenEvents = new WeakSet<Event>();

const allowedEvents = [
    "click",
    "dblclick",
    "resize",
    "scroll",
    "focus",
    "blur",
    "load",
    "visibilitychange",
    "keydown",
    "keyup",
] as const;

interface EventMetadata {
    type: string;
    captureMethod: string;
    targetTag: string;
    timestamp: number;
    isTrusted: boolean;
    bubbles: boolean;
    cancelable: boolean;
    composed: boolean;
}

function getTargetTag(target: EventTarget | null): string {
    if (target instanceof Element) {
        return target.tagName;
    }

    if (target instanceof Document) {
        return "DOCUMENT";
    }

    if (target instanceof Window) {
        return "WINDOW";
    }

    return "UNKNOWN";
}

function logEvent(event: Event, source: string): void {
    if (seenEvents.has(event)) return;
    seenEvents.add(event);

    const payload: EventMetadata = {
        type: event.type,
        captureMethod: source,
        targetTag: getTargetTag(event.target),
        timestamp: Date.now(),
        isTrusted: event.isTrusted,
        bubbles: event.bubbles,
        cancelable: event.cancelable,
        composed: event.composed,
    };

    void chrome.runtime.sendMessage({
        source: "EXT_EVENT_CAPTURE",
        payload,
    }).catch(console.error);
}

for (const eventName of allowedEvents) {
    addEventListener(
        eventName,
        (event) => logEvent(event, "globalCapture"),
        {
            capture: true,
            passive: true,
        },
    );
}