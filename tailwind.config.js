/** @type {import('tailwindcss').Config} */
// Lokalny CSS zamiast Tailwind CDN (runtime w przeglądarce).
// Regeneracja po dodaniu nowych klas w index.html/app.js:
// npx tailwindcss@3.4.17 -c tailwind.config.js -i styles.src.css -o styles.css --minify
module.exports = {
  content: ['./index.html', './app.js'],
  theme: { extend: {} },
  plugins: []
};
