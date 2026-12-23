/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        cream: {
          50: '#FDFCFA',
          100: '#FAF7F2',
          200: '#F2ECE1',
        },
        stonewarm: {
          200: '#E8E2D6',
          300: '#D6CCBC',
          500: '#857C6F',
          600: '#6B6358',
          700: '#4F4940',
        },
        slateink: {
          700: '#3C4752',
          800: '#2C353D',
          900: '#1F262C',
        },
        terracotta: {
          100: '#F6E8E0',
          500: '#B86B43',
          600: '#9B5633',
          700: '#7D4427',
        },
      },
      fontFamily: {
        serif: ['"Newsreader"', 'Georgia', 'Cambria', '"Times New Roman"', 'serif'],
        sans: ['"Inter"', 'system-ui', '-apple-system', 'Segoe UI', 'sans-serif'],
      },
      boxShadow: {
        soft: '0 8px 30px -12px rgba(44, 53, 61, 0.12)',
        card: '0 2px 12px -4px rgba(44, 53, 61, 0.08)',
      },
    },
  },
  plugins: [],
};
