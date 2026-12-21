/** Sends the browser to a short-lived file link (a download). Its own module so tests can replace it. */
export function openFile(url: string): void {
  window.location.assign(url);
}
