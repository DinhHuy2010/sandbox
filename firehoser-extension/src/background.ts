import { connectLiveReload } from "./dev/reload.ts";

declare const __DEV__: boolean;

if (__DEV__) {
  connectLiveReload();
}
console.log("Background script loaded!");

chrome.runtime.onInstalled.addListener(() => {
  console.log("Extension installed");
});

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  console.log("Received message in background script:", message);
  console.log("Sender:", sender);
  const response = { status: "success", receivedMessage: message };
  sendResponse(response);
});