'use strict';
// The chosen theme (see THEMES in app.js), set before the page is drawn so it does not flash.
try {
  const theme = localStorage.getItem('gui.theme');
  if (['paper', 'forest', 'isfahan', 'persia', 'norway', 'bold', 'retro', 'pastel'].includes(theme)) document.documentElement.dataset.theme = theme;
} catch { /* No saved theme. */ }
