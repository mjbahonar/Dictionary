'use strict';
// The chosen theme (Modern or Paper), set before the page is drawn so it does not flash.
try {
  if (localStorage.getItem('gui.theme') === 'paper') document.documentElement.dataset.theme = 'paper';
} catch { /* No saved theme. */ }
