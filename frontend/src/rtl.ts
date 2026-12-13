// Lets every piece of text align by its own language: Arabic reads right to left,
// English stays left to right. Runs once and also covers elements React adds later.
const SELECTOR = [
  "p",
  "li",
  "h1",
  "h2",
  "h3",
  "h4",
  "blockquote",
  "td",
  "th",
  "dd",
  "summary",
  "textarea",
  "input:not([type])",
  'input[type="text"]',
  'input[type="search"]',
].join(",");

function mark(node: Node): void {
  if (!(node instanceof Element)) return;
  const targets: Element[] = node.matches(SELECTOR) ? [node] : [];
  node.querySelectorAll(SELECTOR).forEach((element) => targets.push(element));
  for (const element of targets) {
    if (!element.hasAttribute("dir")) element.setAttribute("dir", "auto");
  }
}

function start(): void {
  mark(document.body);
  new MutationObserver((records) => {
    for (const record of records) record.addedNodes.forEach((added) => mark(added));
  }).observe(document.body, { childList: true, subtree: true });
}

if (typeof document !== "undefined" && document.body) start();
