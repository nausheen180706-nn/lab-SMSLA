/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        navy: {
          900: '#0b192c',
          800: '#122640',
          700: '#1c3557',
        },
        emerald: {
          600: '#059669',
          700: '#047857',
        },
      },
    },
  },
  plugins: [],
}
