/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'InterVariable', '"Segoe UI"', 'system-ui', '-apple-system', 'Roboto', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'SFMono-Regular', 'Menlo', 'Consolas', 'monospace'],
      },
      fontSize: {
        // Thang chữ thống nhất: label 12 · body 14 · title 15/18 · page 22 · display 28+
        '2xs': ['11px', { lineHeight: '16px' }],
      },
      colors: {
        canvas: '#f5f7fa',
        ink: '#1f1f1f',
        // Xanh dương đậm kiểu nền tảng học trực tuyến (primary = 600).
        brand: {
          50: '#eef4ff', 100: '#d9e6fd', 200: '#b5cdfb', 300: '#82acf7', 400: '#4a84f0',
          500: '#1f66e5', 600: '#0056d2', 700: '#0047b3', 800: '#003a92', 900: '#002f75', 950: '#001d4a',
        },
      },
      borderRadius: { xl: '12px', '2xl': '16px' },
      boxShadow: {
        card: '0 1px 2px rgba(15,23,42,.04)',
        pop: '0 4px 12px -2px rgba(15,23,42,.08), 0 2px 4px -2px rgba(15,23,42,.06)',
        lift: '0 12px 32px -12px rgba(15,23,42,.16)',
      },
      keyframes: {
        'fade-in': { from: { opacity: 0, transform: 'translateY(3px)' }, to: { opacity: 1, transform: 'none' } },
        'slide-in': { from: { transform: 'translateX(24px)', opacity: 0 }, to: { transform: 'none', opacity: 1 } },
      },
      animation: { 'fade-in': 'fade-in .2s ease-out both', 'slide-in': 'slide-in .22s cubic-bezier(.2,.8,.2,1) both' },
    },
  },
  plugins: [],
}
