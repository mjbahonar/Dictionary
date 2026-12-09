'use strict';
// The chosen theme (Modern, Paper or Forest), set before the page is drawn so it does not flash.
try {
  const theme = localStorage.getItem('gui.theme');
  if (theme === 'paper' || theme === 'forest') document.documentElement.dataset.theme = theme;
} catch { /* No saved theme. */ }
