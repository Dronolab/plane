// Dronolab: link preview (Discord, Teams, ...) for the public onboarding guide.
// Crawlers don't run JavaScript, so they only see index.html, which carries Plane's preview.
// Writes onboarding-guide.html: the same app shell with the guide's own title and image.
// Caddy serves it for /onboarding-guide. Run after the web build, from apps/web.

import { readFileSync, writeFileSync } from "node:fs";

const TITLE = "Dronolab Initiation";
const IMAGE = "/onboarding-guide-preview.jpg"; // in public/, 1200x630

const DIR = "build/client";
let html = readFileSync(`${DIR}/index.html`, "utf8");

const REMOVED = [
  /<title>[^<]*<\/title>/g,
  /<meta name="(?:description|keywords)"[^>]*>/g,
  /<meta property="og:[^"]*"[^>]*>/g,
  /<meta name="twitter:[^"]*"[^>]*>/g,
];
for (const pattern of REMOVED) {
  if (!pattern.test(html)) throw new Error(`index.html has nothing matching ${pattern}; update this script`);
  html = html.replace(pattern, "");
}

const tags = [
  `<title>${TITLE}</title>`,
  `<meta name="robots" content="noindex, nofollow"/>`,
  `<meta property="og:type" content="website"/>`,
  `<meta property="og:title" content="${TITLE}"/>`,
  `<meta property="og:image" content="${IMAGE}"/>`,
  `<meta property="og:image:type" content="image/jpeg"/>`,
  `<meta property="og:image:width" content="1200"/>`,
  `<meta property="og:image:height" content="630"/>`,
  `<meta property="og:image:alt" content="${TITLE}"/>`,
  `<meta name="twitter:card" content="summary_large_image"/>`,
  `<meta name="twitter:title" content="${TITLE}"/>`,
  `<meta name="twitter:image" content="${IMAGE}"/>`,
];
if (!html.includes("</head>")) throw new Error("index.html has no </head>");
writeFileSync(`${DIR}/onboarding-guide.html`, html.replace("</head>", `${tags.join("")}</head>`));
console.log("wrote onboarding-guide.html");
