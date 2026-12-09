// ==UserScript==
// @name         Lotte Go Vap - Doomsday Superflex Helper
// @namespace    https://github.com/dodangquang/doomsday-ticket-hunter
// @version      1.0.0
// @description  Highlight Doomsday, Superflex/Superplex, and evening Dec 18 showtimes on Lotte Cinema VN
// @match        https://www.lottecinemavn.com/*
// @match        https://lottecinemavn.com/*
// @grant        none
// ==/UserScript==

(function () {
  "use strict";

  const STYLE = document.createElement("style");
  STYLE.textContent = `
    .doomsday-highlight {
      outline: 3px solid #ef4444 !important;
      box-shadow: 0 0 16px rgba(239, 68, 68, 0.7) !important;
      background-color: rgba(239, 68, 68, 0.14) !important;
      animation: ddPulse 1.2s infinite;
    }
    @keyframes ddPulse {
      0%, 100% { transform: scale(1); }
      50% { transform: scale(1.03); }
    }
  `;
  document.head.appendChild(STYLE);

  function scanAndHighlight() {
    const nodes = document.querySelectorAll("a, button, li, span, div, strong, p");
    for (const el of nodes) {
      if (el.children.length > 3) continue;
      const text = (el.textContent || "").trim().toLowerCase();
      if (!text || text.length > 120) continue;
      if (
        text.includes("doomsday") ||
        text.includes("superflex") ||
        text.includes("superplex") ||
        text.includes("gò vấp")
      ) {
        el.classList.add("doomsday-highlight");
      }
    }
  }

  setInterval(scanAndHighlight, 1200);
})();
