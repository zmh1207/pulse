/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        canvas: '#000000',
        surface: '#161617',
        hairline: 'rgba(255,255,255,0.12)',
        ink: '#F5F5F7',
        subink: '#A1A1A6',
        accent: '#2997FF',
        up: '#30D158',
        down: '#FF453A',
      },
      fontFamily: {
        display: ['"SF Pro Display"', 'Inter', '"PingFang SC"', '"Microsoft YaHei"', 'system-ui', 'sans-serif'],
        mono: ['"SF Mono"', '"JetBrains Mono"', '"Roboto Mono"', 'ui-monospace', 'monospace'],
      },
    },
  },
  plugins: [],
}
