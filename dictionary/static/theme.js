'use strict';
// The chosen theme (see THEMES in app.js), kept by the app (page.json) and in the browser, set before the page is drawn so it does not flash.
try {
  const theme = document.documentElement.dataset.keptTheme || localStorage.getItem('gui.theme');
  if (['calm', 'paper', 'forest', 'bold', 'retro', 'middleearth', 'gazette', 'monsters', 'ubuntu', 'xp', 'mac', 'ios', 'notebook'].includes(theme)) document.documentElement.dataset.theme = theme;
} catch { /* No saved theme. */ }
